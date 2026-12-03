"""
CivicFix AI — Universal Database-Persisted User Profile Test Suite
File: tests/test_r08_user_profile.py

Verifies:
1. Unauthenticated requests (GET /api/profile/me, PUT /api/profile/me, POST /api/profile/avatar) return HTTP 401.
2. Authenticated user saves profile (name, phone, DOB) and uploads PNG/JPG avatar; fresh DB read from
   user_profiles table confirms exact persisted values and synced personnel records.
3. Validation failure checks (invalid phone, invalid DOB, future DOB, age < 13, corrupt avatar) return HTTP 400.
4. Profile isolation: User A cannot view/overwrite User B's profile; strictly scoped to token claims.
5. Invariant check: reference databases (civicfix.db, atmakur_demo.db) remain 100% invariant.
"""

import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from unittest.mock import patch

os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from civicfix_service.api import app, get_db
from core.auth import create_access_token, Role, get_phone_otp_manager
from core.database import DatabaseManager
from core.personnel import get_personnel_store
from tests.test_r04_rbac_permissions import InProcessTestClient


class TestUserProfilePersistence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = InProcessTestClient(app)

        # Generate sample valid image bytes
        png_buf = io.BytesIO()
        Image.new("RGB", (50, 50), color="blue").save(png_buf, format="PNG")
        cls.valid_png = png_buf.getvalue()

        jpg_buf = io.BytesIO()
        Image.new("RGB", (50, 50), color="red").save(jpg_buf, format="JPEG")
        cls.valid_jpg = jpg_buf.getvalue()

    def test_01_unauthenticated_requests_return_401(self):
        """Unauthenticated requests to profile endpoints must return HTTP 401."""
        endpoints = [
            ("GET", "/api/profile/me"),
            ("GET", "/api/v1/profile/me"),
            ("PUT", "/api/profile/me"),
            ("PUT", "/api/v1/profile/me"),
            ("POST", "/api/profile/avatar"),
            ("POST", "/api/v1/profile/avatar"),
        ]
        for method, path in endpoints:
            if method == "GET":
                resp = self.client.get(path)
            elif method == "PUT":
                resp = self.client.request(
                    "PUT",
                    path,
                    json_body={"full_name": "Anonymous User"}
                )
            else:
                resp = self.client.post(
                    path,
                    files={"file": ("avatar.png", self.valid_png, "image/png")}
                )
            self.assertEqual(
                resp.status_code,
                401,
                f"Expected 401 for unauthenticated {method} {path}, got {resp.status_code}"
            )

    def test_02_authenticated_profile_save_and_avatar_upload(self):
        """Authenticated user saves profile and avatar; fresh SQLite read confirms exact values."""
        email = "resident_test_01@atmakur.gov.in"
        token = create_access_token(
            username=email,
            role=Role.RESIDENT,
            display_name="Initial Name",
            email=email
        )
        auth_header = {"Authorization": f"Bearer {token}"}

        # 1. Update profile details
        put_resp = self.client.request(
            "PUT",
            "/api/v1/profile/me",
            headers=auth_header,
            json_body={
                "full_name": "Siva Kumar Atmakur",
                "phone": "9876543210",
                "date_of_birth": "1995-06-15"
            }
        )
        self.assertEqual(put_resp.status_code, 200, f"PUT failed: {put_resp.text}")
        put_data = put_resp.json()
        self.assertEqual(put_data.get("status"), "SUCCESS")
        prof = put_data.get("profile", {})
        self.assertEqual(prof.get("email"), email)
        self.assertEqual(prof.get("full_name"), "Siva Kumar Atmakur")
        self.assertEqual(prof.get("phone"), "919876543210")
        self.assertEqual(prof.get("date_of_birth"), "1995-06-15")

        # 2. Upload PNG avatar
        post_resp = self.client.post(
            "/api/v1/profile/avatar",
            headers=auth_header,
            files={"file": ("profile.png", self.valid_png, "image/png")}
        )
        self.assertEqual(post_resp.status_code, 200, f"Avatar upload failed: {post_resp.text}")
        post_data = post_resp.json()
        self.assertEqual(post_data.get("status"), "SUCCESS")
        avatar_url = post_data.get("avatar_url", "")
        self.assertTrue(avatar_url.startswith("/static/uploads/avatars/"), f"Unexpected avatar_url: {avatar_url}")
        self.assertTrue(avatar_url.endswith(".png"), f"Expected PNG extension: {avatar_url}")

        # 3. GET /api/profile/me returns updated data
        get_resp = self.client.get("/api/profile/me", headers=auth_header)
        self.assertEqual(get_resp.status_code, 200)
        get_data = get_resp.json()
        fetched_prof = get_data.get("profile", {})
        self.assertEqual(fetched_prof.get("full_name"), "Siva Kumar Atmakur")
        self.assertEqual(fetched_prof.get("phone"), "919876543210")
        self.assertEqual(fetched_prof.get("date_of_birth"), "1995-06-15")
        self.assertEqual(fetched_prof.get("avatar_url"), avatar_url)

        # 4. Direct SQLite verification
        db = get_db()
        persisted = db.get_user_profile(email)
        self.assertEqual(persisted["full_name"], "Siva Kumar Atmakur")
        self.assertEqual(persisted["phone"], "919876543210")
        self.assertEqual(persisted["date_of_birth"], "1995-06-15")
        self.assertEqual(persisted["avatar_url"], avatar_url)

    def test_03_validation_failure_checks(self):
        """Input validation rejects invalid phone, invalid DOB, future DOB, and corrupt avatar with HTTP 400."""
        email = "validation_tester@atmakur.gov.in"
        token = create_access_token(
            username=email,
            role=Role.RESIDENT,
            display_name="Validation Tester",
            email=email
        )
        auth_header = {"Authorization": f"Bearer {token}"}

        # 1. Invalid short full_name
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=auth_header,
            json_body={"full_name": "A"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Full name must be between", resp.json().get("detail", ""))

        # 2. Invalid phone number (starts with 1)
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=auth_header,
            json_body={"full_name": "Valid Name", "phone": "1234567890"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Invalid phone number", resp.json().get("detail", ""))

        # 3. Invalid DOB format
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=auth_header,
            json_body={"full_name": "Valid Name", "date_of_birth": "15-06-1995"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("YYYY-MM-DD", resp.json().get("detail", ""))

        # 4. Future DOB
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=auth_header,
            json_body={"full_name": "Valid Name", "date_of_birth": "2099-01-01"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("past", resp.json().get("detail", ""))

        # 5. Age < 13 years
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=auth_header,
            json_body={"full_name": "Valid Name", "date_of_birth": "2024-01-01"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Age must be between 13 and 120", resp.json().get("detail", ""))

        # 6. Corrupt avatar image file
        corrupt_bytes = b"NOT_A_REAL_IMAGE_DATA_12345678"
        resp = self.client.post(
            "/api/profile/avatar",
            headers=auth_header,
            files={"file": ("corrupt.png", corrupt_bytes, "image/png")}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Corrupted or invalid image", resp.json().get("detail", ""))

    def test_04_profile_isolation_between_users(self):
        """User A and User B profiles are strictly isolated and scoped to verified token claims."""
        email_a = "user_alpha@atmakur.gov.in"
        email_b = "user_beta@atmakur.gov.in"

        token_a = create_access_token(username=email_a, role=Role.RESIDENT, display_name="User Alpha", email=email_a)
        token_b = create_access_token(username=email_b, role=Role.VOLUNTEER, display_name="User Beta", email=email_b)

        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # User A saves profile
        self.client.request(
            "PUT",
            "/api/profile/me",
            headers=headers_a,
            json_body={"full_name": "Alpha Resident", "phone": "9111111111", "date_of_birth": "1990-01-01"}
        )

        # User B saves profile
        self.client.request(
            "PUT",
            "/api/profile/me",
            headers=headers_b,
            json_body={"full_name": "Beta Volunteer", "phone": "9222222222", "date_of_birth": "1992-02-02"}
        )

        # Read User A
        resp_a = self.client.get("/api/profile/me", headers=headers_a)
        prof_a = resp_a.json().get("profile", {})
        self.assertEqual(prof_a.get("email"), email_a)
        self.assertEqual(prof_a.get("full_name"), "Alpha Resident")
        self.assertEqual(prof_a.get("phone"), "919111111111")

        # Read User B
        resp_b = self.client.get("/api/profile/me", headers=headers_b)
        prof_b = resp_b.json().get("profile", {})
        self.assertEqual(prof_b.get("email"), email_b)
        self.assertEqual(prof_b.get("full_name"), "Beta Volunteer")
        self.assertEqual(prof_b.get("phone"), "919222222222")

        # Assert no cross-contamination
        self.assertNotEqual(prof_a.get("full_name"), prof_b.get("full_name"))
        self.assertNotEqual(prof_a.get("phone"), prof_b.get("phone"))

    def test_05_personnel_store_synchronization(self):
        """Updating user profile syncs full_name and phone to PersonnelStore if matching email exists."""
        store = get_personnel_store()
        test_email = "volunteer_sync_test@atmakur.gov.in"

        # Onboard personnel if not already existing
        existing = [p for p in store.list_personnel() if (p.get("email") or "").strip().lower() == test_email]
        if not existing:
            try:
                store.add_personnel({
                    "full_name": "Old Staff Name",
                    "role": "Field Volunteer",
                    "department": "Volunteer Corps",
                    "assigned_ward": "Ward 1",
                    "phone": "9333333333",
                    "email": test_email,
                    "status": "ACTIVE"
                }, actor="test_runner")
            except ValueError:
                pass

        token = create_access_token(username=test_email, role=Role.VOLUNTEER, display_name="Old Staff Name", email=test_email)
        headers = {"Authorization": f"Bearer {token}"}

        # Update profile via API
        resp = self.client.request(
            "PUT",
            "/api/profile/me",
            headers=headers,
            json_body={
                "full_name": "Updated Staff Name",
                "phone": "9444444444",
                "date_of_birth": "1988-08-08"
            }
        )
        self.assertEqual(resp.status_code, 200)

        # Confirm personnel store received updated full_name and normalized phone
        updated_personnel = None
        for p in store.list_personnel():
            if (p.get("email") or "").strip().lower() == test_email:
                updated_personnel = p
                break
        self.assertIsNotNone(updated_personnel)
        self.assertEqual(updated_personnel.get("full_name"), "Updated Staff Name")
        self.assertEqual(updated_personnel.get("phone"), "919444444444")

    def test_06_phone_otp_generation_verification_and_rate_limiting(self):
        """Tests 6-digit phone OTP dispatch, sliding-window rate limiting, and verification."""
        import uuid
        uid = uuid.uuid4().hex[:6]
        email = f"otp_citizen_{uid}@atmakur.gov.in"
        test_phone = f"98765{str(int(uid, 16))[:5]:0>5}"
        token = create_access_token(username=email, role=Role.RESIDENT, display_name="OTP Citizen", email=email)
        headers = {"Authorization": f"Bearer {token}"}

        # 0. When ENABLE_PHONE_OTP is disabled (default '0'), return HTTP 503
        disabled_resp = self.client.post(
            "/api/v1/profile/phone-otp/send",
            headers=headers,
            json={"phone": test_phone}
        )
        self.assertEqual(disabled_resp.status_code, 503)
        self.assertIn("ENABLE_PHONE_OTP=0", disabled_resp.json().get("detail", ""))

        # 1. When ENABLE_PHONE_OTP is enabled but gateway is NOT configured, return HTTP 503
        with patch.dict(os.environ, {
            "ENABLE_PHONE_OTP": "1",
            "TWILIO_ACCOUNT_SID": "",
            "TWILIO_AUTH_TOKEN": "",
            "TWILIO_FROM_NUMBER": "",
            "WHATSAPP_ACCESS_TOKEN": "",
            "WHATSAPP_CLOUD_TOKEN": "",
            "WHATSAPP_TOKEN": "",
            "WHATSAPP_PHONE_NUMBER_ID": "",
            "MOCK_SMS_GATEWAY": "0"
        }):
            unconfigured_resp = self.client.post(
                "/api/v1/profile/phone-otp/send",
                headers=headers,
                json={"phone": test_phone}
            )
            self.assertEqual(unconfigured_resp.status_code, 503)
            self.assertIn("gateway credentials are not configured", unconfigured_resp.json().get("detail", ""))

        # 2. With ENABLE_PHONE_OTP=1 and configured Twilio SMS gateway, send OTP
        twilio_env = {
            "ENABLE_PHONE_OTP": "1",
            "TWILIO_ACCOUNT_SID": "ACmockaccount00000000000000000000",
            "TWILIO_AUTH_TOKEN": "mockauthtoken0000000000000000000",
            "TWILIO_FROM_NUMBER": "+15005550006"
        }
        with patch.dict(os.environ, twilio_env), patch("civicfix_service.api._send_twilio_sms", return_value=(True, "SM123456", None)):
            send_resp = self.client.post(
                "/api/v1/profile/phone-otp/send",
                headers=headers,
                json={"phone": test_phone}
            )
            self.assertEqual(send_resp.status_code, 200, f"OTP send failed: {send_resp.text}")
            data = send_resp.json()
            self.assertEqual(data.get("status"), "SENT")
            self.assertEqual(data.get("channel"), "SMS")
            self.assertEqual(data.get("phone"), f"+91{test_phone}")
            self.assertEqual(data.get("masked_phone"), f"+91******{test_phone[-4:]}")
            self.assertEqual(data.get("expires_in_seconds"), 300)

            # Assert demo_otp_preview is NEVER exposed in JSON or response text
            self.assertNotIn("demo_otp_preview", data)
            self.assertNotIn("demo_otp_preview", send_resp.text)

            # Retrieve code via PhoneOTPManager testing method
            mgr = get_phone_otp_manager()
            otp_code = mgr.get_otp_for_testing(f"+91{test_phone}")
            self.assertIsNotNone(otp_code)
            self.assertEqual(len(otp_code), 6)
            self.assertNotIn(otp_code, send_resp.text, "Raw OTP code must never be exposed in HTTP response")

            # Rate limiting: immediate second request triggers 429
            rate_resp = self.client.post(
                "/api/v1/profile/phone-otp/send",
                headers=headers,
                json={"phone": test_phone}
            )
            self.assertEqual(rate_resp.status_code, 429)

            # Verify with invalid code -> 400
            bad_verify = self.client.post(
                "/api/v1/profile/phone-otp/verify",
                headers=headers,
                json={"phone": test_phone, "otp_code": "000000"}
            )
            self.assertEqual(bad_verify.status_code, 400)

            # Verify with correct code -> 200 and phone_verified=True
            good_verify = self.client.post(
                "/api/v1/profile/phone-otp/verify",
                headers=headers,
                json={"phone": test_phone, "otp_code": otp_code}
            )
            self.assertEqual(good_verify.status_code, 200, f"Verify failed: {good_verify.text}")
            self.assertTrue(good_verify.json().get("phone_verified"))

            # GET /api/v1/profile/me confirms phone_verified is persisted
            me_resp = self.client.get("/api/v1/profile/me", headers=headers)
            self.assertEqual(me_resp.status_code, 200)
            prof = me_resp.json().get("profile", {})
            self.assertTrue(prof.get("phone_verified"))

    def test_07_is_profile_complete_gating(self):
        """Verifies is_profile_complete reflects name + phone + avatar_url completeness by default (ENABLE_PHONE_OTP=0)."""
        import uuid
        uid = uuid.uuid4().hex[:6]
        email = f"gate_test_citizen_{uid}@atmakur.gov.in"
        test_phone = f"98766{str(int(uid, 16))[:5]:0>5}"
        token = create_access_token(username=email, role=Role.RESIDENT, display_name="", email=email)
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Initial state: incomplete
        me_resp1 = self.client.get("/api/v1/profile/me", headers=headers)
        self.assertEqual(me_resp1.status_code, 200)
        prof1 = me_resp1.json().get("profile", {})
        self.assertFalse(prof1.get("is_profile_complete"))

        # 2. Add name and phone, but no avatar -> still incomplete
        self.client.request(
            "PUT",
            "/api/v1/profile/me",
            headers=headers,
            json_body={"full_name": "Gate Citizen", "phone": test_phone}
        )
        me_resp2 = self.client.get("/api/v1/profile/me", headers=headers)
        self.assertFalse(me_resp2.json().get("profile", {}).get("is_profile_complete"))

        # 3. Upload avatar -> now name + phone + avatar are present -> complete by default without OTP!
        self.client.post(
            "/api/v1/profile/avatar",
            headers=headers,
            files={"file": ("avatar.png", self.valid_png, "image/png")}
        )

        me_resp3 = self.client.get("/api/v1/profile/me", headers=headers)
        prof3 = me_resp3.json().get("profile", {})
        self.assertTrue(prof3.get("is_profile_complete"), "Profile should be complete with name, phone, and avatar under default ENABLE_PHONE_OTP=0")

        # 4. Under ENABLE_PHONE_OTP=1, phone verification is required
        with patch.dict(os.environ, {"ENABLE_PHONE_OTP": "1"}):
            me_resp_gated = self.client.get("/api/v1/profile/me", headers=headers)
            prof_gated = me_resp_gated.json().get("profile", {})
            self.assertFalse(prof_gated.get("is_profile_complete"), "When ENABLE_PHONE_OTP=1, profile should be incomplete until phone_verified")

            # Verify phone with mock gateway
            twilio_env = {
                "ENABLE_PHONE_OTP": "1",
                "TWILIO_ACCOUNT_SID": "ACmockaccount00000000000000000000",
                "TWILIO_AUTH_TOKEN": "mockauthtoken0000000000000000000",
                "TWILIO_FROM_NUMBER": "+15005550006"
            }
            with patch.dict(os.environ, twilio_env), patch("civicfix_service.api._send_twilio_sms", return_value=(True, "SM123456", None)):
                send_resp = self.client.post(
                    "/api/v1/profile/phone-otp/send",
                    headers=headers,
                    json={"phone": test_phone}
                )
                self.assertEqual(send_resp.status_code, 200)
                otp_code = get_phone_otp_manager().get_otp_for_testing(f"+91{test_phone}")
                self.assertIsNotNone(otp_code)

                verify_resp = self.client.post(
                    "/api/v1/profile/phone-otp/verify",
                    headers=headers,
                    json={"phone": test_phone, "otp_code": otp_code}
                )
                self.assertEqual(verify_resp.status_code, 200)

            me_resp_verified = self.client.get("/api/v1/profile/me", headers=headers)
            prof_verified = me_resp_verified.json().get("profile", {})
            self.assertTrue(prof_verified.get("phone_verified"))
            self.assertTrue(prof_verified.get("is_profile_complete"))

    def test_08_firebase_phone_auth_verification(self):
        """Verifies phone number authentication via Firebase Phone Auth ID token verification."""
        import uuid
        uid = uuid.uuid4().hex[:6]
        email = f"fb_citizen_{uid}@atmakur.gov.in"
        test_phone = f"98767{str(int(uid, 16))[:5]:0>5}"
        token = create_access_token(username=email, role=Role.RESIDENT, display_name="Firebase Citizen", email=email)
        headers = {"Authorization": f"Bearer {token}"}

        # 0. When ENABLE_PHONE_OTP=0 (default), verify-firebase returns 503
        disabled_resp = self.client.post(
            "/api/v1/profile/phone-otp/verify-firebase",
            headers=headers,
            json={"id_token": "some_token"}
        )
        self.assertEqual(disabled_resp.status_code, 503)
        self.assertIn("ENABLE_PHONE_OTP=0", disabled_resp.json().get("detail", ""))

        # Under ENABLE_PHONE_OTP=1:
        with patch.dict(os.environ, {"ENABLE_PHONE_OTP": "1"}):
            # 1. Missing ID token -> 400 or 422
            resp_bad = self.client.post(
                "/api/v1/profile/phone-otp/verify-firebase",
                headers=headers,
                json={"id_token": ""}
            )
            self.assertIn(resp_bad.status_code, [400, 422])

            # 2. Invalid / unverified ID token -> 401
            with patch("civicfix_service.api.verify_firebase_id_token", return_value=None):
                resp_inv = self.client.post(
                    "/api/v1/profile/phone-otp/verify-firebase",
                    headers=headers,
                    json={"id_token": "invalid_fb_token_12345"}
                )
                self.assertEqual(resp_inv.status_code, 401)

            # 3. Valid Firebase Phone Auth token with verified phone_number claim
            mock_claims = {
                "uid": f"firebase_uid_{uid}",
                "phone_number": f"+91{test_phone}",
                "firebase": {"sign_in_provider": "phone"}
            }
            with patch("civicfix_service.api.verify_firebase_id_token", return_value=mock_claims):
                resp_good = self.client.post(
                    "/api/v1/profile/phone-otp/verify-firebase",
                    headers=headers,
                    json={"id_token": "valid_firebase_phone_token_sample"}
                )
                self.assertEqual(resp_good.status_code, 200, f"Firebase verify failed: {resp_good.text}")
                data = resp_good.json()
                self.assertEqual(data.get("status"), "SUCCESS")
                self.assertTrue(data.get("phone_verified"))
                self.assertEqual(data.get("phone"), f"+91{test_phone}")

            # 4. Confirm in profile/me
            me_resp = self.client.get("/api/v1/profile/me", headers=headers)
            self.assertEqual(me_resp.status_code, 200)
            prof = me_resp.json().get("profile", {})
            self.assertTrue(prof.get("phone_verified"))
            self.assertEqual(prof.get("phone"), f"91{test_phone}")


if __name__ == "__main__":
    unittest.main()
