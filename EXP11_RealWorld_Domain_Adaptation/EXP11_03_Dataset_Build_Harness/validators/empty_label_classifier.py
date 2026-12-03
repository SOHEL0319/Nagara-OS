"""
CivicFix AI — EXP11-03 Empty-Label Classifier
Distinguishes verified negative pavement examples from unannotated quarantined files.
"""

from pathlib import Path
from typing import Tuple, List, Set, Optional
from ..models import (
    EmptyLabelClassification,
    ImageRecord,
    ValidationIssue,
    IssueSeverity
)


class EmptyLabelClassifier:
    """
    Guarantees that 0-byte label files are never blindly ingested as negative training examples.
    A 0-byte file from a quarantined campaign path is an unexported task, NOT a negative example.
    Only images with explicit certified zero-defect provenance qualify as valid negatives.
    """

    def __init__(self, certified_negative_ids: Optional[Set[str]] = None):
        self.certified_negative_ids = certified_negative_ids or set()

    def register_certified_negative(self, image_id: str) -> None:
        self.certified_negative_ids.add(image_id)

    def classify_empty_label(
        self,
        label_path: Path,
        image_record: ImageRecord
    ) -> Tuple[EmptyLabelClassification, List[ValidationIssue]]:
        issues: List[ValidationIssue] = []

        is_certified = (
            image_record.image_id in self.certified_negative_ids or
            image_record.empty_label_classification == EmptyLabelClassification.CONFIRMED_NEGATIVE
        )

        if is_certified:
            image_record.is_empty_label = True
            image_record.empty_label_classification = EmptyLabelClassification.CONFIRMED_NEGATIVE
            return EmptyLabelClassification.CONFIRMED_NEGATIVE, issues

        # Uncertified empty label: Reject as unannotated quarantine breach
        image_record.is_empty_label = True
        image_record.empty_label_classification = EmptyLabelClassification.UNANNOTATED_QUARANTINE

        issues.append(ValidationIssue(
            severity=IssueSeverity.ERROR,
            category="EMPTY_LABEL_QUARANTINE_REJECTION",
            message=(
                f"Image '{image_record.image_id}' has an empty label file '{label_path.name}' "
                "without certified zero-defect negative provenance. Quarantined unannotated images "
                "cannot be used as negative training examples as this would poison model detection."
            ),
            target=str(label_path),
            details={"image_id": image_record.image_id}
        ))

        return EmptyLabelClassification.UNANNOTATED_QUARANTINE, issues

