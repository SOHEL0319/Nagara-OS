"""
CivicFix AI — Ultra-Reliable Detection, Decision & Severity Engine (Phases 2, 3, 4, 10, 11)
Transforms raw model tensor outputs into validated, explained, and transparent
civic infrastructure intelligence.
"""

from dataclasses import dataclass, asdict, field
import math
from typing import List, Dict, Any, Optional

from core.config import (
    PRODUCTION_CONFIDENCE_THRESHOLD,
    REVIEW_CONFIDENCE_THRESHOLD,
    CONF_HIGH as CFG_CONF_HIGH,
    CONF_MED as CFG_CONF_MED,
    CONF_LOW as CFG_CONF_LOW,
)

@dataclass
class CivicDetection:
    detection_id: str             # e.g. "DET-01"
    index: int                    # 1, 2, 3...
    class_id: int                 # 0 = pothole, 1 = garbage_overflow
    class_name: str               # "pothole" or "garbage_overflow"
    confidence: float             # Raw AI model confidence (0.0 to 1.0, NEVER fabricated)
    confidence_pct: int           # Raw confidence percentage (e.g. 78 or 43)
    bbox_xyxy: List[float]        # [x1, y1, x2, y2] in pixels
    bbox_normalized: List[float]  # [xc, yc, w, h] normalized [0, 1]
    norm_area: float
    aspect_ratio: float
    reliability: str              # "HIGH", "MEDIUM", "LOW", "UNCERTAIN"
    reliability_label: str        # "HIGH RELIABILITY", etc.
    estimated_severity: str       # "HIGH", "MEDIUM", "LOW", "NEEDS MANUAL ASSESSMENT"
    severity_basis: str           # Explicit factual basis for estimation
    recommended_action: str       # Actionable municipal recommendation
    is_border_partial: bool       # Touches boundary
    is_small: bool                # Small feature scale
    has_nearby_overlap: bool      # Nearby or adjacent detection
    smart_warnings: List[str]     # Dynamic contextual warnings
    human_verification_needed: bool
    review_status: str = "PENDING"  # "PENDING", "CONFIRMED", "REJECTED", "NEEDS_REVIEW"
    display_class_name: str = ""    # e.g. "POTHOLE CANDIDATE", "POTHOLE"
    is_candidate: bool = False      # True if confidence is below confirmed threshold

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class CivicAnalysisResult:
    overall_status: str           # "NO_HIGH_CONFIDENCE_ISSUE", "CANDIDATES_FOR_REVIEW", "CONFIRMED_ISSUES_DETECTED", "IMAGE_QUALITY_INSUFFICIENT", "AI_FAILED"
    primary_issue: Optional[str] = None
    max_confidence: float = 0.0
    max_confidence_pct: int = 0
    overall_reliability: str = "UNCERTAIN"  # "HIGH", "MEDIUM", "LOW", "UNCERTAIN", "NO_ISSUE_DETECTED"
    overall_severity: str = "NONE"          # "HIGH", "MEDIUM", "LOW", "NEEDS MANUAL ASSESSMENT", "NONE"
    total_issues: int = 0
    confirmed_issues_count: int = 0         # Count of high/medium confirmed issues (Tasks 2, 3, 10)
    low_confidence_candidates_count: int = 0 # Count of low-confidence candidates (Tasks 2, 3, 10)
    pothole_count: int = 0
    garbage_count: int = 0
    high_confidence_count: int = 0
    medium_confidence_count: int = 0
    low_confidence_count: int = 0
    needs_review_count: int = 0
    detections: List[CivicDetection] = field(default_factory=list)
    summary_text: str = ""
    recommended_action: str = ""
    global_warnings: List[str] = field(default_factory=list)
    quality_checks: Optional[Dict[str, Any]] = None
    quality_metrics: Optional[Dict[str, Any]] = None
    quality_verdict: str = "GOOD"
    # Three-State Decision & Diagnostic Metadata (Tasks 5 & 6)
    decision_state: str = "NONE"            # "HIGH_CONFIDENCE", "REVIEW", "NONE"
    highest_pothole_confidence: float = 0.0
    highest_pothole_confidence_pct: int = 0
    threshold_used: float = 0.18
    threshold_used_pct: int = 18
    review_threshold: float = 0.08
    review_threshold_pct: int = 8
    review_explanation: str = ""
    advisory_notice: str = "AI-GENERATED ADVISORY RESULT — HUMAN VERIFICATION REQUIRED."

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["detections"] = [det.to_dict() if isinstance(det, CivicDetection) else det for det in (self.detections or [])]
        return d

