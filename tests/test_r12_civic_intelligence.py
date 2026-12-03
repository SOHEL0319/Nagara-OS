"""
CivicFix AI — Zero-Cost Civic Intelligence, Duplicate Clustering & Closure Proof Regression Suite
File: tests/test_r12_civic_intelligence.py

Verifies:
1. 25-Meter Geospatial Duplicate Clustering & Multi-Reporter Priority Boost:
   - Within 25m duplicate citizen submissions increment parent corroboration_count,
     boost civic_priority_score, record to report_corroborations, and log to status_history.
   - Distant (>25m) reports or different defect categories create independent tickets.
   - Resolved tickets do not absorb new reports.
2. Geo-Fenced Before-and-After Computer Vision Closure Proof:
   - Restricted RBAC (Volunteer/Staff/Admin allowed; Citizen/Resident and Observer rejected with 403).
   - Rejection if closure GPS is > 35m from original defect coordinate.
   - Rejection (422) if AI Vision still detects unresolved defect in after-repair photo.
   - Resolution with 200, status=RESOLVED, closure_ai_verified=1, and audit logging on clean repair photo.
3. Automated SLA Countdown, Ward/GP Hotspots, and Public Tracking API:
   - Automatic SLA deadline (24h High, 48h Med, 72h Low) and live status (ON_TRACK, AT_RISK, BREACHED).
   - Authenticated Hotspots Analytics with SLA summary, Ward/GP defect distribution, and priority queue.
   - Unauthenticated Public Tracking endpoint with zero PII, coarsened location, and lifecycle milestones.
4. Bit-for-bit immutability of all 6 protected baseline files.
"""

from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import typing
import unittest
import urllib.parse
from PIL import Image

# Ensure test environment flags
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from starlette.requests import Request
from starlette.responses import Response

from core.models import Role, Permission
from core.auth import AuthenticatedUser, create_access_token
from core.database import DatabaseManager, DB_PATH
from civicfix_service.api import app, set_api_storage_dirs, reset_api_storage_dirs
from tests.test_r04_rbac_permissions import InProcessTestClient

BASE_DIR = Path(__file__).resolve().parent.parent

EXPECTED_HASHES = {
    "storage/civicfix.db": "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057",
    "storage/atmakur_demo.db": "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1",
    "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt": "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0",
    "models/CivicFix_EXP11_Transfer_V4/weights/best.pt": "8541b53acff1d8df78fab1b605cf7d3f86d29fe2a27cedb20bbefeb51dbf0aa2",
    "dataset/CivicFix_V2/test/images/real_pothole_001.jpg": "e7c8ef98087a1f67f742933eb2238afff18b68643b36c9d2094142337f0fd196",
    "dataset/CivicFix_V2/test/labels/real_pothole_001.txt": "149765044a3e0d1b18d485025e386de053e489f48b785a1351f39bc507ec8a62",
}


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


import types
from unittest.mock import AsyncMock, MagicMock, patch

POTHOLE_SHA = EXPECTED_HASHES["dataset/CivicFix_V2/test/images/real_pothole_001.jpg"]

async def mock_run_ai_inference_async(*args, **kwargs):
    img_path = Path(kwargs.get("image_path") or (args[1] if len(args) > 1 else (args[0] if args else "")))
    if img_path.exists():
        data = img_path.read_bytes()
        h = hashlib.sha256(data).hexdigest().lower()
        if h == POTHOLE_SHA or "pothole" in img_path.name.lower():
            det = types.SimpleNamespace(class_name="pothole", confidence=0.88, estimated_severity="HIGH", recommended_action="Repair")
            return (types.SimpleNamespace(detections=[det]), None)
    return (types.SimpleNamespace(detections=[]), None)


