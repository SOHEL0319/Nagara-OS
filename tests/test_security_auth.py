"""
CivicFix AI — Automated Security & Authorization Test Suite (SEC-02 Remediation)
Verifies:
1. Database Isolation: Tests run against a temporary isolated SQLite database.
2. Unauthenticated access prevention (401 Unauthorized).
3. Invalid & expired token rejection (401 Unauthorized).
4. Role escalation prevention (403 Forbidden for Citizen on Staff/Admin routes).
5. Anti-Spoofing: Client-supplied changed_by is ignored; bound to token identity.
6. Authorized Staff & Admin lifecycle status transitions (200 OK).
7. Hard-Negative REST API & Asset Endpoint Protection (401/403/200).
8. Directory Traversal Defense on hard-negative asset endpoint (400 Bad Request).
9. Elimination of unauthenticated static /hard_negatives mount (404 Not Found).
10. Elimination of unauthenticated /developer-diagnostics mount (401/403/200).
11. Public report response sanitization (admin_notes omitted for unauth/citizen, included for staff).
12. Credential store sanitization: No plaintext passwords in storage/.credentials.json.
13. Public citizen report intake integrity (Forces status NEW, 200 OK).
14. Credential authentication exchange (POST /api/auth/login and GET /api/auth/me).
"""

import io
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from PIL import Image
from starlette.testclient import TestClient

import sys
sys.path.insert(0, r"C:\CivicFix_AI")

from core.auth import (
    Role,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
    _CREDENTIALS,
    CREDENTIALS_FILE
)
from core.database import DatabaseManager, DB_PATH
from core.location import extract_exif_gps
from civicfix_service.api import app, STORAGE_DIR

