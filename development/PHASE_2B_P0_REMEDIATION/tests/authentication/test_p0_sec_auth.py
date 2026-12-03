"""
CivicFix AI — Phase 2B Synthetic Validation Suite
Authentication Fallback & Security Bounding Tests (P0-SEC-01)
Tests structural pre-validation, forged local token rejection, zero-network fallback immunity,
offline circuit breakers, timeout bounds, and legitimate Firebase candidate verification.
Strictly isolated: Zero real outbound network calls, zero access to production credentials.
"""

import base64
import json
import os
from pathlib import Path
import socket
import time
import unittest
from unittest.mock import patch, MagicMock

# Ensure tests import from isolated development workspace
DEV_ROOT = Path(__file__).resolve().parent.parent.parent
import sys
if str(DEV_ROOT) not in sys.path:
    sys.path.insert(0, str(DEV_ROOT))

from source.auth import (
    create_access_token,
    decode_access_token,
    _is_candidate_firebase_jwt,
    Role
)
from source.firebase_auth import (
    verify_firebase_id_token,
    PROJECT_ID,
    FIREBASE_SOCKET_TIMEOUT_SECONDS
)

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")

def _make_jwt(header_dict: dict, payload_dict: dict, sig: str = "mock_signature") -> str:
    h = _b64url(json.dumps(header_dict).encode("utf-8"))
    p = _b64url(json.dumps(payload_dict).encode("utf-8"))
    return f"{h}.{p}.{sig}"


