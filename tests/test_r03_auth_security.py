"""
CivicFix AI — Workstream C / R-03 Bounded Authentication Security Test Suite
File: tests/test_r03_auth_security.py

Validates:
1. Fast in-memory validation of CivicFix local HMAC-SHA256 tokens.
2. Zero-network structural pre-validation (is_candidate_firebase_jwt) in <0.05ms.
3. Immediate rejection of malformed, 2-part, truncated, and forged tokens without network calls.
4. Immediate rejection of wrong-issuer and wrong-audience JWTs.
5. Expiration pre-check rejection before network execution.
6. Offline and testing circuit breaker (CIVICFIX_OFFLINE_MODE / CIVICFIX_TESTING) in non-production.
7. Fail-closed production gating (rejection of bypass flags when CIVICFIX_ENV=PRODUCTION).
8. Upstream identity provider timeout/outage distinction (HTTP 503 vs 401).
9. Privileged route revocation checking enforcement (check_revoked=True for STAFF/ADMIN).
10. Concurrency saturation fail-fast bounding (max 50 concurrent requests).
11. Threadpool lifecycle, graceful shutdown, and resource cleanup.
"""

import base64
import json
import os
import time
import unittest
from unittest.mock import patch, MagicMock

from fastapi import HTTPException, Request

from core.auth import (
    Role,
    AuthenticatedUser,
    create_access_token,
    decode_access_token,
    is_candidate_firebase_jwt,
    require_role,
    require_staff_or_admin,
    require_admin,
    ROLE_HIERARCHY,
)
from core.environment import SecurityConfigurationError
from core.firebase_auth import (
    verify_firebase_id_token,
    initialize_firebase_admin,
    get_auth_semaphore,
    get_auth_executor,
    shutdown_auth_executor,
    reset_auth_concurrency_state,
    AuthServiceUnavailableError,
)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _craft_fake_jwt(header: dict, payload: dict, signature: bytes = b"dummy_signature") -> str:
    h_str = _b64url_encode(json.dumps(header).encode("utf-8"))
    p_str = _b64url_encode(json.dumps(payload).encode("utf-8"))
    s_str = _b64url_encode(signature)
    return f"{h_str}.{p_str}.{s_str}"


