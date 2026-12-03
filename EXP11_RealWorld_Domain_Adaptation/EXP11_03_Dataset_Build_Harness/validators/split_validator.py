"""
CivicFix AI — EXP11-03 Dataset Split Integrity & Cluster Leakage Validator
Enforces atomic cluster-level allocation and prevents temporal/spatial frame leakage.
"""

from typing import Dict, List, Set
from ..models import ImageRecord, ValidationIssue, IssueSeverity


class SplitIntegrityValidator:
    """Verifies that geographic clusters or recording sessions do not span multiple splits."""

    def validate_cluster_exclusivity(
        self,
        split_records: Dict[str, List[ImageRecord]]
    ) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        cluster_to_split: Dict[str, str] = {}

        for split_name, records in split_records.items():
            for rec in records:
                cid = rec.cluster_id
                if not cid or cid == "cluster_default":
                    continue

                if cid in cluster_to_split:
                    prior_split = cluster_to_split[cid]
                    if prior_split != split_name:
                        issues.append(ValidationIssue(
                            severity=IssueSeverity.ERROR,
                            category="SPLIT_CLUSTER_LEAKAGE",
                            message=(
                                f"Spatial/Temporal Leakage Detected! Cluster '{cid}' containing image "
                                f"'{rec.image_id}' is assigned to '{split_name}', but was already assigned "
                                f"to '{prior_split}'. Clusters must be assigned atomically."
                            ),
                            target=rec.image_id,
                            details={
                                "cluster_id": cid,
                                "first_split": prior_split,
                                "conflicting_split": split_name
                            }
                        ))
                else:
                    cluster_to_split[cid] = split_name

        return issues

    def validate_split_balance(
        self,
        split_records: Dict[str, List[ImageRecord]]
    ) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        total_images = sum(len(recs) for recs in split_records.values())

        if total_images == 0:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SPLIT_EMPTY_DATASET",
                message="Dataset contains zero images across all splits.",
                target="dataset"
            ))
            return issues

        for split_name in ["train", "val"]:
            if len(split_records.get(split_name, [])) == 0:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category=f"SPLIT_EMPTY_{split_name.upper()}",
                    message=f"Dataset split '{split_name}' contains zero images.",
                    target=split_name
                ))

        return issues

