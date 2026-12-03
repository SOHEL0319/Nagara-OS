"""
CivicFix AI — EXP11-03 Data Models & Entities
Typed representations of bounding boxes, images, splits, and validation results.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Optional, Dict, Any
from .config import (
    MIN_BOX_DIMENSION,
    MIN_BOX_AREA,
    SCALE_BUCKET_SMALL,
    SCALE_BUCKET_MEDIUM,
    TARGET_CLASS_ID
)


class EmptyLabelClassification(str, Enum):
    """Distinguishes genuine negative samples from unannotated quarantined files."""
    CONFIRMED_NEGATIVE = "CONFIRMED_ZERO_DEFECT_NEGATIVE"
    UNANNOTATED_QUARANTINE = "UNANNOTATED_QUARANTINE_REJECTED"


class IssueSeverity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"


@dataclass
class ValidationIssue:
    severity: IssueSeverity
    category: str
    message: str
    target: str
    line_number: Optional[int] = None
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity.value,
            "category": self.category,
            "message": self.message,
            "target": self.target,
            "line_number": self.line_number,
            "details": self.details,
        }


@dataclass
class BoundingBox:
    class_id: int
    x_center: float
    y_center: float
    width: float
    height: float
    box_id: Optional[str] = None

    @property
    def x_min(self) -> float:
        return self.x_center - (self.width / 2.0)

    @property
    def y_min(self) -> float:
        return self.y_center - (self.height / 2.0)

    @property
    def x_max(self) -> float:
        return self.x_center + (self.width / 2.0)

    @property
    def y_max(self) -> float:
        return self.y_center + (self.height / 2.0)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height > 0 else 0.0

    @property
    def scale_category(self) -> str:
        if self.area < SCALE_BUCKET_SMALL:
            return "small"
        elif self.area < SCALE_BUCKET_MEDIUM:
            return "medium"
        return "large"

    def to_yolo_line(self) -> str:
        return f"{self.class_id} {self.x_center:.6f} {self.y_center:.6f} {self.width:.6f} {self.height:.6f}"


@dataclass
class ImageRecord:
    image_id: str
    image_path: Path
    sha256: str
    width: int
    height: int
    channels: int
    cluster_id: str
    label_path: Optional[Path] = None
    boxes: List[BoundingBox] = field(default_factory=list)
    is_empty_label: bool = False
    empty_label_classification: Optional[EmptyLabelClassification] = None
    assigned_split: Optional[str] = None
    c5_task_id: Optional[int] = None
    c6_review_id: Optional[int] = None
    c6_decision: Optional[str] = None
    provenance_verified: bool = False


@dataclass
class DatasetMetrics:
    total_images: int = 0
    total_boxes: int = 0
    box_counts_per_class: Dict[int, int] = field(default_factory=dict)
    scale_distribution: Dict[str, int] = field(default_factory=lambda: {"small": 0, "medium": 0, "large": 0})
    split_counts: Dict[str, Dict[str, int]] = field(default_factory=dict)
    cluster_counts: Dict[str, int] = field(default_factory=dict)
    empty_negative_images: int = 0
    unannotated_quarantine_images: int = 0


@dataclass
class ValidationReport:
    is_valid: bool
    mode: str
    issues: List[ValidationIssue] = field(default_factory=list)
    metrics: DatasetMetrics = field(default_factory=DatasetMetrics)
    safety_checks_passed: bool = False
    protected_baselines_verified: bool = False

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == IssueSeverity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == IssueSeverity.WARNING)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "mode": self.mode,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "safety_checks_passed": self.safety_checks_passed,
            "protected_baselines_verified": self.protected_baselines_verified,
            "metrics": {
                "total_images": self.metrics.total_images,
                "total_boxes": self.metrics.total_boxes,
                "scale_distribution": self.metrics.scale_distribution,
                "split_counts": self.metrics.split_counts,
                "empty_negatives": self.metrics.empty_negative_images,
                "unannotated_quarantined": self.metrics.unannotated_quarantine_images
            },
            "issues": [i.to_dict() for i in self.issues]
        }

