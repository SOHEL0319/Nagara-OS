"""
CivicFix AI — EXP11-03 Automated Test Suite
Exhaustive verification of dataset build harness, validation engine, and safety controls.
Operates exclusively against synthetic fixtures in isolated temporary directories.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

_REPO_ROOT = Path("C:/CivicFix_AI").resolve()
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.config import (
    HARNESS_ROOT,
    REPO_ROOT,
    TARGET_CLASS_ID,
    PROTECTED_HOLDOUT_HASHES,
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.models import (
    BoundingBox,
    ImageRecord,
    EmptyLabelClassification,
    IssueSeverity,
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.safety_guard import (
    SafetyGuard,
    SafetyViolationError,
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.image_validator import ImageIntegrityValidator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.yolo_validator import YOLOLabelValidator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.empty_label_classifier import EmptyLabelClassifier
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.duplicate_detector import DuplicateDetector
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.split_validator import SplitIntegrityValidator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.provenance_validator import ProvenanceValidator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.generators.synthetic_fixtures import SyntheticFixtureGenerator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core.build_planner import DryRunBuildPlanner
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core.reporting import ReportGenerator


class TestDatasetBuildHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_dir = HARNESS_ROOT / "fixtures" / "automated_unit_tests"
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.generator = SyntheticFixtureGenerator(root_dir=cls.test_dir)
        cls.safety_guard = SafetyGuard(sandbox_root=HARNESS_ROOT)
        cls.yolo_validator = YOLOLabelValidator()
        cls.image_validator = ImageIntegrityValidator(safety_guard=cls.safety_guard)

    @classmethod
    def tearDownClass(cls):
        if cls.test_dir.exists():
            shutil.rmtree(cls.test_dir, ignore_errors=True)

    # 1. Valid YOLO Labels
    def test_01_valid_yolo_labels(self):
        """Verifies that well-formed YOLO annotations parse without errors."""
        lbl_p = self.test_dir / "test_valid.txt"
        boxes = [
            BoundingBox(class_id=0, x_center=0.5, y_center=0.5, width=0.2, height=0.2),
            BoundingBox(class_id=0, x_center=0.2, y_center=0.3, width=0.1, height=0.15)
        ]
        self.generator.generate_valid_label(lbl_p, boxes)
        parsed_boxes, issues = self.yolo_validator.validate_label_file(lbl_p)

        self.assertEqual(len(parsed_boxes), 2)
        self.assertEqual(len(issues), 0)
        self.assertEqual(parsed_boxes[0].class_id, 0)
        self.assertAlmostEqual(parsed_boxes[0].area, 0.04)

    # 2. Invalid Class IDs
    def test_02_invalid_class_ids(self):
        """Verifies rejection of non-zero class IDs (e.g. class 1)."""
        lbl_p = self.test_dir / "test_invalid_class.txt"
        self.generator.generate_invalid_label(lbl_p, "invalid_class_id")
        _, issues = self.yolo_validator.validate_label_file(lbl_p)

        err_categories = [i.category for i in issues]
        self.assertIn("YOLO_INVALID_CLASS_ID", err_categories)

    # 3. Invalid Normalized Coordinates
    def test_03_invalid_normalized_coordinates(self):
        """Verifies rejection of coordinates outside [0, 1] and non-finite coordinates."""
        # Out of bounds center
        lbl_oob = self.test_dir / "test_oob.txt"
        self.generator.generate_invalid_label(lbl_oob, "out_of_bounds_coords")
        _, issues_oob = self.yolo_validator.validate_label_file(lbl_oob)
        self.assertIn("YOLO_OUT_OF_BOUNDS_CENTER", [i.category for i in issues_oob])

        # NaN coordinates
        lbl_nan = self.test_dir / "test_nan.txt"
        self.generator.generate_invalid_label(lbl_nan, "nan_coords")
        _, issues_nan = self.yolo_validator.validate_label_file(lbl_nan)
        self.assertTrue(any(i.category in ("YOLO_NON_FINITE_COORDINATE", "YOLO_INVALID_COORDINATE_FORMAT") for i in issues_nan))

    # 4. Zero-Area and Malformed Boxes
    def test_04_zero_area_and_malformed_boxes(self):
        """Verifies rejection of negative dimensions, zero areas, and exterior bounding boxes."""
        # Zero area
        lbl_zero = self.test_dir / "test_zero_area.txt"
        self.generator.generate_invalid_label(lbl_zero, "zero_area")
        _, issues_zero = self.yolo_validator.validate_label_file(lbl_zero)
        self.assertTrue(any("ZERO" in i.category or "DEGENERATE" in i.category for i in issues_zero))

        # Negative dimension
        lbl_neg = self.test_dir / "test_negative_dim.txt"
        self.generator.generate_invalid_label(lbl_neg, "negative_dimension")
        _, issues_neg = self.yolo_validator.validate_label_file(lbl_neg)
        self.assertTrue(any("ZERO_OR_NEGATIVE" in i.category for i in issues_neg))

        # Exterior bounds
        lbl_ext = self.test_dir / "test_exterior.txt"
        self.generator.generate_invalid_label(lbl_ext, "exterior_bounds")
        _, issues_ext = self.yolo_validator.validate_label_file(lbl_ext)
        self.assertIn("YOLO_BOUNDING_BOX_EXTERIOR", [i.category for i in issues_ext])

    # 5. Missing Images
    def test_05_missing_images(self):
        """Verifies error handling when a label file exists without its corresponding image."""
        orphan_img = self.test_dir / "non_existent_image_1234.jpg"
        record, issues = self.image_validator.validate_image(orphan_img)
        self.assertIsNone(record)
        self.assertIn("IMAGE_FILE_NOT_FOUND", [i.category for i in issues])

    # 6. Corrupt Image Files
    def test_06_corrupt_image_files(self):
        """Verifies rejection of 0-byte images and corrupted JPEG bitstreams."""
        # 0-byte image
        empty_img = self.test_dir / "corrupt_empty.jpg"
        empty_img.write_bytes(b"")
        rec_empty, issues_empty = self.image_validator.validate_image(empty_img)
        self.assertIsNone(rec_empty)
        self.assertIn("IMAGE_ZERO_BYTE_CORRUPTION", [i.category for i in issues_empty])

        # Truncated bitstream
        corrupt_img = self.test_dir / "corrupt_truncated.jpg"
        self.generator.generate_corrupt_image(corrupt_img)
        rec_corrupt, issues_corrupt = self.image_validator.validate_image(corrupt_img)
        self.assertIsNone(rec_corrupt)
        self.assertTrue(any("CORRUPT" in i.category or "FAILED" in i.category for i in issues_corrupt))

    # 7. Duplicate Images
    def test_07_duplicate_images(self):
        """Verifies detection of multiple image files with identical SHA-256 hashes."""
        img1 = self.test_dir / "dup_original.jpg"
        img2 = self.test_dir / "dup_copy.jpg"
        self.generator.generate_synthetic_image(img1, seed=42)
        shutil.copyfile(img1, img2)

        rec1, _ = self.image_validator.validate_image(img1)
        rec2, _ = self.image_validator.validate_image(img2)
        self.assertIsNotNone(rec1)
        self.assertIsNotNone(rec2)

        detector = DuplicateDetector()
        dups, issues = detector.detect_intra_dataset_duplicates([rec1, rec2])
        self.assertEqual(len(dups), 1)
        self.assertIn("DUPLICATE_IMAGE_CONTENT", [i.category for i in issues])

    # 8. Empty Labels: Certified Negative Handling
    def test_08_empty_labels_certified_negative(self):
        """Verifies that 0-byte label files with certified zero-defect provenance are accepted."""
        classifier = EmptyLabelClassifier(certified_negative_ids={"clean_road_01"})
        rec = ImageRecord(
            image_id="clean_road_01",
            image_path=self.test_dir / "clean_road_01.jpg",
            sha256="DUMMYSHA1",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_neg"
        )
        lbl_p = self.test_dir / "clean_road_01.txt"
        self.generator.generate_empty_label(lbl_p)

        res, issues = classifier.classify_empty_label(lbl_p, rec)
        self.assertEqual(res, EmptyLabelClassification.CONFIRMED_NEGATIVE)
        self.assertEqual(len(issues), 0)
        self.assertTrue(rec.is_empty_label)

    # 9. Empty Labels: Unannotated Quarantine Handling
    def test_09_unannotated_quarantine_handling(self):
        """Verifies that uncertified 0-byte label files are rejected as quarantine breaches."""
        classifier = EmptyLabelClassifier(certified_negative_ids=set())
        rec = ImageRecord(
            image_id="unannotated_task_99",
            image_path=self.test_dir / "unannotated_task_99.jpg",
            sha256="DUMMYSHA2",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_1"
        )
        lbl_p = self.test_dir / "unannotated_task_99.txt"
        self.generator.generate_empty_label(lbl_p)

        res, issues = classifier.classify_empty_label(lbl_p, rec)
        self.assertEqual(res, EmptyLabelClassification.UNANNOTATED_QUARANTINE)
        self.assertIn("EMPTY_LABEL_QUARANTINE_REJECTION", [i.category for i in issues])

    # 10. Provenance Mismatches
    def test_10_provenance_mismatches_and_rejections(self):
        """Verifies rejection of images with hash mismatch, missing record, or C6 REJECTED status."""
        validator = ProvenanceValidator()
        rec_ok = ImageRecord("img_ok", Path("img_ok.jpg"), "HASH_OK", 640, 640, 3, "c1")
        rec_mismatch = ImageRecord("img_bad_hash", Path("img_bad.jpg"), "HASH_ACTUAL", 640, 640, 3, "c1")
        rec_rejected = ImageRecord("img_c6_rejected", Path("img_rej.jpg"), "HASH_REJ", 640, 640, 3, "c1")
        rec_missing = ImageRecord("img_missing", Path("img_mis.jpg"), "HASH_MIS", 640, 640, 3, "c1")

        mock_prov = {
            "items": {
                "img_ok": {"image_sha256": "HASH_OK", "c6_decision": "APPROVED"},
                "img_bad_hash": {"image_sha256": "HASH_DIFFERENT", "c6_decision": "APPROVED"},
                "img_c6_rejected": {"image_sha256": "HASH_REJ", "c6_decision": "REJECTED"}
            }
        }

        issues = validator.validate_provenance_manifest([rec_ok, rec_mismatch, rec_rejected, rec_missing], mock_prov)
        categories = [i.category for i in issues]
        self.assertIn("PROVENANCE_HASH_MISMATCH", categories)
        self.assertIn("PROVENANCE_REJECTED_DATA_INCLUDED", categories)
        self.assertIn("PROVENANCE_RECORD_MISSING", categories)

    # 11. Train/Validation Leakage Prevention
    def test_11_train_validation_cluster_leakage(self):
        """Verifies detection of cluster leakage across train and val partitions."""
        validator = SplitIntegrityValidator()
        r1 = ImageRecord("r1", Path("r1.jpg"), "H1", 640, 640, 3, "cluster_street_A")
        r2 = ImageRecord("r2", Path("r2.jpg"), "H2", 640, 640, 3, "cluster_street_A")

        # Cluster street A split across train and val
        splits = {"train": [r1], "val": [r2]}
        issues = validator.validate_cluster_exclusivity(splits)
        self.assertIn("SPLIT_CLUSTER_LEAKAGE", [i.category for i in issues])

    # 12. Path Traversal Protection
    def test_12_path_traversal_rejection(self):
        """Verifies that paths attempting to escape the harness sandbox are blocked."""
        traversal_path = HARNESS_ROOT / ".." / ".." / "Windows" / "System32"
        issues = self.safety_guard.validate_target_path(traversal_path)
        self.assertIn("SAFETY_SANDBOX_BREACH", [i.category for i in issues])

    # 13. Production Path Rejection
    def test_13_production_path_rejection(self):
        """Verifies that attempting to target production datasets or models is blocked."""
        guard = SafetyGuard(sandbox_root=REPO_ROOT)  # Even if sandbox root was wider
        prod_ds = REPO_ROOT / "dataset" / "CivicFix_V1"
        issues = guard.validate_target_path(prod_ds)
        self.assertIn("SAFETY_PROTECTED_PATH_COLLISION", [i.category for i in issues])

    # 14. Sealed Holdout Protection
    def test_14_sealed_holdout_protection(self):
        """Verifies detection and immediate flagging of permanent holdout image hashes."""
        holdout_hash = "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
        issue = self.safety_guard.screen_file_hash(holdout_hash, "attempted_leak.jpg")
        self.assertIsNotNone(issue)
        self.assertEqual(issue.category, "SAFETY_HOLDOUT_COLLISION")

    # 15. Dry-Run Output Correctness
    def test_15_dry_run_output_correctness(self):
        """Verifies that dry-run planning succeeds on valid synthetic fixtures and generates dataset.yaml."""
        fixture_target = self.test_dir / "fixture_dataset"
        data = self.generator.build_synthetic_dataset_fixture(
            fixture_target, num_positive=6, num_negative=2, num_clusters=3
        )
        planner = DryRunBuildPlanner(
            sandbox_root=HARNESS_ROOT,
            certified_negatives=data["certified_negatives"]
        )
        report = planner.plan_and_validate(
            images_dir=data["images_dir"],
            labels_dir=data["labels_dir"],
            provenance_manifest_path=data["provenance_path"],
            synthetic_only=True
        )

        self.assertTrue(report.is_valid)
        self.assertEqual(report.error_count, 0)
        self.assertEqual(report.metrics.total_images, 8)
        self.assertEqual(report.metrics.empty_negative_images, 2)
        self.assertTrue(report.safety_checks_passed)

        # YAML generator test
        yaml_str = planner.generate_simulated_dataset_yaml(Path("C:/simulated/target"))
        self.assertIn("names:", yaml_str)
        self.assertIn("pothole", yaml_str)
        self.assertIn("images/train", yaml_str)


if __name__ == "__main__":
    unittest.main()

