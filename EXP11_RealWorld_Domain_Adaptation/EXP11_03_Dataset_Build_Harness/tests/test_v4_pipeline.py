"""
CivicFix AI — EXP11-03 V4 Dataset Pipeline Automated Test Suite
Exhaustive verification of V4 preparation, staging, validation gates, and safety constraints.
Tests all 10 required criteria using isolated synthetic fixtures only.
"""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Tuple, List, Dict, Set, Optional, Any
import sys

_REPO_ROOT = Path("C:/CivicFix_AI").resolve()
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.config import (
    HARNESS_ROOT,
    REPO_ROOT,
    PROTECTED_HOLDOUT_HASHES,
    TARGET_CLASS_ID,
    TARGET_CLASS_NAME
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.models import (
    BoundingBox,
    ImageRecord,
    EmptyLabelClassification,
    IssueSeverity
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.safety_guard import (
    SafetyGuard,
    SafetyViolationError
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.empty_label_classifier import (
    EmptyLabelClassifier
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.generators.synthetic_fixtures import (
    SyntheticFixtureGenerator
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core.v4_pipeline import (
    V4DatasetStructureGenerator,
    V4ProvenanceReconciliationEngine,
    V4ManifestGenerator,
    V4DeterministicRebuilder,
    V4PipelineManager,
    compute_sha256
)


class TestV4DatasetPipeline(unittest.TestCase):
    """Exhaustive test suite verifying the 10 core pre-flight validation gates for CivicFix V4."""

    def setUp(self):
        # Create isolated temporary workspace for this test run
        self.test_dir = Path(tempfile.mkdtemp(prefix="civicfix_v4_test_")).resolve()
        self.fixtures_dir = self.test_dir / "fixtures"
        self.raw_images_dir = self.fixtures_dir / "raw_images"
        self.raw_labels_dir = self.fixtures_dir / "raw_labels"
        self.staging_dir = self.test_dir / "staging"
        self.prov_path = self.fixtures_dir / "provenance.json"

        self.raw_images_dir.mkdir(parents=True, exist_ok=True)
        self.raw_labels_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)

        self.gen = SyntheticFixtureGenerator(root_dir=self.fixtures_dir)
        self.manager = V4PipelineManager(sandbox_root=self.test_dir)

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def _create_synthetic_dataset_fixture(
        self,
        num_positive: int = 4,
        num_negative: int = 2,
        num_clusters: int = 3
    ) -> Tuple[Path, Path, Path]:
        """Helper to create a valid baseline synthetic dataset with provenance."""
        records = []
        cluster_names = [f"cluster_{i}" for i in range(num_clusters)]

        # Positive images
        for i in range(num_positive):
            img_id = f"synth_pot_{i:04d}"
            img_p = self.raw_images_dir / f"{img_id}.jpg"
            lbl_p = self.raw_labels_dir / f"{img_id}.txt"
            cid = cluster_names[i % num_clusters]

            self.gen.generate_synthetic_image(img_p, seed=100 + i)
            sha = compute_sha256(img_p)

            boxes = [
                BoundingBox(
                    class_id=0,
                    x_center=0.45 + (i * 0.02),
                    y_center=0.50,
                    width=0.20,
                    height=0.15,
                    box_id=f"{img_id}_box_0"
                )
            ]
            self.gen.generate_valid_label(lbl_p, boxes)

            records.append({
                "image_id": img_id,
                "sha256": sha,
                "cluster_id": cid,
                "is_negative": False,
                "c5_task_id": 100 + i,
                "c5_completion_id": 200 + i,
                "c6_review_id": 300 + i,
                "c6_decision": "PASS",
                "c6_reviewer_id": 1001,
                "reviewer_username": "independent_qa_reviewer_1",
                "reviewer_signoff": "SIGNOFF_TOKEN_VALID"
            })

        # Negative images (clean road)
        for j in range(num_negative):
            img_id = f"synth_neg_{j:04d}"
            img_p = self.raw_images_dir / f"{img_id}.jpg"
            lbl_p = self.raw_labels_dir / f"{img_id}.txt"
            cid = cluster_names[(num_positive + j) % num_clusters]

            self.gen.generate_synthetic_image(img_p, seed=500 + j)
            sha = compute_sha256(img_p)
            self.gen.generate_empty_label(lbl_p)

            records.append({
                "image_id": img_id,
                "sha256": sha,
                "cluster_id": cid,
                "is_negative": True,
                "c5_task_id": 200 + j,
                "c5_completion_id": 300 + j,
                "c6_review_id": 400 + j,
                "c6_decision": "PASS",
                "c6_reviewer_id": 1002,
                "reviewer_username": "independent_qa_reviewer_2",
                "reviewer_signoff": "SIGNOFF_TOKEN_VALID"
            })

        self.gen.generate_mock_provenance(records, self.prov_path)
        return self.raw_images_dir, self.raw_labels_dir, self.prov_path

    # =========================================================================
    # 1. Missing Annotations Test
    # =========================================================================
    def test_01_missing_annotations(self):
        """Verify pipeline rejects candidate images missing corresponding label files."""
        self._create_synthetic_dataset_fixture(num_positive=2, num_negative=1)
        # Delete one label file
        target_label = self.raw_labels_dir / "synth_pot_0000.txt"
        self.assertTrue(target_label.exists())
        target_label.unlink()

        report, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )

        self.assertFalse(report.is_valid)
        missing_errors = [i for i in report.issues if i.category == "MISSING_LABEL_FILE"]
        self.assertGreaterEqual(len(missing_errors), 1)
        self.assertEqual(missing_errors[0].target, "synth_pot_0000")

    # =========================================================================
    # 2. Invalid Annotations Test
    # =========================================================================
    def test_02_invalid_annotations(self):
        """Verify pipeline catches coordinates out-of-bounds, negative dimensions, or malformed tokens."""
        self._create_synthetic_dataset_fixture(num_positive=2, num_negative=1)
        # Corrupt label with out-of-bounds coordinate
        lbl_p = self.raw_labels_dir / "synth_pot_0001.txt"
        self.gen.generate_invalid_label(lbl_p, mode="out_of_bounds_coords")

        report, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )

        self.assertFalse(report.is_valid)
        coord_errors = [i for i in report.issues if i.category in ("YOLO_OUT_OF_BOUNDS_CENTER", "YOLO_BOUNDING_BOX_EXTERIOR")]
        self.assertGreaterEqual(len(coord_errors), 1)

    # =========================================================================
    # 3. Duplicate Images Test
    # =========================================================================
    def test_03_duplicate_images(self):
        """Verify pipeline detects identical duplicate images within the candidate set."""
        self._create_synthetic_dataset_fixture(num_positive=3, num_negative=1)
        # Duplicate synth_pot_0000 into synth_pot_0099
        dup_img = self.raw_images_dir / "synth_pot_0099.jpg"
        dup_lbl = self.raw_labels_dir / "synth_pot_0099.txt"
        shutil.copy2(self.raw_images_dir / "synth_pot_0000.jpg", dup_img)
        shutil.copy2(self.raw_labels_dir / "synth_pot_0000.txt", dup_lbl)

        # Update provenance to include synth_pot_0099
        p_data = json.loads(self.prov_path.read_text(encoding="utf-8"))
        p_data["items"]["synth_pot_0099"] = dict(p_data["items"]["synth_pot_0000"])
        self.prov_path.write_text(json.dumps(p_data, indent=2), encoding="utf-8")

        report, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )

        self.assertFalse(report.is_valid)
        dup_issues = [i for i in report.issues if i.category == "DUPLICATE_IMAGE_CONTENT"]
        self.assertGreaterEqual(len(dup_issues), 1)

    # =========================================================================
    # 4. Provenance Mismatches & C6 Independence Test
    # =========================================================================
    def test_04_provenance_mismatches(self):
        """Verify pipeline rejects SHA mismatches, rejected C6 status, and disallowed reviewer IDs."""
        self._create_synthetic_dataset_fixture(num_positive=3, num_negative=1)

        # 4a: Modify provenance to simulate SHA-256 hash mismatch
        p_data = json.loads(self.prov_path.read_text(encoding="utf-8"))
        p_data["items"]["synth_pot_0000"]["image_sha256"] = "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        self.prov_path.write_text(json.dumps(p_data, indent=2), encoding="utf-8")

        report, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )
        self.assertFalse(report.is_valid)
        sha_errors = [i for i in report.issues if i.category == "PROVENANCE_HASH_MISMATCH"]
        self.assertGreaterEqual(len(sha_errors), 1)

        # 4b: Simulate C6 annotator self-review violation (User 2)
        p_data["items"]["synth_pot_0000"]["image_sha256"] = compute_sha256(self.raw_images_dir / "synth_pot_0000.jpg")
        p_data["items"]["synth_pot_0001"]["c6_reviewer_id"] = 2  # Disallowed annotator
        self.prov_path.write_text(json.dumps(p_data, indent=2), encoding="utf-8")

        report2, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )
        self.assertFalse(report2.is_valid)
        indep_errors = [i for i in report2.issues if i.category == "PROVENANCE_INDEPENDENCE_VIOLATION"]
        self.assertGreaterEqual(len(indep_errors), 1)

    # =========================================================================
    # 5. Split Leakage Test
    # =========================================================================
    def test_05_split_leakage(self):
        """Verify cluster exclusivity checker flags leakage if same cluster exists in multiple splits."""
        rec_a = ImageRecord(
            image_id="img_leak_1",
            image_path=Path("dummy1.jpg"),
            sha256="AAAA",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_cross_leak"
        )
        rec_b = ImageRecord(
            image_id="img_leak_2",
            image_path=Path("dummy2.jpg"),
            sha256="BBBB",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_cross_leak"
        )

        # Force rec_a in train, rec_b in val
        split_dict = {
            "train": [rec_a],
            "val": [rec_b],
            "test": []
        }

        issues = self.manager.split_validator.validate_cluster_exclusivity(split_dict)
        leak_errors = [i for i in issues if i.category == "SPLIT_CLUSTER_LEAKAGE"]
        self.assertGreaterEqual(len(leak_errors), 1)
        self.assertEqual(leak_errors[0].severity, IssueSeverity.ERROR)

    # =========================================================================
    # 6. Invalid Class IDs Test
    # =========================================================================
    def test_06_invalid_class_ids(self):
        """Verify pipeline rejects label files containing unmapped class IDs."""
        self._create_synthetic_dataset_fixture(num_positive=2, num_negative=1)
        # Write label with invalid class ID 99
        lbl_p = self.raw_labels_dir / "synth_pot_0000.txt"
        lbl_p.write_text("99 0.500000 0.500000 0.200000 0.200000\n", encoding="utf-8")

        report, _ = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )

        self.assertFalse(report.is_valid)
        class_errors = [i for i in report.issues if i.category == "YOLO_INVALID_CLASS_ID"]
        self.assertGreaterEqual(len(class_errors), 1)

    # =========================================================================
    # 7. Empty-Label Handling Test
    # =========================================================================
    def test_07_empty_label_handling(self):
        """Verify pipeline discriminates certified clean road negatives from unannotated quarantine files."""
        # 7a: Certified clean negative
        img_rec = ImageRecord(
            image_id="synth_neg_certified",
            image_path=Path("synth_neg_certified.jpg"),
            sha256="1234",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_0"
        )
        empty_lbl = self.fixtures_dir / "empty_cert.txt"
        empty_lbl.write_bytes(b"")

        classifier = EmptyLabelClassifier(certified_negative_ids={"synth_neg_certified"})
        cls_type, issues = classifier.classify_empty_label(empty_lbl, img_rec)
        self.assertEqual(cls_type, EmptyLabelClassification.CONFIRMED_NEGATIVE)
        self.assertEqual(len(issues), 0)

        # 7b: Unannotated quarantined file (NOT in certified negatives)
        img_rec_unannotated = ImageRecord(
            image_id="synth_unannotated_quarantine",
            image_path=Path("synth_unannotated_quarantine.jpg"),
            sha256="5678",
            width=640,
            height=640,
            channels=3,
            cluster_id="cluster_0"
        )
        cls_type2, issues2 = classifier.classify_empty_label(empty_lbl, img_rec_unannotated)
        self.assertEqual(cls_type2, EmptyLabelClassification.UNANNOTATED_QUARANTINE)
        self.assertEqual(len(issues2), 1)
        self.assertEqual(issues2[0].category, "EMPTY_LABEL_QUARANTINE_REJECTION")

    # =========================================================================
    # 8. Protected Path Rejection Test
    # =========================================================================
    def test_08_protected_path_rejection(self):
        """Verify SafetyGuard rejects any attempt to output into production or benchmark directories."""
        safety = SafetyGuard(sandbox_root=self.test_dir)

        # Test rejection of production models directory
        prod_model_target = REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer"
        issues = safety.validate_target_path(prod_model_target)
        self.assertTrue(any(i.category in ("SAFETY_PROTECTED_PATH_COLLISION", "SAFETY_SANDBOX_BREACH") for i in issues))

        # Test rejection of sealed holdout
        holdout_target = REPO_ROOT / "dataset" / "CivicFix_V2" / "test"
        issues_h = safety.validate_target_path(holdout_target)
        self.assertTrue(any(i.category in ("SAFETY_PROTECTED_PATH_COLLISION", "SAFETY_SANDBOX_BREACH") for i in issues_h))

        # Test direct exception on Structure Generator initialization
        with self.assertRaises(SafetyViolationError):
            gen = V4DatasetStructureGenerator(base_dir=prod_model_target, safety_guard=safety)
            gen.initialize_directory_structure()

    # =========================================================================
    # 9. Deterministic Rebuild Behavior Test
    # =========================================================================
    def test_09_deterministic_rebuild_behavior(self):
        """Verify building dataset twice from identical inputs yields bit-for-bit identical outputs."""
        self._create_synthetic_dataset_fixture(num_positive=4, num_negative=2, num_clusters=3)

        staging_a = self.test_dir / "build_a"
        staging_b = self.test_dir / "build_b"

        # Build A
        report_a, artifacts_a = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=staging_a,
            fixed_timestamp="2026-11-12T00:00:00Z",
            canonical_yaml_root="CivicFix_V4_Canonical"
        )
        self.assertTrue(report_a.is_valid)

        # Build B
        report_b, artifacts_b = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=staging_b,
            fixed_timestamp="2026-11-12T00:00:00Z",
            canonical_yaml_root="CivicFix_V4_Canonical"
        )
        self.assertTrue(report_b.is_valid)

        # Compare SHA manifests
        manifest_a = Path(artifacts_a["sha256_manifest_path"])
        manifest_b = Path(artifacts_b["sha256_manifest_path"])
        rebuilder = V4DeterministicRebuilder(safety_guard=self.manager.safety_guard)
        is_det, discrepancies = rebuilder.verify_rebuild_determinism(manifest_a, manifest_b)

        self.assertTrue(is_det, f"Rebuild was not deterministic! Discrepancies: {discrepancies}")
        self.assertEqual(len(discrepancies), 0)

    # =========================================================================
    # 10. Dataset Manifest Integrity Test
    # =========================================================================
    def test_10_dataset_manifest_integrity(self):
        """Verify generated dataset manifest and provenance files adhere to formal schemas and integrity rules."""
        self._create_synthetic_dataset_fixture(num_positive=4, num_negative=2, num_clusters=3)

        report, artifacts = self.manager.execute_pipeline(
            raw_images_dir=self.raw_images_dir,
            raw_labels_dir=self.raw_labels_dir,
            provenance_manifest_path=self.prov_path,
            output_staging_dir=self.staging_dir
        )
        self.assertTrue(report.is_valid)

        manifest_path = Path(artifacts["dataset_manifest_path"])
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        # Verify Top-Level Structure
        required_keys = [
            "schema_version",
            "dataset_name",
            "dataset_version",
            "status",
            "created_at",
            "target_framework",
            "class_mapping",
            "split_policy",
            "summary_metrics",
            "images",
            "integrity_manifest"
        ]
        for k in required_keys:
            self.assertIn(k, manifest, f"Missing required top-level key: {k}")

        self.assertEqual(manifest["status"], "V4_BUILD_PIPELINE_PREPARED")
        self.assertEqual(manifest["dataset_name"], "CivicFix_V4_RealWorld")
        self.assertEqual(manifest["target_framework"], "Ultralytics_YOLOv8")

        # Verify summary metrics
        metrics = manifest["summary_metrics"]
        self.assertEqual(metrics["total_images"], 6)
        self.assertEqual(metrics["empty_negative_images"], 2)
        self.assertEqual(metrics["total_boxes"], 4)

        # Verify image records
        self.assertEqual(len(manifest["images"]), 6)
        for img_rec in manifest["images"]:
            self.assertIn(img_rec["split"], ("train", "val", "test"))
            self.assertEqual(len(img_rec["sha256"]), 64)
            self.assertTrue(Path(img_rec["relative_image_path"]).suffix in (".jpg", ".png"))

        # Verify provenance manifest
        prov_manifest_path = Path(artifacts["provenance_manifest_path"])
        self.assertTrue(prov_manifest_path.is_file())
        prov_doc = json.loads(prov_manifest_path.read_text(encoding="utf-8"))
        self.assertIn("lineage_records", prov_doc)
        self.assertEqual(len(prov_doc["lineage_records"]), 6)
        self.assertTrue(prov_doc["independent_qa_enforced"])


if __name__ == "__main__":
    unittest.main()
