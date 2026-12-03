"""
CivicFix AI — Model Promotion Regression Test Suite
Runs head-to-head empirical regression tests between Current Production (EXP04)
and Candidate (EXP05) on the validation distribution.
Evaluates false positives, false negatives, small objects, wide cavities, and stability.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
import cv2
import numpy as np
import torch
from ultralytics import YOLO

DATASET_VAL_IMG = Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\images")
DATASET_VAL_LBL = Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\labels")

MODEL_EXP04 = Path(r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt")
MODEL_EXP05 = Path(r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP05\weights\best.pt")
OUTPUT_JSON = Path(r"C:\CivicFix_AI\reports\CivicFix_regression_test_results.json")

def compute_iou(b1, b2):
    xA = max(b1[0], b2[0])
    yA = max(b1[1], b2[1])
    xB = min(b1[2], b2[2])
    yB = min(b1[3], b2[3])
    inter = max(0.0, xB - xA) * max(0.0, yB - yA)
    area1 = (b1[2] - b1[0]) * (b1[3] - b1[1])
    area2 = (b2[2] - b2[0]) * (b2[3] - b2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0.0

def run_regression_on_model(model_path: Path, conf_threshold: float = 0.25):
    print(f"[Regression] Testing model: {model_path.name} at conf={conf_threshold}...")
    model = YOLO(str(model_path))
    val_images = sorted(list(DATASET_VAL_IMG.glob("*.*")))

    stats = {
        "total_images": len(val_images),
        "total_gt": 0,
        "tp": 0,
        "fp": 0,
        "fn": 0,
        "pothole_tp": 0,
        "pothole_fp": 0,
        "pothole_fn": 0,
        "garbage_tp": 0,
        "garbage_fp": 0,
        "garbage_fn": 0,
        "small_pothole_detected": 0,
        "small_pothole_total": 0,
        "wide_pothole_detected": 0,
        "wide_pothole_total": 0,
        "duplicate_boxes": 0,
        "latencies_ms": []
    }

    for img_p in val_images:
        lbl_p = DATASET_VAL_LBL / f"{img_p.stem}.txt"
        img = cv2.imread(str(img_p))
        if img is None:
            continue
        h, w = img.shape[:2]

        gt_boxes = []
        if lbl_p.exists():
            with open(lbl_p, "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 5:
                        cls_id = int(parts[0])
                        xc, yc, bw, bh = map(float, parts[1:5])
                        x1 = (xc - bw / 2.0) * w
                        y1 = (yc - bh / 2.0) * h
                        x2 = (xc + bw / 2.0) * w
                        y2 = (yc + bh / 2.0) * h
                        area = bw * bh
                        is_small = area < 0.02
                        is_wide = (bw / max(1e-4, bh)) >= 2.0

                        if cls_id == 0:
                            if is_small:
                                stats["small_pothole_total"] += 1
                            if is_wide:
                                stats["wide_pothole_total"] += 1

                        gt_boxes.append({
                            "cls": cls_id,
                            "box": [x1, y1, x2, y2],
                            "is_small": is_small,
                            "is_wide": is_wide
                        })
        stats["total_gt"] += len(gt_boxes)

        t0 = time.perf_counter()
        pred_res = model.predict(source=img, imgsz=640, conf=conf_threshold, device=0, verbose=False)[0]
        stats["latencies_ms"].append((time.perf_counter() - t0) * 1000.0)

        preds = []
        for box in pred_res.boxes:
            preds.append({
                "cls": int(box.cls[0].item()),
                "conf": float(box.conf[0].item()),
                "box": box.xyxy[0].tolist()
            })

        matched_gt = set()
        for p in sorted(preds, key=lambda x: x["conf"], reverse=True):
            best_iou = 0.0
            best_idx = -1
            for g_idx, g in enumerate(gt_boxes):
                if g_idx in matched_gt:
                    continue
                if g["cls"] == p["cls"]:
                    iou = compute_iou(p["box"], g["box"])
                    if iou > best_iou:
                        best_iou = iou
                        best_idx = g_idx

            if best_iou >= 0.5:
                matched_gt.add(best_idx)
                stats["tp"] += 1
                if p["cls"] == 0:
                    stats["pothole_tp"] += 1
                    if gt_boxes[best_idx]["is_small"]:
                        stats["small_pothole_detected"] += 1
                    if gt_boxes[best_idx]["is_wide"]:
                        stats["wide_pothole_detected"] += 1
                else:
                    stats["garbage_tp"] += 1
            elif best_iou >= 0.1:
                # Poor localization or duplicate
                stats["fp"] += 1
                if p["cls"] == 0:
                    stats["pothole_fp"] += 1
                else:
                    stats["garbage_fp"] += 1
                stats["duplicate_boxes"] += 1
            else:
                stats["fp"] += 1
                if p["cls"] == 0:
                    stats["pothole_fp"] += 1
                else:
                    stats["garbage_fp"] += 1

        for g_idx, g in enumerate(gt_boxes):
            if g_idx not in matched_gt:
                stats["fn"] += 1
                if g["cls"] == 0:
                    stats["pothole_fn"] += 1
                else:
                    stats["garbage_fn"] += 1

    prec = stats["tp"] / max(1, stats["tp"] + stats["fp"])
    rec = stats["tp"] / max(1, stats["tp"] + stats["fn"])
    f1 = 2 * prec * rec / max(1e-6, prec + rec)

    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "false_positives": stats["fp"],
        "false_negatives": stats["fn"],
        "pothole_tp": stats["pothole_tp"],
        "pothole_fp": stats["pothole_fp"],
        "pothole_fn": stats["pothole_fn"],
        "garbage_tp": stats["garbage_tp"],
        "garbage_fp": stats["garbage_fp"],
        "garbage_fn": stats["garbage_fn"],
        "small_pothole_recall": f"{stats['small_pothole_detected']}/{stats['small_pothole_total']} ({stats['small_pothole_detected']/max(1, stats['small_pothole_total'])*100:.1f}%)",
        "wide_pothole_recall": f"{stats['wide_pothole_detected']}/{stats['wide_pothole_total']} ({stats['wide_pothole_detected']/max(1, stats['wide_pothole_total'])*100:.1f}%)",
        "duplicate_count": stats["duplicate_boxes"],
        "avg_latency_ms": round(float(np.mean(stats["latencies_ms"][5:])), 2)
    }

def main():
    print("=" * 70)
    print("CIVICFIX AI — MODEL REGRESSION TEST SUITE (EXP04 vs EXP05)")
    print("=" * 70)

    if not MODEL_EXP04.exists() or not MODEL_EXP05.exists():
        print(f"Waiting for models to be present: EXP04={MODEL_EXP04.exists()}, EXP05={MODEL_EXP05.exists()}")
        return

    res_exp04 = run_regression_on_model(MODEL_EXP04)
    res_exp05 = run_regression_on_model(MODEL_EXP05)

    regression_data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "production_baseline_exp04": res_exp04,
        "candidate_exp05": res_exp05
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(regression_data, f, indent=2)

    print(f"\nRegression results successfully saved to: {OUTPUT_JSON}")

if __name__ == "__main__":
    main()
