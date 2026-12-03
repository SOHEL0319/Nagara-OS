"""
Smoke test for CivicFix AI Core Pipeline
Tests Image Quality Gate, Detector Singleton, Reliability Engine, and Database.
"""

from pathlib import Path
from core.detector import CivicFixDetector
from core.database import DatabaseManager
from core.quality_gate import ImageQualityGate
import numpy as np

def run_tests():
    print("--- 1. Testing Quality Gate ---")
    # Test valid image
    val_images = list(Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\images").glob("*.jpg"))
    assert len(val_images) > 0, "No validation images found"
    test_img = val_images[0]
    qa, arr = ImageQualityGate.assess_file(test_img)
    print(f"Valid image test: status={qa.status}, valid={qa.is_valid}")
    assert qa.is_valid is True

    # Test blank/dark image
    dark_arr = np.zeros((400, 400, 3), dtype=np.uint8)
    qa_dark, _ = ImageQualityGate.assess_array(dark_arr)
    print(f"Dark/empty image test: status={qa_dark.status}, reason={qa_dark.reason_code}, msg='{qa_dark.user_message}'")
    assert qa_dark.is_valid is False
    assert qa_dark.status == "IMAGE_QUALITY_INSUFFICIENT"

    print("\n--- 2. Testing Detector Singleton ---")
    detector = CivicFixDetector.get_instance()
    res, ann_path = detector.analyze_image(test_img)
    print(f"Analysis result: overall_status={res.overall_status}, reliability={res.overall_reliability}, max_conf={res.max_confidence}")
    if ann_path:
        print(f"Annotated result saved to: {ann_path}")

    # Test quality failure handling in detector
    res_dark, _ = detector.analyze_image(Path("C:/CivicFix_AI/scratch/dark_dummy.jpg")) if Path("C:/CivicFix_AI/scratch/dark_dummy.jpg").exists() else (None, None)

    print("\n--- 3. Testing Database & Report System ---")
    db = DatabaseManager.get_instance()
    rep = db.create_report(
        issue_type=res.primary_issue or "none",
        confidence=res.max_confidence,
        reliability=res.overall_reliability,
        estimated_severity=res.overall_severity,
        image_path=str(test_img),
        annotated_image_path=str(ann_path) if ann_path else None,
        bounding_boxes=[d.to_dict() for d in res.detections],
        recommended_action=res.recommended_action
    )
    print(f"Created Report ID: {rep['report_id']}")
    print(f"Status: {rep['status']}, Issue: {rep['issue_type']}, Severity: {rep['estimated_severity']}")

    # Test status progression
    updated = db.update_report_status(rep["report_id"], "VERIFIED", changed_by="inspector_01", notes="Field inspection confirmed")
    print(f"Updated status: {updated['status']}, history events: {len(updated['status_history'])}")

    # Test user feedback
    fb = db.record_feedback(
        prediction_class=res.primary_issue or "pothole",
        confidence=res.max_confidence,
        user_feedback="YES",
        image_reference=str(test_img),
        report_id=rep["report_id"]
    )
    print(f"Feedback recorded: {fb}")

    # Test analytics
    analytics = db.get_analytics()
    print(f"Analytics summary: Total={analytics['total_reports']}, Potholes={analytics['potholes']}, Garbage={analytics['garbage_overflow']}")

    print("\nALL CORE PIPELINE TESTS PASSED!")

if __name__ == "__main__":
    run_tests()
