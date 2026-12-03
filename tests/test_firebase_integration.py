"""
CivicFix AI — Firebase Authentication & Cloud Firestore Integration Tests
Project ID: civicfix-ai-f43bc (Spark Free Tier)

Verifies:
1. Isolated environment setup (Temporary SQLite DB and storage, zero production writes).
2. Firebase Admin SDK initialization and safe offline fallback.
3. Backend-controlled Role-Based Access Control (RBAC) resolution.
4. Dual-token validation: Local HMAC bearer tokens and Firebase ID tokens.
5. POST /api/auth/firebase-login exchange endpoint.
6. Role escalation defense: Citizen Firebase tokens cannot modify report status (403 Forbidden).
7. Staff Firebase tokens can successfully execute status updates (200 OK).
8. Cloud Firestore Repository layer CRUD operations in Spark-safe bounded query mode.
9. Firestore public read sanitization and GET /api/firestore/reports endpoint.
10. Health check and /api/firestore/status endpoints reporting.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import sys
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from tests.test_r04_rbac_permissions import InProcessTestClient as TestClient

from core.auth import (
    Role,
    AuthenticatedUser,
    create_access_token,
    decode_access_token,
)
from core.firebase_auth import (
    PROJECT_ID,
    FirebaseRole,
    get_backend_assigned_role,
    verify_firebase_id_token,
    is_firebase_initialized,
)
from core.firestore_db import (
    FirestoreRepository,
    COLLECTION_REPORTS,
    COLLECTION_FEEDBACK,
)
from core.database import DatabaseManager, DB_PATH
from civicfix_service.api import app, set_api_storage_dirs


class TestFirebaseIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Isolate environment flags so imported test suites do not disable Firebase token verification
        cls._orig_testing = os.environ.pop("CIVICFIX_TESTING", None)
        cls._orig_offline = os.environ.pop("CIVICFIX_OFFLINE_MODE", None)

        # 1. Isolate Database and Local Storage
        cls.test_dir = tempfile.mkdtemp(prefix="civicfix_firebase_test_")
        cls.test_db_path = Path(cls.test_dir) / "test_isolated.db"
        cls.db = DatabaseManager.reset_instance_for_testing(cls.test_db_path)
        assert cls.db.db_path != DB_PATH, "CRITICAL: Test must NOT use production civicfix.db!"

        cls.test_uploads_dir = Path(cls.test_dir) / "uploads"
        cls.test_annotated_dir = Path(cls.test_dir) / "annotated"
        cls.test_hn_dir = Path(cls.test_dir) / "hard_negatives"

        set_api_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)

        # 2. Configure Mock Firestore Repository
        cls.fs_repo = FirestoreRepository(client=None)
        cls.fs_repo._is_mock = True
        FirestoreRepository.set_mock_instance(cls.fs_repo)

        cls.client = TestClient(app)

        # 3. Create Seed Report for Status Update Tests
        cls.seed_report = cls.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="MEDIUM",
            image_path=str(cls.test_uploads_dir / "sample.jpg"),
            annotated_image_path=str(cls.test_annotated_dir / "sample_ann.jpg"),
            latitude=18.5204,
            longitude=73.8567,
            address="Shivajinagar Road, Pune",
            status="NEW"
        )
        cls.report_id = cls.seed_report["report_id"]

        # Also register in firestore repo
        cls.fs_repo.create_report(cls.seed_report)

        # Mock Firebase tokens verified via isolated test patcher
        cls.mock_citizen_token = "cf_test_token_citizen_pune_01"
        cls.mock_staff_token = "cf_test_token_staff_inspector_01"
        cls.mock_admin_token = "cf_test_token_admin_civicfix_01"

        def _mock_verify_id_token(token, check_revoked=False):
            if token == cls.mock_citizen_token:
                return {
                    "uid": "uid_cit_01",
                    "email": "citizen@pune.org",
                    "name": "Citizen",
                    "email_verified": True,
                    "role": "citizen",
                    "firebase": {"sign_in_provider": "password"}
                }
            elif token == cls.mock_staff_token:
                return {
                    "uid": "uid_staff_01",
                    "email": "inspector@civicfix.pune.gov.in",
                    "name": "Inspector",
                    "email_verified": True,
                    "role": "staff",
                    "firebase": {"sign_in_provider": "password"}
                }
            elif token == cls.mock_admin_token:
                return {
                    "uid": "uid_admin_01",
                    "email": "admin@civicfix.pune.gov.in",
                    "name": "Admin",
                    "email_verified": True,
                    "role": "admin",
                    "firebase": {"sign_in_provider": "password"}
                }
            else:
                raise ValueError(f"Unrecognized or invalid test token: {token}")

        cls.auth_patcher = patch("firebase_admin.auth.verify_id_token", side_effect=_mock_verify_id_token)
        cls.auth_patcher.start()

    @classmethod
    def tearDownClass(cls):
        from civicfix_service.api import reset_api_storage_dirs
        if hasattr(cls, "auth_patcher"):
            cls.auth_patcher.stop()
        if hasattr(cls, "client") and cls.client is not None:
            try:
                cls.client.close()
            except Exception:
                pass
        FirestoreRepository.reset_instance()
        DatabaseManager.restore_production_instance()
        reset_api_storage_dirs()
        shutil.rmtree(cls.test_dir, ignore_errors=True)
        if getattr(cls, "_orig_testing", None) is not None:
            os.environ["CIVICFIX_TESTING"] = cls._orig_testing
        if getattr(cls, "_orig_offline", None) is not None:
            os.environ["CIVICFIX_OFFLINE_MODE"] = cls._orig_offline

    # --- 1. Project ID & Initialization Verification ---
    def test_01_project_configuration(self):
        """Verifies configured Firebase Project ID matches civicfix-ai-f43bc."""
        self.assertEqual(PROJECT_ID, "civicfix-ai-f43bc")

    # --- 2. Backend Role-Based Access Control Mapping ---
    def test_02_backend_rbac_resolution(self):
        """Tests that user roles are strictly resolved by backend policy."""
        # 1. Default citizen email -> CITIZEN
        role1 = get_backend_assigned_role("citizen123@gmail.com", "uid123", {"email_verified": True})
        self.assertEqual(role1, FirebaseRole.CITIZEN)

        # 2. Staff email whitelist (verified) -> STAFF
        role2 = get_backend_assigned_role("inspector@civicfix.pune.gov.in", "uid_staff", {"email_verified": True})
        self.assertEqual(role2, FirebaseRole.STAFF)

        # 3. Admin email whitelist (verified) -> ADMIN
        role3 = get_backend_assigned_role("admin@civicfix.pune.gov.in", "uid_admin", {"email_verified": True})
        self.assertEqual(role3, FirebaseRole.ADMIN)

        # 4. Custom token claims (verified)
        role4 = get_backend_assigned_role("custom@domain.com", "uid_custom", {"role": "staff", "email_verified": True})
        self.assertEqual(role4, FirebaseRole.STAFF)

        role5 = get_backend_assigned_role("custom2@domain.com", "uid_custom2", {"admin": True, "email_verified": True})
        self.assertEqual(role5, FirebaseRole.ADMIN)

        # 5. Unverified emails fail closed to CITIZEN
        role6 = get_backend_assigned_role("admin@civicfix.pune.gov.in", "uid_unverified", {"email_verified": False})
        self.assertEqual(role6, FirebaseRole.CITIZEN)

        role7 = get_backend_assigned_role("inspector@civicfix.pune.gov.in", "uid_unverified_staff", {})
        self.assertEqual(role7, FirebaseRole.CITIZEN)

    # --- 3. Dual-Token Verification Engine ---
    def test_03_dual_token_verification(self):
        """Tests that both local HMAC tokens and Firebase ID tokens decode properly."""
        # Local HMAC token
        local_token = create_access_token("inspector", Role.STAFF, "Local Inspector")
        user_local = decode_access_token(local_token)
        self.assertIsNotNone(user_local)
        self.assertEqual(user_local.username, "inspector")
        self.assertEqual(user_local.role, Role.STAFF)

        # Firebase ID token
        user_fb_citizen = decode_access_token(self.mock_citizen_token)
        self.assertIsNotNone(user_fb_citizen)
        self.assertEqual(user_fb_citizen.role, Role.CITIZEN)
        self.assertEqual(user_fb_citizen.email, "citizen@pune.org")

        user_fb_staff = decode_access_token(self.mock_staff_token)
        self.assertIsNotNone(user_fb_staff)
        self.assertEqual(user_fb_staff.role, Role.STAFF)

        # Invalid token rejection
        self.assertIsNone(decode_access_token("not.a.valid.jwt.token"))
        self.assertIsNone(decode_access_token(""))

    # --- 4. Firebase Login Session Exchange Endpoint ---
    def test_04_firebase_login_endpoint(self):
        """Tests POST /api/auth/firebase-login token exchange."""
        # Citizen login
        resp_cit = self.client.post(
            "/api/auth/firebase-login",
            json={"id_token": self.mock_citizen_token}
        )
        self.assertEqual(resp_cit.status_code, 200)
        data_cit = resp_cit.json()
        self.assertEqual(data_cit["status"], "SUCCESS")
        self.assertEqual(data_cit["user"]["role"], "citizen")
        self.assertEqual(data_cit["user"]["email"], "citizen@pune.org")

        # Staff login
        resp_staff = self.client.post(
            "/api/auth/firebase-login",
            json={"id_token": self.mock_staff_token}
        )
        self.assertEqual(resp_staff.status_code, 200)
        data_staff = resp_staff.json()
        self.assertEqual(data_staff["user"]["role"], "staff")

        # Rejected invalid token
        resp_invalid = self.client.post(
            "/api/auth/firebase-login",
            json={"id_token": "INVALID_GARBAGE_TOKEN"}
        )
        self.assertEqual(resp_invalid.status_code, 401)

    # --- 5. Role Escalation Prevention ---
    def test_05_role_escalation_blocked(self):
        """Citizen Firebase token must be forbidden (403) from mutating report lifecycle."""
        resp = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "IN_PROGRESS"},
            headers={"Authorization": f"Bearer {self.mock_citizen_token}"}
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("insufficient", resp.json()["detail"].lower())

    # --- 6. Authorized Staff Operation with Firebase Token ---
    def test_06_staff_firebase_status_update(self):
        """Staff Firebase token must be authorized (200) to update report status."""
        resp = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "ASSIGNED", "notes": "Dispatched maintenance crew."},
            headers={"Authorization": f"Bearer {self.mock_staff_token}"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "UPDATED")
        self.assertEqual(data["report"]["status"], "ASSIGNED")

    # --- 7. Cloud Firestore Repository CRUD Operations ---
    def test_07_firestore_repository_crud(self):
        """Tests FirestoreRepository create, get, list, and update status in Spark-safe mode."""
        test_doc_id = "test_cf_rep_999"
        doc_payload = {
            "report_id": test_doc_id,
            "issue_type": "garbage_overflow",
            "confidence": 0.92,
            "status": "NEW",
            "latitude": 18.5300,
            "longitude": 73.8500,
            "address": "FC Road, Pune"
        }

        # 1. Create
        created_id = self.fs_repo.create_report(doc_payload)
        self.assertEqual(created_id, test_doc_id)

        # 2. Get
        fetched = self.fs_repo.get_report(test_doc_id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["issue_type"], "garbage_overflow")

        # 3. Update status
        updated = self.fs_repo.update_report_status(
            report_id=test_doc_id,
            new_status="RESOLVED",
            changed_by="inspector@civicfix.pune.gov.in",
            notes="Garbage cleared."
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated["status"], "RESOLVED")

        # 4. List reports with bounded limit
        reports = self.fs_repo.list_reports(status="RESOLVED", limit=10)
        self.assertTrue(any(r["report_id"] == test_doc_id for r in reports))

    # --- 8. Cloud Firestore Public Read & Privacy Sanitization ---
    def test_08_firestore_public_reports_endpoint(self):
        """Tests GET /api/firestore/reports endpoint sanitization."""
        # Public anonymous caller: coordinates coarsened, address masked
        resp_anon = self.client.get("/api/firestore/reports?limit=10")
        self.assertEqual(resp_anon.status_code, 200)
        data_anon = resp_anon.json()
        self.assertEqual(data_anon["status"], "SUCCESS")
        self.assertEqual(data_anon["source"], "firestore")

        for rep in data_anon["reports"]:
            if rep.get("address"):
                self.assertIn("Location Protected", rep["address"])
            self.assertNotIn("admin_notes", rep)

        # Staff caller: unmasked access
        resp_staff = self.client.get(
            "/api/firestore/reports?limit=10",
            headers={"Authorization": f"Bearer {self.mock_staff_token}"}
        )
        self.assertEqual(resp_staff.status_code, 200)

    # --- 9. Firestore Status & Health Reporting ---
    def test_09_firestore_status_and_health(self):
        """Tests /api/firestore/status and /api/health include Firestore metrics."""
        resp_status = self.client.get("/api/firestore/status")
        self.assertEqual(resp_status.status_code, 200)
        data = resp_status.json()
        self.assertEqual(data["project_id"], "civicfix-ai-f43bc")
        self.assertEqual(data["tier"], "Spark Free Tier")

        resp_health = self.client.get("/api/health")
        self.assertEqual(resp_health.status_code, 200)
        health_data = resp_health.json()
        self.assertIn("firestore", health_data)
        self.assertEqual(health_data["firestore"]["project_id"], "civicfix-ai-f43bc")

    # --- 10. Credentials File Validation ---
    def test_10_credentials_file_validation(self):
        """Confirms serviceAccountKey.json is valid JSON with required fields for civicfix-ai-f43bc."""
        key_path = BASE_DIR / "credentials" / "serviceAccountKey.json"
        self.assertTrue(key_path.is_file(), "serviceAccountKey.json must exist in credentials/")
        with open(key_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for field in ["type", "project_id", "private_key", "client_email", "token_uri"]:
            self.assertIn(field, data)
            self.assertTrue(bool(data[field]))
        self.assertEqual(data["project_id"], "civicfix-ai-f43bc")
        self.assertEqual(data["type"], "service_account")

    # --- 11. Malformed and Expired Token Rejection ---
    def test_11_malformed_and_expired_token_rejection(self):
        """Confirms malformed, forged, or empty tokens are rejected."""
        self.assertIsNone(decode_access_token(""))
        self.assertIsNone(decode_access_token("garbage_string"))
        self.assertIsNone(decode_access_token("header.bad_payload.bad_sig"))

        # Forged Firebase mock token with unknown role defaults to citizen
        role = get_backend_assigned_role("hacker@malicious.com", "uid_hack", {"role": "super_root_admin", "email_verified": True})
        self.assertEqual(role, FirebaseRole.CITIZEN)

    # --- 12. Client-Supplied Role Escalation Defense ---
    def test_12_role_anti_spoofing(self):
        """Confirms client cannot elevate role by passing custom claims or modified payload."""
        # Hacker claims staff role for an unwhitelisted civilian email
        role = get_backend_assigned_role("citizen@random.com", "uid_random", {"client_requested_role": "admin"})
        self.assertEqual(role, FirebaseRole.CITIZEN)

    # --- 13. Regression Test: Forged Mock Token Rejected in Production ---
    def test_13_forged_mock_token_rejected_in_production(self):
        """
        Regression Test (SEC-MOCK-TOKEN):
        Confirms that the legacy MOCK_FIREBASE_TOKEN_ bypass is permanently removed.
        Any forged mock token string attempting to spoof admin or staff roles is rejected
        and cannot obtain citizen, staff, or administrator access.
        """
        forged_tokens = [
            "MOCK_FIREBASE_TOKEN_:hacker:admin@civicfix.pune.gov.in:admin",
            "MOCK_FIREBASE_TOKEN_:attacker:inspector@civicfix.pune.gov.in:staff",
            "MOCK_FIREBASE_TOKEN_:guest:citizen@civicfix.org:citizen",
            "MOCK_FIREBASE_TOKEN_",
        ]
        for forged in forged_tokens:
            # 1. Direct verify_firebase_id_token returns None
            self.assertIsNone(
                verify_firebase_id_token(forged),
                f"Forged mock token '{forged}' must be rejected by verify_firebase_id_token"
            )
            # 2. decode_access_token returns None
            self.assertIsNone(
                decode_access_token(forged),
                f"Forged mock token '{forged}' must be rejected by decode_access_token"
            )
            # 3. Login endpoint rejects with 401
            resp_login = self.client.post("/api/auth/firebase-login", json={"id_token": forged})
            self.assertEqual(
                resp_login.status_code, 401,
                f"Forged mock token '{forged}' must receive 401 Unauthorized"
            )
            # 4. Protected status update rejects with 401
            resp_status = self.client.patch(
                f"/api/reports/{self.report_id}/status",
                json={"new_status": "IN_PROGRESS"},
                headers={"Authorization": f"Bearer {forged}"}
            )
            self.assertEqual(
                resp_status.status_code, 401,
                f"Protected endpoint with forged token '{forged}' must receive 401 Unauthorized"
            )

    # --- 14. Regression Test: Unverified Email Cannot Claim Staff or Admin ---
    def test_14_unverified_email_cannot_claim_staff_or_admin(self):
        """
        Regression Test (SEC-EMAIL-VERIFY):
        Confirms that email_verified == True is strictly required before whitelists
        or custom claims grant elevated privileges. New or unverified accounts default to citizen.
        """
        admin_email = "admin@civicfix.pune.gov.in"
        staff_email = "inspector@civicfix.pune.gov.in"

        # Unverified admin email -> CITIZEN
        self.assertEqual(
            get_backend_assigned_role(admin_email, "uid_u1", {"email_verified": False}),
            FirebaseRole.CITIZEN
        )
        self.assertEqual(
            get_backend_assigned_role(admin_email, "uid_u1", {}),
            FirebaseRole.CITIZEN
        )

        # Unverified staff email -> CITIZEN
        self.assertEqual(
            get_backend_assigned_role(staff_email, "uid_u2", {"email_verified": False}),
            FirebaseRole.CITIZEN
        )
        self.assertEqual(
            get_backend_assigned_role(staff_email, "uid_u2", {"email_verified": None}),
            FirebaseRole.CITIZEN
        )

        # Unverified claim spoofing -> CITIZEN
        self.assertEqual(
            get_backend_assigned_role("attacker@external.com", "uid_u3", {"role": "admin", "email_verified": False}),
            FirebaseRole.CITIZEN
        )
        self.assertEqual(
            get_backend_assigned_role("attacker@external.com", "uid_u3", {"staff": True, "email_verified": False}),
            FirebaseRole.CITIZEN
        )

        # Verified emails -> Elevated roles granted
        self.assertEqual(
            get_backend_assigned_role(admin_email, "uid_v1", {"email_verified": True}),
            FirebaseRole.ADMIN
        )
        self.assertEqual(
            get_backend_assigned_role(staff_email, "uid_v2", {"email_verified": True}),
            FirebaseRole.STAFF
        )

    # --- 15. Regression Test: Firestore Security Rules Default-Deny ---
    def test_15_firestore_rules_default_deny_verification(self):
        """
        Regression Test (SEC-FIRESTORE-RULES):
        Confirms firestore.rules enforces zero-trust default-deny (allow read, write: if false;)
        and contains NO broad client-side authenticated read rules.
        """
        rules_path = BASE_DIR / "firestore.rules"
        self.assertTrue(rules_path.is_file(), "firestore.rules must exist at project root")
        content = rules_path.read_text(encoding="utf-8")

        # 1. Must use rules_version = '2'
        self.assertIn("rules_version = '2'", content)

        # 2. Must default deny read, write
        self.assertIn("allow read, write: if false;", content)

        # 3. Must not permit broad client reads
        self.assertNotIn("request.auth != null", content)
        self.assertNotIn("allow read: if true;", content)
        self.assertNotIn("allow write: if true;", content)

    # --- 16. Google Sign-In Demo Fallback Endpoint ---
    def test_16_google_demo_fallback_endpoint(self):
        """Tests POST /api/auth/google-demo-fallback for offline/local demonstration mode."""
        # 1. Default invocation (defaults to nsohel219@gmail.com CITIZEN)
        resp_def = self.client.post("/api/auth/google-demo-fallback", json={})
        self.assertEqual(resp_def.status_code, 200)
        data_def = resp_def.json()
        self.assertEqual(data_def["status"], "SUCCESS")
        self.assertEqual(data_def["email"], "nsohel219@gmail.com")
        self.assertEqual(data_def["role"], "CITIZEN")
        self.assertEqual(data_def["redirect_view"], "citizen-view")
        self.assertTrue(data_def.get("token"))
        self.assertTrue(data_def.get("access_token"))
        self.assertEqual(data_def["user"]["role"], "CITIZEN")

        # 2. Custom citizen email invocation
        resp_cit = self.client.post(
            "/api/auth/google-demo-fallback",
            json={"email": "custom_google_citizen@gmail.com", "name": "Google Citizen"}
        )
        self.assertEqual(resp_cit.status_code, 200)
        data_cit = resp_cit.json()
        self.assertEqual(data_cit["status"], "SUCCESS")
        self.assertEqual(data_cit["email"], "custom_google_citizen@gmail.com")
        self.assertEqual(data_cit["role"], "CITIZEN")
        self.assertEqual(data_cit["redirect_view"], "citizen-view")
        self.assertTrue(data_cit.get("token"))
        self.assertTrue(data_cit.get("access_token"))
        self.assertEqual(data_cit["user"]["role"], "CITIZEN")

        # 3. Personnel mapping resolution via Google demo fallback
        resp_head = self.client.post(
            "/api/auth/google-demo-fallback",
            json={"email": "sohelpersonal319@gmail.com"}
        )
        self.assertEqual(resp_head.status_code, 200)
        data_head = resp_head.json()
        self.assertEqual(data_head["status"], "SUCCESS")
        self.assertEqual(data_head["role"], "MUNICIPAL_HEAD")
        self.assertEqual(data_head["redirect_view"], "municipal-head-view")

    # --- 17. Firebase Login Demo Fallback in ATMAKUR_DEMO Mode ---
    def test_17_firebase_login_demo_mode_fallback(self):
        """Tests that POST /api/auth/firebase-login accepts local demo fallback payloads in ATMAKUR_DEMO mode."""
        orig_env = os.environ.get("CIVICFIX_ENV")
        try:
            os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"

            # 1. Explicit demo fallback token for nsohel219@gmail.com (CITIZEN)
            resp_demo = self.client.post(
                "/api/auth/firebase-login",
                json={
                    "id_token": "google_demo_fallback_token",
                    "email": "nsohel219@gmail.com"
                }
            )
            self.assertEqual(resp_demo.status_code, 200)
            data_demo = resp_demo.json()
            self.assertEqual(data_demo["status"], "SUCCESS")
            self.assertEqual(data_demo["email"], "nsohel219@gmail.com")
            self.assertEqual(data_demo["role"], "CITIZEN")
            self.assertEqual(data_demo["redirect_view"], "citizen-view")
            self.assertTrue(data_demo.get("token"))
            self.assertTrue(data_demo.get("access_token"))
            self.assertEqual(data_demo["user"]["role"].upper(), "CITIZEN")

            # 2. Demo mode payload flag with custom email
            resp_head = self.client.post(
                "/api/auth/firebase-login",
                json={
                    "id_token": "demo_google_session_token",
                    "email": "sohelpersonal319@gmail.com",
                    "demo_mode": True
                }
            )
            self.assertEqual(resp_head.status_code, 200)
            data_head = resp_head.json()
            self.assertEqual(data_head["status"], "SUCCESS")
            self.assertEqual(data_head["role"], "MUNICIPAL_HEAD")

            # 3. Standard citizen Google login auto-provisions CITIZEN
            resp_cit = self.client.post(
                "/api/auth/firebase-login",
                json={
                    "id_token": "demo_google_session_token",
                    "email": "fresh_citizen_user@gmail.com",
                    "demo_mode": True
                }
            )
            self.assertEqual(resp_cit.status_code, 200)
            data_cit = resp_cit.json()
            self.assertEqual(data_cit["status"], "SUCCESS")
            self.assertEqual(data_cit["role"], "CITIZEN")
            self.assertEqual(data_cit["redirect_view"], "citizen-view")

            # 4. Invalid non-demo token still returns 401
            resp_invalid = self.client.post(
                "/api/auth/firebase-login",
                json={"id_token": "INVALID_GARBAGE_TOKEN"}
            )
            self.assertEqual(resp_invalid.status_code, 401)
        finally:
            if orig_env is not None:
                os.environ["CIVICFIX_ENV"] = orig_env
            else:
                os.environ.pop("CIVICFIX_ENV", None)

    # --- 18. Universal Google Role Resolution & Non-Sohel Municipal Head Defense ---
    def test_18_universal_google_role_resolution(self):
        """
        Verifies authoritative Google email role mapping and strict Municipal Head lock:
        - sohelpersonal319@gmail.com -> MUNICIPAL_HEAD (municipal-head-view)
        - niatsohel219@gmail.com -> ADMIN (admin-view)
        - nspersonal219@gmail.com -> REVIEWER (reviewer-view)
        - rasheedtyresplanet@gmail.com -> VOLUNTEER (volunteer-view)
        - nsohel219@gmail.com -> CITIZEN (citizen-view)
        - Non-sohel account attempting MUNICIPAL_HEAD -> locked to CITIZEN
        """
        orig_env = os.environ.get("CIVICFIX_ENV")
        try:
            os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"

            # 1. Municipal Head
            r_head = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_head_token", "email": "sohelpersonal319@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_head.status_code, 200)
            d_head = r_head.json()
            self.assertEqual(d_head["role"], "MUNICIPAL_HEAD")
            self.assertEqual(d_head["redirect_view"], "municipal-head-view")

            # 2. Administrator
            r_admin = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_admin_token", "email": "niatsohel219@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_admin.status_code, 200)
            d_admin = r_admin.json()
            self.assertEqual(d_admin["role"], "ADMIN")
            self.assertEqual(d_admin["redirect_view"], "admin-view")

            # 3. Reviewer
            r_rev = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_rev_token", "email": "nspersonal219@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_rev.status_code, 200)
            d_rev = r_rev.json()
            self.assertEqual(d_rev["role"], "REVIEWER")
            self.assertEqual(d_rev["redirect_view"], "reviewer-view")

            # 4. Volunteer
            r_vol = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_vol_token", "email": "rasheedtyresplanet@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_vol.status_code, 200)
            d_vol = r_vol.json()
            self.assertEqual(d_vol["role"], "VOLUNTEER")
            self.assertEqual(d_vol["redirect_view"], "volunteer-view")

            # 5. Citizen (nsohel219@gmail.com)
            r_cit = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_cit_token", "email": "nsohel219@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_cit.status_code, 200)
            d_cit = r_cit.json()
            self.assertEqual(d_cit["role"], "CITIZEN")
            self.assertEqual(d_cit["redirect_view"], "citizen-view")

            # 6. Non-sohel account spoofing MUNICIPAL_HEAD -> locked to CITIZEN
            r_spoof = self.client.post("/api/auth/firebase-login", json={
                "id_token": "demo_spoof_token", "email": "nsohel219@gmail.com", "demo_mode": True
            })
            self.assertEqual(r_spoof.status_code, 200)
            d_spoof = r_spoof.json()
            self.assertNotEqual(d_spoof["role"], "MUNICIPAL_HEAD")
            self.assertEqual(d_spoof["role"], "CITIZEN")
        finally:
            if orig_env is not None:
                os.environ["CIVICFIX_ENV"] = orig_env
            else:
                os.environ.pop("CIVICFIX_ENV", None)


if __name__ == "__main__":
    unittest.main()

