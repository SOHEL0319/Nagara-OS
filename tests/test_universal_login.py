"""
CivicFix AI — Universal Authentication & 6-Digit Email OTP Test Suite
File: tests/test_universal_login.py

Verifies:
1. POST /api/auth/request-otp email validation, 30s cooldown, generic response without leaking plaintext OTP.
2. POST /api/auth/verify-otp validation against salted SHA-256 HMAC hash.
3. Role resolution across all handover personas (MUNICIPAL_HEAD, ADMIN, REVIEWER, VOLUNTEER).
4. Live sync with active municipal personnel store (onboarded staff resolution).
5. Auto-provisioning of unrecognized new emails as CITIZEN.
6. Security hardening:
   - Wrong OTP returns HTTP 401.
   - Lockout and invalidation after 5 failed attempts.
   - Single-use immediate invalidation (replay attack prevention).
   - Expired OTP code rejection (300-second TTL).
   - Zero plaintext OTP leakage across all responses.
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from civicfix_service.api import app
from core.database import DatabaseManager
from core.auth import (
    create_access_token,
    decode_access_token,
    get_otp_manager,
    get_otp_rate_limiter,
    resolve_email_role,
    Role,
    redact_email,
    send_otp_email,
)
from core.environment import SecurityConfigurationError
from core.personnel import get_personnel_store
from tests.test_r04_rbac_permissions import InProcessTestClient


class TestUniversalLoginOTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = InProcessTestClient(app)
        cls.otp_mgr = get_otp_manager()
        cls.rate_limiter = get_otp_rate_limiter()

    def setUp(self):
        # Reset in-memory OTP and rate limiter state between tests
        self.otp_mgr.clear()
        self.rate_limiter.clear()

    def tearDown(self):
        self.otp_mgr.clear()
        self.rate_limiter.clear()

    # --- 1. Request OTP Endpoint & Plaintext Leakage Guard ---
    def test_01_request_otp_success_and_never_leaks_plaintext(self):
        """Requesting an OTP returns generic confirmation and NEVER returns the plaintext OTP in JSON."""
        email = "sohelpersonal319@gmail.com"
        resp = self.client.request(
            "POST",
            "/api/auth/request-otp",
            json_body={"email": email}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "OTP_SENT")
        self.assertIn("expires_in", data)
        self.assertEqual(data["expires_in"], 300)

        # Critical security check: OTP plaintext must NEVER appear in JSON response
        self.assertNotIn("otp", data)
        self.assertNotIn("code", data)
        self.assertNotIn("token", data)
        # Verify no 6-digit numeric string leaked in raw text
        import re
        numbers = re.findall(r"\b\d{6}\b", resp.text)
        self.assertEqual(len(numbers), 0, f"Leaked 6-digit code in response: {numbers}")

    def test_02_request_otp_invalid_email(self):
        """Invalid email syntax returns HTTP 400."""
        for invalid_email in ["notanemail", "user@", "@domain.com", ""]:
            resp = self.client.request(
                "POST",
                "/api/auth/request-otp",
                json_body={"email": invalid_email}
            )
            self.assertEqual(resp.status_code, 400)

    def test_03_request_otp_cooldown_enforcement(self):
        """Requesting an OTP twice within 30 seconds triggers HTTP 429 Too Many Requests."""
        email = "cooldown_test@atmakur.gov.in"
        resp1 = self.client.request(
            "POST",
            "/api/auth/request-otp",
            json_body={"email": email}
        )
        self.assertEqual(resp1.status_code, 200)

        resp2 = self.client.request(
            "POST",
            "/api/auth/request-otp",
            json_body={"email": email}
        )
        self.assertEqual(resp2.status_code, 429)
        self.assertIn("wait", resp2.json()["detail"].lower())

    # --- 2. Full Role Resolution via OTP Verification ---
    def test_04_verify_otp_valid_routes_all_personas(self):
        """Valid OTP routes each handover persona directly to their respective role and workspace."""
        personas = [
            ("sohelpersonal319@gmail.com", "MUNICIPAL_HEAD", "municipal-head-view"),
            ("niatsohel219@gmail.com", "ADMIN", "admin-view"),
            ("nspersonal219@gmail.com", "REVIEWER", "reviewer-view"),
            ("rasheedtyresplanet@gmail.com", "VOLUNTEER", "volunteer-view"),
            ("nsohel219@gmail.com", "CITIZEN", "citizen-view"),
        ]

        for email, expected_role, expected_view in personas:
            self.otp_mgr.clear()
            # Generate OTP internally to acquire the issued code
            success, code, _ = self.otp_mgr.generate_otp(email)
            self.assertTrue(success)

            resp = self.client.request(
                "POST",
                "/api/auth/verify-otp",
                json_body={"email": email, "otp": code}
            )
            self.assertEqual(resp.status_code, 200, f"Failed for {email}: {resp.text}")
            data = resp.json()
            self.assertEqual(data["status"], "SUCCESS")
            self.assertEqual(data["role"], expected_role)
            self.assertEqual(data["redirect_view"], expected_view)
            self.assertTrue(bool(data["token"]))
            self.assertEqual(data["email"], email)

    def test_05_verify_otp_newly_onboarded_personnel(self):
        """Newly onboarded active personnel dynamically resolves to assigned role on OTP login."""
        store = get_personnel_store()
        test_email = "dynamic_inspector@atmakur.gov.in"
        p_record = store.add_personnel({
            "full_name": "Dynamic Staff",
            "role": "Reviewer Staff (REVIEWER)",
            "assigned_ward": "Ward 4",
            "email": test_email,
            "status": "ACTIVE"
        })
        pid = p_record["id"]

        try:
            self.otp_mgr.clear()
            success, code, _ = self.otp_mgr.generate_otp(test_email)
            self.assertTrue(success)

            resp = self.client.request(
                "POST",
                "/api/auth/verify-otp",
                json_body={"email": test_email, "otp": code}
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["role"], "REVIEWER")
            self.assertEqual(data["redirect_view"], "reviewer-view")
        finally:
            store.delete_personnel(pid)
            # Remove record from json store
            records = store._load()
            records["personnel"] = [p for p in records.get("personnel", []) if p.get("id") != pid]
            store._save(records)

    def test_06_verify_otp_new_unrecognized_email_citizen(self):
        """Any brand-new or unrecognized email auto-provisions as CITIZEN."""
        new_email = "brand_new_citizen_999@gmail.com"
        success, code, _ = self.otp_mgr.generate_otp(new_email)
        self.assertTrue(success)

        resp = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": new_email, "otp": code}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["role"], "CITIZEN")
        self.assertEqual(data["redirect_view"], "citizen-view")

    # --- 3. Security Hardening & Edge Cases ---
    def test_07_verify_otp_wrong_code_returns_401(self):
        """Submitting an incorrect OTP code returns HTTP 401 Unauthorized."""
        email = "test_wrong_otp@atmakur.gov.in"
        success, code, _ = self.otp_mgr.generate_otp(email)
        self.assertTrue(success)

        # Intentionally wrong code
        wrong_code = "000000" if code != "000000" else "999999"
        resp = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": wrong_code}
        )
        self.assertEqual(resp.status_code, 401)
        self.assertIn("invalid", resp.json()["detail"].lower())

    def test_08_verify_otp_lockout_after_5_failed_attempts(self):
        """5 failed OTP attempts trigger automatic lockout/deletion; subsequent attempts fail closed."""
        email = "lockout_user@atmakur.gov.in"
        success, correct_code, _ = self.otp_mgr.generate_otp(email)
        self.assertTrue(success)

        wrong_code = "111111" if correct_code != "111111" else "222222"

        # Attempts 1 through 4: Rejected with 401
        for i in range(4):
            resp = self.client.request(
                "POST",
                "/api/auth/verify-otp",
                json_body={"email": email, "otp": wrong_code}
            )
            self.assertEqual(resp.status_code, 401)

        # Attempt 5: Triggers lockout and code invalidation
        resp5 = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": wrong_code}
        )
        self.assertEqual(resp5.status_code, 401)

        # Attempt 6: Even submitting the previously CORRECT code now returns 401 because it was deleted
        resp_after = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": correct_code}
        )
        self.assertEqual(resp_after.status_code, 401)

    def test_09_verify_otp_single_use_replay_attack_prevention(self):
        """A verified OTP is immediately invalidated; replay attempts return HTTP 401."""
        email = "replay_prevention@atmakur.gov.in"
        success, code, _ = self.otp_mgr.generate_otp(email)
        self.assertTrue(success)

        # First use: 200 OK
        resp1 = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": code}
        )
        self.assertEqual(resp1.status_code, 200)

        # Replay attempt: Must fail with 401
        resp2 = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": code}
        )
        self.assertEqual(resp2.status_code, 401)

    def test_10_verify_otp_expired_code_returns_401(self):
        """Expired OTP code (exceeding 300s TTL) returns HTTP 401."""
        email = "expired_user@atmakur.gov.in"
        success, code, _ = self.otp_mgr.generate_otp(email)
        self.assertTrue(success)

        # Artificially expire the code in memory
        with self.otp_mgr._lock:
            self.otp_mgr._otps[email]["expires_at"] = time.monotonic() - 1.0

        resp = self.client.request(
            "POST",
            "/api/auth/verify-otp",
            json_body={"email": email, "otp": code}
        )
        self.assertEqual(resp.status_code, 401)

    # --- 4. Security Hardening & Zero-Trust Production Tests ---
    def test_11_security_headers_present(self):
        """Security headers and Cache-Control: no-store are present on auth and admin endpoints."""
        resp = self.client.request(
            "POST",
            "/api/auth/request-otp",
            json_body={"email": "headers_test@atmakur.gov.in"}
        )
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("x-frame-options"), "DENY")
        self.assertEqual(resp.headers.get("referrer-policy"), "strict-origin-when-cross-origin")
        self.assertEqual(resp.headers.get("cache-control"), "no-store")

    def test_12_rate_limiting_sliding_window(self):
        """Rate limiter allows 10 requests within window and rejects the 11th with HTTP 429."""
        email = "rate_limit_test@atmakur.gov.in"
        # Directly test rate limiter key
        for _ in range(10):
            allowed, _ = self.rate_limiter.is_allowed(f"req_email:{email}")
            self.assertTrue(allowed)
        # 11th request is blocked
        allowed, retry_after = self.rate_limiter.is_allowed(f"req_email:{email}")
        self.assertFalse(allowed)
        self.assertGreater(retry_after, 0)

        # Also verify endpoint returns 429 when rate limit is exceeded
        resp = self.client.request(
            "POST",
            "/api/auth/request-otp",
            json_body={"email": email}
        )
        self.assertEqual(resp.status_code, 429)
        self.assertIn("rate limit", resp.json()["detail"].lower())

    def test_13_production_mode_demo_bypass_closure(self):
        """In PRODUCTION mode, /api/auth/demo-login returns HTTP 403 Forbidden."""
        orig_env = os.environ.get("CIVICFIX_ENV")
        try:
            os.environ["CIVICFIX_ENV"] = "PRODUCTION"
            resp = self.client.request(
                "POST",
                "/api/auth/demo-login",
                json_body={"persona": "municipal_head"}
            )
            self.assertEqual(resp.status_code, 403)
            self.assertIn("disabled in production", resp.json()["detail"].lower())
        finally:
            if orig_env is not None:
                os.environ["CIVICFIX_ENV"] = orig_env
            else:
                os.environ.pop("CIVICFIX_ENV", None)

    def test_14_production_mode_smtp_unconfigured_fails_closed(self):
        """In PRODUCTION mode without SMTP credentials, send_otp_email raises SecurityConfigurationError."""
        orig_env = os.environ.get("CIVICFIX_ENV")
        orig_user = os.environ.get("SMTP_USER")
        orig_pass = os.environ.get("SMTP_PASS")
        try:
            os.environ["CIVICFIX_ENV"] = "PRODUCTION"
            os.environ["SMTP_USER"] = ""
            os.environ["SMTP_PASS"] = ""
            with self.assertRaises(SecurityConfigurationError):
                send_otp_email("test@civicfix.gov.in", "123456")
        finally:
            if orig_env is not None:
                os.environ["CIVICFIX_ENV"] = orig_env
            else:
                os.environ.pop("CIVICFIX_ENV", None)
            if orig_user is not None:
                os.environ["SMTP_USER"] = orig_user
            else:
                os.environ.pop("SMTP_USER", None)
            if orig_pass is not None:
                os.environ["SMTP_PASS"] = orig_pass
            else:
                os.environ.pop("SMTP_PASS", None)

    def test_15_email_redaction_audit_logging(self):
        """Email addresses are redacted for security audit logging without data leakage."""
        self.assertEqual(redact_email("sohelpersonal319@gmail.com"), "s***@gmail.com")
        self.assertEqual(redact_email("niatsohel219@gmail.com"), "n***@gmail.com")
        self.assertEqual(redact_email("a@b.com"), "a***@b.com")
        self.assertEqual(redact_email(""), "unknown")
        self.assertEqual(redact_email(None), "unknown")

    # --- 5. Firebase Email & Password Universal Login Sync Tests ---
    @patch("civicfix_service.api.verify_firebase_id_token")
    def test_16_firebase_login_resolves_all_roles(self, mock_verify):
        """POST /api/auth/firebase-login resolves roles for all personas and onboarded personnel."""
        test_cases = [
            ("sohelpersonal319@gmail.com", "MUNICIPAL_HEAD", "municipal-head-view"),
            ("niatsohel219@gmail.com", "ADMIN", "admin-view"),
            ("nspersonal219@gmail.com", "REVIEWER", "reviewer-view"),
            ("rasheedtyresplanet@gmail.com", "VOLUNTEER", "volunteer-view"),
            ("nsohel219@gmail.com", "CITIZEN", "citizen-view"),
            ("random_new_citizen@gmail.com", "CITIZEN", "citizen-view"),
        ]

        for email, expected_role, expected_view in test_cases:
            mock_verify.return_value = {
                "uid": f"uid_{email.replace('@', '_')}",
                "email": email,
                "name": email.split("@")[0].capitalize(),
                "email_verified": True
            }
            resp = self.client.request(
                "POST",
                "/api/auth/firebase-login",
                json_body={"id_token": f"mock_token_{email}"}
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["status"], "SUCCESS")
            self.assertEqual(data["role"], expected_role)
            self.assertEqual(data["redirect_view"], expected_view)
            self.assertEqual(data["email"], email)

    def test_16b_real_rs256_firebase_token_clock_skew_and_role_routing(self):
        """Real RS256 Firebase ID tokens for civicfix-ai-f43bc verify with clock skew tolerance and route roles."""
        import datetime
        import jwt
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization
        from core.firebase_auth import set_google_public_certs_for_testing

        # 1. Generate RSA key pair and self-signed certificate for Google cert mock
        priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        priv_pem = priv_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, u"securetoken@system.gserviceaccount.com")
        ])
        cert = x509.CertificateBuilder().subject_name(
            subject
        ).issuer_name(
            issuer
        ).public_key(
            priv_key.public_key()
        ).serial_number(
            x509.random_serial_number()
        ).not_valid_before(
            datetime.datetime.now(datetime.timezone.utc)
        ).not_valid_after(
            datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
        ).sign(priv_key, hashes.SHA256())

        cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("utf-8")
        kid = "test_google_kid_777"
        set_google_public_certs_for_testing({kid: cert_pem})

        try:
            now = int(time.time())
            test_cases = [
                # email, expected_role, expected_view, exp_offset, iat_offset
                ("sohelpersonal319@gmail.com", "MUNICIPAL_HEAD", "municipal-head-view", -15, -3600),
                ("niatsohel219@gmail.com", "ADMIN", "admin-view", 3600, 25),
                ("nspersonal219@gmail.com", "REVIEWER", "reviewer-view", 3600, 0),
                ("rasheedtyresplanet@gmail.com", "VOLUNTEER", "volunteer-view", 3600, 0),
                ("new_resident_atmakur_555@gmail.com", "CITIZEN", "citizen-view", 3600, 0),
            ]

            for email, expected_role, expected_view, exp_offset, iat_offset in test_cases:
                payload = {
                    "sub": f"uid_{email.replace('@', '_')}",
                    "aud": "civicfix-ai-f43bc",
                    "iss": "https://securetoken.google.com/civicfix-ai-f43bc",
                    "exp": now + exp_offset,
                    "iat": now + iat_offset,
                    "email": email,
                    "name": email.split("@")[0].capitalize(),
                    "email_verified": True
                }
                token = jwt.encode(payload, priv_pem, algorithm="RS256", headers={"kid": kid})

                resp = self.client.request(
                    "POST",
                    "/api/auth/firebase-login",
                    json_body={"id_token": token}
                )
                self.assertEqual(resp.status_code, 200, f"Failed for {email}: {resp.text}")
                data = resp.json()
                self.assertEqual(data["status"], "SUCCESS")
                self.assertEqual(data["role"], expected_role)
                self.assertEqual(data["redirect_view"], expected_view)
                self.assertEqual(data["email"], email)

                # Verify local session token was generated and decodes cleanly
                session_token = data.get("token")
                self.assertTrue(session_token)
                decoded_user = decode_access_token(session_token)
                self.assertIsNotNone(decoded_user)
                self.assertEqual(decoded_user.email, email)

            # Reject token expired beyond leeway (e.g. expired 120 seconds ago)
            expired_payload = {
                "sub": "uid_expired",
                "aud": "civicfix-ai-f43bc",
                "iss": "https://securetoken.google.com/civicfix-ai-f43bc",
                "exp": now - 120,
                "iat": now - 3600,
                "email": "sohelpersonal319@gmail.com"
            }
            expired_token = jwt.encode(expired_payload, priv_pem, algorithm="RS256", headers={"kid": kid})
            resp_expired = self.client.request(
                "POST",
                "/api/auth/firebase-login",
                json_body={"id_token": expired_token}
            )
            self.assertEqual(resp_expired.status_code, 401)
            self.assertIn("Invalid or expired Firebase ID token", resp_expired.json().get("detail", ""))

        finally:
            set_google_public_certs_for_testing({})

    def test_17_deactivated_personnel_downgraded_to_citizen(self):
        """Deactivated personnel (status != ACTIVE) are downgraded to CITIZEN / citizen-view."""
        store = get_personnel_store()
        deact_email = "deactivated_staff_audit@atmakur.gov.in"
        record = store.add_personnel({
            "full_name": "Temporary Reviewer",
            "role": "Reviewer Staff (REVIEWER)",
            "assigned_ward": "Ward 2",
            "email": deact_email,
            "status": "ACTIVE"
        })
        pid = record["id"]

        try:
            # 1. While ACTIVE: resolves to REVIEWER
            resolved_active = resolve_email_role(deact_email)
            self.assertEqual(resolved_active["role"], Role.REVIEWER)
            self.assertTrue(resolved_active["is_mapped"])
            self.assertEqual(resolved_active["redirect_view"], "reviewer-view")

            # 2. Deactivate: update status to INACTIVE
            store.update_personnel(pid, {"status": "INACTIVE"})
            resolved_inactive = resolve_email_role(deact_email)
            self.assertEqual(resolved_inactive["role"], Role.RESIDENT)
            self.assertEqual(resolved_inactive["role_name"], "CITIZEN")
            self.assertEqual(resolved_inactive["redirect_view"], "citizen-view")
            self.assertFalse(resolved_inactive["is_mapped"])
            self.assertTrue(resolved_inactive.get("is_inactive_staff"))

            # 3. OTP login for deactivated staff returns CITIZEN and citizen-view
            self.otp_mgr.clear()
            success, code, _ = self.otp_mgr.generate_otp(deact_email)
            self.assertTrue(success)
            resp = self.client.request(
                "POST",
                "/api/auth/verify-otp",
                json_body={"email": deact_email, "otp": code}
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["role"], "CITIZEN")
            self.assertEqual(data["redirect_view"], "citizen-view")
        finally:
            store.delete_personnel(pid)
            records = store._load()
            records["personnel"] = [p for p in records.get("personnel", []) if p.get("id") != pid]
            store._save(records)

    def test_18_citizen_privilege_isolation_rejects_admin_triage_volunteer_endpoints(self):
        """Tokens issued to CITIZEN accounts strictly receive HTTP 403 on staff/admin/volunteer endpoints."""
        citizen_email = "audit_citizen@civicfix.local"
        citizen_token = create_access_token(
            username=citizen_email,
            role=Role.CITIZEN,
            email=citizen_email,
            display_name="Audit Citizen"
        )
        auth_headers = {"Authorization": f"Bearer {citizen_token}"}

        # 1. Municipal Workforce Onboarding: POST /api/admin/personnel -> 403
        resp_onboard = self.client.request(
            "POST",
            "/api/admin/personnel",
            headers=auth_headers,
            json_body={
                "full_name": "Unauthorized Onboard",
                "role": "Reviewer Staff (REVIEWER)",
                "assigned_ward": "Ward 1",
                "email": "unauthorized@test.local",
                "status": "ACTIVE"
            }
        )
        self.assertEqual(resp_onboard.status_code, 403, f"Expected 403, got {resp_onboard.status_code}")

        # 2. Municipal Workforce Directory: GET /api/admin/personnel -> 403
        resp_list = self.client.request(
            "GET",
            "/api/admin/personnel",
            headers=auth_headers
        )
        self.assertEqual(resp_list.status_code, 403, f"Expected 403, got {resp_list.status_code}")

        # 3. Municipal Workforce Update: PATCH /api/admin/personnel/{id} -> 403
        resp_patch = self.client.request(
            "PATCH",
            "/api/admin/personnel/ATM-ENG-001",
            headers=auth_headers,
            json_body={"status": "INACTIVE"}
        )
        self.assertEqual(resp_patch.status_code, 403, f"Expected 403, got {resp_patch.status_code}")

        # 4. Triage Status Update: PATCH /api/reports/{id}/status -> 403
        resp_triage = self.client.request(
            "PATCH",
            "/api/reports/REP-AP-001/status",
            headers=auth_headers,
            json_body={"new_status": "RESOLVED", "notes": "Unauthorized resolution attempt"}
        )
        self.assertEqual(resp_triage.status_code, 403, f"Expected 403, got {resp_triage.status_code}")

        # 5. Field Volunteer Task Claim: POST /api/reports/{id}/claim -> 403
        resp_claim = self.client.request(
            "POST",
            "/api/reports/REP-AP-001/claim",
            headers=auth_headers,
            json_body={"notes": "Unauthorized claim attempt"}
        )
        self.assertEqual(resp_claim.status_code, 403, f"Expected 403, got {resp_claim.status_code}")

        # 6. Municipal Dispatch / Assign: POST /api/admin/reports/{id}/assign -> 403
        resp_assign = self.client.request(
            "POST",
            "/api/admin/reports/REP-AP-001/assign",
            headers=auth_headers,
            json_body={"personnel_id": "ATM-ENG-001"}
        )
        self.assertEqual(resp_assign.status_code, 403, f"Expected 403, got {resp_assign.status_code}")

    # --- 6. Municipal Head Total Workforce Control & Admin Rejection ---
    def test_19_municipal_head_personnel_authority_and_admin_rejection(self):
        """
        Municipal Head (sohelpersonal319@gmail.com) has exclusive authority to onboard/manage personnel.
        Admin (niatsohel219@gmail.com) is strictly rejected with HTTP 403 Forbidden.
        """
        admin_token = create_access_token(
            username="niatsohel219@gmail.com",
            role=Role.ADMINISTRATOR,
            email="niatsohel219@gmail.com",
            display_name="Niat Sohel (Admin)"
        )
        head_token = create_access_token(
            username="sohelpersonal319@gmail.com",
            role=Role.MUNICIPAL_HEAD,
            email="sohelpersonal319@gmail.com",
            display_name="Sohel (Municipal Head)"
        )
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        head_headers = {"Authorization": f"Bearer {head_token}"}

        test_payload = {
            "full_name": "Test Inspector",
            "role": "Reviewer Staff (REVIEWER)",
            "assigned_ward": "Ward 7",
            "email": "test_inspector_role@atmakur.gov.in",
            "status": "ACTIVE"
        }

        # 1. Admin attempts to onboard personnel -> HTTP 403
        resp_admin_onboard = self.client.request(
            "POST",
            "/api/admin/personnel",
            headers=admin_headers,
            json_body=test_payload
        )
        self.assertEqual(resp_admin_onboard.status_code, 403, f"Expected 403 Forbidden for Admin, got {resp_admin_onboard.status_code}")

        # 2. Municipal Head onboards personnel -> HTTP 200 SUCCESS
        resp_head_onboard = self.client.request(
            "POST",
            "/api/admin/personnel",
            headers=head_headers,
            json_body=test_payload
        )
        self.assertEqual(resp_head_onboard.status_code, 200, f"Expected 200 for Municipal Head, got {resp_head_onboard.text}")
        created_p = resp_head_onboard.json().get("personnel", {})
        pid = created_p.get("id")
        self.assertTrue(bool(pid))

        try:
            # 3. Admin attempts to update/deactivate personnel -> HTTP 403
            resp_admin_patch = self.client.request(
                "PATCH",
                f"/api/admin/personnel/{pid}",
                headers=admin_headers,
                json_body={"status": "INACTIVE"}
            )
            self.assertEqual(resp_admin_patch.status_code, 403)

            # 4. Municipal Head updates personnel -> HTTP 200
            resp_head_patch = self.client.request(
                "PATCH",
                f"/api/admin/personnel/{pid}",
                headers=head_headers,
                json_body={"status": "INACTIVE"}
            )
            self.assertEqual(resp_head_patch.status_code, 200)
            self.assertEqual(resp_head_patch.json()["personnel"]["status"], "INACTIVE")

            # 5. Admin attempts to delete personnel -> HTTP 403
            resp_admin_del = self.client.request(
                "DELETE",
                f"/api/admin/personnel/{pid}",
                headers=admin_headers
            )
            self.assertEqual(resp_admin_del.status_code, 403)

            # 6. Municipal Head deactivates/deletes personnel -> HTTP 200
            resp_head_del = self.client.request(
                "DELETE",
                f"/api/admin/personnel/{pid}",
                headers=head_headers
            )
            self.assertEqual(resp_head_del.status_code, 200)
        finally:
            store = get_personnel_store()
            store.delete_personnel(pid)

    # --- 7. Dual-Reviewer Gate & AI Mistake Correction ---
    def test_20_dual_reviewer_gate_and_ai_mistake_correction(self):
        """
        Stage 1: Primary reviewer corrects AI mistake and advances to PENDING_SECOND_REVIEW.
        Stage 2: Same reviewer is rejected with HTTP 400 (Dual-Reviewer Gate Violation).
                 A different second reviewer confirms and advances to REVIEWER_VERIFIED.
        """
        temp_dir = tempfile.mkdtemp(prefix="civicfix_rev_test_")
        temp_db_path = Path(temp_dir) / "disposable_rev.db"
        orig_db = DatabaseManager._instance
        try:
            test_db = DatabaseManager.reset_instance_for_testing(temp_db_path)
            seed_rep = test_db.create_report(
                issue_type="pothole",
                confidence=0.88,
                reliability="MEDIUM",
                estimated_severity="LOW",
                image_path="sample_test.jpg",
                latitude=15.879,
                longitude=78.583,
                address="Ward 1",
                status="NEW"
            )
            rep_id = seed_rep["report_id"]

            rev1_token = create_access_token(
                username="nspersonal219@gmail.com",
                role=Role.REVIEWER,
                email="nspersonal219@gmail.com",
                display_name="NS Personal (Reviewer 1)"
            )
            rev2_token = create_access_token(
                username="reviewer_anita@atmakur.gov.in",
                role=Role.REVIEWER,
                email="reviewer_anita@atmakur.gov.in",
                display_name="Anita (Reviewer 2)"
            )

            # 1. Reviewer 1 corrects AI category/severity/ward mistakes & submits decision ACCEPT
            resp_rev1 = self.client.request(
                "POST",
                f"/api/reviewer/reports/{rep_id}/review",
                headers={"Authorization": f"Bearer {rev1_token}"},
                json_body={
                    "corrected_category": "garbage_overflow",
                    "corrected_severity": "High",
                    "corrected_ward": "Ward 3",
                    "decision": "ACCEPT",
                    "ai_correction_notes": "AI misclassified overflow as pothole. Corrected."
                }
            )
            self.assertEqual(resp_rev1.status_code, 200, f"Failed primary review: {resp_rev1.text}")
            self.assertEqual(resp_rev1.json()["status"], "PENDING_SECOND_REVIEW")

            rep_after_rev1 = test_db.get_report(rep_id)
            self.assertEqual(rep_after_rev1["status"], "PENDING_SECOND_REVIEW")
            self.assertEqual(rep_after_rev1["issue_type"], "garbage_overflow")
            self.assertEqual(rep_after_rev1["estimated_severity"], "High")

            # 2. Reviewer 1 attempts second review on their own triage -> Rejection 400
            resp_rev1_dup = self.client.request(
                "POST",
                f"/api/reviewer/reports/{rep_id}/second-review",
                headers={"Authorization": f"Bearer {rev1_token}"},
                json_body={"decision": "CONFIRM", "notes": "Self-approval attempt"}
            )
            self.assertEqual(resp_rev1_dup.status_code, 400, f"Expected 400 Dual-Reviewer Gate violation, got {resp_rev1_dup.status_code}")
            self.assertIn("dual-reviewer gate violation", resp_rev1_dup.json()["detail"].lower())

            # 3. Reviewer 2 confirms second review -> HTTP 200, status becomes REVIEWER_VERIFIED
            resp_rev2 = self.client.request(
                "POST",
                f"/api/reviewer/reports/{rep_id}/second-review",
                headers={"Authorization": f"Bearer {rev2_token}"},
                json_body={"decision": "CONFIRM", "notes": "Second reviewer verified and approved."}
            )
            self.assertEqual(resp_rev2.status_code, 200, f"Second review failed: {resp_rev2.text}")
            self.assertEqual(resp_rev2.json()["status"], "REVIEWER_VERIFIED")

            rep_after_rev2 = test_db.get_report(rep_id)
            self.assertEqual(rep_after_rev2["status"], "REVIEWER_VERIFIED")
        finally:
            DatabaseManager._instance = orig_db
            shutil.rmtree(temp_dir, ignore_errors=True)

    # --- 8. Volunteer Ground-Truth Verification & Admin Crew Dispatch ---
    def test_21_volunteer_ground_truth_verification_and_admin_dispatch(self):
        """
        Volunteer conducts on-site verification:
        - verdict TRUE -> FIELD_TRUE_VERIFIED (unlocking Admin dispatch).
        - verdict FALSE -> FIELD_FALSE_REJECTED (closed to prevent resource waste).
        Admin dispatches verified issue -> ASSIGNED.
        """
        temp_dir = tempfile.mkdtemp(prefix="civicfix_vol_test_")
        temp_db_path = Path(temp_dir) / "disposable_vol.db"
        orig_db = DatabaseManager._instance
        crew_pid = None
        try:
            test_db = DatabaseManager.reset_instance_for_testing(temp_db_path)
            rep1 = test_db.create_report(
                issue_type="pothole",
                confidence=0.92,
                reliability="HIGH",
                estimated_severity="HIGH",
                image_path="sample1.jpg",
                status="REVIEWER_VERIFIED",
                latitude=15.88,
                longitude=78.58,
                address="Ward 4"
            )
            rep2 = test_db.create_report(
                issue_type="garbage_overflow",
                confidence=0.85,
                reliability="HIGH",
                estimated_severity="MEDIUM",
                image_path="sample2.jpg",
                status="REVIEWER_VERIFIED",
                latitude=15.89,
                longitude=78.59,
                address="Ward 2"
            )
            id1 = rep1["report_id"]
            id2 = rep2["report_id"]

            vol_token = create_access_token(
                username="rasheedtyresplanet@gmail.com",
                role=Role.VOLUNTEER,
                email="rasheedtyresplanet@gmail.com",
                display_name="Rasheed (Volunteer)"
            )
            admin_token = create_access_token(
                username="niatsohel219@gmail.com",
                role=Role.ADMINISTRATOR,
                email="niatsohel219@gmail.com",
                display_name="Niat Sohel (Admin)"
            )
            head_token = create_access_token(
                username="sohelpersonal319@gmail.com",
                role=Role.MUNICIPAL_HEAD,
                email="sohelpersonal319@gmail.com",
                display_name="Sohel (Municipal Head)"
            )

            # Onboard a field worker/crew via Municipal Head authority
            resp_onboard = self.client.request(
                "POST",
                "/api/admin/personnel",
                headers={"Authorization": f"Bearer {head_token}"},
                json_body={
                    "full_name": "Atmakur Municipal Repair Crew 1",
                    "role": "Field Volunteer (VOLUNTEER)",
                    "department": "Town Roads & Infrastructure",
                    "assigned_ward": "Ward 4",
                    "status": "ACTIVE",
                    "email": "crew1@atmakur.gov.in"
                }
            )
            self.assertEqual(resp_onboard.status_code, 200, f"Crew onboarding failed: {resp_onboard.text}")
            crew_pid = resp_onboard.json().get("personnel", {}).get("id")
            self.assertTrue(bool(crew_pid))

            # 1. Volunteer verifies Report 1 as TRUE (Real defect confirmed)
            resp_truth_true = self.client.request(
                "POST",
                f"/api/volunteer/reports/{id1}/ground-truth",
                headers={"Authorization": f"Bearer {vol_token}"},
                json_body={"verdict": "TRUE", "notes": "Inspected on ground: 30cm deep pothole confirmed."}
            )
            self.assertEqual(resp_truth_true.status_code, 200, f"Ground-truth TRUE failed: {resp_truth_true.text}")
            self.assertEqual(resp_truth_true.json()["status"], "FIELD_TRUE_VERIFIED")

            rep1_updated = test_db.get_report(id1)
            self.assertEqual(rep1_updated["status"], "FIELD_TRUE_VERIFIED")

            # 2. Admin dispatches Report 1 to repair crew using onboarded person_id -> status ASSIGNED
            resp_dispatch = self.client.request(
                "POST",
                "/api/admin/reports/assign",
                headers={"Authorization": f"Bearer {admin_token}"},
                json_body={
                    "report_id": id1,
                    "target_person_id": crew_pid,
                    "notes": "Emergency pothole filling dispatched."
                }
            )
            self.assertEqual(resp_dispatch.status_code, 200, f"Admin assign failed: {resp_dispatch.text}")
            self.assertEqual(test_db.get_report(id1)["status"], "ASSIGNED")
            self.assertEqual(resp_dispatch.json()["assignment"]["person_id"], crew_pid)

            # Also verify name-based lookup resolution ("Atmakur Municipal Repair Crew 1") works seamlessly
            resp_dispatch_name = self.client.request(
                "POST",
                "/api/admin/reports/assign",
                headers={"Authorization": f"Bearer {admin_token}"},
                json_body={
                    "report_id": id1,
                    "target_person_id": "Atmakur Municipal Repair Crew 1",
                    "notes": "Emergency pothole filling dispatched via crew name lookup."
                }
            )
            self.assertEqual(resp_dispatch_name.status_code, 200, f"Admin assign by name failed: {resp_dispatch_name.text}")
            self.assertEqual(resp_dispatch_name.json()["assignment"]["person_id"], crew_pid)

            # 3. Volunteer verifies Report 2 as FALSE (False alarm / invalid) -> FIELD_FALSE_REJECTED
            resp_truth_false = self.client.request(
                "POST",
                f"/api/volunteer/reports/{id2}/ground-truth",
                headers={"Authorization": f"Bearer {vol_token}"},
                json_body={"verdict": "FALSE", "notes": "No overflow present. Bin was emptied."}
            )
            self.assertEqual(resp_truth_false.status_code, 200)
            self.assertEqual(resp_truth_false.json()["status"], "FIELD_FALSE_REJECTED")
            self.assertEqual(test_db.get_report(id2)["status"], "FIELD_FALSE_REJECTED")

        finally:
            if crew_pid:
                store = get_personnel_store()
                store.delete_personnel(crew_pid)
            DatabaseManager._instance = orig_db
            shutil.rmtree(temp_dir, ignore_errors=True)

    # --- 9. Admin SLA Countdown Telemetry & Data Export ---
    def test_22_admin_sla_and_export_telemetry(self):
        """Admin monitors real-time SLA countdown telemetry and downloads CSV/JSON operational exports."""
        admin_token = create_access_token(
            username="niatsohel219@gmail.com",
            role=Role.ADMINISTRATOR,
            email="niatsohel219@gmail.com",
            display_name="Niat Sohel (Admin)"
        )
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # 1. GET /api/admin/reports/sla
        resp_sla = self.client.request("GET", "/api/admin/reports/sla", headers=admin_headers)
        self.assertEqual(resp_sla.status_code, 200)
        sla_data = resp_sla.json()
        self.assertEqual(sla_data["status"], "SUCCESS")
        self.assertIn("counts", sla_data)
        self.assertIn("sla_reports", sla_data)

        # 2. GET /api/admin/reports/export?format=csv
        resp_csv = self.client.request("GET", "/api/admin/reports/export?format=csv", headers=admin_headers)
        self.assertEqual(resp_csv.status_code, 200)
        self.assertIn("report_id", resp_csv.text)

        # 3. GET /api/admin/reports/export?format=json
        resp_json = self.client.request("GET", "/api/admin/reports/export?format=json", headers=admin_headers)
        self.assertEqual(resp_json.status_code, 200)
        self.assertIn("reports", resp_json.json())

    # --- 10. Privileged Role Login Hardening & Demo Persona Bypass Closure ---
    def test_23_unauthenticated_privileged_persona_bypass_rejected(self):
        """Unauthenticated raw email POSTs and demo persona bypasses targeting privileged roles are strictly rejected."""
        privileged_emails = [
            "sohelpersonal319@gmail.com",   # MUNICIPAL_HEAD
            "niatsohel219@gmail.com",       # ADMINISTRATOR
            "nspersonal219@gmail.com",       # REVIEWER
            "rasheedtyresplanet@gmail.com",  # VOLUNTEER
        ]

        # 1. POST /api/auth/login with raw privileged emails (no password/token) returns 401 Unauthorized
        for email in privileged_emails:
            resp = self.client.request(
                "POST",
                "/api/auth/login",
                json_body={"email": email}
            )
            self.assertEqual(resp.status_code, 401, f"Expected 401 for unauthenticated email {email}")
            self.assertIn(
                "Privileged role requires verified Firebase ID token or 6-digit Email OTP.",
                resp.json().get("detail", "")
            )

        # 2. POST /api/auth/demo-login targeting privileged personas or mapped emails returns 403 Forbidden
        privileged_personas = [
            "municipal_head",
            "admin",
            "administrator",
            "reviewer",
            "volunteer",
            "sohelpersonal319@gmail.com",
            "niatsohel219@gmail.com"
        ]
        for p in privileged_personas:
            resp_demo = self.client.request(
                "POST",
                "/api/auth/demo-login",
                json_body={"persona": p}
            )
            self.assertEqual(resp_demo.status_code, 403, f"Expected 403 for privileged persona {p}")
            self.assertIn(
                "Privileged staff roles cannot be accessed via demo personas",
                resp_demo.json().get("detail", "")
            )

        # 3. Unmapped citizen/resident email sent to /api/auth/login auto-provisions as CITIZEN (HTTP 200)
        resp_citizen = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "unmapped_resident_999@gmail.com"}
        )
        self.assertEqual(resp_citizen.status_code, 200)
        data = resp_citizen.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertEqual(data["role"], "CITIZEN")
        self.assertEqual(data["redirect_view"], "citizen-view")

        # 4. Public demo personas (resident, observer) succeed with HTTP 200
        for public_persona in ["resident", "observer"]:
            resp_pub = self.client.request(
                "POST",
                "/api/auth/demo-login",
                json_body={"persona": public_persona}
            )
            self.assertEqual(resp_pub.status_code, 200, f"Expected 200 for public persona {public_persona}")

    # --- 11. Ward/Village-Targeted WhatsApp Volunteer Dispatch & Proxy Rejection ---
    def test_24_ward_village_whatsapp_volunteer_dispatch_and_proxy_rejection(self):
        """
        Validates:
        1. Reviewer confirmation dispatches automated WhatsApp alert from 9182736329 (+919182736329)
           strictly targeting the volunteer assigned to that specific ward/village.
        2. Volunteer ground-truth rejection with PROXY_SUBMISSION transitions to FIELD_FALSE_REJECTED
           and strictly blocks Admin repair crew dispatch.
        3. Volunteer ground-truth verification with additional_evidence_notes transitions to
           FIELD_TRUE_VERIFIED and permits Admin repair crew dispatch.
        """
        temp_dir = tempfile.mkdtemp(prefix="civicfix_wa_dispatch_")
        temp_db_path = Path(temp_dir) / "disposable_wa.db"
        orig_db = DatabaseManager._instance
        store = get_personnel_store()
        vol_a_id = None
        vol_b_id = None
        crew_id = None

        try:
            test_db = DatabaseManager.reset_instance_for_testing(temp_db_path)

            head_token = create_access_token(
                username="sohelpersonal319@gmail.com",
                role=Role.MUNICIPAL_HEAD,
                email="sohelpersonal319@gmail.com",
                display_name="Sohel (Municipal Head)"
            )
            reviewer1_token = create_access_token(
                username="reviewer1@atmakur.gov.in",
                role=Role.REVIEWER,
                email="reviewer1@atmakur.gov.in",
                display_name="Reviewer One"
            )
            reviewer2_token = create_access_token(
                username="nspersonal219@gmail.com",
                role=Role.REVIEWER,
                email="nspersonal219@gmail.com",
                display_name="NS Personal (Reviewer 2)"
            )
            admin_token = create_access_token(
                username="niatsohel219@gmail.com",
                role=Role.ADMINISTRATOR,
                email="niatsohel219@gmail.com",
                display_name="Niat Sohel (Admin)"
            )

            # 1. Onboard Volunteer A (Ward 13, phone: 9876543210) & Volunteer B (Karivena, phone: 9123456789)
            resp_vol_a = self.client.request(
                "POST",
                "/api/admin/personnel",
                headers={"Authorization": f"Bearer {head_token}"},
                json_body={
                    "full_name": "Volunteer A",
                    "role": "Field Volunteer (VOLUNTEER)",
                    "department": "Citizen Field Corps",
                    "assigned_ward": "Ward 13",
                    "phone": "9876543210",
                    "email": "vol.a@atmakur.test",
                    "status": "ACTIVE"
                }
            )
            self.assertEqual(resp_vol_a.status_code, 200, f"Onboard Volunteer A failed: {resp_vol_a.text}")
            vol_a_id = resp_vol_a.json()["personnel"]["id"]
            self.assertEqual(resp_vol_a.json()["personnel"]["phone"], "919876543210")

            resp_vol_b = self.client.request(
                "POST",
                "/api/admin/personnel",
                headers={"Authorization": f"Bearer {head_token}"},
                json_body={
                    "full_name": "Volunteer B",
                    "role": "Field Volunteer (VOLUNTEER)",
                    "department": "Citizen Field Corps",
                    "assigned_ward": "Karivena",
                    "phone": "9123456789",
                    "email": "vol.b@atmakur.test",
                    "status": "ACTIVE"
                }
            )
            self.assertEqual(resp_vol_b.status_code, 200, f"Onboard Volunteer B failed: {resp_vol_b.text}")
            vol_b_id = resp_vol_b.json()["personnel"]["id"]
            self.assertEqual(resp_vol_b.json()["personnel"]["phone"], "919123456789")

            # Onboard a repair crew for admin dispatch tests
            resp_crew = self.client.request(
                "POST",
                "/api/admin/personnel",
                headers={"Authorization": f"Bearer {head_token}"},
                json_body={
                    "full_name": "Ward 13 Emergency Asphalt Crew",
                    "role": "Municipal Engineer (Field Ops)",
                    "department": "Town Roads & Infrastructure",
                    "assigned_ward": "Ward 13",
                    "phone": "9440123899",
                    "email": "crew13@atmakur.gov.in",
                    "status": "ACTIVE"
                }
            )
            self.assertEqual(resp_crew.status_code, 200)
            crew_id = resp_crew.json()["personnel"]["id"]

            # 2. Create Report 1 in Ward 13 and advance through Stage 1 Review
            rep1 = test_db.create_report(
                issue_type="pothole",
                confidence=0.88,
                reliability="HIGH",
                estimated_severity="HIGH",
                image_path="test_pothole_ward13.jpg",
                status="NEW",
                latitude=15.8834,
                longitude=78.5842,
                address="Ward 13 (Market Road / Ext)"
            )
            id1 = rep1["report_id"]

            # Stage 1 review by Reviewer 1 -> PENDING_SECOND_REVIEW
            resp_q1 = self.client.request(
                "POST",
                f"/api/reviewer/reports/{id1}/review",
                headers={"Authorization": f"Bearer {reviewer1_token}"},
                json_body={
                    "decision": "ACCEPT",
                    "corrected_category": "pothole",
                    "corrected_severity": "HIGH",
                    "corrected_ward": "Ward 13",
                    "ai_correction_notes": "Primary review verified: hazardous cavity in Ward 13."
                }
            )
            self.assertEqual(resp_q1.status_code, 200)
            self.assertEqual(resp_q1.json()["status"], "PENDING_SECOND_REVIEW")

            # Stage 2 review by Reviewer 2 -> CONFIRM -> triggers WhatsApp dispatch
            resp_q2 = self.client.request(
                "POST",
                f"/api/reviewer/reports/{id1}/second-review",
                headers={"Authorization": f"Bearer {reviewer2_token}"},
                json_body={
                    "decision": "CONFIRM",
                    "notes": "Second-reviewer dual sign-off confirmed."
                }
            )
            self.assertEqual(resp_q2.status_code, 200, f"Second review failed: {resp_q2.text}")
            q2_data = resp_q2.json()
            self.assertEqual(q2_data["status"], "REVIEWER_VERIFIED")

            # Verify WhatsApp dispatch targets ONLY Volunteer A (Ward 13), NOT Volunteer B (Karivena)
            dispatches = q2_data.get("whatsapp_dispatches", [])
            self.assertGreaterEqual(len(dispatches), 1, "Expected automated WhatsApp dispatch record.")
            target_phones = [d["recipient_phone"] for d in dispatches]
            self.assertIn("+919876543210", target_phones, "Volunteer A (+919876543210) must be targeted.")
            self.assertNotIn("+919123456789", target_phones, "Volunteer B (+919123456789) must be excluded.")

            disp = [d for d in dispatches if d["recipient_phone"] == "+919876543210"][0]
            self.assertEqual(disp["sender"], "+919182736329")
            self.assertTrue(disp["wa_link"].startswith("https://wa.me/919876543210?text="))
            self.assertIn("Ward%2013", disp["wa_link"])
            self.assertIn(id1, disp["wa_link"])

            # 3. Volunteer A flags Report 1 as FALSE with PROXY_SUBMISSION rejection reason
            vol_a_token = create_access_token(
                username="vol.a@atmakur.test",
                role=Role.VOLUNTEER,
                email="vol.a@atmakur.test",
                display_name="Volunteer A"
            )
            resp_reject_proxy = self.client.request(
                "POST",
                f"/api/volunteer/reports/{id1}/ground-truth",
                headers={"Authorization": f"Bearer {vol_a_token}"},
                json_body={
                    "verdict": "FALSE",
                    "rejection_reason": "PROXY_SUBMISSION",
                    "notes": "Physical inspection found zero damage at these coordinates. Photo was a web stock image."
                }
            )
            self.assertEqual(resp_reject_proxy.status_code, 200)
            self.assertEqual(resp_reject_proxy.json()["status"], "FIELD_FALSE_REJECTED")
            self.assertEqual(resp_reject_proxy.json()["rejection_reason"], "PROXY_SUBMISSION")
            self.assertEqual(test_db.get_report(id1)["status"], "FIELD_FALSE_REJECTED")

            # Attempting to assign rejected report to repair crew must be strictly blocked (HTTP 400)
            resp_assign_blocked = self.client.request(
                "POST",
                "/api/admin/reports/assign",
                headers={"Authorization": f"Bearer {admin_token}"},
                json_body={
                    "report_id": id1,
                    "target_person_id": crew_id,
                    "notes": "Try assigning rejected report."
                }
            )
            self.assertEqual(resp_assign_blocked.status_code, 400, "Dispatch on rejected report must be blocked.")
            self.assertIn("Ground-truth inspection rejected this report", resp_assign_blocked.json()["detail"])

            # 4. Create Report 2 in Karivena and verify Volunteer B dispatch + FIELD_TRUE_VERIFIED
            rep2 = test_db.create_report(
                issue_type="garbage_overflow",
                confidence=0.91,
                reliability="HIGH",
                estimated_severity="MEDIUM",
                image_path="test_garbage_karivena.jpg",
                status="NEW",
                latitude=15.9124,
                longitude=78.6142,
                address="Karivena Village (Mandal Zone)"
            )
            id2 = rep2["report_id"]

            # Review 1 -> PENDING_SECOND_REVIEW
            self.client.request(
                "POST",
                f"/api/reviewer/reports/{id2}/review",
                headers={"Authorization": f"Bearer {reviewer1_token}"},
                json_body={
                    "decision": "ACCEPT",
                    "corrected_category": "garbage_overflow",
                    "corrected_severity": "MEDIUM",
                    "corrected_ward": "Karivena",
                    "ai_correction_notes": "Karivena waste overflow approved."
                }
            )
            # Review 2 -> CONFIRM -> WhatsApp dispatch
            resp_q2_b = self.client.request(
                "POST",
                f"/api/reviewer/reports/{id2}/second-review",
                headers={"Authorization": f"Bearer {reviewer2_token}"},
                json_body={
                    "decision": "CONFIRM",
                    "notes": "Karivena second review approved."
                }
            )
            self.assertEqual(resp_q2_b.status_code, 200)
            dispatches_b = resp_q2_b.json().get("whatsapp_dispatches", [])
            target_phones_b = [d["recipient_phone"] for d in dispatches_b]
            self.assertIn("+919123456789", target_phones_b, "Volunteer B (+919123456789) must be targeted.")
            self.assertNotIn("+919876543210", target_phones_b, "Volunteer A must be excluded for Karivena report.")

            # Volunteer B verifies report 2 with additional_evidence_notes -> FIELD_TRUE_VERIFIED
            vol_b_token = create_access_token(
                username="vol.b@atmakur.test",
                role=Role.VOLUNTEER,
                email="vol.b@atmakur.test",
                display_name="Volunteer B"
            )
            resp_verify_true = self.client.request(
                "POST",
                f"/api/volunteer/reports/{id2}/ground-truth",
                headers={"Authorization": f"Bearer {vol_b_token}"},
                json_body={
                    "verdict": "TRUE",
                    "additional_evidence_notes": "On-site verified: 2 tons spilled refuse outside Karivena community bin."
                }
            )
            self.assertEqual(resp_verify_true.status_code, 200)
            self.assertEqual(resp_verify_true.json()["status"], "FIELD_TRUE_VERIFIED")
            self.assertEqual(test_db.get_report(id2)["status"], "FIELD_TRUE_VERIFIED")

            # Admin can now dispatch verified report -> ASSIGNED
            resp_assign_success = self.client.request(
                "POST",
                "/api/admin/reports/assign",
                headers={"Authorization": f"Bearer {admin_token}"},
                json_body={
                    "report_id": id2,
                    "target_person_id": crew_id,
                    "notes": "Dispatching sanitary loader to Karivena site."
                }
            )
            self.assertEqual(resp_assign_success.status_code, 200)
            self.assertEqual(resp_assign_success.json()["assignment"]["status"], "ASSIGNED")
            self.assertEqual(test_db.get_report(id2)["status"], "ASSIGNED")

        finally:
            if vol_a_id:
                store.delete_personnel(vol_a_id)
            if vol_b_id:
                store.delete_personnel(vol_b_id)
            if crew_id:
                store.delete_personnel(crew_id)
            DatabaseManager._instance = orig_db
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_23_whatsapp_dispatch_telemetry_and_cloud_api_simulation(self):
        """
        Tests automated WhatsApp dispatch telemetry from sender +919182736329:
        - Default fallback produces DEMO_DISPATCHED with proper wa_link.
        - Cloud API simulation records SENT_CLOUD_API with message_id.
        - GET /api/whatsapp/dispatch-logs returns telemetry logs for staff.
        """
        from unittest.mock import patch

        temp_dir = tempfile.mkdtemp()
        orig_db = DatabaseManager._instance
        vol_id = None
        try:
            db_path = Path(temp_dir) / "test_whatsapp.db"
            test_db = DatabaseManager.reset_instance_for_testing(db_path)

            store = get_personnel_store()

            head_token = create_access_token(
                username="head.test",
                role=Role.MUNICIPAL_HEAD,
                email="head@atmakur.test",
                display_name="Municipal Head"
            )
            reviewer2_token = create_access_token(
                username="rev2.test",
                role=Role.REVIEWER,
                email="rev2@atmakur.test",
                display_name="Reviewer 2"
            )
            observer_token = create_access_token(
                username="observer.test",
                role=Role.OBSERVER,
                email="observer@atmakur.test",
                display_name="Observer"
            )

            # Onboard a volunteer in Pamulapadu
            resp_vol = self.client.request(
                "POST",
                "/api/admin/personnel",
                headers={"Authorization": f"Bearer {head_token}"},
                json_body={
                    "full_name": "Volunteer Pamulapadu",
                    "role": "Field Volunteer (VOLUNTEER)",
                    "department": "Citizen Field Corps",
                    "assigned_ward": "Pamulapadu",
                    "phone": "9555123456",
                    "email": "vol.pam@atmakur.test",
                    "status": "ACTIVE"
                }
            )
            self.assertEqual(resp_vol.status_code, 200)
            vol_id = resp_vol.json()["personnel"]["id"]

            # Create a report in Pamulapadu
            rep = test_db.create_report(
                issue_type="water_logging",
                confidence=0.89,
                reliability="HIGH",
                estimated_severity="MEDIUM",
                image_path="test_pamulapadu.jpg",
                status="PENDING_SECOND_REVIEW",
                latitude=15.8286,
                longitude=78.4739,
                address="Pamulapadu Village"
            )
            rep_id = rep["report_id"]

            # 1. Test Reviewer 2 confirmation with WhatsApp Cloud API mocked
            with patch("civicfix_service.api._send_whatsapp_cloud_api") as mock_cloud_send, \
                 patch.dict(os.environ, {
                     "WHATSAPP_CLOUD_API_ENABLED": "true",
                     "WHATSAPP_CLOUD_PHONE_NUMBER_ID": "100200300400",
                     "WHATSAPP_CLOUD_TOKEN": "mock-meta-token"
                 }):
                mock_cloud_send.return_value = (True, "wamid.HBgLMTE5ODc2NTQzMjEwFQIAERgSRjQ1QzBFNzRFMTQ0", None)

                resp_conf = self.client.request(
                    "POST",
                    f"/api/reviewer/reports/{rep_id}/second-review",
                    headers={"Authorization": f"Bearer {reviewer2_token}"},
                    json_body={
                        "decision": "CONFIRM",
                        "notes": "Verified by second reviewer for WhatsApp Cloud API dispatch."
                    }
                )
                self.assertEqual(resp_conf.status_code, 200)
                conf_data = resp_conf.json()
                self.assertEqual(conf_data.get("status"), "REVIEWER_VERIFIED")
                dispatches = conf_data.get("whatsapp_dispatches", [])
                self.assertGreaterEqual(len(dispatches), 1)

                d = dispatches[0]
                self.assertEqual(d["sender"], "+919182736329")
                self.assertEqual(d["delivery_status"], "SENT_CLOUD_API")
                self.assertEqual(d["message_id"], "wamid.HBgLMTE5ODc2NTQzMjEwFQIAERgSRjQ1QzBFNzRFMTQ0")
                self.assertIn("+919555123456", d["recipient_phone"])

            # 2. Test GET /api/whatsapp/dispatch-logs endpoint
            # Authorized staff caller (Reviewer) gets dispatch logs
            resp_logs = self.client.request(
                "GET",
                f"/api/whatsapp/dispatch-logs?report_id={rep_id}",
                headers={"Authorization": f"Bearer {reviewer2_token}"}
            )
            self.assertEqual(resp_logs.status_code, 200)
            logs_data = resp_logs.json()
            self.assertEqual(logs_data.get("status"), "SUCCESS")
            self.assertEqual(logs_data.get("sender"), "+919182736329")
            self.assertGreaterEqual(logs_data.get("count", 0), 1)
            found_log = next((l for l in logs_data["logs"] if l.get("report_id") == rep_id), None)
            self.assertIsNotNone(found_log)
            self.assertEqual(found_log["delivery_status"], "SENT_CLOUD_API")
            self.assertEqual(found_log["sender"], "+919182736329")

            # 3. Test RBAC: Observer is rejected from viewing dispatch logs (HTTP 403)
            resp_obs = self.client.request(
                "GET",
                "/api/whatsapp/dispatch-logs",
                headers={"Authorization": f"Bearer {observer_token}"}
            )
            self.assertEqual(resp_obs.status_code, 403)

        finally:
            if vol_id:
                store.delete_personnel(vol_id)
            DatabaseManager._instance = orig_db
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_38_phase3_phase4_phase5_integration(self):
        """
        Comprehensive test for Phase 3 (Volunteer GPS/photo evidence & proxy rejection),
        Phase 4 (Admin SLA countdowns, crew performance & operational CSV export),
        and Phase 5 (Municipal Head multi-ward coverage matrix & governance audit CSV export).
        """
        temp_dir = tempfile.mkdtemp(prefix="civicfix_p345_test_")
        orig_db = DatabaseManager.get_instance()
        try:
            db_path = Path(temp_dir) / "test.db"
            test_db = DatabaseManager.reset_instance_for_testing(db_path)

            head_token = create_access_token("sohelpersonal319@gmail.com", Role.MUNICIPAL_HEAD, "Head Sohel")
            admin_token = create_access_token("niatsohel219@gmail.com", Role.ADMINISTRATOR, "Admin Niat")
            vol_token = create_access_token("vol_test@atmakur.gov", Role.VOLUNTEER, "Volunteer Test")
            res_token = create_access_token("resident_test@atmakur.gov", Role.RESIDENT, "Resident Test")
            obs_token = create_access_token("observer_test@atmakur.gov", Role.OBSERVER, "Observer Test")

            # Create test reports
            rep1 = test_db.create_report(
                issue_type="pothole",
                confidence=0.88,
                reliability="HIGH",
                estimated_severity="HIGH",
                image_path="test_pothole.jpg",
                status="REVIEWER_VERIFIED",
                latitude=15.8785,
                longitude=78.5830,
                address="Ward 5, Near Clock Tower, Atmakur"
            )
            rep1_id = rep1["report_id"]

            rep2 = test_db.create_report(
                issue_type="garbage",
                confidence=0.72,
                reliability="MEDIUM",
                estimated_severity="LOW",
                image_path="test_garbage.jpg",
                status="REVIEWER_VERIFIED",
                latitude=15.8286,
                longitude=78.4739,
                address="Karivena Village"
            )
            rep2_id = rep2["report_id"]

            # --- Phase 3 Tests: Volunteer GPS Proximity & Photo Evidence ---
            # 1. Volunteer verifies TRUE with GPS proximity & photo base64
            mock_b64 = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
            resp_true = self.client.request(
                "POST",
                f"/api/volunteer/reports/{rep1_id}/ground-truth",
                headers={"Authorization": f"Bearer {vol_token}"},
                json_body={
                    "verdict": "TRUE",
                    "notes": "Physical pothole verified on site.",
                    "additional_evidence_notes": "Loose gravel edges, 40cm width.",
                    "gps_distance_meters": 18.0,
                    "field_photo_data": mock_b64
                }
            )
            self.assertEqual(resp_true.status_code, 200)
            true_data = resp_true.json()
            self.assertEqual(true_data.get("status"), "FIELD_TRUE_VERIFIED")
            self.assertEqual(true_data.get("gps_distance_meters"), 18.0)
            self.assertTrue(str(true_data.get("field_evidence_url", "")).startswith("/uploads/field_verify_"))

            updated_rep1 = test_db.get_report(rep1_id)
            self.assertEqual(updated_rep1["status"], "FIELD_TRUE_VERIFIED")
            self.assertIn("On-Site Proximity: 18m", updated_rep1["field_verification_notes"])

            # 2. Volunteer rejects FALSE as PROXY_SUBMISSION
            resp_false = self.client.request(
                "POST",
                f"/api/volunteer/reports/{rep2_id}/ground-truth",
                headers={"Authorization": f"Bearer {vol_token}"},
                json_body={
                    "verdict": "FALSE",
                    "notes": "Clean road, zero garbage on site.",
                    "rejection_reason": "PROXY_SUBMISSION",
                    "gps_distance_meters": 22.0
                }
            )
            self.assertEqual(resp_false.status_code, 200)
            false_data = resp_false.json()
            self.assertEqual(false_data.get("status"), "FIELD_FALSE_REJECTED")
            self.assertEqual(false_data.get("rejection_reason"), "PROXY_SUBMISSION")

            updated_rep2 = test_db.get_report(rep2_id)
            self.assertEqual(updated_rep2["status"], "FIELD_FALSE_REJECTED")

            # --- Phase 4 Tests: Admin SLA Telemetry, Crew Performance & Operations CSV ---
            # 1. Admin SLA status
            resp_sla = self.client.request(
                "GET",
                "/api/admin/reports/sla",
                headers={"Authorization": f"Bearer {admin_token}"}
            )
            self.assertEqual(resp_sla.status_code, 200)
            self.assertIn("counts", resp_sla.json())

            # 2. Admin Operational CSV Export
            resp_csv = self.client.request(
                "GET",
                "/api/admin/reports/export-csv",
                headers={"Authorization": f"Bearer {admin_token}"}
            )
            self.assertEqual(resp_csv.status_code, 200)
            self.assertIn("report_id,created_at,category,ward_village,status", resp_csv.text)
            self.assertIn("assigned_crew,sla_status,csat_rating", resp_csv.text)

            # 3. RBAC: Resident receives HTTP 403 on CSV export
            resp_csv_forbidden = self.client.request(
                "GET",
                "/api/admin/reports/export-csv",
                headers={"Authorization": f"Bearer {res_token}"}
            )
            self.assertEqual(resp_csv_forbidden.status_code, 403)

            # --- Phase 5 Tests: Municipal Head Multi-Ward Coverage Matrix & Audit CSV ---
            # 1. Multi-ward coverage matrix
            resp_cov = self.client.request(
                "GET",
                "/api/admin/ward-coverage",
                headers={"Authorization": f"Bearer {head_token}"}
            )
            self.assertEqual(resp_cov.status_code, 200)
            cov_data = resp_cov.json()
            self.assertEqual(cov_data.get("status"), "SUCCESS")
            self.assertEqual(cov_data.get("total_zones"), 26)
            self.assertEqual(len(cov_data.get("coverage", [])), 26)

            # 2. RBAC: Observer receives HTTP 403 on ward coverage
            resp_cov_forbidden = self.client.request(
                "GET",
                "/api/admin/ward-coverage",
                headers={"Authorization": f"Bearer {obs_token}"}
            )
            self.assertEqual(resp_cov_forbidden.status_code, 403)

            # 3. Governance Audit CSV export
            resp_audit_csv = self.client.request(
                "GET",
                "/api/admin/audit-logs/export-csv",
                headers={"Authorization": f"Bearer {head_token}"}
            )
            self.assertEqual(resp_audit_csv.status_code, 200)
            self.assertIn("timestamp,report_id,event_type,actor,old_status,new_status,details", resp_audit_csv.text)

            # 4. RBAC: Resident receives HTTP 403 on Governance Audit CSV export
            resp_audit_forbidden = self.client.request(
                "GET",
                "/api/admin/audit-logs/export-csv",
                headers={"Authorization": f"Bearer {res_token}"}
            )
            self.assertEqual(resp_audit_forbidden.status_code, 403)

        finally:
            DatabaseManager._instance = orig_db
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_25_direct_email_password_login_and_autoregistration(self):
        """
        Direct Email + Password Authentication & Auto-Registration:
        1. New citizen auto-registration via POST /api/auth/register (PBKDF2-HMAC-SHA256, 310k iters).
        2. Short password (< 8 chars) rejected with HTTP 400.
        3. Subsequent login with email + password succeeds without OTP.
        4. Invalid password returns HTTP 401.
        5. New citizen auto-registration directly via POST /api/auth/login.
        6. Privileged role logins with password authenticate directly without OTP blocker.
        """
        # Clean up test users from credentials file before test
        from core.auth import CREDENTIALS_FILE
        if CREDENTIALS_FILE.exists():
            import json
            try:
                with open(CREDENTIALS_FILE, "r") as f:
                    creds = json.load(f)
                creds.pop("direct_citizen_2026@gmail.com", None)
                creds.pop("autoreg_citizen_777@gmail.com", None)
                with open(CREDENTIALS_FILE, "w") as f:
                    json.dump(creds, f, indent=2)
            except Exception:
                pass

        # 1. Short password (< 8 chars) rejected
        short_resp = self.client.request(
            "POST",
            "/api/auth/register",
            json_body={"email": "short_pw_user@gmail.com", "password": "123"}
        )
        self.assertEqual(short_resp.status_code, 400)
        self.assertIn("at least 8 characters", short_resp.json()["detail"])

        # 2. Direct registration of new citizen
        new_email = "direct_citizen_2026@gmail.com"
        reg_resp = self.client.request(
            "POST",
            "/api/auth/register",
            json_body={"email": new_email, "password": "StrongPassword2026!"}
        )
        self.assertEqual(reg_resp.status_code, 200)
        reg_data = reg_resp.json()
        self.assertEqual(reg_data["status"], "SUCCESS")
        self.assertEqual(reg_data["role"], "CITIZEN")
        self.assertEqual(reg_data["redirect_view"], "citizen-view")
        self.assertTrue(bool(reg_data["token"]))

        # 3. Subsequent sign-in with verified password
        login_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"username": new_email, "email": new_email, "password": "StrongPassword2026!"}
        )
        self.assertEqual(login_resp.status_code, 200)
        login_data = login_resp.json()
        self.assertEqual(login_data["status"], "SUCCESS")
        self.assertEqual(login_data["role"], "CITIZEN")
        self.assertEqual(login_data["redirect_view"], "citizen-view")

        # 4. Wrong password returns HTTP 401
        wrong_pw_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"username": new_email, "email": new_email, "password": "WrongPasswordXYZ!"}
        )
        self.assertEqual(wrong_pw_resp.status_code, 401)

        # 5. Unrecognized citizen email auto-registers via POST /api/auth/login with password >= 8 chars
        auto_reg_email = "autoreg_citizen_777@gmail.com"
        auto_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"username": auto_reg_email, "email": auto_reg_email, "password": "AutoRegisterPass2026!"}
        )
        self.assertEqual(auto_resp.status_code, 200)
        auto_data = auto_resp.json()
        self.assertEqual(auto_data["status"], "SUCCESS")
        self.assertEqual(auto_data["role"], "CITIZEN")
        self.assertEqual(auto_data["redirect_view"], "citizen-view")

        # Verify auto-registered citizen can log back in with same password
        relogin_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"username": auto_reg_email, "email": auto_reg_email, "password": "AutoRegisterPass2026!"}
        )
        self.assertEqual(relogin_resp.status_code, 200)

        # 6. Privileged role logins with password authenticate directly
        head_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "commissioner@atmakur.gov.in", "password": "AtmakurCommissioner2026!"}
        )
        self.assertEqual(head_resp.status_code, 200)
        self.assertEqual(head_resp.json()["role"], "MUNICIPAL_HEAD")

        vol_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "volunteer@atmakur.gov.in", "password": "AtmakurVolunteer2026!"}
        )
        self.assertEqual(vol_resp.status_code, 200)
        self.assertEqual(vol_resp.json()["role"], "VOLUNTEER")

    def test_26_gateway_handover_and_citizen_login_flows(self):
        """
        Verify:
        1. Municipal Head handover account (sohelpersonal319@gmail.com) authenticates to MUNICIPAL_HEAD (municipal-head-view).
        2. Citizen account (nsohel219@gmail.com) authenticates to CITIZEN (citizen-view) via /api/auth/login and /api/auth/google-demo-fallback.
        3. Citizen account (nsohel219@gmail.com) is forbidden (HTTP 403) from Municipal Head workforce endpoints.
        4. Municipal Head (sohelpersonal319@gmail.com) is authorized on workforce endpoints.
        5. Zero 404 responses from /api/auth endpoints.
        """
        # 1. Municipal Head login (sohelpersonal319@gmail.com)
        mh_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "sohelpersonal319@gmail.com", "password": "AtmakurCommissioner2026!"}
        )
        self.assertEqual(mh_resp.status_code, 200)
        self.assertEqual(mh_resp.json()["role"], "MUNICIPAL_HEAD")
        self.assertEqual(mh_resp.json()["redirect_view"], "municipal-head-view")

        # 2. Citizen login (nsohel219@gmail.com) via POST /api/auth/login
        cit_resp = self.client.request(
            "POST",
            "/api/auth/login",
            json_body={"email": "nsohel219@gmail.com", "password": "CitizenPassword2026!"}
        )
        self.assertEqual(cit_resp.status_code, 200)
        self.assertEqual(cit_resp.json()["role"], "CITIZEN")
        self.assertEqual(cit_resp.json()["redirect_view"], "citizen-view")

        # 3. Google demo fallback login for nsohel219@gmail.com -> CITIZEN
        demo_resp = self.client.request(
            "POST",
            "/api/auth/google-demo-fallback",
            json_body={"email": "nsohel219@gmail.com", "demo_mode": True}
        )
        self.assertEqual(demo_resp.status_code, 200)
        demo_data = demo_resp.json()
        self.assertEqual(demo_data["status"], "SUCCESS")
        self.assertEqual(demo_data["email"], "nsohel219@gmail.com")
        self.assertEqual(demo_data["role"], "CITIZEN")
        self.assertEqual(demo_data["redirect_view"], "citizen-view")

        # 4. Standard Citizen login via POST /api/auth/google-demo-fallback
        cit_demo_resp = self.client.request(
            "POST",
            "/api/auth/google-demo-fallback",
            json_body={"email": "regular_citizen_atmakur@gmail.com", "demo_mode": True}
        )
        self.assertEqual(cit_demo_resp.status_code, 200)
        cit_data = cit_demo_resp.json()
        self.assertEqual(cit_data["status"], "SUCCESS")
        self.assertEqual(cit_data["role"], "CITIZEN")
        self.assertEqual(cit_data["redirect_view"], "citizen-view")

        # 5. Citizen (nsohel219@gmail.com) is forbidden (HTTP 403) from Municipal Head workforce mutation
        cit_wf_resp = self.client.request(
            "POST",
            "/api/admin/personnel",
            json_body={
                "full_name": "Test Field Worker",
                "role": "Field Volunteer (VOLUNTEER)",
                "department": "Sanitation",
                "assigned_ward": "Ward 01",
                "phone": "+919876543210",
                "email": "worker@atmakur.gov.in"
            },
            headers={"X-User-Email": "nsohel219@gmail.com"}
        )
        self.assertEqual(cit_wf_resp.status_code, 403)
        self.assertIn("Forbidden", cit_wf_resp.json().get("detail", ""))

        # 6. Municipal Head (sohelpersonal319@gmail.com) is authorized on workforce endpoints
        head_wf_resp = self.client.request(
            "GET",
            "/api/admin/personnel",
            headers={"X-User-Email": "sohelpersonal319@gmail.com"}
        )
        self.assertEqual(head_wf_resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
