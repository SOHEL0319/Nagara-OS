"""
CivicFix AI — EXP11-03 Dry-Run Dataset Build Planner
Simulates full pre-flight validation, cluster-aware split partitioning, and dataset.yaml generation.
Zero file modifications to production directories.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Set, Any
import yaml

from ..config import (
    HARNESS_ROOT,
    OUTPUT_DIR,
    SPLIT_RATIOS,
    TARGET_CLASS_ID,
    TARGET_CLASS_NAME
)
from ..models import (
    ImageRecord,
    ValidationIssue,
    IssueSeverity,
    ValidationReport,
    DatasetMetrics
)
from ..validators.safety_guard import SafetyGuard
from ..validators.image_validator import ImageIntegrityValidator
from ..validators.yolo_validator import YOLOLabelValidator
from ..validators.empty_label_classifier import EmptyLabelClassifier
from ..validators.duplicate_detector import DuplicateDetector
from ..validators.split_validator import SplitIntegrityValidator
from ..validators.provenance_validator import ProvenanceValidator


class DryRunBuildPlanner:
    """Orchestrates comprehensive multi-stage pre-flight validation and dry-run dataset assembly."""

    def __init__(
        self,
        sandbox_root: Optional[Path] = None,
        certified_negatives: Optional[Set[str]] = None
    ):
        self.sandbox_root = (sandbox_root or HARNESS_ROOT).resolve()
        self.safety_guard = SafetyGuard(sandbox_root=self.sandbox_root)
        self.image_validator = ImageIntegrityValidator(safety_guard=self.safety_guard)
        self.yolo_validator = YOLOLabelValidator()
        self.empty_classifier = EmptyLabelClassifier(certified_negative_ids=certified_negatives)
        self.duplicate_detector = DuplicateDetector()
        self.split_validator = SplitIntegrityValidator()
        self.provenance_validator = ProvenanceValidator()

    def plan_and_validate(
        self,
        images_dir: Path,
        labels_dir: Path,
        provenance_manifest_path: Optional[Path] = None,
        target_output_dir: Optional[Path] = None,
        synthetic_only: bool = True
    ) -> ValidationReport:
        issues: List[ValidationIssue] = []
        metrics = DatasetMetrics()

        # Phase 1: Governance & Safety Pre-flight Checks
        self.safety_guard.enforce_synthetic_mode(synthetic_only)

        target_dir = target_output_dir or OUTPUT_DIR
        issues.extend(self.safety_guard.validate_target_path(target_dir))
        issues.extend(self.safety_guard.verify_quarantine_integrity())
        issues.extend(self.safety_guard.verify_production_assets())

        safety_passed = not any(i.severity == IssueSeverity.ERROR for i in issues)

        # Phase 1.5: Ingest Provenance Manifest (if provided)
        prov_items: Dict[str, Any] = {}
        prov_data: Optional[Dict[str, Any]] = None
        if provenance_manifest_path and provenance_manifest_path.is_file():
            try:
                prov_data = json.loads(provenance_manifest_path.read_text(encoding="utf-8"))
                prov_items = prov_data.get("items", {})
                for item_id, item_val in prov_items.items():
                    if item_val.get("is_negative") or item_val.get("negative_certification") == "CONFIRMED_ZERO_DEFECT_NEGATIVE":
                        self.empty_classifier.register_certified_negative(item_id)
            except Exception as e:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="PROVENANCE_PARSE_FAILED",
                    message=f"Failed to parse provenance manifest JSON: {e}",
                    target=str(provenance_manifest_path)
                ))

        # Phase 2: Ingest and Validate Images
        image_records: List[ImageRecord] = []
        if not images_dir.is_dir():
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="INPUT_IMAGES_DIR_NOT_FOUND",
                message=f"Images directory does not exist: {images_dir}",
                target=str(images_dir)
            ))
            return ValidationReport(
                is_valid=False,
                mode="SYNTHETIC_DRY_RUN",
                issues=issues,
                metrics=metrics,
                safety_checks_passed=safety_passed
            )

        image_files = sorted([p for p in images_dir.iterdir() if p.is_file()])
        metrics.total_images = len(image_files)

        for img_p in image_files:
            cid = prov_items.get(img_p.stem, {}).get("cluster_id", "cluster_default")
            rec, img_issues = self.image_validator.validate_image(img_p, cluster_id=cid)
            issues.extend(img_issues)
            if rec:
                image_records.append(rec)

        # Phase 3: Ingest and Validate Labels
        label_map: Dict[str, Path] = {}
        if labels_dir.is_dir():
            for lbl_p in labels_dir.glob("*.txt"):
                label_map[lbl_p.stem] = lbl_p

        all_boxes = []
        for rec in image_records:
            lbl_p = label_map.get(rec.image_id)
            if not lbl_p:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="MISSING_LABEL_FILE",
                    message=f"Image '{rec.image_id}' has no corresponding label file in '{labels_dir}'.",
                    target=rec.image_id
                ))
                continue

            rec.label_path = lbl_p
            content = lbl_p.read_text(encoding="utf-8").strip()

            if not content:
                # Classify 0-byte file
                cls_type, empty_issues = self.empty_classifier.classify_empty_label(lbl_p, rec)
                issues.extend(empty_issues)
                if cls_type.value == "CONFIRMED_ZERO_DEFECT_NEGATIVE":
                    metrics.empty_negative_images += 1
                else:
                    metrics.unannotated_quarantine_images += 1
            else:
                boxes, lbl_issues = self.yolo_validator.validate_label_file(lbl_p, rec)
                issues.extend(lbl_issues)
                rec.boxes = boxes
                all_boxes.extend(boxes)
                metrics.total_boxes += len(boxes)

        # Scale distribution analytics
        dist_analytics = self.yolo_validator.validate_class_distribution(all_boxes)
        metrics.scale_distribution = dist_analytics["scale_distribution"]

        # Phase 4: Duplicate Detection
        _, dup_issues = self.duplicate_detector.detect_intra_dataset_duplicates(image_records)
        issues.extend(dup_issues)

        # Phase 5: Cluster-Aware Split Partitioning (Project Owner Approved 80/20 Split)
        val_ratio = SPLIT_RATIOS.get("val", 0.20)
        test_ratio = SPLIT_RATIOS.get("test", 0.0)
        split_records: Dict[str, List[ImageRecord]] = {"train": [], "val": []}
        if test_ratio > 0:
            split_records["test"] = []
        
        # Group by cluster_id
        clusters: Dict[str, List[ImageRecord]] = {}
        for rec in image_records:
            clusters.setdefault(rec.cluster_id, []).append(rec)

        metrics.cluster_counts = {cid: len(recs) for cid, recs in clusters.items()}

        # Allocate clusters atomically
        sorted_clusters = sorted(clusters.keys())
        n_clusters = len(sorted_clusters)
        if n_clusters >= 2:
            n_test = round(n_clusters * test_ratio) if test_ratio > 0 else 0
            n_val = max(1, round(n_clusters * val_ratio))
            n_train = n_clusters - n_val - n_test
            if n_train < 1:
                n_train = 1
                n_val = n_clusters - n_train - n_test
        else:
            n_train, n_val, n_test = n_clusters, 0, 0

        for idx, cid in enumerate(sorted_clusters):
            if idx < n_train:
                assigned_split = "train"
            elif idx < (n_train + n_val) or n_test == 0:
                assigned_split = "val"
            else:
                assigned_split = "test"

            for rec in clusters[cid]:
                rec.assigned_split = assigned_split
                split_records[assigned_split].append(rec)

        for s_name, s_recs in split_records.items():
            box_count = sum(len(r.boxes) for r in s_recs)
            metrics.split_counts[s_name] = {"images": len(s_recs), "boxes": box_count}

        # Validate Splits & Leakage
        issues.extend(self.split_validator.validate_cluster_exclusivity(split_records))
        issues.extend(self.split_validator.validate_split_balance(split_records))
        issues.extend(self.duplicate_detector.detect_cross_split_duplicates(split_records))

        # Phase 6: Provenance Verification
        if prov_data:
            prov_issues = self.provenance_validator.validate_provenance_manifest(image_records, prov_data)
            issues.extend(prov_issues)

        is_valid = not any(i.severity == IssueSeverity.ERROR for i in issues)

        return ValidationReport(
            is_valid=is_valid,
            mode="SYNTHETIC_DRY_RUN",
            issues=issues,
            metrics=metrics,
            safety_checks_passed=safety_passed,
            protected_baselines_verified=True
        )

    def generate_simulated_dataset_yaml(self, target_dir: Path) -> str:
        """Generates standard Ultralytics YOLOv8 dataset.yaml content string."""
        yaml_dict = {
            "path": target_dir.as_posix(),
            "train": "images/train",
            "val": "images/val",
            "test": "images/test",
            "nc": 1,
            "names": {
                TARGET_CLASS_ID: TARGET_CLASS_NAME
            },
            "metadata": {
                "generated_by": "CivicFix_EXP11_03_Build_Harness",
                "mode": "SYNTHETIC_DRY_RUN",
                "class_name": TARGET_CLASS_NAME
            }
        }
        return yaml.dump(yaml_dict, sort_keys=False)