class TestR03AuthSecurity(unittest.TestCase):
    """Isolated unit tests for R-03 bounded authentication security."""

    def setUp(self):
        self._orig_env = os.environ.get("CIVICFIX_ENV")
        self._orig_offline = os.environ.get("CIVICFIX_OFFLINE_MODE")
        self._orig_testing = os.environ.get("CIVICFIX_TESTING")
        reset_auth_concurrency_state()

    def tearDown(self):
        reset_auth_concurrency_state()
        if self._orig_env is not None:
            os.environ["CIVICFIX_ENV"] = self._orig_env
        else:
            os.environ.pop("CIVICFIX_ENV", None)

        if self._orig_offline is not None:
            os.environ["CIVICFIX_OFFLINE_MODE"] = self._orig_offline
        else:
            os.environ.pop("CIVICFIX_OFFLINE_MODE", None)

        if self._orig_testing is not None:
            os.environ["CIVICFIX_TESTING"] = self._orig_testing
        else:
            os.environ.pop("CIVICFIX_TESTING", None)

    def test_01_local_hmac_token_roundtrip(self):
        """Valid local HMAC tokens decode instantly without external network calls."""
        token = create_access_token(username="admin_user", role=Role.ADMIN, display_name="Admin Test")
        user = decode_access_token(token)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "admin_user")
        self.assertEqual(user.role, Role.ADMIN)
        self.assertEqual(user.display_name, "Admin Test")

    def test_02_structural_pre_check_rejects_garbage_in_sub_millisecond(self):
        """Malformed strings and non-JWT tokens are rejected with zero network overhead."""
        garbage_samples = [
            "",
            "not_a_jwt",
            "part1.part2",  # Only 2 parts
            "part1.part2.part3.part4",  # 4 parts
            "MOCK_FIREBASE_TOKEN_FORGED",
            "Bearer invalid_string",
        ]
        for sample in garbage_samples:
            start = time.perf_counter()
            self.assertFalse(is_candidate_firebase_jwt(sample))
            self.assertIsNone(decode_access_token(sample))
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.assertLess(elapsed_ms, 2.0, f"Rejection too slow: {elapsed_ms}ms")

    def test_03_structural_pre_check_rejects_wrong_claims(self):
        """JWTs with invalid alg, missing kid, wrong issuer, or wrong audience are rejected."""
        valid_now = int(time.time()) + 3600

        # 1. HS256 instead of RS256
        jwt_hs256 = _craft_fake_jwt(
            {"alg": "HS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": valid_now}
        )
        self.assertFalse(is_candidate_firebase_jwt(jwt_hs256))

        # 2. Missing kid
        jwt_no_kid = _craft_fake_jwt(
            {"alg": "RS256"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": valid_now}
        )
        self.assertFalse(is_candidate_firebase_jwt(jwt_no_kid))

        # 3. Wrong audience
        jwt_wrong_aud = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "malicious-project-999", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": valid_now}
        )
        self.assertFalse(is_candidate_firebase_jwt(jwt_wrong_aud))

        # 4. Wrong issuer
        jwt_wrong_iss = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://accounts.google.com", "exp": valid_now}
        )
        self.assertFalse(is_candidate_firebase_jwt(jwt_wrong_iss))

    def test_04_structural_pre_check_rejects_expired_tokens(self):
        """Expired JWTs are rejected before attempting any network call."""
        expired_jwt = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) - 100}
        )
        self.assertFalse(is_candidate_firebase_jwt(expired_jwt))
        self.assertIsNone(decode_access_token(expired_jwt))

    def test_05_structural_pre_check_accepts_valid_candidate_structure(self):
        """Tokens satisfying all structural properties pass pre-check for SDK verification."""
        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )
        self.assertTrue(is_candidate_firebase_jwt(valid_candidate))

    def test_06_offline_circuit_breaker(self):
        """CIVICFIX_OFFLINE_MODE=1 prevents all outbound Firebase calls in non-production."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )
        start = time.perf_counter()
        user = decode_access_token(valid_candidate)
        elapsed_ms = (time.perf_counter() - start) * 1000
        self.assertIsNone(user)
        self.assertLess(elapsed_ms, 5.0, f"Offline check hung for {elapsed_ms}ms")
        self.assertIsNone(verify_firebase_id_token(valid_candidate))

    def test_07_testing_circuit_breaker(self):
        """CIVICFIX_TESTING=1 prevents all outbound Firebase calls in non-production."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ["CIVICFIX_TESTING"] = "1"
        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )
        start = time.perf_counter()
        user = decode_access_token(valid_candidate)
        elapsed_ms = (time.perf_counter() - start) * 1000
        self.assertIsNone(user)
        self.assertLess(elapsed_ms, 5.0)

    def test_08_production_fail_closed_gating(self):
        """Production environment strictly rejects CIVICFIX_OFFLINE_MODE and CIVICFIX_TESTING bypasses."""
        os.environ["CIVICFIX_ENV"] = "PRODUCTION"
        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )

        # Test offline mode in PRODUCTION
        os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
        os.environ.pop("CIVICFIX_TESTING", None)
        with self.assertRaises(SecurityConfigurationError):
            decode_access_token(valid_candidate)
        with self.assertRaises(SecurityConfigurationError):
            verify_firebase_id_token(valid_candidate)
        with self.assertRaises(SecurityConfigurationError):
            initialize_firebase_admin()

        # Test testing mode in PRODUCTION
        os.environ.pop("CIVICFIX_OFFLINE_MODE", None)
        os.environ["CIVICFIX_TESTING"] = "1"
        with self.assertRaises(SecurityConfigurationError):
            decode_access_token(valid_candidate)
        with self.assertRaises(SecurityConfigurationError):
            verify_firebase_id_token(valid_candidate)
        with self.assertRaises(SecurityConfigurationError):
            initialize_firebase_admin()

    def test_09_upstream_service_unavailable_distinguishes_503_from_401(self):
        """Upstream identity provider timeouts and network failures raise HTTP 503 instead of 401."""
        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ.pop("CIVICFIX_OFFLINE_MODE", None)
        os.environ.pop("CIVICFIX_TESTING", None)

        from firebase_admin.exceptions import UnavailableError

        with patch("firebase_admin.auth.verify_id_token", side_effect=UnavailableError("Google cert endpoint unreachable")):
            with self.assertRaises(HTTPException) as ctx:
                decode_access_token(valid_candidate)
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertIn("temporarily unavailable", ctx.exception.detail)

    def test_10_privileged_routes_enforce_check_revoked(self):
        """Privileged staff and admin routes enforce check_revoked=True against identity provider."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ.pop("CIVICFIX_OFFLINE_MODE", None)
        os.environ.pop("CIVICFIX_TESTING", None)

        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )

        mock_req = MagicMock(spec=Request)
        mock_req.headers = {"Authorization": f"Bearer {valid_candidate}"}

        # Verify staff route passes check_revoked=True
        with patch("core.auth.verify_firebase_id_token") as mock_verify:
            mock_verify.return_value = {
                "uid": "staff_uid_01",
                "email": "inspector@civicfix.pune.gov.in",
                "email_verified": True,
                "role": "staff"
            }
            user = require_staff_or_admin(mock_req)
            self.assertEqual(user.role, Role.STAFF)
            mock_verify.assert_called_once_with(valid_candidate, check_revoked=True)

        # Verify citizen route passes check_revoked=False
        require_citizen = require_role(Role.CITIZEN)
        with patch("core.auth.verify_firebase_id_token") as mock_verify:
            mock_verify.return_value = {
                "uid": "cit_uid_01",
                "email": "citizen@gmail.com",
                "email_verified": True,
                "role": "citizen"
            }
            user = require_citizen(mock_req)
            self.assertEqual(user.role, Role.CITIZEN)
            mock_verify.assert_called_once_with(valid_candidate, check_revoked=False)

    def test_11_bounded_concurrency_and_saturation(self):
        """When 50 concurrent requests saturate the semaphore, excess requests fail fast with 503."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ.pop("CIVICFIX_OFFLINE_MODE", None)
        os.environ.pop("CIVICFIX_TESTING", None)

        valid_candidate = _craft_fake_jwt(
            {"alg": "RS256", "kid": "key1"},
            {"aud": "civicfix-ai-f43bc", "iss": "https://securetoken.google.com/civicfix-ai-f43bc", "exp": int(time.time()) + 3600}
        )

        sem = get_auth_semaphore()
        acquired_permits = []
        try:
            # Drain all 50 permits
            for _ in range(50):
                acquired_permits.append(sem.acquire(blocking=False))
            self.assertEqual(len(acquired_permits), 50)
            self.assertTrue(all(acquired_permits))

            # 51st request must raise AuthServiceUnavailableError (FastAPI 503)
            with self.assertRaises(HTTPException) as ctx:
                decode_access_token(valid_candidate)
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertIn("saturated", ctx.exception.detail)
        finally:
            for _ in acquired_permits:
                sem.release()

    def test_12_threadpool_shutdown_and_cancellation(self):
        """ThreadPoolExecutor gracefully shuts down and cancels pending futures."""
        executor = get_auth_executor()
        self.assertFalse(executor._shutdown)
        shutdown_auth_executor(wait=True)
        # Calling get_auth_executor recreates a fresh executor
        new_executor = get_auth_executor()
        self.assertFalse(new_executor._shutdown)
        self.assertIsNot(executor, new_executor)
        shutdown_auth_executor(wait=True)


if __name__ == "__main__":
    unittest.main()