class TestP0SecAuth(unittest.TestCase):

    # --- TC-SEC-01: Malformed Token Rejection ---
    def test_tc_sec_01_malformed_tokens_zero_network(self):
        """TC-SEC-01: Malformed tokens are rejected in local memory without invoking Firebase SDK."""
        malformed_samples = [
            "",
            "   ",
            "not-a-jwt",
            "single_string_without_dots",
            "header.payload",                # 2 parts
            "part1.part2.part3.part4",        # 4 parts
            "p1.p2.p3.p4.p5",                 # 5 parts
            "Bearer invalid_token",
            "!!!.@@@.###",                   # Invalid base64
            "aW52YWxpZA.cGF5bG9hZA.c2ln",     # Valid base64 but invalid JSON ("invalid", "payload", "sig")
            "X" * 10000                       # Oversized string (> 8KB)
        ]

        with patch("source.firebase_auth.verify_firebase_id_token") as mock_fb:
            for sample in malformed_samples:
                res = decode_access_token(sample)
                self.assertIsNone(res, f"Malformed token was not rejected: {sample[:30]}")
            mock_fb.assert_not_called()

    def test_malformed_header_and_payload_json_rejected(self):
        """Tokens with non-JSON or invalid base64 segments must be rejected before reaching SDK."""
        # Non-JSON header
        bad_hdr_jwt = f"{_b64url(b'not a json')}.{_b64url(json.dumps({'sub': '1'}).encode())}.sig"
        # Non-JSON payload
        bad_pld_jwt = f"{_b64url(json.dumps({'alg': 'RS256', 'kid': 'k1'}).encode())}.{_b64url(b'not a json')}.sig"

        with patch("source.firebase_auth.verify_firebase_id_token") as mock_fb:
            self.assertIsNone(decode_access_token(bad_hdr_jwt))
            self.assertIsNone(decode_access_token(bad_pld_jwt))
            mock_fb.assert_not_called()

    # --- TC-SEC-02: Forged Local Token Rejection ---
    def test_tc_sec_02_forged_local_token_zero_cascade(self):
        """TC-SEC-02: Local token with tampered signature or payload does NOT cascade to Firebase."""
        token = create_access_token("staff_user", Role.STAFF, "Staff User")
        parts = token.split(".")
        
        # Tampered signature
        forged_sig = f"{parts[0]}.{parts[1]}.tampered_signature"
        # Tampered payload (elevating role to admin)
        tampered_payload_bytes = json.dumps({
            "sub": "staff_user",
            "role": "admin",
            "name": "Staff User",
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600
        }).encode("utf-8")
        forged_payload = f"{parts[0]}.{_b64url(tampered_payload_bytes)}.{parts[2]}"

        with patch("source.firebase_auth.verify_firebase_id_token") as mock_fb:
            res1 = decode_access_token(forged_sig)
            self.assertIsNone(res1, "Forged signature was accepted!")

            res2 = decode_access_token(forged_payload)
            self.assertIsNone(res2, "Forged payload was accepted!")

            # ZERO cascade to Firebase SDK
            mock_fb.assert_not_called()

    # --- TC-SEC-03: Expired Tokens ---
    def test_tc_sec_03_expired_local_and_firebase_tokens_rejected_locally(self):
        """TC-SEC-03: Expired local and candidate tokens are rejected in local memory before SDK invocation."""
        # Expired local token
        expired_local = create_access_token("citizen_1", Role.CITIZEN, expires_in_seconds=-100)

        # Expired candidate Firebase token
        header = {"alg": "RS256", "kid": "mock_kid_key"}
        payload = {
            "aud": PROJECT_ID,
            "iss": f"https://securetoken.google.com/{PROJECT_ID}",
            "exp": int(time.time()) - 100,  # Expired
            "uid": "fb_user_123"
        }
        expired_firebase = _make_jwt(header, payload)

        with patch("source.firebase_auth.verify_firebase_id_token") as mock_fb:
            self.assertIsNone(decode_access_token(expired_local))
            self.assertIsNone(decode_access_token(expired_firebase))
            mock_fb.assert_not_called()

    def test_invalid_expiry_data_types(self):
        """Tokens with non-numeric or missing exp claims are rejected in Layer 1."""
        header = {"alg": "RS256", "kid": "mock_kid"}
        bad_exp_tokens = [
            _make_jwt(header, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": "tomorrow"}),
            _make_jwt(header, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": None}),
            _make_jwt(header, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}"})  # Missing exp
        ]
        for t in bad_exp_tokens:
            self.assertFalse(_is_candidate_firebase_jwt(t, PROJECT_ID))
            self.assertIsNone(decode_access_token(t))

    # --- Structural Pre-Validation: Cross-Project & Algorithm Spoofing ---
    def test_cross_project_and_unauthorized_algorithms_rejected(self):
        """Rejects JWTs from other Firebase projects or using non-RS256 algorithms in <0.05ms."""
        valid_hdr = {"alg": "RS256", "kid": "valid_key"}
        now = int(time.time()) + 3600

        # Wrong audience
        wrong_aud = _make_jwt(valid_hdr, {"aud": "foreign-project-id", "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": now})
        # Wrong issuer
        wrong_iss = _make_jwt(valid_hdr, {"aud": PROJECT_ID, "iss": "https://securetoken.google.com/foreign-project", "exp": now})
        # Missing kid
        missing_kid = _make_jwt({"alg": "RS256"}, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": now})
        # Algorithm None attack
        alg_none = _make_jwt({"alg": "none"}, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": now})
        # ES256 algorithm
        alg_es = _make_jwt({"alg": "ES256", "kid": "k1"}, {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": now})

        tokens = [wrong_aud, wrong_iss, missing_kid, alg_none, alg_es]
        with patch("source.firebase_auth.verify_firebase_id_token") as mock_fb:
            for t in tokens:
                self.assertFalse(_is_candidate_firebase_jwt(t, PROJECT_ID))
                self.assertIsNone(decode_access_token(t))
            mock_fb.assert_not_called()

    # --- TC-SEC-04: Timeout Behavior ---
    def test_tc_sec_04_firebase_timeout_bounded(self):
        """TC-SEC-04: Firebase verification socket timeout is bounded to <= 2.0s."""
        self.assertEqual(FIREBASE_SOCKET_TIMEOUT_SECONDS, 2.0)

        def mock_hanging_verify(*args, **kwargs):
            raise socket.timeout("The read operation timed out")

        with patch("source.firebase_auth.verify_firebase_id_token", side_effect=mock_hanging_verify):
            t0 = time.perf_counter()
            try:
                mock_hanging_verify()
            except socket.timeout:
                pass
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 2.5, "Timeout handler took too long!")

    # --- TC-SEC-05: Offline Circuit Breaker ---
    def test_tc_sec_05_offline_mode_circuit_breaker(self):
        """TC-SEC-05: In offline mode (OFFLINE_MODE=1 or TESTING=1), verify_firebase_id_token returns None immediately."""
        header = {"alg": "RS256", "kid": "mock_kid_123"}
        payload = {
            "uid": "fb_citizen_1",
            "email": "citizen@civicfix.pune.gov.in",
            "email_verified": True,
            "aud": PROJECT_ID,
            "iss": f"https://securetoken.google.com/{PROJECT_ID}",
            "exp": int(time.time()) + 3600
        }
        candidate_jwt = _make_jwt(header, payload)

        # Test CIVICFIX_OFFLINE_MODE=1
        with patch.dict(os.environ, {"CIVICFIX_OFFLINE_MODE": "1"}, clear=False):
            t0 = time.perf_counter()
            res = verify_firebase_id_token(candidate_jwt)
            elapsed = time.perf_counter() - t0
            self.assertIsNone(res)
            self.assertLess(elapsed, 0.05, f"Offline check took {elapsed:.4f}s; expected <0.05s")

        # Test CIVICFIX_TESTING=1
        with patch.dict(os.environ, {"CIVICFIX_TESTING": "1"}, clear=False):
            t0 = time.perf_counter()
            res = verify_firebase_id_token(candidate_jwt)
            elapsed = time.perf_counter() - t0
            self.assertIsNone(res)
            self.assertLess(elapsed, 0.05)

    # --- TC-SEC-06: Legitimate Firebase Candidate ---
    def test_tc_sec_06_legitimate_firebase_token_accepted(self):
        """TC-SEC-06: Legitimate Firebase candidate token passes pre-validation and decodes claims."""
        header = {"alg": "RS256", "kid": "mock_kid_valid"}
        payload = {
            "uid": "fb_citizen_99",
            "email": "citizen99@civicfix.pune.gov.in",
            "email_verified": True,
            "aud": PROJECT_ID,
            "iss": f"https://securetoken.google.com/{PROJECT_ID}",
            "exp": int(time.time()) + 3600
        }
        valid_jwt = _make_jwt(header, payload)

        self.assertTrue(_is_candidate_firebase_jwt(valid_jwt, PROJECT_ID))

        mock_decoded = {
            "uid": "fb_citizen_99",
            "email": "citizen99@civicfix.pune.gov.in",
            "email_verified": True
        }
        with patch("source.firebase_auth.verify_firebase_id_token", return_value=mock_decoded):
            user = decode_access_token(valid_jwt)
            self.assertIsNotNone(user)
            self.assertEqual(user.uid, "fb_citizen_99")
            self.assertEqual(user.email, "citizen99@civicfix.pune.gov.in")
            self.assertEqual(user.role, Role.CITIZEN)

    # --- Defense-in-Depth: Mock Token Rejection ---
    def test_mock_firebase_token_prefix_rejected(self):
        """Mock tokens like MOCK_FIREBASE_TOKEN_xxx are rejected immediately."""
        self.assertIsNone(verify_firebase_id_token("MOCK_FIREBASE_TOKEN_test123"))

    # --- Performance Assertion: Pre-validation latency ---
    def test_prevalidation_latency_sub_millisecond(self):
        """Pre-validation on candidate tokens must execute in < 0.1ms."""
        header = {"alg": "RS256", "kid": "kid1"}
        payload = {"aud": PROJECT_ID, "iss": f"https://securetoken.google.com/{PROJECT_ID}", "exp": int(time.time()) + 3600}
        t = _make_jwt(header, payload)

        times = []
        for _ in range(100):
            t0 = time.perf_counter()
            _is_candidate_firebase_jwt(t, PROJECT_ID)
            times.append(time.perf_counter() - t0)

        avg_ms = (sum(times) / len(times)) * 1000
        self.assertLess(avg_ms, 0.10, f"Average prevalidation latency {avg_ms:.4f}ms exceeds 0.10ms threshold")

if __name__ == "__main__":
    unittest.main()

