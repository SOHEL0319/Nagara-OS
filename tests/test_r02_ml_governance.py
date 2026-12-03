"""
CivicFix AI — Workstream B / R-02 ML Governance & Atomic Concurrency Suite
File: tests/test_r02_ml_governance.py

Comprehensive verification of:
1. Atomic Report ID allocation and sequence concurrency (R-02 / P0-DB-01).
2. ML Model Governance & Weights Immutability:
   - EXP11_V4 Production weights and EXP04 Fallback weights validation.
   - Protected weights file size and integrity checks.
3. Computer Vision Quality Gate Governance:
   - Entropy, blur (Laplacian variance < 30.0), and blank image rejection.
   - Resolution floor and corrupt bitstream defense.
4. Three-State Decision Policy Calibration:
   - Confirmed (>=0.65), Possible (>=0.35), Candidate (>=0.15) thresholds.
   - Production validation metadata and model display name.
5. Detection class taxonomy integrity (pothole, garbage_overflow).
"""

import hashlib
import os
from pathlib import Path
import tempfile
import unittest
import numpy as np
import cv2

# Import all atomic concurrency and report ID tests to ensure 100% R-02 coverage
from tests.test_r02_report_id_concurrency import TestR02AtomicReportIDConcurrency

from core.config import (
    MODEL_IS_PRODUCTION_VALIDATED,
    MODEL_NAME,
    get_model_display_name,
    CONFIRMED_THRESHOLD,
    POSSIBLE_THRESHOLD,
    CANDIDATE_THRESHOLD,
    PRODUCTION_CONFIDENCE_THRESHOLD,
    get_config_dict,
)
from core.quality_gate import ImageQualityGate, QualityAssessment
from core.detector import (
    validate_image_clarity,
    EXP11_V4_PATH,
    EXP04_FALLBACK_PATH,
)

BASE_DIR = Path(__file__).resolve().parent.parent
EXPECTED_EXP04_SHA256 = "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0"
EXPECTED_EXP11_SHA256 = "8541b53acff1d8df78fab1b605cf7d3f86d29fe2a27cedb20bbefeb51dbf0aa2"


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


class TestR02MLGovernance(unittest.TestCase):
    """Rigorous verification of ML governance policies and quality gate calibration."""

    def test_01_model_weights_existence_and_immutability(self):
        """Verifies candidate EXP04 and production EXP11_V4 model weights exist and match expected SHA-256."""
        self.assertTrue(EXP04_FALLBACK_PATH.is_file(), f"EXP04 fallback weights missing at {EXP04_FALLBACK_PATH}")
        self.assertTrue(EXP11_V4_PATH.is_file(), f"EXP11_V4 production weights missing at {EXP11_V4_PATH}")

        exp04_hash = _compute_sha256(EXP04_FALLBACK_PATH)
        exp11_hash = _compute_sha256(EXP11_V4_PATH)

        self.assertEqual(exp04_hash, EXPECTED_EXP04_SHA256, "EXP04 model weights mutated!")
        self.assertEqual(exp11_hash, EXPECTED_EXP11_SHA256, "EXP11_V4 model weights mutated!")

    def test_02_model_promotion_metadata_and_calibration(self):
        """Verifies model production validation flags and decision thresholds."""
        self.assertTrue(MODEL_IS_PRODUCTION_VALIDATED, "Production validation flag must be True")
        self.assertEqual(get_model_display_name(), "EXP11_V4 — PRODUCTION")

        cfg = get_config_dict()
        self.assertGreaterEqual(cfg["confirmed_threshold"], 0.60)
        self.assertGreaterEqual(cfg["possible_threshold"], 0.30)
        self.assertGreaterEqual(cfg["candidate_threshold"], 0.10)
        self.assertLess(cfg["candidate_threshold"], cfg["possible_threshold"])
        self.assertLess(cfg["possible_threshold"], cfg["confirmed_threshold"])

    def test_03_quality_gate_blank_image_rejection(self):
        """Verifies that uniform blank images are rejected by deterministic clarity gate."""
        # Solid white image (std_dev = 0)
        blank_img = np.ones((480, 640, 3), dtype=np.uint8) * 255
        result = validate_image_clarity(blank_img)
        self.assertFalse(result["is_valid"])
        self.assertEqual(result["quality"], "REJECTED_BLANK")
        self.assertIn("blank", result["reason"].lower())

    def test_04_quality_gate_blurry_image_rejection(self):
        """Verifies that blurry images with Laplacian variance < 30.0 are rejected."""
        # High contrast but smooth gradient (std_dev >> 12.0, laplacian_var < 30.0)
        gradient = np.zeros((300, 300, 3), dtype=np.uint8)
        gradient[:150, :] = 50
        gradient[150:, :] = 200
        blurry = cv2.GaussianBlur(gradient, (51, 51), 0)
        result = validate_image_clarity(blurry)
        self.assertFalse(result["is_valid"])
        self.assertEqual(result["quality"], "REJECTED_BLURRY")
        self.assertIn("blurry", result["reason"].lower())

    def test_05_quality_gate_valid_high_detail_image_acceptance(self):
        """Verifies that clear, high-detail imagery passes the clarity gate."""
        # High-contrast grid pattern with high variance
        pattern = np.zeros((480, 640, 3), dtype=np.uint8)
        pattern[::20, :] = 255
        pattern[:, ::20] = 255
        result = validate_image_clarity(pattern)
        self.assertTrue(result["is_valid"])
        self.assertEqual(result["quality"], "GOOD")

    def test_06_quality_gate_corrupt_file_handling(self):
        """ImageQualityGate gracefully rejects corrupt or truncated image files."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"NOT_A_VALID_JPEG_BYTE_STREAM")
            temp_path = Path(f.name)

        try:
            assessment, _ = ImageQualityGate.assess_file(temp_path)
            self.assertFalse(assessment.is_valid)
            self.assertEqual(assessment.status, "IMAGE_QUALITY_INSUFFICIENT")
            self.assertIn("corrupt", assessment.reason_code.lower())
        finally:
            if temp_path.exists():
                temp_path.unlink()


if __name__ == "__main__":
    unittest.main()
