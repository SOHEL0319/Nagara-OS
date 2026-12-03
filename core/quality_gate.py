"""
CivicFix AI — Enhanced Image Quality Gate (Phase 5)
Provides granular, multi-point pre-inference validation:
1. Resolution Floor & Usability
2. Sharpness & Motion Blur Analysis (Laplacian Variance)
3. Luminance & Illuminance Balance
4. Exposure & Glare Analysis
5. Information Density & Scene Usability
"""

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional, Union, Tuple, Dict, Any
import numpy as np
from PIL import Image

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    cv2 = None
    HAS_CV2 = False


def _laplacian_var_fallback(gray: np.ndarray) -> float:
    g = gray.astype(np.float64)
    if g.shape[0] < 3 or g.shape[1] < 3:
        return 0.0
    lap = (-4.0 * g[1:-1, 1:-1]) + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MIN_DIMENSION = 256
RECOMMENDED_DIMENSION = 480
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25MB safety ceiling

BLUR_THRESHOLD_STRICT = 55.0     # Below this is unacceptable blur
BLUR_THRESHOLD_MARGINAL = 80.0   # Between 55 and 80 is acceptable but marginal

DARKNESS_THRESHOLD_STRICT = 22.0
DARKNESS_THRESHOLD_MARGINAL = 45.0

BRIGHTNESS_THRESHOLD_STRICT = 242.0
BRIGHTNESS_THRESHOLD_MARGINAL = 220.0

MIN_VARIANCE_EMPTY = 14.0
MIN_VARIANCE_MARGINAL = 18.0

@dataclass
class QualityAssessment:
    is_valid: bool
    status: str              # "PASSED" or "IMAGE_QUALITY_INSUFFICIENT"
    overall_verdict: str     # "GOOD", "ACCEPTABLE", or "NEEDS BETTER IMAGE"
    reason_code: Optional[str] = None
    user_message: str = "Image passed all quality checks."
    checks: Dict[str, Dict[str, Any]] = None
    metrics: Dict[str, Any] = None

    def to_dict(self):
        return asdict(self)

