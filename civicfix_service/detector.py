"""
CivicFix AI — Service Detector Bridge (Re-exports from core.detector)
"""
from core.detector import (
    CivicFixDetector,
    validate_image_clarity,
    PRODUCTION_CONFIDENCE_THRESHOLD,
    DEFAULT_MODEL_PATH
)

__all__ = [
    "CivicFixDetector",
    "validate_image_clarity",
    "PRODUCTION_CONFIDENCE_THRESHOLD",
    "DEFAULT_MODEL_PATH"
]