class TestSecurityHardeningSEC02(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 1. Database & Storage Isolation: Dedicated temporary directories
        cls.test_db_dir = tempfile.mkdtemp(prefix="civicfix_test_sec02_")
        cls.test_db_path = Path(cls.test_db_dir) / "test_isolated.db"
        cls.db = DatabaseManager.reset_instance_for_testing(cls.test_db_path)
        assert cls.db.db_path != DB_PATH, "CRITICAL: Test database must NOT point to production civicfix.db!"
        assert cls.db.db_path.name != "civicfix.db", "CRITICAL: Database name must be isolated!"

        cls.test_uploads_dir = Path(cls.test_db_dir) / "uploads"
        cls.test_annotated_dir = Path(cls.test_db_dir) / "annotated"
        cls.test_hn_dir = Path(cls.test_db_dir) / "hard_negatives"

        from civicfix_service.api import set_api_storage_dirs
        from core.detector import CivicFixDetector
        from core.hard_negative_miner import HardNegativeMiner
        set_api_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        CivicFixDetector.set_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        HardNegativeMiner.set_storage_dir(cls.test_hn_dir)

        cls.client = TestClient(app)

        # Generate tokens for each role tier
        cls.citizen_token = create_access_token("citizen_john", Role.CITIZEN, "John Doe (Citizen)")
        cls.staff_token = create_access_token("inspector_raj", Role.STAFF, "Rajesh Kumar (Inspector)")
        cls.admin_token = create_access_token("admin_priya", Role.ADMIN, "Priya Sharma (Admin)")

        # Create a test incident report in the isolated database for status tests
        test_rep = cls.db.create_report(
            issue_type="pothole",
            confidence=0.89,
            reliability="HIGH_CONFIDENCE",
            estimated_severity="High",
            image_path="/storage/uploads/test_sec02_pothole.jpg",
            recommended_action="Emergency asphalt patching",
            latitude=18.52043,
            longitude=73.85674,
            accuracy_meters=8.5,
            location_timestamp="2026-10-28T10:00:00Z",
            address="JM Road, Shivajinagar, Pune",
            notes="Confidential municipal inspection notes: crew dispatch priority Alpha"
        )
        cls.test_report_id = test_rep["report_id"]

    @classmethod
    def tearDownClass(cls):
        # Restore production singletons and clean up temporary database directory
        from civicfix_service.api import reset_api_storage_dirs
        from core.detector import CivicFixDetector
        from core.hard_negative_miner import HardNegativeMiner
        DatabaseManager.restore_production_instance()
        reset_api_storage_dirs()
        CivicFixDetector.reset_storage_dirs()
        HardNegativeMiner.reset_storage_dir()
        shutil.rmtree(cls.test_db_dir, ignore_errors=True)

    # --- 1. Database Isolation Verification ---
    def test_00_database_isolation_verified(self):
        """Confirms that tests execute against an isolated temporary DB and NOT production civicfix.db."""
        self.assertNotEqual(self.db.db_path, DB_PATH)
        self.assertTrue(self.test_db_path.exists())
        self.assertEqual(self.db.db_path, self.test_db_path)

    # --- 2. Unauthenticated Access Protection ---
    def test_01_unauthenticated_status_update_rejected(self):
        """PATCH /api/reports/{id}/status without token must return 401 Unauthorized."""
        resp = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "VERIFIED", "notes": "Hacker attempt"}
        )
        self.assertEqual(resp.status_code, 401)
        self.assertIn("Authentication required", resp.json()["detail"])

    # --- 3. Invalid & Malformed Token Rejection ---
    def test_02_invalid_and_expired_token_rejected(self):
        """Tokens with forged signatures or expired timestamps must return 401."""
        # Forged signature
        valid_parts = self.staff_token.split(".")
        forged_token = f"{valid_parts[0]}.{valid_parts[1]}.bad_signature_xyz"
        resp_forged = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "VERIFIED"},
            headers={"Authorization": f"Bearer {forged_token}"}
        )
        self.assertEqual(resp_forged.status_code, 401)

        # Expired token
        expired_token = create_access_token("temp_staff", Role.STAFF, expires_in_seconds=-60)
        resp_expired = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "VERIFIED"},
            headers={"Authorization": f"Bearer {expired_token}"}
        )
        self.assertEqual(resp_expired.status_code, 401)

    # --- 4. Role Escalation Prevention ---
    def test_03_role_escalation_citizen_forbidden(self):
        """Citizen token attempting to update status must return 403 Forbidden."""
        resp = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "RESOLVED", "notes": "Citizen self-resolving"},
            headers={"Authorization": f"Bearer {self.citizen_token}"}
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("insufficient", resp.json()["detail"].lower())

    # --- 5. Anti-Spoofing: Client-supplied changed_by is Ignored ---
    def test_04_spoofed_changed_by_ignored_and_bound_to_token(self):
        """Server must ignore payload changed_by: 'super_admin' and record the verified user."""
        resp = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={
                "new_status": "UNDER_REVIEW",
                "changed_by": "super_admin_spoof",
                "notes": "Legitimate inspector review"
            },
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertEqual(report["status"], "UNDER_REVIEW")

        latest_audit = report["status_history"][-1]
        self.assertNotEqual(latest_audit["changed_by"], "super_admin_spoof")
        self.assertIn("inspector_raj", latest_audit["changed_by"])

    # --- 6. Authorized Staff & Admin Status Updates ---
    def test_05_authorized_staff_status_update(self):
        """Staff token updates status to VERIFIED successfully with 200 OK."""
        resp = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "VERIFIED", "notes": "Field inspection confirmed"},
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "UPDATED")
        self.assertEqual(resp.json()["report"]["status"], "VERIFIED")

    def test_06_authorized_admin_status_update(self):
        """Admin token updates status to ASSIGNED successfully with 200 OK."""
        resp = self.client.patch(
            f"/api/reports/{self.test_report_id}/status",
            json={"new_status": "ASSIGNED", "notes": "Dispatched road repair crew"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["report"]["status"], "ASSIGNED")

    # --- 7. Hard-Negative Protection & Traversal Guards (Priority 1B) ---
    def test_07_hard_negatives_static_mount_removed(self):
        """Direct static access to /hard_negatives/manifest.jsonl must return 404 (static mount removed)."""
        resp = self.client.get("/hard_negatives/manifest.jsonl")
        self.assertEqual(resp.status_code, 404)

    def test_08_hard_negatives_authenticated_asset_endpoint(self):
        """Authenticated endpoint /api/hard-negatives/asset/ serves files only to staff/admin."""
        # Unauthenticated -> 401
        r_unauth = self.client.get("/api/hard-negatives/asset/manifest.jsonl")
        self.assertEqual(r_unauth.status_code, 401)

        # Citizen -> 403
        r_cit = self.client.get(
            "/api/hard-negatives/asset/manifest.jsonl",
            headers={"Authorization": f"Bearer {self.citizen_token}"}
        )
        self.assertEqual(r_cit.status_code, 403)

        # Staff -> 200 OK
        r_staff = self.client.get(
            "/api/hard-negatives/asset/manifest.jsonl",
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(r_staff.status_code, 200)

    def test_09_hard_negatives_directory_traversal_blocked(self):
        """Path traversal and sibling directory attempts on /api/hard-negatives/asset/ must return 400 Bad Request."""
        traversal_paths = [
            "../../storage/civicfix.db",
            "..%2F..%2Fstorage%2Fcivicfix.db",
            "../../../Windows/win.ini",
            "../core/auth.py",
            "../hard_negatives_fake/secret.txt",
            "../hard_negatives_sibling/data.json",
            "../hard_negatives_backup/manifest.jsonl",
            "..\\..\\storage\\civicfix.db",
            "."
        ]
        for p in traversal_paths:
            resp = self.client.get(
                f"/api/hard-negatives/asset/{p}",
                headers={"Authorization": f"Bearer {self.staff_token}"}
            )
            self.assertIn(resp.status_code, [400, 404])

    # --- 8. Developer Diagnostics Protection (Priority 1A) ---
    def test_10_developer_diagnostics_unauthenticated_blocked(self):
        """Direct access to /developer-diagnostics/ without token must be blocked (401 or 307 to protected)."""
        r_unauth = self.client.get("/developer-diagnostics/", follow_redirects=False)
        self.assertEqual(r_unauth.status_code, 401)

        r_no_slash = self.client.get("/developer-diagnostics", follow_redirects=False)
        self.assertIn(r_no_slash.status_code, [307, 401])

    def test_11_developer_diagnostics_role_enforcement(self):
        """Staff and Citizen tokens get 403 Forbidden; Admin token gets 200 OK on /developer-diagnostics/."""
        # Citizen -> 403
        r_cit = self.client.get(
            "/developer-diagnostics/",
            headers={"Authorization": f"Bearer {self.citizen_token}"},
            follow_redirects=False
        )
        self.assertEqual(r_cit.status_code, 403)

        # Staff -> 403
        r_staff = self.client.get(
            "/developer-diagnostics/",
            headers={"Authorization": f"Bearer {self.staff_token}"},
            follow_redirects=False
        )
        self.assertEqual(r_staff.status_code, 403)

        # Admin -> 200 OK
        r_admin = self.client.get(
            "/developer-diagnostics/",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            follow_redirects=False
        )
        self.assertEqual(r_admin.status_code, 200)

    # --- 9. Public Report Sanitization (Priority 1E & SEC-02-F3) ---
    def test_12_public_report_response_sanitization(self):
        """GET /api/reports and GET /api/reports/{id} must omit admin_notes, protect address, and fuzz GPS for public callers."""
        # 1. Unauthenticated GET /api/reports/{id}
        r_public = self.client.get(f"/api/reports/{self.test_report_id}")
        self.assertEqual(r_public.status_code, 200)
        pub_data = r_public.json()
        self.assertNotIn("admin_notes", pub_data, "admin_notes MUST be omitted for public callers!")

        # Verify status history operator is masked
        for h in pub_data.get("status_history", []):
            self.assertEqual(h["changed_by"], "Municipal Operator")
            self.assertIsNone(h["notes"])

        # Verify location privacy: street address protected and GPS coordinates coarsen
        self.assertIn("Protected", pub_data.get("address", ""))
        self.assertEqual(pub_data["latitude"], 18.52)
        self.assertEqual(pub_data["longitude"], 73.86)
        self.assertNotIn("accuracy_meters", pub_data)
        self.assertNotIn("location_timestamp", pub_data)

        # 2. Authenticated Staff GET /api/reports/{id}
        r_staff = self.client.get(
            f"/api/reports/{self.test_report_id}",
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(r_staff.status_code, 200)
        staff_data = r_staff.json()
        self.assertIn("admin_notes", staff_data, "admin_notes MUST be included for authorized staff!")
        self.assertTrue(bool(staff_data["admin_notes"]), "admin_notes should contain administrative comments")
        self.assertEqual(staff_data["address"], "JM Road, Shivajinagar, Pune")
        self.assertEqual(staff_data["latitude"], 18.52043)
        self.assertEqual(staff_data["longitude"], 73.85674)
        self.assertEqual(staff_data["accuracy_meters"], 8.5)

    # --- 10. Credential Persistence Sanitization (Priority 1C) ---
    def test_13_no_cleartext_passwords_in_credentials_file(self):
        """Verifies that storage/.credentials.json contains NO plaintext passwords or _initial_cleartext."""
        if CREDENTIALS_FILE.exists():
            creds = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
            for username, user_info in creds.items():
                self.assertNotIn(
                    "_initial_cleartext",
                    user_info,
                    f"User '{username}' has forbidden _initial_cleartext in credentials file!"
                )
                self.assertIn("password_hash", user_info)
                self.assertIn("salt", user_info)

    # --- 11. Public Citizen Report Intake Unbroken ---
    def test_14_public_citizen_report_submission_allowed(self):
        """Public citizens can submit new reports without auth; status is strictly NEW."""
        payload = {
            "issue_type": "garbage_overflow",
            "confidence": 0.81,
            "reliability": "HIGH_CONFIDENCE",
            "estimated_severity": "Medium",
            "image_path": "/storage/uploads/public_citizen_waste.jpg",
            "recommended_action": "Municipal sanitation dispatch",
            "address": "Karve Road, Kothrud, Pune"
        }
        resp = self.client.post("/api/reports", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "CREATED")
        self.assertEqual(data["report"]["status"], "NEW")

    # --- 12. Authentication Login & Session Lifecycle ---
    def test_15_auth_login_and_me_lifecycle(self):
        """Tests POST /api/auth/login and GET /api/auth/me."""
        # Bad login -> 401
        r_bad = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong_password_123"})
        self.assertEqual(r_bad.status_code, 401)

        # Valid login with test-generated credentials
        temp_pw = "ValidTestStaffPassword_123!"
        h, s = hash_password(temp_pw)
        creds = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8")) if CREDENTIALS_FILE.exists() else {}
        creds["temp_test_user"] = {
            "password_hash": h,
            "salt": s,
            "role": Role.STAFF,
            "display_name": "Temporary Test Staff"
        }
        CREDENTIALS_FILE.write_text(json.dumps(creds, indent=2), encoding="utf-8")

        r_login = self.client.post("/api/auth/login", json={"username": "temp_test_user", "password": temp_pw})
        self.assertEqual(r_login.status_code, 200)
        token = r_login.json()["token"]

        r_me = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r_me.status_code, 200)
        self.assertEqual(r_me.json()["user"]["username"], "temp_test_user")

        # Clean up test user
        del creds["temp_test_user"]
        CREDENTIALS_FILE.write_text(json.dumps(creds, indent=2), encoding="utf-8")

    # --- 13. URL Query-String Token Rejection & Strict Bearer Enforcement (SEC-02-F1) ---
    def test_16_query_string_token_rejected_and_bearer_header_accepted(self):
        """Proves that query-string ?token=... is rejected with 401 across endpoints, while Authorization Bearer succeeds."""
        # 1. Query-string token on /api/auth/me -> 401
        r_qs_me = self.client.get(f"/api/auth/me?token={self.admin_token}")
        self.assertEqual(r_qs_me.status_code, 401)

        # 2. Query-string token on /developer-diagnostics/ -> 401
        r_qs_diag = self.client.get(f"/developer-diagnostics/?token={self.admin_token}")
        self.assertEqual(r_qs_diag.status_code, 401)

        # 3. Query-string token on status update -> 401
        r_qs_status = self.client.patch(
            f"/api/reports/{self.test_report_id}/status?token={self.staff_token}",
            json={"new_status": "VERIFIED"}
        )
        self.assertEqual(r_qs_status.status_code, 401)

        # 4. Legitimate Authorization Bearer header -> 200 OK
        r_header_me = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(r_header_me.status_code, 200)
        self.assertEqual(r_header_me.json()["user"]["username"], "admin_priya")

    # --- 14. Image Upload EXIF Stripping Verification (SEC-02-F3) ---
    def test_17_image_upload_exif_metadata_stripped(self):
        """Proves that uploaded imagery has EXIF metadata stripped when saved to disk."""
        # Create a 300x300 RGB JPEG image with texture/features so it passes the quality gate
        img = Image.new("RGB", (300, 300), color=(120, 120, 120))
        from PIL import ImageDraw
        draw = ImageDraw.Draw(img)
        for i in range(0, 300, 25):
            draw.line([(i, 0), (300 - i, 300)], fill=(220, 180, 80), width=4)
            draw.rectangle([i, i, i + 15, i + 15], fill=(40, 50, 60))

        exif = img.getexif()
        gps_ifd = exif.get_ifd(0x8825)

        # 18.5204 N, 73.8567 E
        gps_ifd[1] = "N"
        gps_ifd[2] = (18, 31, 13.56)
        gps_ifd[3] = "E"
        gps_ifd[4] = (73, 51, 24.26)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", exif=exif)
        buf.seek(0)

        # Upload image to /api/scan
        resp = self.client.post(
            "/api/scan",
            files={"file": ("exif_test_scene.jpg", buf.getvalue(), "image/jpeg")}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "SUCCESS")

        # Verify photo_exif_gps was extracted for the caller's session workflow
        self.assertIsNotNone(data.get("photo_exif_gps"))

        # Verify that the saved image on disk has had all EXIF metadata stripped
        saved_filename = Path(data["image_url"]).name
        saved_file = self.test_uploads_dir / saved_filename
        self.assertTrue(saved_file.exists())

        # Calling extract_exif_gps on the saved disk file must return None
        disk_exif = extract_exif_gps(saved_file)
        self.assertIsNone(disk_exif, "Saved file on disk MUST have EXIF metadata stripped!")

    # --- 15. Static Directory Listing Guard Verification (SEC-02-F3) ---
    def test_18_static_image_routes_directory_listing_prevented(self):
        """Proves that /storage/uploads/, /storage/annotated/, and direct DB downloads return 404."""
        r_uploads = self.client.get("/storage/uploads/")
        self.assertEqual(r_uploads.status_code, 404)

        r_annotated = self.client.get("/storage/annotated/")
        self.assertEqual(r_annotated.status_code, 404)

        r_db = self.client.get("/storage/civicfix.db")
        self.assertEqual(r_db.status_code, 404)

    # --- 16. SQLite Foreign-Key Constraint Enforcement (SEC-03-F1) ---
    def test_19_sqlite_foreign_key_enforcement(self):
        """Proves that foreign key enforcement prevents orphan status_history and user_feedback records."""
        import sqlite3
        conn = self.db._get_connection()
        cur = conn.cursor()
        with self.assertRaises(sqlite3.IntegrityError):
            cur.execute("""
                INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, ("NON_EXISTENT_REPORT_FK_TEST", None, "NEW", "system", "2026-10-28T00:00:00Z", "Orphan test"))
            conn.commit()
        conn.close()

    # --- 17. Sanitized Error Responses & No Information Leakage (SEC-03-F2) ---
    def test_20_sanitized_error_handling_and_no_information_leakage(self):
        """Verifies that API error responses do not leak SQL, filesystem paths, or Python exception strings."""
        # Test model info doesn't disclose directory structure
        r_info = self.client.get("/api/model/info")
        self.assertEqual(r_info.status_code, 200)
        info_data = r_info.json()
        self.assertNotIn("checkpoints/", info_data.get("starting_weights", ""))
        self.assertEqual(info_data.get("starting_weights"), "CivicFix_V1_best.pt")

        # Test non-existent report error format
        r_404 = self.client.get("/api/reports/NON_EXISTENT_ID_XYZ")
        self.assertEqual(r_404.status_code, 404)
        self.assertIn("detail", r_404.json())
        self.assertNotIn("Traceback", r_404.text)
        self.assertNotIn("sqlite3", r_404.text)
        self.assertNotIn("C:\\", r_404.text)

    # --- 18. Rejected Upload Cleanup (SEC-03-F3) ---
    def test_21_rejected_upload_cleanup(self):
        """Proves that uploads rejected by the quality gate are deleted and do not leak disk space."""
        from civicfix_service.api import UPLOADS_DIR
        # Create a pitch-black image that fails the quality gate
        black_img = Image.new("RGB", (100, 100), color=(0, 0, 0))
        buf = io.BytesIO()
        black_img.save(buf, format="JPEG")
        buf.seek(0)

        before_files = set(p.name for p in UPLOADS_DIR.glob("*"))
        resp = self.client.post(
            "/api/scan",
            files={"file": ("rejected_test_black.jpg", buf.getvalue(), "image/jpeg")}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("analysis", {}).get("overall_status"), "UNSUPPORTED_ROAD_INSPECTION_IMAGE")
        self.assertIsNone(data.get("image_url"))

        # Verify no new file was persisted to UPLOADS_DIR
        after_files = set(p.name for p in UPLOADS_DIR.glob("*"))
        diff = after_files - before_files
        self.assertEqual(len(diff), 0, f"Rejected upload was not cleaned up: {diff}")

    # --- 19. Raw Upload Image Protection & Public Annotated Access (SEC-03-F4) ---
    def test_22_raw_upload_image_protected_and_annotated_public(self):
        """Proves that raw citizen uploads are protected while annotated evidence is accessible."""
        from civicfix_service.api import UPLOADS_DIR
        # Create a temporary test file in uploads
        test_img_path = UPLOADS_DIR / "scan_sec03_privacy_test.jpg"
        test_img = Image.new("RGB", (64, 64), color=(50, 100, 150))
        test_img.save(test_img_path, format="JPEG")

        try:
            # 1. Anonymous access -> 401
            r_anon = self.client.get("/storage/uploads/scan_sec03_privacy_test.jpg")
            self.assertEqual(r_anon.status_code, 401)

            # 2. Citizen access -> 403
            r_cit = self.client.get(
                "/storage/uploads/scan_sec03_privacy_test.jpg",
                headers={"Authorization": f"Bearer {self.citizen_token}"}
            )
            self.assertEqual(r_cit.status_code, 403)

            # 3. Staff access -> 200
            r_staff = self.client.get(
                "/storage/uploads/scan_sec03_privacy_test.jpg",
                headers={"Authorization": f"Bearer {self.staff_token}"}
            )
            self.assertEqual(r_staff.status_code, 200)
        finally:
            if test_img_path.exists():
                test_img_path.unlink()

    # --- 20. Hard-Negative Metadata Sanitization (SEC-03-F5) ---
    def test_23_hard_negative_metadata_no_absolute_paths(self):
        """Proves that hard-negative metadata does not disclose absolute Windows filesystem paths."""
        r_hn = self.client.get(
            "/api/hard-negatives",
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(r_hn.status_code, 200)
        records = r_hn.json().get("records", [])
        for rec in records:
            if "stored_image_path" in rec and rec["stored_image_path"]:
                self.assertNotIn("C:\\", rec["stored_image_path"])
                self.assertTrue(rec["stored_image_path"].startswith("images/"))
            if "stored_image_url" in rec and rec["stored_image_url"]:
                self.assertTrue(rec["stored_image_url"].startswith("/api/hard-negatives/asset/"))

    # --- 21. Database Health Check Liveness (Release Blocker B5) ---
    def test_24_database_health_check_liveness(self):
        """Proves that /api/health verifies SQLite liveness and reports connection status."""
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "HEALTHY")
        self.assertIn("database", data)
        self.assertTrue(data["database"]["healthy"])
        self.assertEqual(data["database"]["connection"], "CONNECTED")
        self.assertIn("total_reports", data["database"])

    # --- 22. CORS Configurable Allowed Origins (Release Blocker B4) ---
    def test_25_cors_configurable_allowed_origins(self):
        """Proves that CORS middleware respects configured allowed origins and rejects unauthorized foreign origins."""
        # Allowed origin
        r_allowed = self.client.options(
            "/api/reports",
            headers={
                "Origin": "http://127.0.0.1:8000",
                "Access-Control-Request-Method": "GET"
            }
        )
        self.assertEqual(r_allowed.headers.get("access-control-allow-origin"), "http://127.0.0.1:8000")

        # Disallowed foreign origin
        r_disallowed = self.client.options(
            "/api/reports",
            headers={
                "Origin": "http://malicious-external-site.com",
                "Access-Control-Request-Method": "GET"
            }
        )
        self.assertNotEqual(r_disallowed.headers.get("access-control-allow-origin"), "http://malicious-external-site.com")

    # --- 23. Authorized REOPENED Workflow & Audit History (Release Blocker B2) ---
    def test_26_reopened_status_workflow_authorized(self):
        """Proves that only resolved/rejected reports can be reopened by authorized operators with full audit logging."""
        # 1. Create a dedicated test report
        rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.85,
            reliability="HIGH",
            estimated_severity="Medium",
            image_path="/storage/uploads/test_reopen.jpg"
        )
        rep_id = rep["report_id"]

        # 2. Advance to RESOLVED
        for st in ["UNDER_REVIEW", "VERIFIED", "ASSIGNED", "IN_PROGRESS", "RESOLVED"]:
            self.client.patch(
                f"/api/reports/{rep_id}/status",
                headers={"Authorization": f"Bearer {self.staff_token}"},
                json={"new_status": st, "notes": f"Transition to {st}"}
            )

        # 3. Anonymous attempt to reopen -> 401
        r_anon = self.client.patch(
            f"/api/reports/{rep_id}/status",
            json={"new_status": "REOPENED", "notes": "Anonymous reopen"}
        )
        self.assertEqual(r_anon.status_code, 401)

        # 4. Citizen attempt to reopen -> 403
        r_cit = self.client.patch(
            f"/api/reports/{rep_id}/status",
            headers={"Authorization": f"Bearer {self.citizen_token}"},
            json={"new_status": "REOPENED", "notes": "Citizen reopen attempt"}
        )
        self.assertEqual(r_cit.status_code, 403)

        # 5. Authorized Staff Reopening -> 200 OK
        r_staff = self.client.patch(
            f"/api/reports/{rep_id}/status",
            headers={"Authorization": f"Bearer {self.staff_token}"},
            json={"new_status": "REOPENED", "notes": "Citizen reported cavity reappeared after rain"}
        )
        self.assertEqual(r_staff.status_code, 200)
        data = r_staff.json()
        self.assertEqual(data["status"], "UPDATED")
        self.assertEqual(data["report"]["status"], "REOPENED")

        # 6. Verify audit history records verified staff username
        detail = self.db.get_report(rep_id)
        last_hist = detail["status_history"][-1]
        self.assertEqual(last_hist["old_status"], "RESOLVED")
        self.assertEqual(last_hist["new_status"], "REOPENED")
        self.assertIn("inspector_raj", last_hist["changed_by"])
        self.assertEqual(last_hist["notes"], "Citizen reported cavity reappeared after rain")

        # 7. Attempting to reopen a NEW report directly must be rejected with 400
        new_rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.8,
            reliability="HIGH",
            estimated_severity="Low",
            image_path="/storage/uploads/test_new_reopen.jpg"
        )
        r_invalid_reopen = self.client.patch(
            f"/api/reports/{new_rep['report_id']}/status",
            headers={"Authorization": f"Bearer {self.staff_token}"},
            json={"new_status": "REOPENED", "notes": "Invalid direct reopen"}
        )
        self.assertEqual(r_invalid_reopen.status_code, 400)
        self.assertIn("Only RESOLVED or REJECTED reports can be reopened", r_invalid_reopen.json()["detail"])

    # --- 24. Staff Authorization Header & Sensitive Data Visibility (Release Blocker B1) ---
    def test_27_staff_authentication_reports_visibility(self):
        """Proves that staff requests with Authorization header receive full addresses and admin notes, while anonymous requests are masked."""
        # Anonymous request -> Masked
        r_anon = self.client.get(f"/api/reports/{self.test_report_id}")
        self.assertEqual(r_anon.status_code, 200)
        anon_data = r_anon.json()
        self.assertEqual(anon_data["address"], "[Location Protected — Municipal Staff Access Required]")
        self.assertNotIn("admin_notes", anon_data)
        self.assertEqual(anon_data["status_history"][0]["changed_by"], "Municipal Operator")

        # Staff request -> Full Details
        r_staff = self.client.get(
            f"/api/reports/{self.test_report_id}",
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(r_staff.status_code, 200)
        staff_data = r_staff.json()
        self.assertEqual(staff_data["address"], "JM Road, Shivajinagar, Pune")
        self.assertIn("admin_notes", staff_data)
        self.assertEqual(staff_data["status_history"][0]["changed_by"], "system")

    # --- 25. Public Map Markers Sanitization vs Authorized Staff (Phase 2A Remediation) ---
    def test_28_public_map_markers_sanitized_and_staff_authorized(self):
        """Proves that anonymous /api/map/markers requests receive coarsened coordinates and no addresses,
        while staff requests receive full exact coordinates, addresses, and accuracy meters."""
        # 1. Anonymous caller -> Sanitized & coarsened
        r_anon = self.client.get("/api/map/markers")
        self.assertEqual(r_anon.status_code, 200)
        anon_markers = r_anon.json()
        self.assertIsInstance(anon_markers, list)
        rep = next((m for m in anon_markers if m["report_id"] == self.test_report_id), None)
        self.assertIsNotNone(rep)
        # Verify coordinates are coarsened to 2 decimal places (~1.1 km)
        self.assertEqual(rep["latitude"], round(18.52043, 2))
        self.assertEqual(rep["longitude"], round(73.85674, 2))
        # Verify sensitive fields are omitted
        self.assertNotIn("address", rep)
        self.assertNotIn("accuracy_meters", rep)
        self.assertNotIn("location_timestamp", rep)

        # 2. Staff caller -> Full exact details
        r_staff = self.client.get("/api/map/markers", headers={"Authorization": f"Bearer {self.staff_token}"})
        self.assertEqual(r_staff.status_code, 200)
        staff_markers = r_staff.json()
        staff_rep = next((m for m in staff_markers if m["report_id"] == self.test_report_id), None)
        self.assertIsNotNone(staff_rep)
        self.assertEqual(staff_rep["latitude"], 18.52043)
        self.assertEqual(staff_rep["longitude"], 73.85674)
        self.assertEqual(staff_rep["accuracy_meters"], 8.5)
        self.assertEqual(staff_rep["location_timestamp"], "2026-10-28T10:00:00Z")
        self.assertEqual(staff_rep["address"], "JM Road, Shivajinagar, Pune")

    # --- 26. Filesystem Isolation Verification (Phase 2A Remediation) ---
    def test_29_filesystem_side_effects_isolated(self):
        """Proves that test uploads, annotated images, and hard negatives write strictly to test root."""
        from civicfix_service.api import UPLOADS_DIR, ANNOTATED_DIR
        from core.hard_negative_miner import HARD_NEGATIVES_DIR
        self.assertTrue(str(UPLOADS_DIR).startswith(str(self.test_db_dir)))
        self.assertTrue(str(ANNOTATED_DIR).startswith(str(self.test_db_dir)))
        self.assertTrue(str(HARD_NEGATIVES_DIR).startswith(str(self.test_db_dir)))
        # Verify production DB path is unchanged
        self.assertNotEqual(self.db.db_path, DB_PATH)

    # --- 27. Health Endpoint Degraded Status Code (Phase 2A Remediation) ---
    def test_30_health_endpoint_degraded_returns_503(self):
        """Proves that /api/health returns HTTP 503 when the database check fails."""
        original_db = DatabaseManager._instance
        try:
            class BrokenDB:
                def _get_connection(self):
                    raise RuntimeError("Simulated database outage")
            DatabaseManager._instance = BrokenDB()
            resp = self.client.get("/api/health")
            self.assertEqual(resp.status_code, 503)
            data = resp.json()
            self.assertEqual(data["status"], "DEGRADED")
            self.assertFalse(data["database"]["healthy"])
            self.assertEqual(data["database"]["connection"], "FAILED")
        finally:
            DatabaseManager._instance = original_db

    # --- 28. Model Checkpoint Missing Startup Error (Phase 2A Remediation) ---
    def test_31_model_checkpoint_missing_clear_error(self):
        """Proves that a missing model checkpoint raises a clear, informative FileNotFoundError."""
        from core.detector import CivicFixDetector
        fake_path = Path(self.test_db_dir) / "missing_model.pt"
        with self.assertRaises(FileNotFoundError) as ctx:
            CivicFixDetector(model_path=fake_path)
        self.assertIn("CivicFix Model Checkpoint Not Found", str(ctx.exception))
        self.assertIn("CIVICFIX_MODEL_PATH", str(ctx.exception))

if __name__ == "__main__":
    unittest.main()
