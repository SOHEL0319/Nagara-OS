"""
CivicFix AI — EXP11-03 YOLO Label Syntax & Geometry Validator
Validates class IDs, normalized coordinate ranges, non-zero areas, and frame containment.
"""

import math
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
from ..config import (
    TARGET_CLASS_ID,
    MIN_BOX_DIMENSION,
    MIN_BOX_AREA,
)
from ..models import BoundingBox, ValidationIssue, IssueSeverity, ImageRecord


class YOLOLabelValidator:
    """Validates YOLOv8 single-line annotation syntax and strict geometric box invariants."""

    def __init__(self, target_class_id: int = TARGET_CLASS_ID):
        self.target_class_id = target_class_id

    def validate_label_file(
        self,
        label_path: Path,
        image_record: Optional[ImageRecord] = None
    ) -> Tuple[List[BoundingBox], List[ValidationIssue]]:
        boxes: List[BoundingBox] = []
        issues: List[ValidationIssue] = []

        if not label_path.is_file():
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="YOLO_LABEL_NOT_FOUND",
                message=f"Label file not found: {label_path}",
                target=str(label_path)
            ))
            return boxes, issues

        content = label_path.read_text(encoding="utf-8").strip()
        if not content:
            # Empty file - handled by EmptyLabelClassifier
            return boxes, issues

        lines = content.splitlines()
        for line_no, raw_line in enumerate(lines, 1):
            line = raw_line.strip()
            if not line:
                continue

            parts = line.split()
            if len(parts) != 5:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_INVALID_TOKEN_COUNT",
                    message=f"Line {line_no} has {len(parts)} tokens; exactly 5 required (class xc yc w h).",
                    target=str(label_path),
                    line_number=line_no,
                    details={"raw_line": line}
                ))
                continue

            # Class ID parsing
            try:
                class_id_val = int(parts[0])
            except ValueError:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_INVALID_CLASS_ID_FORMAT",
                    message=f"Line {line_no}: Class ID '{parts[0]}' is not a valid integer.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            if class_id_val != self.target_class_id:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_INVALID_CLASS_ID",
                    message=f"Line {line_no}: Class ID {class_id_val} does not match required single-class {self.target_class_id} (pothole).",
                    target=str(label_path),
                    line_number=line_no,
                    details={"expected_class": self.target_class_id, "found_class": class_id_val}
                ))
                continue

            # Coordinate parsing
            try:
                xc, yc, w, h = map(float, parts[1:5])
            except ValueError:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_INVALID_COORDINATE_FORMAT",
                    message=f"Line {line_no}: Coordinates contain non-numeric values.",
                    target=str(label_path),
                    line_number=line_no,
                    details={"coords": parts[1:5]}
                ))
                continue

            # Finiteness check
            if not (math.isfinite(xc) and math.isfinite(yc) and math.isfinite(w) and math.isfinite(h)):
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_NON_FINITE_COORDINATE",
                    message=f"Line {line_no}: Coordinates contain NaN or infinite values.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            # Normalized coordinate bounds check: (0.0, 1.0]
            if not (0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0):
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_OUT_OF_BOUNDS_CENTER",
                    message=f"Line {line_no}: Center coordinates ({xc}, {yc}) outside normalized [0, 1] range.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            # Dimension checks
            if w <= 0.0 or h <= 0.0:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_ZERO_OR_NEGATIVE_DIMENSION",
                    message=f"Line {line_no}: Width ({w}) or Height ({h}) is zero or negative.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            if w < MIN_BOX_DIMENSION or h < MIN_BOX_DIMENSION:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_SUB_MINIMUM_DIMENSION",
                    message=f"Line {line_no}: Box dimension (w={w:.4f}, h={h:.4f}) below minimum {MIN_BOX_DIMENSION}.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            area = w * h
            if area < MIN_BOX_AREA:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_DEGENERATE_BOX_AREA",
                    message=f"Line {line_no}: Box area {area:.6f} below threshold {MIN_BOX_AREA}.",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            # Containment bounds check
            x_min = xc - (w / 2.0)
            x_max = xc + (w / 2.0)
            y_min = yc - (h / 2.0)
            y_max = yc + (h / 2.0)

            # Tolerance for floating point precision: 1e-5
            tol = 1e-4
            if x_min < -tol or y_min < -tol or x_max > (1.0 + tol) or y_max > (1.0 + tol):
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="YOLO_BOUNDING_BOX_EXTERIOR",
                    message=f"Line {line_no}: Box bounds [{x_min:.4f}, {y_min:.4f}, {x_max:.4f}, {y_max:.4f}] extend beyond canvas boundary [0, 1].",
                    target=str(label_path),
                    line_number=line_no
                ))
                continue

            box = BoundingBox(
                class_id=class_id_val,
                x_center=xc,
                y_center=yc,
                width=w,
                height=h,
                box_id=f"{label_path.stem}_{line_no}"
            )
            boxes.append(box)

        return boxes, issues

    def validate_class_distribution(self, boxes: List[BoundingBox]) -> Dict[str, Any]:
        """Calculates distribution statistics and scale proportions across a collection of boxes."""
        scale_dist = {"small": 0, "medium": 0, "large": 0}
        aspect_ratios = []

        for b in boxes:
            scale_dist[b.scale_category] += 1
            aspect_ratios.append(b.aspect_ratio)

        avg_ar = sum(aspect_ratios) / len(aspect_ratios) if aspect_ratios else 0.0

        return {
            "total_boxes": len(boxes),
            "scale_distribution": scale_dist,
            "average_aspect_ratio": round(avg_ar, 4),
        }

