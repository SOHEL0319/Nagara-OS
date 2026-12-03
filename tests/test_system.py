"""
CivicFix AI — Production Verification & System Test Suite (Part 16)
Automated verification for AI inference, Quality Gate, REST API,
Database lifecycle, Security, and Error handling.
"""

import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import cv2
import numpy as np
from PIL import Image
from starlette.testclient import TestClient

import sys
sys.path.insert(0, r"C:\CivicFix_AI")

from core.quality_gate import ImageQualityGate
from core.reliability_engine import ReliabilityEngine
from core.detector import CivicFixDetector
from core.database import DatabaseManager, DB_PATH
from civicfix_service.api import app

class TestCivicFixAI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Database & Storage Isolation: Dedicated temporary directories (Phase 2A Remediation)
        cls.test_db_dir = tempfile.mkdtemp(prefix="civicfix_test_system_")
        cls.test_db_path = Path(cls.test_db_dir) / "test_isolated_system.db"
        cls.db = DatabaseManager.reset_instance_for_testing(cls.test_db_path)
        assert cls.db.db_path != DB_PATH, "CRITICAL: System test database must not be production civicfix.db!"

        cls.test_uploads_dir = Path(cls.test_db_dir) / "uploads"
        cls.test_annotated_dir = Path(cls.test_db_dir) / "annotated"
        cls.test_hn_dir = Path(cls.test_db_dir) / "hard_negatives"

        from civicfix_service.api import set_api_storage_dirs
        from core.hard_negative_miner import HardNegativeMiner
        set_api_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        CivicFixDetector.set_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        HardNegativeMiner.set_storage_dir(cls.test_hn_dir)

        cls.detector = CivicFixDetector.get_instance()
        cls.client = TestClient(app)
        base_dir = Path(__file__).resolve().parent.parent
        cls.val_images = list((base_dir / "dataset" / "CivicFix_EXP03_Clean" / "val" / "images").glob("*.jpg"))
        assert len(cls.val_images) > 0, "No validation images found"

    @classmethod
    def tearDownClass(cls):
        from civicfix_service.api import reset_api_storage_dirs
        from core.hard_negative_miner import HardNegativeMiner
        DatabaseManager.restore_production_instance()
        reset_api_storage_dirs()
        CivicFixDetector.reset_storage_dirs()
        HardNegativeMiner.reset_storage_dir()
        shutil.rmtree(cls.test_db_dir, ignore_errors=True)

    # --- AI & Quality Gate Tests ---
    def test_01_model_loading_singleton(self):
        """Verifies model singleton instantiates properly and retains architecture."""
        self.assertIsNotNone(self.detector.model)
        self.assertEqual(len(self.detector.model.names), 2)
        self.assertEqual(self.detector.model.names[0], "pothole")
        self.assertEqual(self.detector.model.names[1], "garbage_overflow")

    def test_02_quality_gate_empty_or_solid_color(self):
        """Empty or solid image must return IMAGE_QUALITY_INSUFFICIENT."""
        solid = np.zeros((400, 400, 3), dtype=np.uint8) + 128
        qa, _ = ImageQualityGate.assess_array(solid)
        self.assertFalse(qa.is_valid)
        self.assertEqual(qa.status, "IMAGE_QUALITY_INSUFFICIENT")
        self.assertEqual(qa.reason_code, "EMPTY_OR_UNIFORM")

    def test_03_quality_gate_extreme_blur(self):
        """Heavily blurred image must be caught by blur threshold."""
        sharp = np.random.randint(0, 255, (400, 400, 3), dtype=np.uint8)
        blurred = cv2.GaussianBlur(sharp, (45, 45), 0)
        qa, _ = ImageQualityGate.assess_array(blurred)
        self.assertFalse(qa.is_valid)
        self.assertEqual(qa.status, "IMAGE_QUALITY_INSUFFICIENT")

    def test_04_quality_gate_low_resolution(self):
        """Images below 256x256 must be rejected."""
        small = np.zeros((120, 120, 3), dtype=np.uint8)
        qa, _ = ImageQualityGate.assess_array(small)
        self.assertFalse(qa.is_valid)
        self.assertEqual(qa.reason_code, "LOW_RESOLUTION")

    def test_05_valid_image_inference(self):
        """A valid image must proceed through quality check and return structured result."""
        img_path = self.val_images[0]
        res, ann_path = self.detector.analyze_image(img_path)
        self.assertIn(res.overall_status, [
            "CONFIRMED_ISSUES_DETECTED",
            "CANDIDATES_FOR_REVIEW",
            "NO_CIVIC_ISSUE_DETECTED",
            "NO_HIGH_CONFIDENCE_ISSUE",
            "ISSUES_DETECTED",
            "NO_ISSUE_DETECTED",
            "UNCERTAIN"
        ])
        self.assertIn(res.overall_reliability, ["HIGH", "MEDIUM", "LOW", "HIGH_CONFIDENCE", "MEDIUM_CONFIDENCE", "LOW_CONFIDENCE", "UNCERTAIN", "NO_ISSUE_DETECTED"])
        self.assertIsNotNone(res.summary_text)

    # --- Backend & API Tests ---
    def test_06_api_health_endpoint(self):
        """GET /api/health returns 200 and healthy GPU/CPU status."""
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "HEALTHY")
        self.assertTrue("EXP11_V4" in data["active_model"] or "EXP04" in data["active_model"] or "CivicFix" in data["active_model"], f"Unexpected active model: {data['active_model']}")

    def test_07_api_model_info(self):
        """GET /api/model/info returns model specs and classes."""
        resp = self.client.get("/api/model/info")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["classes"]["0"], "pothole")
        self.assertEqual(data["classes"]["1"], "garbage_overflow")

    def test_08_api_scan_image_success(self):
        """POST /api/scan with valid JPEG returns 200 and structured detection analysis."""
        img_path = self.val_images[0]
        with open(img_path, "rb") as f:
            resp = self.client.post("/api/scan", files={"file": (img_path.name, f, "image/jpeg")})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertIn("analysis", data)
        self.assertIn("image_url", data)

    def test_09_api_scan_invalid_extension_rejected(self):
        """POST /api/scan with unsupported file (e.g. .exe or .txt) must return 400."""
        fake_file = io.BytesIO(b"malicious executable or text")
        resp = self.client.post("/api/scan", files={"file": ("malware.exe", fake_file, "application/octet-stream")})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Unsupported file format", resp.json()["detail"])

    def test_10_api_report_lifecycle(self):
        """Tests full report creation, status update, and history tracking."""
        create_payload = {
            "issue_type": "pothole",
            "confidence": 0.88,
            "reliability": "HIGH_CONFIDENCE",
            "estimated_severity": "High",
            "image_path": "/storage/uploads/test_pothole.jpg",
            "recommended_action": "Urgent asphalt patching",
            "latitude": 18.5204,
            "longitude": 73.8567,
            "address": "Shivajinagar Road, Pune"
        }
        res_create = self.client.post("/api/reports", json=create_payload)
        self.assertEqual(res_create.status_code, 200)
        report = res_create.json()["report"]
        report_id = report["report_id"]
        self.assertEqual(report["status"], "NEW")

        # Unauthenticated update must be rejected with 401 (SEC-02)
        res_unauth = self.client.patch(
            f"/api/reports/{report_id}/status",
            json={"new_status": "VERIFIED", "notes": "Unauthenticated attempt"}
        )
        self.assertEqual(res_unauth.status_code, 401)

        # Authenticated update with staff token succeeds
        from core.auth import create_access_token, Role
        staff_token = create_access_token("qa_inspector", Role.STAFF, "QA Field Inspector")
        res_update = self.client.patch(
            f"/api/reports/{report_id}/status",
            json={"new_status": "VERIFIED", "notes": "Verified by field team"},
            headers={"Authorization": f"Bearer {staff_token}"}
        )
        self.assertEqual(res_update.status_code, 200)
        updated = res_update.json()["report"]
        self.assertEqual(updated["status"], "VERIFIED")
        self.assertEqual(len(updated["status_history"]), 2)

    def test_11_api_feedback_recording(self):
        """POST /api/feedback saves user verification for future curation."""
        fb_payload = {
            "prediction_class": "pothole",
            "confidence": 0.85,
            "user_feedback": "YES",
            "image_reference": "/storage/uploads/test.jpg"
        }
        resp = self.client.post("/api/feedback", json=fb_payload)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "RECORDED")

    def test_12_api_analytics_endpoint(self):
        """GET /api/analytics returns valid statistics."""
        resp = self.client.get("/api/analytics")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["has_data"])
        self.assertGreaterEqual(data["total_reports"], 1)

    def test_13_quality_gate_five_point_checks(self):
        """ImageQualityGate returns structured 5-point checks: resolution, sharpness, lighting, exposure, scene_usability."""
        good_img = np.random.randint(50, 200, (640, 640, 3), dtype=np.uint8)
        qa, _ = ImageQualityGate.assess_array(good_img)
        self.assertTrue(qa.is_valid)
        self.assertIn("resolution", qa.checks)
        self.assertIn("sharpness", qa.checks)
        self.assertIn("lighting", qa.checks)
        self.assertIn("exposure", qa.checks)
        self.assertIn("scene_usability", qa.checks)
        self.assertEqual(qa.overall_verdict, "GOOD")

    def test_14_confidence_and_reliability_separation(self):
        """ReliabilityEngine separates raw confidence across HIGH, MEDIUM, and LOW tiers and sets severity appropriately."""
        raw_preds = [
            {"cls_id": 0, "conf": 0.78, "xyxy": [50.0, 50.0, 200.0, 200.0]},
            {"cls_id": 0, "conf": 0.43, "xyxy": [300.0, 300.0, 450.0, 450.0]},
            {"cls_id": 0, "conf": 0.28, "xyxy": [100.0, 300.0, 200.0, 400.0]}
        ]
        result = ReliabilityEngine.evaluate_detections(raw_preds, 640, 640, min_cutoff=0.18)
        self.assertEqual(result.total_issues, 3)
        
        # Det 1: 78% conf (>= 0.65) -> HIGH reliability, estimated severity
        det1 = result.detections[0]
        self.assertEqual(det1.confidence_pct, 78)
        self.assertEqual(det1.reliability, "HIGH")
        self.assertIn(det1.estimated_severity, ["HIGH", "MEDIUM", "LOW"])

        # Det 2: 43% conf (0.35 <= conf < 0.65) -> MEDIUM reliability, human review needed
        det2 = result.detections[1]
        self.assertEqual(det2.confidence_pct, 43)
        self.assertEqual(det2.reliability, "MEDIUM")
        self.assertEqual(det2.estimated_severity, "MEDIUM")
        self.assertTrue(det2.human_verification_needed)

        # Det 3: 28% conf (0.18 <= conf < 0.35) -> LOW reliability, estimated severity NEEDS MANUAL ASSESSMENT
        det3 = result.detections[2]
        self.assertEqual(det3.confidence_pct, 28)
        self.assertEqual(det3.reliability, "LOW")
        self.assertEqual(det3.estimated_severity, "NEEDS MANUAL ASSESSMENT")
        self.assertTrue(det3.human_verification_needed)
        self.assertTrue(any("candidate" in w.lower() for w in det3.smart_warnings))

    def test_15_api_detection_feedback_recording(self):
        """POST /api/feedback/detection records granular human-in-the-loop decisions."""
        for choice in ["CONFIRMED", "NOT_AN_ISSUE", "NEEDS_REVIEW"]:
            payload = {
                "detection_id": "DET-01",
                "index": 1,
                "prediction_class": "pothole",
                "confidence": 0.74,
                "reliability": "MEDIUM",
                "estimated_severity": "MEDIUM",
                "user_feedback": choice,
                "image_reference": "/storage/uploads/test.jpg"
            }
            resp = self.client.post("/api/feedback/detection", json=payload)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["status"], "RECORDED")
            self.assertEqual(resp.json()["feedback_choice"], choice)

    def test_16_spatial_duplicate_and_smart_warnings(self):
        """Nearby detections trigger proximity warnings without deleting legitimate distinct defects."""
        raw_preds = [
            {"cls_id": 0, "conf": 0.75, "xyxy": [100.0, 100.0, 160.0, 160.0]},
            {"cls_id": 0, "conf": 0.70, "xyxy": [140.0, 130.0, 200.0, 190.0]}  # close center distance
        ]
        result = ReliabilityEngine.evaluate_detections(raw_preds, 640, 640, min_cutoff=0.18)
        self.assertEqual(result.total_issues, 2)
        self.assertTrue(result.detections[0].has_nearby_overlap)
        self.assertTrue(any("nearby detections" in w.lower() for w in result.global_warnings))

    def test_17_candidate_review_explanation_above_scan_cutoff(self):
        """Candidate with conf=0.21 (>=0.18 but <0.35) must explain that it is above scan cutoff but below confirmed."""
        raw_preds = [
            {"cls_id": 0, "conf": 0.21, "xyxy": [50.0, 50.0, 150.0, 150.0]}
        ]
        result = ReliabilityEngine.evaluate_detections(raw_preds, 640, 640, min_cutoff=0.18)
        self.assertEqual(result.decision_state, "REVIEW")
        self.assertEqual(result.overall_status, "CANDIDATES_FOR_REVIEW")
        self.assertEqual(result.confirmed_issues_count, 0)
        self.assertEqual(result.low_confidence_candidates_count, 1)
        self.assertIn("above the scan filter", result.review_explanation)
        self.assertIn("below the confirmed review threshold", result.review_explanation)

    def test_18_candidate_review_explanation_below_prod_cutoff(self):
        """Candidate with conf=0.14 (>=0.08 but <0.18) must explain that it is below prod cutoff but above review floor."""
        raw_preds = [
            {"cls_id": 0, "conf": 0.14, "xyxy": [50.0, 50.0, 150.0, 150.0]}
        ]
        result = ReliabilityEngine.evaluate_detections(raw_preds, 640, 640, min_cutoff=0.18)
        self.assertEqual(result.decision_state, "REVIEW")
        self.assertEqual(result.overall_status, "CANDIDATES_FOR_REVIEW")
        self.assertEqual(result.confirmed_issues_count, 0)
        self.assertEqual(result.low_confidence_candidates_count, 1)
        self.assertIn("below the automated production threshold", result.review_explanation)
        self.assertIn("above the review floor", result.review_explanation)

if __name__ == "__main__":
    unittest.main()

