r"""
CivicFix AI — EXP07 Pilot Evaluation Script
Evaluates:
1. Validation benchmark on 246 validation images (overall and per-class mAP50, mAP50-95, P, R).
2. Challenge image (storage/uploads/scan_c359accb3b52.png) - water pothole vs bicycle wheel.
3. Protected holdout image (dataset/CivicFix_V2/test/images/real_pothole_001.jpg).
4. Direct side-by-side comparison with EXP04 baseline.
5. Strict post-eval invariant checks.
"""

import sys
import os
import json
import hashlib
from pathlib import Path
import torch
from ultralytics import YOLO

BASE_DIR = Path(r"C:\CivicFix_AI")

EXPECTED_EXP04_HASH = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
EXPECTED_EXP01_HASH = "8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B"
EXPECTED_HOLDOUT_IMG_HASH = "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
EXPECTED_HOLDOUT_LBL_HASH = "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
EXPECTED_DB_HASH = "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
EXPECTED_DB_SIZE = 94208
EXPECTED_UPLOADS_COUNT = 71
EXPECTED_ANNOTATED_COUNT = 87

# EXP04 Baseline metrics from previous validation benchmark
EXP04_BASELINE = {
    "mAP50": 0.5507,
    "mAP50_95": 0.3211,
    "precision": 0.5982,
    "recall": 0.5132,
    "pothole_mAP50": 0.4745,
    "pothole_mAP50_95": 0.2310,
    "pothole_recall": 0.4464,
    "pothole_precision": 0.5731,
    "garbage_mAP50": 0.6268,
    "garbage_mAP50_95": 0.4112,
    "garbage_recall": 0.5800,
    "garbage_precision": 0.6234
}

