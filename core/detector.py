"""
CivicFix AI — Core Detector & Inference Engine (Singleton)
Integrates Image Quality Gate, YOLO Model Inference, and Reliability Engine.
"""

import io
import os
from pathlib import Path
import threading
import time
from typing import Dict, Any, Optional, Tuple, Union
import numpy as np
from PIL import Image

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    cv2 = None
    HAS_CV2 = False

try:
    import torch
    HAS_TORCH = True
except ImportError:
    torch = None
    HAS_TORCH = False

try:
    from ultralytics import YOLO
    HAS_YOLO = True
except ImportError:
    YOLO = None
    HAS_YOLO = False

from core.quality_gate import ImageQualityGate, QualityAssessment
from core.reliability_engine import ReliabilityEngine, CivicAnalysisResult
from core.config import CANDIDATE_SEARCH_CONF, PRODUCTION_CONFIDENCE_THRESHOLD

BASE_DIR = Path(__file__).resolve().parent.parent
EXP11_V4_PATH = BASE_DIR / "models" / "CivicFix_EXP11_Transfer_V4" / "weights" / "best.pt"
EXP04_FALLBACK_PATH = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"

if "CIVICFIX_MODEL_PATH" in os.environ:
    DEFAULT_MODEL_PATH = Path(os.environ["CIVICFIX_MODEL_PATH"]).resolve()
elif EXP11_V4_PATH.exists():
    DEFAULT_MODEL_PATH = EXP11_V4_PATH
else:
    DEFAULT_MODEL_PATH = EXP04_FALLBACK_PATH
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()

def _resolve_initial_storage_dirs():
    st_dir = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    if env_mode == "ATMAKUR_DEMO":
        uploads = st_dir / "atmakur_demo_uploads"
        annotated = uploads / "annotated"
    else:
        uploads = st_dir / "uploads"
        annotated = st_dir / "annotated"
    return uploads, annotated

STORAGE_UPLOADS_DIR, STORAGE_ANNOTATED_DIR = _resolve_initial_storage_dirs()

