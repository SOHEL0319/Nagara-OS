"""
CivicFix AI — Central Configuration and Three-State Decision Policy (Tasks 5, 6, 7)
Defines runtime thresholds, decision tiers, and model promotion metadata.
"""

import os
from typing import Dict, Any

# ==========================================
# 1. Model Lifecycle & Promotion Metadata (Task 7)
# ==========================================
# Set to True ONLY after final multi-partition benchmark sign-off.
# During experimentation, this remains False to display "EXP04 — CANDIDATE".
MODEL_IS_PRODUCTION_VALIDATED: bool = False

MODEL_NAME: str = "CivicFix Enhanced EXP04 Transfer"
MODEL_ARCHITECTURE: str = "YOLO26n (Nano-Scale Convolutional/Attention Hybrid)"

def get_model_display_name() -> str:
    """Returns official human-readable model status label."""
    if MODEL_IS_PRODUCTION_VALIDATED:
        return "EXP04 — PRODUCTION"
    return "EXP04 — CANDIDATE"

# ==========================================
# 2. Product Decision & Triage Thresholds (Part 3)
# ==========================================
# 1. CONFIRMED ISSUE: Detections with confidence >= CONFIRMED_THRESHOLD
# Verified high-confidence civic defect ready for automated municipal dispatch.
CONFIRMED_THRESHOLD: float = 0.65

# 2. POSSIBLE ISSUE — REVIEW: Detections with confidence between POSSIBLE_THRESHOLD and CONFIRMED_THRESHOLD
# Medium-confidence detection flagged for human supervisor review before dispatch.
POSSIBLE_THRESHOLD: float = 0.35

# 3. LOW-CONFIDENCE CANDIDATE: Detections with confidence between CANDIDATE_THRESHOLD and POSSIBLE_THRESHOLD
# Low-confidence candidate; displayed as candidate warning, not an established defect.
CANDIDATE_THRESHOLD: float = 0.15

# 4. NO CIVIC ISSUE DETECTED: Max confidence < CANDIDATE_THRESHOLD or 0 candidate detections.
# 5. UNSUPPORTED ROAD INSPECTION IMAGE: Image fails quality gate or is identified as non-road scene.

# YOLO Internal Scan Cutoff: Minimum confidence passed to YOLO predict to capture
# potential candidate defects down to the review floor for triage.
CANDIDATE_SEARCH_CONF: float = 0.05

# Backwards compatibility aliases for API parameters
PRODUCTION_CONFIDENCE_THRESHOLD: float = 0.18
REVIEW_CONFIDENCE_THRESHOLD: float = 0.08

# ==========================================
# 3. Reliability Tier Thresholds
# ==========================================
CONF_HIGH: float = CONFIRMED_THRESHOLD
CONF_MED: float = POSSIBLE_THRESHOLD
CONF_LOW: float = CANDIDATE_THRESHOLD

# ==========================================
# 4. Retrieval-Augmented Generation (RAG) Settings
# ==========================================
# Feature flag: Default to False for backward compatibility
RAG_ENABLED: bool = os.environ.get("CIVICFIX_RAG_ENABLED", "false").lower() in ("true", "1", "yes")
RAG_SIMILARITY_THRESHOLD: float = float(os.environ.get("CIVICFIX_RAG_THRESHOLD", "0.70"))
RAG_TOP_K: int = int(os.environ.get("CIVICFIX_RAG_TOP_K", "3"))

# ==========================================
# 5. Config Dictionary Helper
# ==========================================
def get_config_dict() -> Dict[str, Any]:
    return {
        "model_name": MODEL_NAME,
        "model_label": get_model_display_name(),
        "is_production_validated": MODEL_IS_PRODUCTION_VALIDATED,
        "confirmed_threshold": CONFIRMED_THRESHOLD,
        "possible_threshold": POSSIBLE_THRESHOLD,
        "candidate_threshold": CANDIDATE_THRESHOLD,
        "production_threshold": PRODUCTION_CONFIDENCE_THRESHOLD,
        "review_threshold": REVIEW_CONFIDENCE_THRESHOLD,
        "candidate_search_conf": CANDIDATE_SEARCH_CONF,
        "conf_high": CONF_HIGH,
        "conf_med": CONF_MED,
        "conf_low": CONF_LOW,
        "rag_enabled": RAG_ENABLED,
        "rag_similarity_threshold": RAG_SIMILARITY_THRESHOLD,
        "rag_top_k": RAG_TOP_K,
        "product_states": {
            "CONFIRMED_ISSUE": f">= {CONFIRMED_THRESHOLD:.2f}",
            "POSSIBLE_ISSUE_REVIEW": f"{POSSIBLE_THRESHOLD:.2f} to < {CONFIRMED_THRESHOLD:.2f}",
            "LOW_CONFIDENCE_CANDIDATE": f"{CANDIDATE_THRESHOLD:.2f} to < {POSSIBLE_THRESHOLD:.2f}",
            "NO_CIVIC_ISSUE_DETECTED": f"< {CANDIDATE_THRESHOLD:.2f} (or 0 detections)",
            "UNSUPPORTED_ROAD_INSPECTION_IMAGE": "Quality gate failure or non-road scene"
        }
    }


