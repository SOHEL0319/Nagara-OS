"""
CivicFix AI — EXP11-03 Image Integrity Validator
Multi-layer verification using Pillow container inspection, OpenCV decoding, and dimension checks.
"""

import hashlib
from pathlib import Path
from typing import Tuple, Optional, List
from PIL import Image
import cv2

from ..config import ALLOWED_IMAGE_EXTENSIONS
from ..models import ImageRecord, ValidationIssue, IssueSeverity
from .safety_guard import SafetyGuard


class ImageIntegrityValidator:
    """Validates image decodability, pixel channels, dimension boundaries, and corruptions."""

    def __init__(self, safety_guard: Optional[SafetyGuard] = None):
        self.safety_guard = safety_guard or SafetyGuard()

    def validate_image(
        self,
        image_path: Path,
        cluster_id: str = "cluster_default"
    ) -> Tuple[Optional[ImageRecord], List[ValidationIssue]]:
        issues: List[ValidationIssue] = []

        if not image_path.is_file():
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_FILE_NOT_FOUND",
                message=f"Image file does not exist: {image_path}",
                target=str(image_path)
            ))
            return None, issues

        # Check extension
        ext = image_path.suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_UNSUPPORTED_EXTENSION",
                message=f"Unsupported image extension '{ext}'. Allowed: {ALLOWED_IMAGE_EXTENSIONS}",
                target=str(image_path)
            ))
            return None, issues

        # Check file size
        file_size = image_path.stat().st_size
        if file_size == 0:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_ZERO_BYTE_CORRUPTION",
                message=f"Image file is empty (0 bytes): {image_path}",
                target=str(image_path)
            ))
            return None, issues

        # Compute SHA-256
        h = hashlib.sha256()
        with open(image_path, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        img_sha256 = h.hexdigest().upper()

        # Screen against holdouts
        holdout_issue = self.safety_guard.screen_file_hash(img_sha256, image_path.name)
        if holdout_issue:
            issues.append(holdout_issue)
            return None, issues

        # Pillow container verification
        width, height = 0, 0
        try:
            with Image.open(image_path) as pil_img:
                pil_img.verify()
                # Reopen to read dimensions after verify()
            with Image.open(image_path) as pil_img:
                width, height = pil_img.size
                img_format = pil_img.format
        except Exception as e:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_PILLOW_CONTAINER_CORRUPT",
                message=f"Pillow failed to parse image header/container: {e}",
                target=str(image_path)
            ))
            return None, issues

        # OpenCV bitstream decode verification
        try:
            cv_img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
            if cv_img is None:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="IMAGE_CV2_DECODE_FAILED",
                    message=f"OpenCV failed to decode image bitstream: {image_path}",
                    target=str(image_path)
                ))
                return None, issues

            cv_h, cv_w, cv_c = cv_img.shape
            if cv_w != width or cv_h != height:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.WARNING,
                    category="IMAGE_DIMENSION_MISMATCH",
                    message=f"Pillow dimensions ({width}x{height}) differ from OpenCV ({cv_w}x{cv_h})",
                    target=str(image_path)
                ))

            channels = cv_c
        except Exception as e:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_CV2_EXCEPTION",
                message=f"Exception decoding image with OpenCV: {e}",
                target=str(image_path)
            ))
            return None, issues

        # Dimension sanity checks
        if width < 320 or height < 320:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_RESOLUTION_TOO_LOW",
                message=f"Image resolution {width}x{height} is below minimum required 320x320.",
                target=str(image_path)
            ))
            return None, issues

        if channels != 3:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="IMAGE_CHANNELS_INVALID",
                message=f"Expected 3 color channels (RGB/BGR), found {channels}.",
                target=str(image_path)
            ))
            return None, issues

        record = ImageRecord(
            image_id=image_path.stem,
            image_path=image_path,
            sha256=img_sha256,
            width=width,
            height=height,
            channels=channels,
            cluster_id=cluster_id
        )

        return record, issues