class ReliabilityEngine:
    """Evaluates raw model detections, filters duplicates, assesses reliability,

    and derives heuristic estimated severity and municipal recommendations.
    """

    # Calibrated thresholds derived from validated Phase 4 Error Analysis
    CONF_HIGH = CFG_CONF_HIGH
    CONF_MED = CFG_CONF_MED
    CONF_LOW = CFG_CONF_LOW

    @staticmethod
    def compute_iou(boxA: List[float], boxB: List[float]) -> float:
        xA = max(boxA[0], boxB[0])
        yA = max(boxA[1], boxB[1])
        xB = min(boxA[2], boxB[2])
        yB = min(boxA[3], boxB[3])

        interArea = max(0.0, xB - xA) * max(0.0, yB - yA)
        boxAArea = max(0.0, boxA[2] - boxA[0]) * max(0.0, boxA[3] - boxA[1])
        boxBArea = max(0.0, boxB[2] - boxB[0]) * max(0.0, boxB[3] - boxB[1])

        unionArea = boxAArea + boxBArea - interArea
        if unionArea <= 0:
            return 0.0
        return interArea / unionArea

    @staticmethod
    def suppress_duplicates(raw_boxes: List[Dict[str, Any]], iou_threshold: float = 0.45) -> List[Dict[str, Any]]:
        """Suppresses redundant overlapping bounding boxes of the same class."""
        if not raw_boxes:
            return []
        
        # Sort by confidence descending
        sorted_boxes = sorted(raw_boxes, key=lambda x: x["conf"], reverse=True)
        kept = []

        for candidate in sorted_boxes:
            duplicate = False
            for existing in kept:
                if existing["cls_id"] == candidate["cls_id"]:
                    iou = ReliabilityEngine.compute_iou(candidate["xyxy"], existing["xyxy"])
                    if iou > iou_threshold:
                        duplicate = True
                        break
            if not duplicate:
                kept.append(candidate)

        return kept

    @classmethod
    def evaluate_detections(
        cls,
        raw_predictions: List[Dict[str, Any]],
        img_width: int,
        img_height: int,
        min_cutoff: float = PRODUCTION_CONFIDENCE_THRESHOLD,
        quality_assessment: Optional[Any] = None
    ) -> CivicAnalysisResult:
        """Processes raw model detections into a validated CivicAnalysisResult with Three-State Decision Logic.

        States:
        1. HIGH_CONFIDENCE: Detection >= PRODUCTION_CONFIDENCE_THRESHOLD (0.18)
        2. REVIEW: Detection >= REVIEW_CONFIDENCE_THRESHOLD (0.08) but < PRODUCTION_CONFIDENCE_THRESHOLD
        3. NONE: No detection >= REVIEW_CONFIDENCE_THRESHOLD
        """
        prod_threshold = float(min_cutoff if min_cutoff is not None else PRODUCTION_CONFIDENCE_THRESHOLD)
        prod_threshold_pct = int(round(prod_threshold * 100))
        rev_threshold = float(REVIEW_CONFIDENCE_THRESHOLD)
        rev_threshold_pct = int(round(rev_threshold * 100))

        # Diagnostic measurements across all raw candidates
        pothole_confs = [float(p["conf"]) for p in raw_predictions if int(p.get("cls_id", 0)) == 0]
        highest_pothole_conf = max(pothole_confs) if pothole_confs else 0.0
        highest_pothole_pct = int(round(highest_pothole_conf * 100))

        # Partition raw candidates into Three Decision States
        high_conf_raw = [p for p in raw_predictions if float(p["conf"]) >= prod_threshold]
        review_raw = [p for p in raw_predictions if rev_threshold <= float(p["conf"]) < prod_threshold]
        low_conf_count = len(review_raw)

        if high_conf_raw:
            decision_state = "HIGH_CONFIDENCE"
            candidate_pool = high_conf_raw
            is_review_only = False
        elif review_raw:
            decision_state = "REVIEW"
            candidate_pool = review_raw
            is_review_only = True
        else:
            decision_state = "NONE"
            candidate_pool = []
            is_review_only = False

        # Duplicate suppression / NMS validation on selected candidate pool
        deduped = cls.suppress_duplicates(candidate_pool, iou_threshold=0.45) if candidate_pool else []

        # Minimum detection size filtering
        valid_candidates = []
        for item in deduped:
            x1, y1, x2, y2 = item["xyxy"]
            bw = x2 - x1
            bh = y2 - y1
            if bw >= 12.0 and bh >= 12.0:
                valid_candidates.append(item)

        is_marginal_quality = False
        quality_verdict = "GOOD"
        quality_checks = None
        quality_metrics = None

        if quality_assessment is not None:
            quality_verdict = getattr(quality_assessment, "overall_verdict", "GOOD")
            quality_checks = getattr(quality_assessment, "checks", None)
            quality_metrics = getattr(quality_assessment, "metrics", None)
            is_marginal_quality = (quality_verdict == "ACCEPTABLE")

        validated_detections: List[CivicDetection] = []
        global_warnings: List[str] = []

        if is_marginal_quality:
            global_warnings.append("Detection reliability may be reduced because image quality is below the recommended level.")

        # Check for nearby clusters across valid candidates
        nearby_indices = set()
        for i in range(len(valid_candidates)):
            for j in range(i + 1, len(valid_candidates)):
                boxA = valid_candidates[i]["xyxy"]
                boxB = valid_candidates[j]["xyxy"]
                cA = ((boxA[0] + boxA[2]) / 2.0, (boxA[1] + boxA[3]) / 2.0)
                cB = ((boxB[0] + boxB[2]) / 2.0, (boxB[1] + boxB[3]) / 2.0)
                dist = math.hypot(cA[0] - cB[0], cA[1] - cB[1])
                iou = cls.compute_iou(boxA, boxB)
                if dist < 90.0 or iou > 0.12:
                    nearby_indices.add(i)
                    nearby_indices.add(j)

        if nearby_indices:
            global_warnings.append("Multiple nearby detections observed; adjacent boxes may represent contiguous damage from the same road defect.")

        # Process each detection
        for idx, item in enumerate(valid_candidates):
            cls_id = int(item["cls_id"])
            conf = float(item["conf"])
            x1, y1, x2, y2 = item["xyxy"]
            cls_name = "pothole" if cls_id == 0 else "garbage_overflow"

            box_w = max(1.0, x2 - x1)
            box_h = max(1.0, y2 - y1)
            xc_norm = ((x1 + x2) / 2.0) / img_width
            yc_norm = ((y1 + y2) / 2.0) / img_height
            w_norm = box_w / img_width
            h_norm = box_h / img_height
            norm_area = w_norm * h_norm
            aspect_ratio = box_w / max(1.0, box_h)

            is_border = (x1 <= 8 or y1 <= 8 or x2 >= (img_width - 8) or y2 >= (img_height - 8))
            is_small = (norm_area < 0.015 or box_w < 28 or box_h < 28)
            has_nearby = (idx in nearby_indices)

            smart_warnings = []

            # Multi-tier Semantic Evaluation (Task 3: Confirmed vs Likely vs Candidate)
            if conf >= cls.CONF_HIGH:
                is_candidate = False
                display_class = cls_name.upper()
                reliability = "HIGH"
                reliability_label = "CONFIRMED ISSUE"
                rec = "Urgent road inspection and asphalt patching recommended." if cls_id == 0 else "Priority waste management dispatch recommended."
                human_needed = False
                if cls_id == 0:
                    if norm_area >= 0.06 or (w_norm >= 0.35 and norm_area >= 0.035):
                        severity = "HIGH"
                        severity_basis = f"Estimated Severity: Large surface footprint ({norm_area*100:.1f}% of frame) or wide road breach."
                    elif norm_area >= 0.015:
                        severity = "MEDIUM"
                        severity_basis = f"Estimated Severity: Moderate surface depression ({norm_area*100:.1f}% of frame)."
                    else:
                        severity = "LOW"
                        severity_basis = f"Estimated Severity: Minor localized cavity ({norm_area*100:.1f}% of frame)."
                else:
                    if norm_area >= 0.08:
                        severity = "HIGH"
                        severity_basis = f"Estimated Severity: Substantial refuse accumulation ({norm_area*100:.1f}% of frame)."
                    elif norm_area >= 0.025:
                        severity = "MEDIUM"
                        severity_basis = f"Estimated Severity: Localized refuse pile ({norm_area*100:.1f}% of frame)."
                    else:
                        severity = "LOW"
                        severity_basis = f"Estimated Severity: Minor roadside debris ({norm_area*100:.1f}% of frame)."

            elif conf >= cls.CONF_MED:
                is_candidate = False
                display_class = f"{cls_name.upper()} (REVIEW)"
                reliability = "MEDIUM"
                reliability_label = "POSSIBLE ISSUE — REVIEW"
                rec = "Scheduled road maintenance and verification recommended." if cls_id == 0 else "Standard municipal waste collection recommended."
                human_needed = True
                severity = "MEDIUM"
                severity_basis = f"Likely defect ({int(round(conf*100))}% confidence). Surface area {norm_area*100:.1f}%."

            else:
                # LOW CONFIDENCE CANDIDATE (Tasks 3, 4, 10: conf < CONF_MED, e.g. ~20%)
                is_candidate = True
                display_class = f"{cls_name.upper()} CANDIDATE"
                reliability = "LOW"
                reliability_label = "LOW-CONFIDENCE CANDIDATE"
                severity = "NEEDS MANUAL ASSESSMENT"
                severity_basis = f"Candidate defect confidence ({int(round(conf*100))}%) is in low candidate tier (< {int(cls.CONF_MED*100)}%)."
                rec = "HUMAN REVIEW REQUIRED"
                human_needed = True
                smart_warnings.append("Low-confidence candidate. May represent background roadside objects, vehicles, or surface texture.")

            if is_small:
                smart_warnings.append("Small road defects may be harder to localize accurately.")
            if is_border:
                smart_warnings.append("Detection truncated at image border. Full hazard dimensions may extend beyond frame.")
            if has_nearby:
                smart_warnings.append("Nearby detections may represent the same road defect.")

            det = CivicDetection(
                detection_id=f"DET-{idx+1:02d}",
                index=idx + 1,
                class_id=cls_id,
                class_name=cls_name,
                confidence=round(conf, 3),
                confidence_pct=int(round(conf * 100)),
                bbox_xyxy=[round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                bbox_normalized=[round(xc_norm, 4), round(yc_norm, 4), round(w_norm, 4), round(h_norm, 4)],
                norm_area=round(norm_area, 4),
                aspect_ratio=round(aspect_ratio, 2),
                reliability=reliability,
                reliability_label=reliability_label,
                estimated_severity=severity,
                severity_basis=severity_basis,
                recommended_action=rec,
                is_border_partial=is_border,
                is_small=is_small,
                has_nearby_overlap=has_nearby,
                smart_warnings=smart_warnings,
                human_verification_needed=human_needed,
                review_status="NEEDS_REVIEW" if is_candidate or is_review_only else "PENDING",
                display_class_name=display_class,
                is_candidate=is_candidate
            )
            validated_detections.append(det)

        # Real-time counts separated by semantic tier (Tasks 2, 3, 10)
        total_issues = len(validated_detections)
        confirmed_count = sum(1 for d in validated_detections if not d.is_candidate)
        candidate_count = sum(1 for d in validated_detections if d.is_candidate)
        pothole_count = sum(1 for d in validated_detections if d.class_id == 0 and not d.is_candidate)
        garbage_count = sum(1 for d in validated_detections if d.class_id == 1 and not d.is_candidate)
        high_conf_count = sum(1 for d in validated_detections if d.reliability == "HIGH")
        med_conf_count = sum(1 for d in validated_detections if d.reliability == "MEDIUM")
        low_conf_count = sum(1 for d in validated_detections if d.reliability == "LOW")
        needs_rev_count = sum(1 for d in validated_detections if d.human_verification_needed)

        # STATE 3: NONE (No detections at all)
        if total_issues == 0 or decision_state == "NONE":
            return CivicAnalysisResult(
                overall_status="NO_CIVIC_ISSUE_DETECTED",
                decision_state="NONE",
                primary_issue=None,
                max_confidence=0.0,
                max_confidence_pct=0,
                overall_reliability="NO_ISSUE_DETECTED",
                overall_severity="NONE",
                total_issues=0,
                confirmed_issues_count=0,
                low_confidence_candidates_count=0,
                pothole_count=0,
                garbage_count=0,
                high_confidence_count=0,
                medium_confidence_count=0,
                low_confidence_count=0,
                needs_review_count=0,
                detections=[],
                summary_text="No civic issue detected.",
                recommended_action="No civic action currently required. Regular road inspection schedule continues.",
                global_warnings=global_warnings,
                quality_checks=quality_checks,
                quality_metrics=quality_metrics,
                quality_verdict=quality_verdict,
                highest_pothole_confidence=round(highest_pothole_conf, 3),
                highest_pothole_confidence_pct=highest_pothole_pct,
                threshold_used=round(prod_threshold, 3),
                threshold_used_pct=prod_threshold_pct,
                review_threshold=round(rev_threshold, 3),
                review_threshold_pct=rev_threshold_pct
            )

        max_det = max(validated_detections, key=lambda d: d.confidence)

        # STATE 2: CANDIDATE DETECTED (0 confirmed issues, 1+ low-confidence candidates)
        if confirmed_count == 0 and candidate_count > 0:
            pothole_in_cand = any(d.class_id == 0 for d in validated_detections)
            summary_text = (
                f"0 confirmed issues, {candidate_count} low-confidence candidate(s) awaiting review."
            )
            if is_review_only:
                review_explanation = (
                    f"Candidate defects were identified below the automated production threshold ({prod_threshold:.2f}) "
                    f"but above the review floor ({rev_threshold:.2f}). Review the highlighted candidate defect on the image preview before dispatching crews."
                )
            else:
                review_explanation = (
                    f"Candidate defect detected with confidence {max_det.confidence*100:.1f}%, which is above the scan filter ({prod_threshold:.2f}) "
                    f"but below the confirmed review threshold ({cls.CONF_MED:.2f}). Review the highlighted candidate defect on the image preview before dispatching crews."
                )
            return CivicAnalysisResult(
                overall_status="CANDIDATES_FOR_REVIEW",
                decision_state="REVIEW",
                primary_issue=max_det.class_name,
                max_confidence=max_det.confidence,
                max_confidence_pct=max_det.confidence_pct,
                overall_reliability="LOW",
                overall_severity="NEEDS MANUAL ASSESSMENT",
                total_issues=total_issues,
                confirmed_issues_count=0,
                low_confidence_candidates_count=candidate_count,
                pothole_count=0,
                garbage_count=0,
                high_confidence_count=0,
                medium_confidence_count=0,
                low_confidence_count=candidate_count,
                needs_review_count=candidate_count,
                detections=validated_detections,
                summary_text=summary_text,
                recommended_action="HUMAN REVIEW REQUIRED",
                global_warnings=global_warnings,
                quality_checks=quality_checks,
                quality_metrics=quality_metrics,
                quality_verdict=quality_verdict,
                highest_pothole_confidence=round(highest_pothole_conf, 3),
                highest_pothole_confidence_pct=highest_pothole_pct,
                threshold_used=round(prod_threshold, 3),
                threshold_used_pct=prod_threshold_pct,
                review_threshold=round(rev_threshold, 3),
                review_threshold_pct=rev_threshold_pct,
                review_explanation=review_explanation
            )

        # STATE 1: CONFIRMED ISSUES DETECTED
        overall_rel = "HIGH" if high_conf_count >= (confirmed_count / 2) else "MEDIUM"
        if any(d.estimated_severity == "HIGH" for d in validated_detections if not d.is_candidate):
            overall_sev = "HIGH"
        elif any(d.estimated_severity == "MEDIUM" for d in validated_detections if not d.is_candidate):
            overall_sev = "MEDIUM"
        else:
            overall_sev = "LOW"

        summary_parts = []
        if pothole_count > 0:
            summary_parts.append(f"{pothole_count} pothole(s)")
        if garbage_count > 0:
            summary_parts.append(f"{garbage_count} garbage overflow site(s)")
        summary_text = f"Confirmed civic issue: {', '.join(summary_parts)} detected."

        return CivicAnalysisResult(
            overall_status="CONFIRMED_ISSUES_DETECTED",
            decision_state="HIGH_CONFIDENCE",
            primary_issue=max_det.class_name,
            max_confidence=max_det.confidence,
            max_confidence_pct=max_det.confidence_pct,
            overall_reliability=overall_rel,
            overall_severity=overall_sev,
            total_issues=total_issues,
            confirmed_issues_count=confirmed_count,
            low_confidence_candidates_count=candidate_count,
            pothole_count=pothole_count,
            garbage_count=garbage_count,
            high_confidence_count=high_conf_count,
            medium_confidence_count=med_conf_count,
            low_confidence_count=low_conf_count,
            needs_review_count=needs_rev_count,
            detections=validated_detections,
            summary_text=summary_text,
            recommended_action=max_det.recommended_action,
            global_warnings=global_warnings,
            quality_checks=quality_checks,
            quality_metrics=quality_metrics,
            quality_verdict=quality_verdict,
            highest_pothole_confidence=round(highest_pothole_conf, 3),
            highest_pothole_confidence_pct=highest_pothole_pct,
            threshold_used=round(prod_threshold, 3),
            threshold_used_pct=prod_threshold_pct,
            review_threshold=round(rev_threshold, 3),
            review_threshold_pct=rev_threshold_pct
        )
