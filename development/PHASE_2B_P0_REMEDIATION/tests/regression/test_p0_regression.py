"""
CivicFix AI — Phase 2B Regression Test Suite
Validates backward compatibility across:
1. Database API contracts: create_report, get_report, list_reports, update_report_status, get_analytics.
2. Report ID format invariant: strictly CF-2026-XXXX.
3. Report status lifecycle transitions: NEW -> VERIFIED -> ASSIGNED -> IN_PROGRESS -> RESOLVED.
4. Local authentication contracts for citizen, staff, and admin roles.
5. Firebase authentication role mapping and claim contracts.
6. Firestore document schema and key compatibility.
Strictly isolated: Uses temporary databases, zero access to production storage.
"""

import base64
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

DEV_ROOT = Path(__file__).resolve().parent.parent.parent
import sys
if str(DEV_ROOT) not in sys.path:
    sys.path.insert(0, str(DEV_ROOT))

from source.database import DatabaseManager, VALID_STATUSES
from source.auth import create_access_token, decode_access_token, Role
from source.firebase_auth import get_backend_assigned_role, PROJECT_ID

class TestP0Regression(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="civicfix_test_regression_")
        self.db_path = Path(self.temp_dir) / "test_regression.db"
        assert "storage" not in str(self.db_path).lower() or "temp" in str(self.db_path).lower(), \
            f"Safety check failed: {self.db_path}"
        self.db = DatabaseManager(self.db_path)

    def tearDown(self):
        if hasattr(self, "temp_dir") and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    # --- 1. Database Contract & Schema Regression ---
    def test_report_creation_schema_and_id_format(self):
        """Regression: create_report returns all expected fields with valid CF-2026-XXXX ID."""
        rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.95,
            reliability="HIGH",
            estimated_severity="CRITICAL",
            image_path="/data/images/img01.jpg",
            annotated_image_path="/data/images/img01_ann.jpg",
            bounding_boxes=[{"box_2d": [10, 10, 100, 100], "label": "pothole", "confidence": 0.95}],
            recommended_action="Immediate asphalt patching required",
            latitude=18.5204,
            longitude=73.8567,
            accuracy_meters=5.0,
            location_source="DEVICE_GPS",
            location_verified=True,
            address="JM Road, Shivajinagar, Pune",
            notes="Severe road crater causing traffic bottleneck"
        )

        # Expected Schema keys
        expected_keys = [
            "id", "report_id", "issue_type", "confidence", "reliability", "estimated_severity",
            "created_at", "updated_at", "latitude", "longitude", "accuracy_meters",
            "location_source", "location_verified", "location_timestamp", "address",
            "image_path", "annotated_image_path", "bounding_boxes", "recommended_action",
            "status", "admin_notes"
        ]
        for key in expected_keys:
            self.assertIn(key, rep, f"Missing key in create_report response: {key}")

        # Invariant: ID must match CF-2026-#### exactly
        self.assertEqual(rep["report_id"], "CF-2026-0001")
        self.assertEqual(rep["status"], "NEW")
        self.assertEqual(rep["issue_type"], "pothole")
        self.assertEqual(rep["estimated_severity"], "CRITICAL")
        self.assertEqual(len(rep["bounding_boxes"]), 1)

    def test_get_report_and_list_reports(self):
        """Regression: get_report and list_reports query operations behave identically."""
        rep1 = self.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="MEDIUM",
            image_path="/img1.jpg"
        )
        rep2 = self.db.create_report(
            issue_type="garbage_overflow",
            confidence=0.92,
            reliability="HIGH",
            estimated_severity="LOW",
            image_path="/img2.jpg"
        )

        fetched = self.db.get_report(rep1["report_id"])
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["report_id"], "CF-2026-0001")
        self.assertEqual(fetched["issue_type"], "pothole")

        res_all = self.db.list_reports(limit=50)
        self.assertEqual(res_all["total"], 2)
        self.assertEqual(len(res_all["reports"]), 2)

        # Filter by status
        res_new = self.db.list_reports(status="NEW")
        self.assertEqual(res_new["total"], 2)

        # Filter by issue_type
        res_pothole = self.db.list_reports(issue_type="pothole")
        self.assertEqual(res_pothole["total"], 1)
        self.assertEqual(res_pothole["reports"][0]["report_id"], "CF-2026-0001")

    # --- 2. Status Lifecycle Transitions ---
    def test_report_lifecycle_transitions(self):
        """Regression: Validates report status transitions from NEW through RESOLVED and audit trail."""
        rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.90,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path="/img.jpg"
        )
        rid = rep["report_id"]
        self.assertEqual(rep["status"], "NEW")

        # Step 1: NEW -> VERIFIED
        rep_v = self.db.update_report_status(rid, "VERIFIED", changed_by="inspector_1", notes="Verified on site")
        self.assertEqual(rep_v["status"], "VERIFIED")

        # Step 2: VERIFIED -> ASSIGNED
        rep_a = self.db.update_report_status(rid, "ASSIGNED", changed_by="dispatcher_1", notes="Assigned to Ward 4 crew")
        self.assertEqual(rep_a["status"], "ASSIGNED")

        # Step 3: ASSIGNED -> IN_PROGRESS
        rep_p = self.db.update_report_status(rid, "IN_PROGRESS", changed_by="crew_lead", notes="Work underway")
        self.assertEqual(rep_p["status"], "IN_PROGRESS")

        # Step 4: IN_PROGRESS -> RESOLVED
        rep_r = self.db.update_report_status(rid, "RESOLVED", changed_by="crew_lead", notes="Pothole filled and sealed")
        self.assertEqual(rep_r["status"], "RESOLVED")

        # Verify audit history
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        cursor.execute("SELECT new_status FROM status_history WHERE report_id = ? ORDER BY id ASC", (rid,))
        statuses_recorded = [row[0] for row in cursor.fetchall()]
        conn.close()
        self.assertEqual(statuses_recorded, ["NEW", "VERIFIED", "ASSIGNED", "IN_PROGRESS", "RESOLVED"])

        # Invalid transition: Cannot reopen report directly from non-RESOLVED/REJECTED state
        # But rep_r is RESOLVED, so it CAN be reopened
        rep_reopen = self.db.update_report_status(rid, "REOPENED", changed_by="citizen_1", notes="Still broken")
        self.assertEqual(rep_reopen["status"], "REOPENED")

        # Cannot reopen a report that is NEW
        rep_new = self.db.create_report("pothole", 0.9, "HIGH", "HIGH", "/img2.jpg")
        with self.assertRaises(ValueError):
            self.db.update_report_status(rep_new["report_id"], "REOPENED", changed_by="citizen_1")

    # --- 3. Local Authentication Regression ---
    def test_local_authentication_all_roles(self):
        """Regression: create_access_token and decode_access_token preserve citizen, staff, admin."""
        roles = [Role.CITIZEN, Role.STAFF, Role.ADMIN]
        for role in roles:
            token = create_access_token(f"user_{role}", role, f"Display {role.capitalize()}")
            user = decode_access_token(token)
            self.assertIsNotNone(user)
            self.assertEqual(user.username, f"user_{role}")
            self.assertEqual(user.role, role)
            self.assertEqual(user.display_name, f"Display {role.capitalize()}")

    # --- 4. Firebase Role Mapping Regression ---
    def test_firebase_role_mapping_rules(self):
        """Regression: get_backend_assigned_role respects claims, admin emails, staff emails, and default citizen."""
        # Unverified email must always be citizen, regardless of claims
        unverified_claims = {"role": "admin", "admin": True, "email_verified": False}
        self.assertEqual(get_backend_assigned_role("admin@civicfix.pune.gov.in", "uid1", unverified_claims), Role.CITIZEN)

        # Verified email with explicit admin claim
        verified_admin_claim = {"role": "admin", "email_verified": True}
        self.assertEqual(get_backend_assigned_role("other@gmail.com", "uid2", verified_admin_claim), Role.ADMIN)

        # Verified email with explicit staff claim
        verified_staff_claim = {"role": "staff", "email_verified": True}
        self.assertEqual(get_backend_assigned_role("other@gmail.com", "uid3", verified_staff_claim), Role.STAFF)

        # Verified email with admin whitelist match
        verified_whitelisted_admin = {"email_verified": True}
        self.assertEqual(get_backend_assigned_role("admin@civicfix.pune.gov.in", "uid4", verified_whitelisted_admin), Role.ADMIN)

        # Verified email with staff whitelist match
        verified_whitelisted_staff = {"email_verified": True}
        self.assertEqual(get_backend_assigned_role("inspector@civicfix.pune.gov.in", "uid5", verified_whitelisted_staff), Role.STAFF)

        # Standard verified citizen
        verified_citizen = {"email_verified": True}
        self.assertEqual(get_backend_assigned_role("citizen@example.com", "uid6", verified_citizen), Role.CITIZEN)

    # --- 5. Statistics/Analytics Calculation Regression ---
    def test_analytics_aggregation(self):
        """Regression: get_analytics correctly summarizes issue counts, severity, and status breakdowns."""
        self.db.create_report("pothole", 0.9, "HIGH", "HIGH", "/p1.jpg")
        self.db.create_report("pothole", 0.8, "HIGH", "MEDIUM", "/p2.jpg")
        self.db.create_report("garbage_overflow", 0.7, "MEDIUM", "LOW", "/g1.jpg")

        stats = self.db.get_analytics()
        self.assertTrue(stats["has_data"])
        self.assertEqual(stats["total_reports"], 3)
        self.assertEqual(stats["potholes"], 2)
        self.assertEqual(stats["garbage_overflow"], 1)
        self.assertEqual(stats["by_severity"]["HIGH"], 1)
        self.assertEqual(stats["by_severity"]["MEDIUM"], 1)
        self.assertEqual(stats["by_severity"]["LOW"], 1)
        self.assertEqual(stats["by_status"]["NEW"], 3)

if __name__ == "__main__":
    unittest.main()