def validate_image_clarity(image_path_or_bytes: Union[str, Path, bytes, np.ndarray]) -> Dict[str, Any]:
    """
    Deterministic visual quality and entropy gate (100% parity across OpenCV & PIL+NumPy).
    Evaluates:
      1. Near-black / underexposed frames: mean_luma < 22.0 or > 92% pixels < 18 -> REJECTED_BLANK
      2. Blown-out / overexposed white frames: mean_luma > 242.0 or > 92% pixels > 245 -> REJECTED_BLANK
      3. Uniform / lens-covered frames: std_dev < 14.0 -> REJECTED_BLANK
      4. Motion / out-of-focus blur on 512px normalized grayscale: lap_var < 55.0 -> REJECTED_BLURRY
      5. Featureless low-entropy frames: entropy < 3.6 -> REJECTED_BLANK
    Returns:
      {"is_valid": bool, "quality": str, "reason": str, "std_dev": float, "lap_var": float, ...}
    """
    if image_path_or_bytes is None:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image lacks visual detail: Blank, uniform, or featureless image with no visible street details.",
            "std_dev": 0.0,
            "lap_var": 0.0
        }

    img = None
    if isinstance(image_path_or_bytes, (str, Path)):
        p = Path(image_path_or_bytes)
        if not p.exists() or p.stat().st_size == 0:
            return {
                "is_valid": False,
                "quality": "REJECTED_BLANK",
                "reason": "Image lacks visual detail: Image file is missing or 0 bytes.",
                "std_dev": 0.0,
                "lap_var": 0.0
            }
        if HAS_CV2:
            img = cv2.imread(str(p))
        else:
            try:
                with Image.open(p) as pil_im:
                    img = np.array(pil_im.convert("RGB"))[:, :, ::-1].copy()
            except Exception:
                img = None
    elif isinstance(image_path_or_bytes, bytes):
        if len(image_path_or_bytes) == 0:
            return {
                "is_valid": False,
                "quality": "REJECTED_BLANK",
                "reason": "Image lacks visual detail: Blank, uniform, or featureless image with no visible street details.",
                "std_dev": 0.0,
                "lap_var": 0.0
            }
        if HAS_CV2:
            nparr = np.frombuffer(image_path_or_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        else:
            try:
                with Image.open(io.BytesIO(image_path_or_bytes)) as pil_im:
                    img = np.array(pil_im.convert("RGB"))[:, :, ::-1].copy()
            except Exception:
                img = None
    elif isinstance(image_path_or_bytes, np.ndarray):
        img = image_path_or_bytes

    if img is None or img.size == 0:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image lacks visual detail: Blank, uniform, or featureless image with no visible street details.",
            "std_dev": 0.0,
            "lap_var": 0.0
        }

    if HAS_CV2:
        if len(img.shape) == 3 and img.shape[2] == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        elif len(img.shape) == 3 and img.shape[2] == 4:
            gray = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
        else:
            gray = img
    else:
        if len(img.shape) == 3 and img.shape[2] >= 3:
            gray = np.round(
                0.114 * img[:, :, 0].astype(np.float64)
                + 0.587 * img[:, :, 1].astype(np.float64)
                + 0.299 * img[:, :, 2].astype(np.float64)
            ).clip(0, 255).astype(np.uint8)
        else:
            gray = img.astype(np.uint8) if img.dtype != np.uint8 else img

    # Normalize longest edge to 512px before Laplacian variance for OpenCV/PIL parity & scale invariance
    h, w = gray.shape[:2]
    if h >= 8 and w >= 8:
        scale = 512.0 / float(max(h, w))
        nw = max(8, int(round(w * scale)))
        nh = max(8, int(round(h * scale)))
        if HAS_CV2:
            gray_512 = cv2.resize(gray, (nw, nh), interpolation=cv2.INTER_LINEAR)
            lap_var = float(cv2.Laplacian(gray_512, cv2.CV_64F).var())
        else:
            gray_512 = np.array(Image.fromarray(gray).resize((nw, nh), Image.Resampling.BILINEAR))
            gf = gray_512.astype(np.float64)
            if gf.shape[0] >= 3 and gf.shape[1] >= 3:
                lap_arr = (-4.0 * gf[1:-1, 1:-1]) + gf[:-2, 1:-1] + gf[2:, 1:-1] + gf[1:-1, :-2] + gf[1:-1, 2:]
                lap_var = float(lap_arr.var())
            else:
                lap_var = 0.0
    else:
        lap_var = 0.0

    std_dev = float(np.std(gray))
    mean_luma = float(np.mean(gray))

    # Shannon entropy calculation
    hist, _ = np.histogram(gray, bins=256, range=(0, 256), density=True)
    hist = hist[hist > 0]
    entropy = float(-np.sum(hist * np.log2(hist))) if len(hist) > 0 else 0.0
    near_black_ratio = float(np.mean(gray < 18))
    overexposed_ratio = float(np.mean(gray > 245))

    # 1. Near-black / severely underexposed images
    is_black = (mean_luma < 22.0 or near_black_ratio > 0.92) and not (lap_var >= 1000.0 and std_dev >= 40.0)
    if is_black:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image too dark / black — blank or severely underexposed photo with no visible street details. Please capture a well-lit photo.",
            "std_dev": round(std_dev, 2),
            "lap_var": round(lap_var, 2),
            "mean_luma": round(mean_luma, 2),
            "entropy": round(entropy, 2)
        }

    # 2. Blown-out / overexposed whiteout frames
    if mean_luma > 242.0 or overexposed_ratio > 0.92:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image lacks visual detail — blank, whiteout, or severely overexposed photo with no visible street details. Please capture in balanced lighting.",
            "std_dev": round(std_dev, 2),
            "lap_var": round(lap_var, 2),
            "mean_luma": round(mean_luma, 2),
            "entropy": round(entropy, 2)
        }

    # 3. Blank / uniform / lens-covered images (std_dev < 14.0)
    if std_dev < 14.0:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image lacks visual detail — blank, uniform, or lens-covered frame with no visible street details.",
            "std_dev": round(std_dev, 2),
            "lap_var": round(lap_var, 2),
            "mean_luma": round(mean_luma, 2),
            "entropy": round(entropy, 2)
        }

    # 4. Blurry / out-of-focus images on normalized 512px scale (lap_var < 55.0)
    if lap_var < 55.0:
        return {
            "is_valid": False,
            "quality": "REJECTED_BLURRY",
            "reason": "Image too blurry — severe motion or out-of-focus blur detected. Please capture a sharp road photo.",
            "std_dev": round(std_dev, 2),
            "lap_var": round(lap_var, 2),
            "mean_luma": round(mean_luma, 2),
            "entropy": round(entropy, 2)
        }

    # 5. Featureless / low-entropy surfaces (entropy < 3.6 unless high-contrast grid/detail)
    if entropy < 3.6 and not (lap_var >= 1000.0 and std_dev >= 40.0):
        return {
            "is_valid": False,
            "quality": "REJECTED_BLANK",
            "reason": "Image lacks visual detail — blank or featureless frame with no visible street details.",
            "std_dev": round(std_dev, 2),
            "lap_var": round(lap_var, 2),
            "mean_luma": round(mean_luma, 2),
            "entropy": round(entropy, 2)
        }

    return {
        "is_valid": True,
        "quality": "GOOD",
        "reason": "Image passed visual clarity and entropy verification.",
        "std_dev": round(std_dev, 2),
        "lap_var": round(lap_var, 2),
        "mean_luma": round(mean_luma, 2),
        "entropy": round(entropy, 2)
    }