class ImageQualityGate:
    """Pre-inference validation gate evaluating resolution, blur, luminance, format,

    and scene usability with transparent checkmark breakdowns.
    """

    @staticmethod
    def assess_file(image_path: Union[str, Path]) -> Tuple[QualityAssessment, Optional[np.ndarray]]:
        path = Path(image_path)

        # 1. Existence check
        if not path.exists():
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="FILE_NOT_FOUND",
                user_message="The specified image file could not be found.",
                checks=ImageQualityGate._default_failed_checks("File could not be found.")
            ), None

        # 2. File size ceiling check
        file_size = path.stat().st_size
        if file_size == 0:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="EMPTY_FILE",
                user_message="The uploaded image file is empty (0 bytes). Please upload a valid image.",
                checks=ImageQualityGate._default_failed_checks("Empty 0-byte file.")
            ), None

        if file_size > MAX_FILE_SIZE_BYTES:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="FILE_TOO_LARGE",
                user_message=f"Image file exceeds maximum allowable size (25MB). Uploaded: {file_size / (1024*1024):.1f}MB.",
                checks=ImageQualityGate._default_failed_checks("File exceeds 25MB ceiling.")
            ), None

        # 3. Format / extension validation
        ext = path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="UNSUPPORTED_FORMAT",
                user_message=f"Unsupported image format '{ext}'. Supported formats: JPEG, PNG, WebP.",
                checks=ImageQualityGate._default_failed_checks(f"Unsupported extension {ext}")
            ), None

        # 4. Decoding check using PIL verify
        try:
            with Image.open(path) as pil_img:
                pil_img.verify()
        except Exception:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="CORRUPT_IMAGE",
                user_message="Image file appears corrupted or unreadable. Please upload an intact image.",
                checks=ImageQualityGate._default_failed_checks("Corrupt image bitstream.")
            ), None

        # Read image pixels (OpenCV when available, PIL+NumPy fallback for lightweight serverless builds)
        img_bgr = None
        if HAS_CV2:
            img_bgr = cv2.imread(str(path))
        else:
            try:
                with Image.open(path) as pil_rgb:
                    rgb = pil_rgb.convert("RGB")
                    img_bgr = np.array(rgb)[:, :, ::-1].copy()
            except Exception:
                img_bgr = None
        if img_bgr is None:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="DECODE_FAILED",
                user_message="Unable to decode image pixels. Please re-export or upload a valid JPEG/PNG.",
                checks=ImageQualityGate._default_failed_checks("Pixel decoding failed.")
            ), None

        return ImageQualityGate.assess_array(img_bgr)

    @staticmethod
    def assess_array(img_bgr: np.ndarray) -> Tuple[QualityAssessment, np.ndarray]:
        """Assesses an in-memory BGR numpy image array with detailed 5-point checks."""
        h, w = img_bgr.shape[:2]
        if HAS_CV2:
            if len(img_bgr.shape) == 3 and img_bgr.shape[2] == 3:
                gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
            elif len(img_bgr.shape) == 3 and img_bgr.shape[2] == 4:
                gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGRA2GRAY)
            else:
                gray = img_bgr
        else:
            if len(img_bgr.shape) == 3 and img_bgr.shape[2] >= 3:
                b = img_bgr[:, :, 0].astype(np.float64)
                g = img_bgr[:, :, 1].astype(np.float64)
                r = img_bgr[:, :, 2].astype(np.float64)
                gray = np.round(0.114 * b + 0.587 * g + 0.299 * r).clip(0, 255).astype(np.uint8)
            else:
                gray = img_bgr.astype(np.uint8) if img_bgr.dtype != np.uint8 else img_bgr

        if h >= 8 and w >= 8:
            scale = 512.0 / float(max(h, w))
            nw = max(8, int(round(w * scale)))
            nh = max(8, int(round(h * scale)))
            if HAS_CV2:
                gray_512 = cv2.resize(gray, (nw, nh), interpolation=cv2.INTER_LINEAR)
                laplacian_var = float(cv2.Laplacian(gray_512, cv2.CV_64F).var())
            else:
                gray_512 = np.array(Image.fromarray(gray).resize((nw, nh), Image.Resampling.BILINEAR))
                laplacian_var = _laplacian_var_fallback(gray_512)
        else:
            laplacian_var = 0.0

        mean_lum = float(np.mean(gray))
        std_lum = float(np.std(gray))
        near_black_ratio = float(np.mean(gray < 18))
        overexposed_ratio = float(np.mean(gray > 245))

        metrics = {
            "width": w,
            "height": h,
            "laplacian_variance": round(laplacian_var, 1),
            "mean_luminance": round(mean_lum, 1),
            "std_luminance": round(std_lum, 1)
        }

        # Detailed 5-Point Check Evaluations
        # 1. Resolution Check
        if w < MIN_DIMENSION or h < MIN_DIMENSION:
            res_passed = False
            res_status = "POOR"
            res_detail = f"{w}x{h} px (Min required: 256x256)"
        elif w < RECOMMENDED_DIMENSION or h < RECOMMENDED_DIMENSION:
            res_passed = True
            res_status = "ACCEPTABLE"
            res_detail = f"{w}x{h} px"
        else:
            res_passed = True
            res_status = "GOOD"
            res_detail = f"{w}x{h} px"

        # 2. Sharpness Check
        if laplacian_var < BLUR_THRESHOLD_STRICT:
            sharp_passed = False
            sharp_status = "BLURRY"
            sharp_detail = f"Score {laplacian_var:.1f} (Too blurry)"
        elif laplacian_var < BLUR_THRESHOLD_MARGINAL:
            sharp_passed = True
            sharp_status = "ACCEPTABLE"
            sharp_detail = f"Score {laplacian_var:.1f} (Moderate motion blur)"
        else:
            sharp_passed = True
            sharp_status = "GOOD"
            sharp_detail = f"Score {laplacian_var:.1f} (Sharp)"

        # 3. Lighting Check
        is_black_frame = (mean_lum < DARKNESS_THRESHOLD_STRICT or near_black_ratio > 0.92) and not (laplacian_var >= 1000.0 and std_lum >= 40.0)
        is_white_frame = (mean_lum > BRIGHTNESS_THRESHOLD_STRICT or overexposed_ratio > 0.92)
        if is_black_frame:
            light_passed = False
            light_status = "DARK"
            light_detail = f"Luminance {mean_lum:.1f} (Severe underexposure / near-black)"
        elif is_white_frame:
            light_passed = False
            light_status = "BRIGHT"
            light_detail = f"Luminance {mean_lum:.1f} (Severe overexposure / blown-out white)"
        elif mean_lum < DARKNESS_THRESHOLD_MARGINAL:
            light_passed = True
            light_status = "ACCEPTABLE"
            light_detail = f"Luminance {mean_lum:.1f} (Dim scene)"
        elif mean_lum > BRIGHTNESS_THRESHOLD_MARGINAL:
            light_passed = True
            light_status = "ACCEPTABLE"
            light_detail = f"Luminance {mean_lum:.1f} (High glare)"
        else:
            light_passed = True
            light_status = "GOOD"
            light_detail = f"Luminance {mean_lum:.1f} (Balanced)"

        # 4. Exposure Check
        if not light_passed:
            expo_passed = False
            expo_status = "UNEVEN"
            expo_detail = "Impaired exposure profile"
        elif std_lum < 15.0:
            expo_passed = True
            expo_status = "ACCEPTABLE"
            expo_detail = "Low dynamic contrast"
        else:
            expo_passed = True
            expo_status = "GOOD"
            expo_detail = "Balanced road contrast"

        # 5. Scene Usability / Information Density Check
        if std_lum < MIN_VARIANCE_EMPTY:
            scene_passed = False
            scene_status = "UNUSABLE"
            scene_detail = f"Std dev {std_lum:.1f} (Solid frame/blank lens)"
        elif std_lum < MIN_VARIANCE_MARGINAL:
            scene_passed = True
            scene_status = "ACCEPTABLE"
            scene_detail = f"Std dev {std_lum:.1f} (Sparse scene details)"
        else:
            scene_passed = True
            scene_status = "GOOD"
            scene_detail = "Sufficient pavement surface detail"

        checks = {
            "resolution": {"name": "Resolution", "status": res_status, "detail": res_detail, "passed": res_passed},
            "sharpness": {"name": "Sharpness", "status": sharp_status, "detail": sharp_detail, "passed": sharp_passed},
            "lighting": {"name": "Lighting", "status": light_status, "detail": light_detail, "passed": light_passed},
            "exposure": {"name": "Exposure", "status": expo_status, "detail": expo_detail, "passed": expo_passed},
            "scene_usability": {"name": "Scene Usability", "status": scene_status, "detail": scene_detail, "passed": scene_passed}
        }

        # Gate Evaluation
        if not res_passed:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="LOW_RESOLUTION",
                user_message="Image resolution is too low for reliable civic detection. Minimum required is 256x256.",
                checks=checks,
                metrics=metrics
            ), img_bgr

        if not scene_passed:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="EMPTY_OR_UNIFORM",
                user_message="Image lacks visual detail — solid single color, blank, or lens-covered frame. Please capture a clear road scene.",
                checks=checks,
                metrics=metrics
            ), img_bgr

        if not light_passed:
            reason = "EXTREME_DARKNESS" if light_status == "DARK" else "EXTREME_BRIGHTNESS"
            msg = (
                "Image too dark / black — severely underexposed frame. Please capture the road under adequate daylight or vehicle illumination."
                if reason == "EXTREME_DARKNESS"
                else "Image lacks visual detail — severely overexposed or blown-out white frame. Please capture with balanced lighting."
            )
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code=reason,
                user_message=msg,
                checks=checks,
                metrics=metrics
            ), img_bgr

        if not sharp_passed:
            return QualityAssessment(
                is_valid=False,
                status="IMAGE_QUALITY_INSUFFICIENT",
                overall_verdict="NEEDS BETTER IMAGE",
                reason_code="EXCESSIVE_BLUR",
                user_message="Image too blurry for reliable surface detection. Please hold the camera steady and upload a sharper road photo.",
                checks=checks,
                metrics=metrics
            ), img_bgr

        # Quality Passed (Determine overall verdict: GOOD vs ACCEPTABLE)
        all_good = all(c["status"] == "GOOD" for c in checks.values())
        overall_verdict = "GOOD" if all_good else "ACCEPTABLE"

        return QualityAssessment(
            is_valid=True,
            status="PASSED",
            overall_verdict=overall_verdict,
            reason_code=None,
            user_message="Image quality passed all pre-inference checks.",
            checks=checks,
            metrics=metrics
        ), img_bgr

    @staticmethod
    def _default_failed_checks(error_detail: str) -> Dict[str, Dict[str, Any]]:
        return {
            "resolution": {"name": "Resolution", "status": "FAIL", "detail": error_detail, "passed": False},
            "sharpness": {"name": "Sharpness", "status": "FAIL", "detail": error_detail, "passed": False},
            "lighting": {"name": "Lighting", "status": "FAIL", "detail": error_detail, "passed": False},
            "exposure": {"name": "Exposure", "status": "FAIL", "detail": error_detail, "passed": False},
            "scene_usability": {"name": "Scene Usability", "status": "FAIL", "detail": error_detail, "passed": False}
        }