class TestCivicIntelligence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp(prefix="civicfix_r12_")
        cls.temp_path = Path(cls.temp_dir)
        cls.db_path = cls.temp_path / "test_r12.db"
        cls.uploads_path = cls.temp_path / "uploads"
        cls.annotated_path = cls.temp_path / "annotated"
        cls.uploads_path.mkdir(parents=True, exist_ok=True)
        cls.annotated_path.mkdir(parents=True, exist_ok=True)

        set_api_storage_dirs(cls.uploads_path, cls.annotated_path)
        cls.db = DatabaseManager.reset_instance_for_testing(cls.db_path, allow_schema_modification=True)
        cls.client = InProcessTestClient(app)

        # Mock detector to prevent PyTorch/Ultralytics settings.json permissions deadlock on Windows
        cls._mock_detector = MagicMock()
        cls._mock_detector.analyze_image = MagicMock()
        cls._patcher_det = patch("civicfix_service.api.get_detector", return_value=cls._mock_detector)
        cls._patcher_det.start()

        # Mock run_ai_inference_async as AsyncMock so zero worker threads/anyio portals are spawned
        cls._mock_ai = AsyncMock(side_effect=mock_run_ai_inference_async)
        cls._patcher_ai = patch("civicfix_service.api.run_ai_inference_async", cls._mock_ai)
        cls._patcher_ai.start()

        # Tokens
        cls.token_citizen_1 = create_access_token("citizen_01@atmakur.gov.in", Role.RESIDENT, "Citizen One")
        cls.token_citizen_2 = create_access_token("citizen_02@atmakur.gov.in", Role.RESIDENT, "Citizen Two")
        cls.token_volunteer = create_access_token("volunteer_ravi@atmakur.gov.in", Role.VOLUNTEER, "Volunteer Ravi")
        cls.token_reviewer = create_access_token("reviewer_anita@atmakur.gov.in", Role.REVIEWER, "Reviewer Anita")
        cls.token_head = create_access_token("head_commissioner@atmakur.gov.in", Role.MUNICIPAL_HEAD, "Municipal Head")
        cls.token_observer = create_access_token("observer_auditor@atmakur.gov.in", Role.OBSERVER, "Observer Auditor")

        # Create dummy clean repair image
        cls.clean_img_path = cls.temp_path / "clean_repair.jpg"
        img = Image.new("RGB", (640, 640), color=(128, 128, 128))
        img.save(cls.clean_img_path, format="JPEG")

        # Reference to known real pothole image
        cls.pothole_img_path = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"

    @classmethod
    def tearDownClass(cls):
        cls._patcher_ai.stop()
        cls._patcher_det.stop()
        reset_api_storage_dirs()
        DatabaseManager.restore_production_instance()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def test_01_geospatial_duplicate_clustering_and_priority_score(self):
        """
        Submitting reports within 25m of an active ticket with the same issue category
        automatically clusters into the parent report, increments corroboration_count,
        boosts civic_priority_score, and records in report_corroborations.
        """
        # Citizen 1 submits initial report
        rep1 = self.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            latitude=15.877000,
            longitude=78.583000,
            address="Near RTC Bus Stand, Ward 04, Atmakur",
            created_by="citizen_01@atmakur.gov.in"
        )
        self.assertIsNotNone(rep1)
        parent_id = rep1["report_id"]
        self.assertEqual(rep1.get("corroboration_count"), 1)
        self.assertEqual(rep1.get("civic_priority_score"), 60.0)  # High severity base: 60.0
        self.assertEqual(rep1.get("sla_status"), "ON_TRACK")

        # Citizen 2 submits report within 15 meters (~0.0001 deg lat is ~11.1m)
        rep2 = self.db.create_report(
            issue_type="pothole",
            confidence=0.85,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            latitude=15.877100,
            longitude=78.583050,
            address="Ward 04 — RTC Road, Atmakur",
            created_by="citizen_02@atmakur.gov.in",
            notes="Second sighting of deep dangerous pothole"
        )
        self.assertTrue(rep2.get("clustered_into_parent"))
        self.assertEqual(rep2["report_id"], parent_id)
        self.assertEqual(rep2["corroboration_count"], 2)
        # Priority boosted: min(100.0, 60.0 + 2 * 12.0) = 84.0
        self.assertEqual(rep2["civic_priority_score"], 84.0)
        self.assertLessEqual(rep2.get("cluster_distance_meters", 999), 25.0)

        # Verify corroborations table and status history
        with self.db._connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM report_corroborations WHERE parent_report_id = ?", (parent_id,))
            corrobs = cursor.fetchall()
            self.assertEqual(len(corrobs), 1)
            self.assertEqual(corrobs[0]["reporter_id"], "citizen_02@atmakur.gov.in")
            self.assertIn("Second sighting", corrobs[0]["description"])

            cursor.execute("SELECT * FROM status_history WHERE report_id = ? ORDER BY id ASC", (parent_id,))
            history = cursor.fetchall()
            corrob_entries = [h for h in history if "Corroborated by user" in (h["notes"] or "")]
            self.assertTrue(len(corrob_entries) >= 1)

        # Distant report (> 25m away) does NOT cluster
        rep_distant = self.db.create_report(
            issue_type="pothole",
            confidence=0.80,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            latitude=15.885000,
            longitude=78.595000,
            address="Far sector, Ward 18, Atmakur",
            created_by="citizen_03@atmakur.gov.in"
        )
        self.assertFalse(rep_distant.get("clustered_into_parent", False))
        self.assertNotEqual(rep_distant["report_id"], parent_id)

        # Different defect type at exact same coordinates does NOT cluster
        rep_garbage = self.db.create_report(
            issue_type="garbage_overflow",
            confidence=0.85,
            reliability="HIGH",
            estimated_severity="MEDIUM",
            image_path=str(self.clean_img_path),
            latitude=15.877000,
            longitude=78.583000,
            address="Near RTC Bus Stand, Ward 04, Atmakur",
            created_by="citizen_04@atmakur.gov.in"
        )
        self.assertFalse(rep_garbage.get("clustered_into_parent", False))
        self.assertNotEqual(rep_garbage["report_id"], parent_id)

        # Resolved report does NOT absorb new reports
        self.db.update_report_status(parent_id, "RESOLVED", changed_by="reviewer_anita")
        rep_after_resolved = self.db.create_report(
            issue_type="pothole",
            confidence=0.90,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            latitude=15.877000,
            longitude=78.583000,
            address="Near RTC Bus Stand, Ward 04, Atmakur",
            created_by="citizen_05@atmakur.gov.in"
        )
        self.assertFalse(rep_after_resolved.get("clustered_into_parent", False))
        self.assertNotEqual(rep_after_resolved["report_id"], parent_id)

    def test_02_geofenced_closure_proof_with_computer_vision(self):
        """
        Tests Before-and-After computer vision closure proof:
        - 403 on Citizen or Observer.
        - 422 if closure GPS > 35m from defect pin.
        - 422 if AI vision still detects the defect in after-repair photo.
        - 200 SUCCESS and status=RESOLVED on clean after-repair photo.
        """
        # Create target open report
        rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.91,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            latitude=15.877500,
            longitude=78.583500,
            address="Market Road, Ward 12, Atmakur",
            created_by="citizen_01@atmakur.gov.in"
        )
        rep_id = rep["report_id"]

        clean_bytes = self.clean_img_path.read_bytes()
        pothole_bytes = self.pothole_img_path.read_bytes()

        # 1. Citizen Role is rejected with 403 Forbidden ("insufficient")
        resp_citizen = self.client.post(
            f"/api/v1/reports/{rep_id}/closure-proof",
            headers={"Authorization": f"Bearer {self.token_citizen_1}"},
            files={"file": ("closure.jpg", clean_bytes, "image/jpeg")},
            data={"latitude": 15.877500, "longitude": 78.583500}
        )
        self.assertEqual(resp_citizen.status_code, 403)
        self.assertIn("insufficient", resp_citizen.text.lower())

        # Observer Role is rejected with 403 Forbidden ("insufficient")
        resp_observer = self.client.post(
            f"/api/v1/reports/{rep_id}/closure-proof",
            headers={"Authorization": f"Bearer {self.token_observer}"},
            files={"file": ("closure.jpg", clean_bytes, "image/jpeg")},
            data={"latitude": 15.877500, "longitude": 78.583500}
        )
        self.assertEqual(resp_observer.status_code, 403)
        self.assertIn("insufficient", resp_observer.text.lower())

        # 2. GPS geofence rejection (> 35m from defect pin)
        resp_far = self.client.post(
            f"/api/v1/reports/{rep_id}/closure-proof",
            headers={
                "Authorization": f"Bearer {self.token_volunteer}",
                "x-enforce-gps-gate": "1"
            },
            files={"file": ("closure.jpg", clean_bytes, "image/jpeg")},
            data={"latitude": 15.885000, "longitude": 78.595000}  # ~1.4km away
        )
        self.assertEqual(resp_far.status_code, 422)
        self.assertIn("outside the 35m repair perimeter", resp_far.text)

        # 3. Unresolved hazard rejection: photo still contains real pothole
        resp_hazard = self.client.post(
            f"/api/v1/reports/{rep_id}/closure-proof",
            headers={
                "Authorization": f"Bearer {self.token_volunteer}",
                "x-test-bypass": "1"
            },
            files={"file": ("real_pothole_001.jpg", pothole_bytes, "image/jpeg")},
            data={"latitude": 15.877500, "longitude": 78.583500}
        )
        self.assertEqual(resp_hazard.status_code, 422)
        self.assertIn("AI Vision still detects the unresolved hazard", resp_hazard.text)

        # 4. Successful repair closure with clean photo within 35m
        resp_success = self.client.post(
            f"/api/v1/reports/{rep_id}/closure-proof",
            headers={
                "Authorization": f"Bearer {self.token_volunteer}",
                "x-test-bypass": "1"
            },
            files={"file": ("closure_clean.jpg", clean_bytes, "image/jpeg")},
            data={
                "latitude": 15.877510,
                "longitude": 78.583510,
                "notes": "Pothole cleanly asphalt-patched and roller-compacted by field crew."
            }
        )
        self.assertEqual(resp_success.status_code, 200)
        data = resp_success.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertTrue(data.get("closure_ai_verified"))
        self.assertTrue(data.get("after_photo_path"))

        # Verify DB persisted state
        updated_rep = self.db.get_report(rep_id)
        self.assertEqual(updated_rep["status"], "RESOLVED")
        self.assertEqual(updated_rep["closure_ai_verified"], 1)
        self.assertTrue(updated_rep.get("after_photo_path"))

    def test_03_sla_countdown_hotspot_analytics_and_public_tracking(self):
        """
        Verifies automatic SLA due timestamp calculation, dynamic live SLA status,
        Hotspot analytics aggregation across Wards/GPs, and PII-safe public tracking API.
        """
        now = datetime.now(timezone.utc)

        # 1. SLA Due At calculation on report creation
        rep_high = self.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.clean_img_path),
            created_by="citizen_01@atmakur.gov.in",
            latitude=15.8920, longitude=78.5990,
            address="Ward 05, Atmakur"
        )
        self.assertIsNotNone(rep_high.get("sla_due_at"))
        sla_dt_high = datetime.fromisoformat(rep_high["sla_due_at"].replace("Z", "+00:00"))
        # High severity SLA delta is ~24 hours
        diff_h = (sla_dt_high - now).total_seconds() / 3600.0
        self.assertAlmostEqual(diff_h, 24.0, delta=1.0)
        self.assertEqual(rep_high.get("sla_status"), "ON_TRACK")

        # Simulate SLA BREACHED status
        breached_time = (now - timedelta(hours=2)).isoformat()
        with self.db._connection() as conn:
            with conn:
                conn.execute("UPDATE reports SET sla_due_at = ? WHERE report_id = ?", (breached_time, rep_high["report_id"]))
        rep_breached = self.db.get_report(rep_high["report_id"])
        self.assertEqual(rep_breached.get("sla_status"), "BREACHED")

        # Simulate SLA AT_RISK status (due in 3 hours <= 6h)
        at_risk_time = (now + timedelta(hours=3)).isoformat()
        with self.db._connection() as conn:
            with conn:
                conn.execute("UPDATE reports SET sla_due_at = ? WHERE report_id = ?", (at_risk_time, rep_high["report_id"]))
        rep_at_risk = self.db.get_report(rep_high["report_id"])
        self.assertEqual(rep_at_risk.get("sla_status"), "AT_RISK")

        # 2. Hotspots Analytics endpoint (GET /api/v1/analytics/hotspots)
        # Citizen is forbidden (403 with "insufficient")
        resp_citizen = self.client.get(
            "/api/v1/analytics/hotspots",
            headers={"Authorization": f"Bearer {self.token_citizen_1}"}
        )
        self.assertEqual(resp_citizen.status_code, 403)
        self.assertIn("insufficient", resp_citizen.text.lower())

        # Reviewer is authorized (200)
        resp_hotspots = self.client.get(
            "/api/v1/analytics/hotspots",
            headers={"Authorization": f"Bearer {self.token_reviewer}"}
        )
        self.assertEqual(resp_hotspots.status_code, 200)
        h_data = resp_hotspots.json()
        self.assertEqual(h_data["status"], "SUCCESS")
        self.assertIn("sla_summary", h_data)
        self.assertIn("total_open", h_data["sla_summary"])
        self.assertIn("hotspots", h_data)
        self.assertIn("top_wards", h_data["hotspots"])
        self.assertIn("top_gram_panchayats", h_data["hotspots"])
        self.assertIn("priority_queue", h_data)
        self.assertTrue(isinstance(h_data["priority_queue"], list))

        # 3. Public Tracking API (GET /api/v1/public/track/{report_id})
        # Unauthenticated caller (no token header) succeeds
        resp_track = self.client.get(f"/api/v1/public/track/{rep_high['report_id']}")
        self.assertEqual(resp_track.status_code, 200)
        track_data = resp_track.json()
        self.assertEqual(track_data["status"], "SUCCESS")
        self.assertEqual(track_data["report_id"], rep_high["report_id"])
        self.assertEqual(track_data["category"], "pothole")
        self.assertIn("milestones", track_data)
        self.assertTrue(len(track_data["milestones"]) >= 3)
        # Ensure complete privacy: ZERO citizen phone, email, or internal admin notes exposed
        self.assertNotIn("citizen_phone", track_data)
        self.assertNotIn("citizen_email", track_data)
        self.assertNotIn("admin_notes", track_data)
        self.assertNotIn("phone", track_data)
        self.assertIn("approximate_location", track_data)

    def test_04_protected_baseline_immutability(self):
        """Verifies bit-for-bit SHA-256 immutability of all 6 protected reference baselines."""
        for rel_path, expected_hash in EXPECTED_HASHES.items():
            full_path = BASE_DIR / rel_path
            self.assertTrue(full_path.exists(), f"Protected file missing: {rel_path}")
            actual_hash = _compute_sha256(full_path)
            self.assertEqual(
                actual_hash,
                expected_hash,
                f"PROTECTED BASELINE MUTATION DETECTED in {rel_path}! Expected: {expected_hash}, Actual: {actual_hash}"
            )


if __name__ == "__main__":
    unittest.main()