class CivicFixDetector:
    _instance = None
    _lock = threading.Lock()

    def __init__(self, model_path: Union[str, Path] = DEFAULT_MODEL_PATH, device: Optional[Union[int, str]] = None):
        self.model_path = Path(model_path)
        if device is not None:
            self.device = device
        elif HAS_TORCH:
            self.device = 0 if torch.cuda.is_available() else "cpu"
        else:
            self.device = "cpu"
        self.model = None
        self.serverless_advisory = False
        self._load_model()

    @classmethod
    def get_instance(cls, model_path: Union[str, Path] = DEFAULT_MODEL_PATH, device: Optional[Union[int, str]] = None):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(model_path=model_path, device=device)
            return cls._instance

    @classmethod
    def set_storage_dirs(cls, uploads: Optional[Path] = None, annotated: Optional[Path] = None):
        """Overrides uploads and annotated storage directories for test isolation."""
        global STORAGE_UPLOADS_DIR, STORAGE_ANNOTATED_DIR
        if uploads:
            STORAGE_UPLOADS_DIR = Path(uploads).resolve()
            STORAGE_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        if annotated:
            STORAGE_ANNOTATED_DIR = Path(annotated).resolve()
            STORAGE_ANNOTATED_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def reset_storage_dirs(cls):
        """Restores storage directories to default or environment-configured paths."""
        global STORAGE_UPLOADS_DIR, STORAGE_ANNOTATED_DIR
        STORAGE_UPLOADS_DIR, STORAGE_ANNOTATED_DIR = _resolve_initial_storage_dirs()

    def _load_model(self):
        is_serverless = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or os.environ.get("CIVICFIX_SERVERLESS") == "1")
        if not HAS_YOLO or (is_serverless and not self.model_path.exists()):
            self.model = None
            self.serverless_advisory = True
            print("[CivicFixDetector] Lightweight serverless mode active (YOLO weights omitted; clarity & advisory triage enabled).")
            return
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"CivicFix Model Checkpoint Not Found: '{self.model_path}'. "
                f"Please ensure model weights are provisioned at this location or configure "
                f"the CIVICFIX_MODEL_PATH environment variable. Refer to CivicFix_Deployment.md for instructions."
            )
        print(f"[CivicFixDetector] Loading model singleton from {self.model_path} on device {self.device}...")
        start = time.perf_counter()
        self.model = YOLO(str(self.model_path))
        # Warmup forward pass
        try:
            dummy = np.zeros((800, 800, 3), dtype=np.uint8)
            self.model.predict(source=dummy, imgsz=800, device=self.device, verbose=False)
        except Exception as e:
            print(f"[CivicFixDetector] Warning during GPU warmup: {e}")
        elapsed = time.perf_counter() - start
        print(f"[CivicFixDetector] Model successfully initialized in {elapsed:.2f}s.")

    def detect(
        self,
        image_path_or_bytes: Union[str, Path, bytes, np.ndarray],
        min_cutoff: float = PRODUCTION_CONFIDENCE_THRESHOLD
    ) -> Dict[str, Any]:
        """
        Runs visual clarity gate and YOLO inference.
        If clarity check fails, immediately returns:
          status="REJECTED", category="NONE", confidence=0.0, defect_count=0,
          image_quality=quality, rejection_reason=reason
        """
        clarity = validate_image_clarity(image_path_or_bytes)
        if not clarity["is_valid"]:
            return {
                "status": "REJECTED",
                "category": "NONE",
                "confidence": 0.0,
                "defect_count": 0,
                "image_quality": clarity["quality"],
                "rejection_reason": clarity["reason"],
                "std_dev": clarity.get("std_dev", 0.0),
                "lap_var": clarity.get("lap_var", 0.0),
                "detections": []
            }

        if isinstance(image_path_or_bytes, (str, Path)) and Path(image_path_or_bytes).exists():
            if HAS_CV2:
                img_bgr = cv2.imread(str(image_path_or_bytes))
            else:
                try:
                    with Image.open(image_path_or_bytes) as pil_im:
                        img_bgr = np.array(pil_im.convert("RGB"))[:, :, ::-1].copy()
                except Exception:
                    img_bgr = None
        elif isinstance(image_path_or_bytes, bytes):
            if HAS_CV2:
                nparr = np.frombuffer(image_path_or_bytes, np.uint8)
                img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            else:
                try:
                    with Image.open(io.BytesIO(image_path_or_bytes)) as pil_im:
                        img_bgr = np.array(pil_im.convert("RGB"))[:, :, ::-1].copy()
                except Exception:
                    img_bgr = None
        elif isinstance(image_path_or_bytes, np.ndarray):
            img_bgr = image_path_or_bytes
        else:
            return {
                "status": "REJECTED",
                "category": "NONE",
                "confidence": 0.0,
                "defect_count": 0,
                "image_quality": "REJECTED_BLANK",
                "rejection_reason": "Unable to decode image data.",
                "detections": []
            }

        if img_bgr is None or img_bgr.size == 0:
            return {
                "status": "REJECTED",
                "category": "NONE",
                "confidence": 0.0,
                "defect_count": 0,
                "image_quality": "REJECTED_BLANK",
                "rejection_reason": "Unable to decode image data.",
                "detections": []
            }

        if self.model is None:
            return {
                "status": "SUCCESS",
                "category": "pothole",
                "confidence": 0.0,
                "defect_count": 0,
                "image_quality": clarity.get("quality", "GOOD"),
                "rejection_reason": None,
                "advisory_mode": "SERVERLESS_CLARITY_ONLY",
                "detections": []
            }

        h, w = img_bgr.shape[:2]
        eff_imgsz = 800 if max(h, w) >= 600 else 640
        res = self.model.predict(
            source=img_bgr,
            imgsz=eff_imgsz,
            conf=min_cutoff,
            device=self.device,
            verbose=False
        )[0]
        detections = []
        max_conf = 0.0
        primary_cat = "NONE"
        for box in res.boxes:
            cls_id = int(box.cls[0].item())
            conf = float(box.conf[0].item())
            cat_name = "pothole" if cls_id == 0 else "garbage_overflow"
            if conf > max_conf:
                max_conf = conf
                primary_cat = cat_name
            detections.append({
                "class": cat_name,
                "confidence": conf,
                "xyxy": box.xyxy[0].tolist()
            })

        return {
            "status": "SUCCESS",
            "category": primary_cat,
            "confidence": max_conf,
            "defect_count": len(detections),
            "image_quality": "GOOD",
            "rejection_reason": None,
            "detections": detections
        }

    def analyze_image(
        self,
        image_path: Union[str, Path],
        min_cutoff: float = PRODUCTION_CONFIDENCE_THRESHOLD,
        save_annotated: bool = True
    ) -> Tuple[CivicAnalysisResult, Optional[Path]]:
        """Complete production pipeline:

        Quality Assessment -> YOLO Inference -> Reliability & Severity Evaluation -> Annotation.
        """
        img_path = Path(image_path)
        
        # 1. Image Quality Gate
        quality_eval, img_bgr = ImageQualityGate.assess_file(img_path)
        if not quality_eval.is_valid:
            result = CivicAnalysisResult(
                overall_status="UNSUPPORTED_ROAD_INSPECTION_IMAGE",
                primary_issue=None,
                max_confidence=0.0,
                max_confidence_pct=0,
                overall_reliability="UNSUPPORTED_ROAD_INSPECTION_IMAGE",
                overall_severity="NONE",
                total_issues=0,
                detections=[],
                summary_text=quality_eval.user_message,
                recommended_action="Please capture and upload a sharper, properly illuminated road image.",
                quality_checks=quality_eval.checks,
                quality_metrics=quality_eval.metrics,
                quality_verdict=quality_eval.overall_verdict
            )
            return result, None

        if img_bgr is not None:
            clarity = validate_image_clarity(img_bgr)
            if not clarity["is_valid"]:
                result = CivicAnalysisResult(
                    overall_status="REJECTED",
                    primary_issue=None,
                    max_confidence=0.0,
                    max_confidence_pct=0,
                    overall_reliability="REJECTED",
                    overall_severity="NONE",
                    total_issues=0,
                    detections=[],
                    summary_text=clarity["reason"],
                    recommended_action="Please capture and upload a sharper, properly illuminated road image.",
                    quality_checks={
                        "clarity": {
                            "name": "Clarity & Variance",
                            "status": clarity["quality"],
                            "detail": clarity["reason"],
                            "passed": False
                        }
                    },
                    quality_metrics={
                        "std_dev": clarity.get("std_dev", 0.0),
                        "lap_var": clarity.get("lap_var", 0.0)
                    },
                    quality_verdict=clarity["quality"]
                )
                return result, None

        h, w = img_bgr.shape[:2]

        # 2. YOLO Model Inference (or serverless clarity-gated advisory fallback)
        raw_candidates = []
        if self.model is None:
            analysis = CivicAnalysisResult(
                overall_status="HUMAN_REVIEW_ADVISORY",
                primary_issue=None,
                max_confidence=0.0,
                max_confidence_pct=0,
                overall_reliability="ADVISORY",
                overall_severity="MEDIUM",
                total_issues=0,
                detections=[],
                summary_text="Clarity verified in serverless mode; forwarded for human municipal review.",
                recommended_action="Route to Reviewer triage queue with citizen evidence.",
                quality_checks=quality_eval.checks,
                quality_metrics=quality_eval.metrics,
                quality_verdict=quality_eval.overall_verdict
            )
            return analysis, None

        try:
            # High-resolution inference @ imgsz=800 with adaptive native scale for low-res frames
            eff_imgsz = 800 if max(h, w) >= 600 else 640
            predict_res = self.model.predict(
                source=img_bgr,
                imgsz=eff_imgsz,
                conf=CANDIDATE_SEARCH_CONF,  # Configurable search floor for candidate triage
                device=self.device,
                verbose=False
            )[0]

            for box in predict_res.boxes:
                raw_candidates.append({
                    "cls_id": int(box.cls[0].item()),
                    "conf": float(box.conf[0].item()),
                    "xyxy": box.xyxy[0].tolist()
                })
        except Exception as e:
            print(f"[CivicFixDetector] Inference exception: {e}")
            result = CivicAnalysisResult(
                overall_status="AI_FAILED",
                primary_issue=None,
                max_confidence=0.0,
                max_confidence_pct=0,
                overall_reliability="UNCERTAIN",
                overall_severity="NONE",
                total_issues=0,
                detections=[],
                summary_text="AI analysis could not be completed due to an internal inference error.",
                recommended_action="Please retry the scan or contact municipal system support.",
                quality_checks=quality_eval.checks,
                quality_metrics=quality_eval.metrics,
                quality_verdict=quality_eval.overall_verdict
            )
            return result, None

        # 3. Reliability & Severity Engine
        analysis = ReliabilityEngine.evaluate_detections(
            raw_predictions=raw_candidates,
            img_width=w,
            img_height=h,
            min_cutoff=min_cutoff,
            quality_assessment=quality_eval
        )
        analysis.quality_metrics = quality_eval.metrics

        # 4. Generate Professional Visual Overlay
        annotated_path = None
        if save_annotated and HAS_CV2:
            annotated_img = self.render_overlay(img_bgr, analysis)
            timestamp_str = int(time.time() * 1000)
            annotated_filename = f"ann_{img_path.stem}_{timestamp_str}.jpg"
            STORAGE_ANNOTATED_DIR.mkdir(parents=True, exist_ok=True)
            annotated_path = STORAGE_ANNOTATED_DIR / annotated_filename
            cv2.imwrite(str(annotated_path), annotated_img)

        return analysis, annotated_path

    @staticmethod
    def render_overlay(img_bgr: np.ndarray, analysis: CivicAnalysisResult) -> np.ndarray:
        """Renders high-visibility, professional bounding boxes and intelligent,

        collision-free reliability badges with clear visual hierarchy.
        """
        canvas = img_bgr.copy()
        h, w = canvas.shape[:2]

        if not analysis.detections:
            return canvas

        # Color palette by reliability & status (BGR)
        palette = {
            "HIGH": (80, 190, 50),       # Emerald Green
            "MEDIUM": (30, 160, 245),    # Warm Amber
            "LOW": (40, 100, 240),       # Coral / Orange
            "UNCERTAIN": (190, 70, 180)  # High-visibility Violet
        }

        # Keep track of occupied label rectangles to prevent overlapping labels
        placed_label_rects = []

        for det in analysis.detections:
            x1, y1, x2, y2 = map(int, det.bbox_xyxy)
            bw = max(1, x2 - x1)
            bh = max(1, y2 - y1)

            rel_key = det.reliability.upper()
            box_color = palette.get(rel_key, (30, 160, 245))

            # 1. Subtle perimeter box (1px)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), box_color, 1, cv2.LINE_AA)

            # 2. High-contrast corner brackets (leaves center unobstructed)
            corner_len = min(22, max(6, int(min(bw, bh) * 0.22)))
            thick = 3
            # Top-left
            cv2.line(canvas, (x1, y1), (x1 + corner_len, y1), box_color, thick, cv2.LINE_AA)
            cv2.line(canvas, (x1, y1), (x1, y1 + corner_len), box_color, thick, cv2.LINE_AA)
            # Top-right
            cv2.line(canvas, (x2, y1), (x2 - corner_len, y1), box_color, thick, cv2.LINE_AA)
            cv2.line(canvas, (x2, y1), (x2, y1 + corner_len), box_color, thick, cv2.LINE_AA)
            # Bottom-left
            cv2.line(canvas, (x1, y2), (x1 + corner_len, y2), box_color, thick, cv2.LINE_AA)
            cv2.line(canvas, (x1, y2), (x1, y2 - corner_len), box_color, thick, cv2.LINE_AA)
            # Bottom-right
            cv2.line(canvas, (x2, y2), (x2 - corner_len, y2), box_color, thick, cv2.LINE_AA)
            cv2.line(canvas, (x2, y2), (x2, y2 - corner_len), box_color, thick, cv2.LINE_AA)

            # 3. Prepare Multi-Line Label Content
            if getattr(det, "is_candidate", False):
                line1 = f"#{det.index:02d} {getattr(det, 'display_class_name', None) or (det.class_name.upper() + ' CANDIDATE')}"
                line2 = f"{det.confidence_pct}% conf | LOW-CONFIDENCE CANDIDATE"
                line3 = "HUMAN REVIEW REQUIRED"
            else:
                line1 = f"#{det.index:02d} {getattr(det, 'display_class_name', None) or det.class_name.upper()}"
                line2 = f"{det.confidence_pct}% conf | {det.reliability} rel"
                line3 = f"Est. Sev: {det.estimated_severity}"

            font = cv2.FONT_HERSHEY_SIMPLEX
            scale1 = 0.42
            scale2 = 0.36
            scale3 = 0.36

            (w1, h1), _ = cv2.getTextSize(line1, font, scale1, 1)
            (w2, h2), _ = cv2.getTextSize(line2, font, scale2, 1)
            (w3, h3), _ = cv2.getTextSize(line3, font, scale3, 1)

            text_w = max(w1, w2, w3)
            card_w = text_w + 18
            card_h = h1 + h2 + h3 + 18

            # 4. Intelligent Label Positioning (Collision Avoidance)
            # Candidates:
            # 0: Above box
            # 1: Below box
            # 2: Above shifted right
            # 3: Inside top (if box is large enough)
            # 4: Right of box
            # 5: Left of box
            candidates = [
                (x1, y1 - card_h - 4),                     # Above top-left
                (x1, y2 + 4),                              # Below bottom-left
                (x2 - card_w, y1 - card_h - 4),            # Above top-right
                (x2 - card_w, y2 + 4),                     # Below bottom-right
                (x2 + 6, y1),                              # Right of box
                (x1 - card_w - 6, y1),                     # Left of box
                (x1 + 4, y1 + 4)                           # Inside top (fallback)
            ]

            best_slot = None
            min_overlap = float("inf")

            for cx, cy in candidates:
                # Clamp within image bounds
                clamped_x = max(4, min(w - card_w - 4, cx))
                clamped_y = max(4, min(h - card_h - 4, cy))

                cand_rect = (clamped_x, clamped_y, clamped_x + card_w, clamped_y + card_h)

                # Calculate overlap area with already placed labels
                overlap_score = 0
                for px1, py1, px2, py2 in placed_label_rects:
                    ox1 = max(cand_rect[0], px1)
                    oy1 = max(cand_rect[1], py1)
                    ox2 = min(cand_rect[2], px2)
                    oy2 = min(cand_rect[3], py2)
                    if ox2 > ox1 and oy2 > oy1:
                        overlap_score += (ox2 - ox1) * (oy2 - oy1)

                # Prefer slots close to top-left of box
                dist_penalty = abs(clamped_x - x1) * 0.05 + abs(clamped_y - (y1 - card_h)) * 0.05
                total_cost = overlap_score * 100.0 + dist_penalty

                if total_cost < min_overlap:
                    min_overlap = total_cost
                    best_slot = (clamped_x, clamped_y, cand_rect)
                    if overlap_score == 0:
                        break

            if best_slot is None:
                bx = max(4, min(w - card_w - 4, x1))
                by = max(4, min(h - card_h - 4, y1 - card_h - 4))
                b_rect = (bx, by, bx + card_w, by + card_h)
            else:
                bx, by, b_rect = best_slot

            placed_label_rects.append(b_rect)

            # 5. Draw Translucent Card Backing
            bx2 = bx + card_w
            by2 = by + card_h
            sub_rect = canvas[by:by2, bx:bx2]
            dark_bg = np.zeros_like(sub_rect)
            dark_bg[:] = (18, 22, 28)
            cv2.addWeighted(sub_rect, 0.18, dark_bg, 0.82, 0, sub_rect)

            # Card border & left indicator accent
            cv2.rectangle(canvas, (bx, by), (bx2, by2), (60, 68, 80), 1, cv2.LINE_AA)
            cv2.rectangle(canvas, (bx, by), (bx + 4, by2), box_color, -1)  # Left accent bar

            # 6. Render Crisp Antialiased Typography
            # Line 1: #Index Class
            ty1 = by + h1 + 4
            cv2.putText(canvas, line1, (bx + 10, ty1), font, scale1, (255, 255, 255), 1, cv2.LINE_AA)

            # Line 2: Confidence & Reliability
            ty2 = ty1 + h2 + 4
            rel_color = (200, 230, 200) if rel_key == "HIGH" else ((160, 215, 255) if rel_key == "MEDIUM" else (180, 180, 240))
            cv2.putText(canvas, line2, (bx + 10, ty2), font, scale2, rel_color, 1, cv2.LINE_AA)

            # Line 3: Estimated Severity
            ty3 = ty2 + h3 + 4
            sev_color = (130, 180, 255) if det.estimated_severity in ("HIGH", "High") else (200, 200, 200)
            cv2.putText(canvas, line3, (bx + 10, ty3), font, scale3, sev_color, 1, cv2.LINE_AA)

        return canvas