def get_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def evaluate():
    print("======================================================================")
    print("CIVICFIX AI — EXP07 POST-PILOT EVALUATION")
    print("======================================================================")
    
    exp07_pt = BASE_DIR / "models" / "CivicFix_Enhanced_EXP07" / "weights" / "best.pt"
    if not exp07_pt.exists():
        print(f"ERROR: {exp07_pt} does not exist!")
        sys.exit(1)
        
    exp07_hash = get_sha256(exp07_pt)
    exp07_size = exp07_pt.stat().st_size
    print(f"EXP07 Checkpoint: {exp07_pt}")
    print(f"  Size: {exp07_size} bytes")
    print(f"  SHA256: {exp07_hash}\n")
    
    # 1. Validation benchmark on validation split
    print("--- 1. Evaluating on Validation Split (dataset/CivicFix_EXP07/data.yaml) ---")
    model = YOLO(str(exp07_pt))
    val_results = model.val(
        data=str(BASE_DIR / "dataset" / "CivicFix_EXP07" / "data.yaml"),
        imgsz=640,
        batch=8,
        device=0,
        plots=False,
        verbose=False
    )
    
    box_res = val_results.box
    overall_p = float(box_res.mp)
    overall_r = float(box_res.mr)
    overall_map50 = float(box_res.map50)
    overall_map50_95 = float(box_res.map)
    
    # Class 0: pothole, Class 1: garbage_overflow
    pothole_p = float(box_res.p[0])
    pothole_r = float(box_res.r[0])
    pothole_map50 = float(box_res.ap50[0]) if hasattr(box_res, "ap50") and len(box_res.ap50) > 0 else float(box_res.maps[0])
    pothole_map50_95 = float(box_res.maps[0]) if len(box_res.maps) > 0 else 0.0
    
    garbage_p = float(box_res.p[1]) if len(box_res.p) > 1 else 0.0
    garbage_r = float(box_res.r[1]) if len(box_res.r) > 1 else 0.0
    garbage_map50 = float(box_res.ap50[1]) if hasattr(box_res, "ap50") and len(box_res.ap50) > 1 else float(box_res.maps[1])
    garbage_map50_95 = float(box_res.maps[1]) if len(box_res.maps) > 1 else 0.0
    
    val_metrics = {
        "overall": {
            "mAP50": round(overall_map50, 4),
            "mAP50_95": round(overall_map50_95, 4),
            "precision": round(overall_p, 4),
            "recall": round(overall_r, 4)
        },
        "pothole": {
            "mAP50": round(pothole_map50, 4),
            "mAP50_95": round(pothole_map50_95, 4),
            "precision": round(pothole_p, 4),
            "recall": round(pothole_r, 4)
        },
        "garbage_overflow": {
            "mAP50": round(garbage_map50, 4),
            "mAP50_95": round(garbage_map50_95, 4),
            "precision": round(garbage_p, 4),
            "recall": round(garbage_r, 4)
        }
    }
    
    print(f"Overall: mAP50={val_metrics['overall']['mAP50']}, mAP50-95={val_metrics['overall']['mAP50_95']}, P={val_metrics['overall']['precision']}, R={val_metrics['overall']['recall']}")
    print(f"Pothole: mAP50={val_metrics['pothole']['mAP50']}, mAP50-95={val_metrics['pothole']['mAP50_95']}, P={val_metrics['pothole']['precision']}, R={val_metrics['pothole']['recall']}")
    print(f"Garbage: mAP50={val_metrics['garbage_overflow']['mAP50']}, mAP50-95={val_metrics['garbage_overflow']['mAP50_95']}, P={val_metrics['garbage_overflow']['precision']}, R={val_metrics['garbage_overflow']['recall']}\n")
    
    # 2. Challenge Image Evaluation (storage/uploads/scan_c359accb3b52.png)
    challenge_img = BASE_DIR / "storage" / "uploads" / "scan_c359accb3b52.png"
    print(f"--- 2. Evaluating on Challenge Image ({challenge_img.name}) ---")
    
    pred_res = model.predict(source=str(challenge_img), conf=0.05, imgsz=640, device=0, verbose=False)[0]
    challenge_detections = []
    
    for box in pred_res.boxes:
        cls_id = int(box.cls[0])
        cls_name = model.names[cls_id]
        conf = float(box.conf[0])
        xyxy = [round(float(coord), 1) for coord in box.xyxy[0].tolist()]
        
        # Upper-left bicycle wheel area
        is_upper_left = (xyxy[0] < 500 and xyxy[1] < 500)
        # Center / lower road pothole area
        is_center_road = (xyxy[1] > 350)
        
        challenge_detections.append({
            "class": cls_name,
            "confidence": round(conf, 4),
            "bbox_xyxy": xyxy,
            "is_upper_left_wheel_area": is_upper_left,
            "is_center_road_area": is_center_road
        })
        print(f"  Detected: {cls_name} (conf={conf:.3f}) at {xyxy} [Wheel area: {is_upper_left}, Road area: {is_center_road}]")
    
    # 3. Protected Holdout Image Evaluation
    holdout_img = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
    print(f"\n--- 3. Evaluating on Protected Holdout ({holdout_img.name}) ---")
    holdout_res = model.predict(source=str(holdout_img), conf=0.08, imgsz=640, device=0, verbose=False)[0]
    holdout_detections = []
    for box in holdout_res.boxes:
        cls_id = int(box.cls[0])
        cls_name = model.names[cls_id]
        conf = float(box.conf[0])
        xyxy = [round(float(coord), 1) for coord in box.xyxy[0].tolist()]
        holdout_detections.append({
            "class": cls_name,
            "confidence": round(conf, 4),
            "bbox_xyxy": xyxy
        })
        print(f"  Holdout Detected: {cls_name} (conf={conf:.3f}) at {xyxy}")
        
    # Invariant checks
    print("\n--- 4. Post-Evaluation Invariant Checks ---")
    exp04_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
    exp01_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP01" / "weights" / "best.pt"
    h_img_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
    h_lbl_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "labels" / "real_pothole_001.txt"
    db_p = BASE_DIR / "storage" / "civicfix.db"

    inv_exp04 = (get_sha256(exp04_p) == EXPECTED_EXP04_HASH)
    inv_exp01 = (get_sha256(exp01_p) == EXPECTED_EXP01_HASH)
    inv_h_img = (get_sha256(h_img_p) == EXPECTED_HOLDOUT_IMG_HASH)
    inv_h_lbl = (get_sha256(h_lbl_p) == EXPECTED_HOLDOUT_LBL_HASH)
    inv_db = (get_sha256(db_p) == EXPECTED_DB_HASH and db_p.stat().st_size == EXPECTED_DB_SIZE)
    inv_uploads = (len(list((BASE_DIR / "storage" / "uploads").glob("*"))) == EXPECTED_UPLOADS_COUNT)
    inv_ann = (len(list((BASE_DIR / "storage" / "annotated").glob("*"))) == EXPECTED_ANNOTATED_COUNT)

    invariants_ok = all([inv_exp04, inv_exp01, inv_h_img, inv_h_lbl, inv_db, inv_uploads, inv_ann])
    print(f"  EXP04 Checkpoint Invariant: {'PASS' if inv_exp04 else 'FAIL'}")
    print(f"  EXP01 Checkpoint Invariant: {'PASS' if inv_exp01 else 'FAIL'}")
    print(f"  Holdout Image Invariant:    {'PASS' if inv_h_img else 'FAIL'}")
    print(f"  Holdout Label Invariant:    {'PASS' if inv_h_lbl else 'FAIL'}")
    print(f"  SQLite DB Invariant:        {'PASS' if inv_db else 'FAIL'}")
    print(f"  Media Inventory Invariant:  {'PASS' if (inv_uploads and inv_ann) else 'FAIL'}")
    print(f"  All Invariants Preserved:   {'PASS' if invariants_ok else 'FAIL'}\n")

    # Compile evaluation output
    comparison = {
        "exp04_baseline": EXP04_BASELINE,
        "exp07_pilot": {
            "mAP50": val_metrics["overall"]["mAP50"],
            "mAP50_95": val_metrics["overall"]["mAP50_95"],
            "precision": val_metrics["overall"]["precision"],
            "recall": val_metrics["overall"]["recall"],
            "pothole_mAP50": val_metrics["pothole"]["mAP50"],
            "pothole_mAP50_95": val_metrics["pothole"]["mAP50_95"],
            "pothole_recall": val_metrics["pothole"]["recall"],
            "pothole_precision": val_metrics["pothole"]["precision"],
            "garbage_mAP50": val_metrics["garbage_overflow"]["mAP50"],
            "garbage_mAP50_95": val_metrics["garbage_overflow"]["mAP50_95"],
            "garbage_recall": val_metrics["garbage_overflow"]["recall"],
            "garbage_precision": val_metrics["garbage_overflow"]["precision"]
        },
        "delta_vs_exp04": {
            "mAP50_diff": round(val_metrics["overall"]["mAP50"] - EXP04_BASELINE["mAP50"], 4),
            "pothole_mAP50_diff": round(val_metrics["pothole"]["mAP50"] - EXP04_BASELINE["pothole_mAP50"], 4),
            "pothole_recall_diff": round(val_metrics["pothole"]["recall"] - EXP04_BASELINE["pothole_recall"], 4),
            "garbage_mAP50_diff": round(val_metrics["garbage_overflow"]["mAP50"] - EXP04_BASELINE["garbage_mAP50"], 4)
        },
        "challenge_image_detections": challenge_detections,
        "holdout_image_detections": holdout_detections,
        "invariants_preserved": invariants_ok,
        "checkpoint_hash": exp07_hash
    }

    out_eval_path = BASE_DIR / "reports" / "EXP07_pilot_evaluation.json"
    out_eval_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    print(f"Full evaluation saved to: {out_eval_path}")

if __name__ == "__main__":
    evaluate()
