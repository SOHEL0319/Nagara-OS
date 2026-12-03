"""
CivicFix AI — EXP11-03 Duplicate Image & Data Leakage Detector
Identifies duplicate images via SHA-256 hashing and flags cross-split contamination.
"""

from typing import List, Dict, Tuple
from ..models import ImageRecord, ValidationIssue, IssueSeverity


class DuplicateDetector:
    """Detects identical image bitstreams within datasets and prevents cross-split data leakage."""

    def detect_intra_dataset_duplicates(
        self,
        records: List[ImageRecord]
    ) -> Tuple[Dict[str, List[str]], List[ValidationIssue]]:
        issues: List[ValidationIssue] = []
        hash_to_images: Dict[str, List[str]] = {}

        for rec in records:
            hash_to_images.setdefault(rec.sha256, []).append(rec.image_id)

        duplicates = {h: ids for h, ids in hash_to_images.items() if len(ids) > 1}

        for h, ids in duplicates.items():
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="DUPLICATE_IMAGE_CONTENT",
                message=f"Duplicate image bitstream detected across {len(ids)} files: {ids}",
                target=ids[0],
                details={"duplicate_ids": ids, "sha256": h}
            ))

        return duplicates, issues

    def detect_cross_split_duplicates(
        self,
        split_records: Dict[str, List[ImageRecord]]
    ) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        seen_hashes: Dict[str, str] = {}  # sha256 -> split_name

        for split_name, recs in split_records.items():
            for rec in recs:
                if rec.sha256 in seen_hashes:
                    prior_split = seen_hashes[rec.sha256]
                    if prior_split != split_name:
                        issues.append(ValidationIssue(
                            severity=IssueSeverity.ERROR,
                            category="SPLIT_DATA_LEAKAGE_DUPLICATE",
                            message=(
                                f"Data Leakage Detected! Image '{rec.image_id}' in split '{split_name}' "
                                f"has identical SHA-256 bitstream to an image in split '{prior_split}'."
                            ),
                            target=rec.image_id,
                            details={
                                "sha256": rec.sha256,
                                "first_split": prior_split,
                                "conflicting_split": split_name
                            }
                        ))
                else:
                    seen_hashes[rec.sha256] = split_name

        return issues

