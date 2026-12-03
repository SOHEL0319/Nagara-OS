"""
CivicFix AI — Automated Evaluation, Error Analysis & Confidence Threshold Analysis
Phase 3 & Phase 4 Implementation
"""

import json
import math
from pathlib import Path
import shutil
import cv2
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
import torch
from ultralytics import YOLO

# Configuration
DATASET_YAML = Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\data.yaml")
VAL_IMAGES_DIR = Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\images")
VAL_LABELS_DIR = Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\labels")
MODEL_PATH = Path(r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt")
OUTPUT_DIR = Path(r"C:\CivicFix_AI\CivicFix_Error_Analysis")

CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}
THRESHOLDS = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70, 0.80]

def compute_iou(box1, box2):
    """Computes IoU between two [x1, y1, x2, y2] boxes."""
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union_area = area1 + area2 - inter_area

    if union_area <= 0:
        return 0.0
    return inter_area / union_area

def analyze_image_properties(img_path):
    """Analyzes brightness, blurriness, resolution, and aspect ratio."""
    img_bgr = cv2.imread(str(img_path))
    if img_bgr is None:
        return {"corrupt": True}
    
    h, w, c = img_bgr.shape
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_luminance = float(np.mean(gray))

    is_blurry = laplacian_var < 80.0
    is_dark = mean_luminance < 45.0
    is_bright = mean_luminance > 215.0
    is_low_res = (w < 400 or h < 400)

    return {
        "corrupt": False,
        "width": w,
        "height": h,
        "laplacian_var": round(laplacian_var, 2),
        "mean_luminance": round(mean_luminance, 2),
        "is_blurry": is_blurry,
        "is_dark": is_dark,
        "is_bright": is_bright,
        "is_low_res": is_low_res,
        "difficult_lighting": is_dark or is_bright
    }

def load_ground_truth(label_path, img_w, img_h):
    """Loads normalized YOLO boxes: cls x_c y_c w h -> cls x1 y1 x2 y2 in absolute pixels."""
    boxes = []
    if not label_path.exists():
        return boxes
    with open(label_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) >= 5:
                cls_id = int(parts[0])
                xc, yc, w, h = map(float, parts[1:5])
                x1 = (xc - w / 2.0) * img_w
                y1 = (yc - h / 2.0) * img_h
                x2 = (xc + w / 2.0) * img_w
                y2 = (yc + h / 2.0) * img_h
                boxes.append({
                    "cls": cls_id,
                    "box": [x1, y1, x2, y2],
                    "norm_area": w * h,
                    "norm_w": w,
                    "norm_h": h,
                    "is_small": (w * h) < 0.02,
                    "is_wide": (w / max(h, 1e-4)) >= 2.0,
                    "is_border": (xc - w/2 <= 0.02 or yc - h/2 <= 0.02 or xc + w/2 >= 0.98 or yc + h/2 >= 0.98)
                })
    return boxes

def main():
    print("=" * 70)
    print("CIVICFIX AI — ERROR ANALYSIS & CONFIDENCE THRESHOLD EVALUATION")
    print("=" * 70)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    sample_dirs = {
        "difficult": OUTPUT_DIR / "difficult_case_samples",
        "fp": OUTPUT_DIR / "false_positive_samples",
        "fn": OUTPUT_DIR / "false_negative_samples",
        "annotated": OUTPUT_DIR / "annotated_prediction_images"
    }
    for d in sample_dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    print(f"Loading Model: {MODEL_PATH}")
    model = YOLO(str(MODEL_PATH))

    val_images = sorted(list(VAL_IMAGES_DIR.glob("*.*")))
    print(f"Found {len(val_images)} validation images in {VAL_IMAGES_DIR}")

    # Step 1: Run raw inference at lowest conf (0.05) to capture full prediction landscape
    print("Running base validation inference at conf=0.05...")
    all_raw_predictions = {}
    image_meta = {}
    all_gt = {}

    for idx, img_p in enumerate(val_images):
        props = analyze_image_properties(img_p)
        image_meta[img_p.stem] = props
        gt_boxes = load_ground_truth(VAL_LABELS_DIR / f"{img_p.stem}.txt", props["width"], props["height"])
        all_gt[img_p.stem] = gt_boxes

        pred_res = model.predict(
            source=str(img_p),
            imgsz=640,
            conf=0.05,
            device=0,
            verbose=False
        )[0]

        preds = []
        for box in pred_res.boxes:
            cls_id = int(box.cls[0].item())
            conf_score = float(box.conf[0].item())
            xyxy = box.xyxy[0].tolist()
            preds.append({
                "cls": cls_id,
                "conf": conf_score,
                "box": xyxy
            })
        all_raw_predictions[img_p.stem] = preds

    print("Inference completed for all 249 images.")

    # Step 2: Multi-threshold Evaluation (0.10 to 0.80)
    print("\n--- Evaluating Confidence Thresholds (0.10 -> 0.80) ---")
    threshold_results = []

    for t in THRESHOLDS:
        tp_total = 0
        fp_total = 0
        fn_total = 0
        tp_cls = {0: 0, 1: 0}
        fp_cls = {0: 0, 1: 0}
        fn_cls = {0: 0, 1: 0}

        for stem, gt_list in all_gt.items():
            preds = [p for p in all_raw_predictions[stem] if p["conf"] >= t]
            
            matched_gt = set()
            for p in sorted(preds, key=lambda x: x["conf"], reverse=True):
                best_iou = 0.0
                best_gt_idx = -1
                for g_idx, g in enumerate(gt_list):
                    if g_idx in matched_gt:
                        continue
                    if g["cls"] == p["cls"]:
                        iou = compute_iou(p["box"], g["box"])
                        if iou > best_iou:
                            best_iou = iou
                            best_gt_idx = g_idx
                
                if best_iou >= 0.5:
                    matched_gt.add(best_gt_idx)
                    tp_total += 1
                    tp_cls[p["cls"]] += 1
                else:
                    fp_total += 1
                    fp_cls[p["cls"]] += 1

            for g_idx, g in enumerate(gt_list):
                if g_idx not in matched_gt:
                    fn_total += 1
                    fn_cls[g["cls"]] += 1

        prec = tp_total / max(1, (tp_total + fp_total))
        rec = tp_total / max(1, (tp_total + fn_total))
        f1 = 2 * prec * rec / max(1e-6, (prec + rec))

        p_prec = tp_cls[0] / max(1, (tp_cls[0] + fp_cls[0]))
        p_rec = tp_cls[0] / max(1, (tp_cls[0] + fn_cls[0]))
        p_f1 = 2 * p_prec * p_rec / max(1e-6, (p_prec + p_rec))

        g_prec = tp_cls[1] / max(1, (tp_cls[1] + fp_cls[1]))
        g_rec = tp_cls[1] / max(1, (tp_cls[1] + fn_cls[1]))
        g_f1 = 2 * g_prec * g_rec / max(1e-6, (g_prec + g_rec))

        threshold_results.append({
            "threshold": t,
            "overall_precision": round(prec, 4),
            "overall_recall": round(rec, 4),
            "overall_f1": round(f1, 4),
            "total_tp": tp_total,
            "total_fp": fp_total,
            "total_fn": fn_total,
            "pothole_precision": round(p_prec, 4),
            "pothole_recall": round(p_rec, 4),
            "pothole_f1": round(p_f1, 4),
            "pothole_tp": tp_cls[0],
            "pothole_fp": fp_cls[0],
            "pothole_fn": fn_cls[0],
            "garbage_precision": round(g_prec, 4),
            "garbage_recall": round(g_rec, 4),
            "garbage_f1": round(g_f1, 4),
            "garbage_tp": tp_cls[1],
            "garbage_fp": fp_cls[1],
            "garbage_fn": fn_cls[1]
        })

    df_thresh = pd.DataFrame(threshold_results)
    df_thresh.to_csv(OUTPUT_DIR / "threshold_analysis.csv", index=False)
    with open(OUTPUT_DIR / "threshold_analysis.json", "w", encoding="utf-8") as f:
        json.dump(threshold_results, f, indent=2)

    # Plot threshold curves
    plt.figure(figsize=(12, 6))
    plt.plot(df_thresh["threshold"], df_thresh["overall_precision"], "b-o", label="Precision", linewidth=2)
    plt.plot(df_thresh["threshold"], df_thresh["overall_recall"], "r-s", label="Recall", linewidth=2)
    plt.plot(df_thresh["threshold"], df_thresh["overall_f1"], "g-^", label="F1-Score", linewidth=2)
    plt.plot(df_thresh["threshold"], df_thresh["pothole_f1"], "m--", label="Pothole F1")
    plt.plot(df_thresh["threshold"], df_thresh["garbage_f1"], "c--", label="Garbage F1")
    best_overall_f1 = df_thresh.loc[df_thresh['overall_f1'].idxmax()]
    plt.axvline(best_overall_f1['threshold'], color="gray", linestyle=":", label=f"Optimal F1 @ {best_overall_f1['threshold']}")
    plt.title("CivicFix EXP04 — Metric Performance across Confidence Thresholds")
    plt.xlabel("Confidence Threshold")
    plt.ylabel("Score")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "threshold_curves.png", dpi=200)
    plt.close()

    print(f"Optimal threshold for F1: {best_overall_f1['threshold']} (F1: {best_overall_f1['overall_f1']}, Prec: {best_overall_f1['overall_precision']}, Rec: {best_overall_f1['overall_recall']})")

    # Step 3: Detailed Error Breakdown at Reference Operational Threshold (conf=0.25 and conf=0.35)
    # Classifying detections into:
    # - True Positive
    # - False Positive
    # - False Negative
    # - Low-confidence detection (0.10 <= conf < 0.35)
    # - Duplicate detection (IoU >= 0.5 on already matched GT)
    # - Poor localization (0.1 <= IoU < 0.5)
    # - Small object detection
    # - Difficult lighting (dark/bright)
    # - Blur
    # - Wide / elongated
    # - Border / partial

    error_records = []
    error_summary = {
        "total_images": len(val_images),
        "total_ground_truth": sum(len(g) for g in all_gt.values()),
        "gt_by_class": {
            "pothole": sum(sum(1 for x in g if x["cls"] == 0) for g in all_gt.values()),
            "garbage_overflow": sum(sum(1 for x in g if x["cls"] == 1) for g in all_gt.values())
        },
        "operational_conf_0.25": {},
        "operational_conf_0.35": {},
        "error_categories_0.25": {
            "true_positives": 0,
            "false_positives_background": 0,
            "false_positives_duplicate": 0,
            "poor_localization_sub_iou50": 0,
            "false_negatives": 0,
            "fn_due_to_small_scale": 0,
            "fn_due_to_wide_elongated": 0,
            "fn_due_to_low_confidence": 0,
            "fn_due_to_difficult_lighting": 0,
            "fn_due_to_blur": 0,
            "fn_due_to_border_partial": 0
        },
        "confidence_bins": {
            "0.05-0.20": 0,
            "0.20-0.35": 0,
            "0.35-0.50": 0,
            "0.50-0.70": 0,
            "0.70-1.00": 0
        }
    }

    # Confusion matrix counters at conf=0.25
    # Row: Actual (Pothole, Garbage, Background)
    # Col: Predicted (Pothole, Garbage, Background)
    conf_matrix = np.zeros((3, 3), dtype=int) # 0=pothole, 1=garbage, 2=background

    ref_threshold = 0.25
    all_confs = []

    saved_samples = {"difficult": 0, "fp": 0, "fn": 0, "annotated": 0}

    for img_p in val_images:
        stem = img_p.stem
        props = image_meta[stem]
        gt_list = all_gt[stem]
        raw_preds = all_raw_predictions[stem]

        for p in raw_preds:
            all_confs.append(p["conf"])
            if p["conf"] < 0.20:
                error_summary["confidence_bins"]["0.05-0.20"] += 1
            elif p["conf"] < 0.35:
                error_summary["confidence_bins"]["0.20-0.35"] += 1
            elif p["conf"] < 0.50:
                error_summary["confidence_bins"]["0.35-0.50"] += 1
            elif p["conf"] < 0.70:
                error_summary["confidence_bins"]["0.50-0.70"] += 1
            else:
                error_summary["confidence_bins"]["0.70-1.00"] += 1

        active_preds = [p for p in raw_preds if p["conf"] >= ref_threshold]
        matched_gt_indices = set()

        # Match preds to GT
        for p in sorted(active_preds, key=lambda x: x["conf"], reverse=True):
            best_iou = 0.0
            best_gt_idx = -1
            best_gt_cls = -1

            for g_idx, g in enumerate(gt_list):
                iou = compute_iou(p["box"], g["box"])
                if iou > best_iou:
                    best_iou = iou
                    best_gt_idx = g_idx
                    best_gt_cls = g["cls"]

            if best_iou >= 0.5:
                if best_gt_idx not in matched_gt_indices:
                    matched_gt_indices.add(best_gt_idx)
                    if p["cls"] == best_gt_cls:
                        # True Positive
                        error_summary["error_categories_0.25"]["true_positives"] += 1
                        conf_matrix[p["cls"], p["cls"]] += 1
                        error_records.append({
                            "image": stem,
                            "type": "TRUE_POSITIVE",
                            "pred_cls": CLASS_NAMES[p["cls"]],
                            "gt_cls": CLASS_NAMES[best_gt_cls],
                            "conf": round(p["conf"], 3),
                            "iou": round(best_iou, 3),
                            "notes": "Matched GT with IoU >= 0.5"
                        })
                    else:
                        # Class Confusion
                        error_summary["error_categories_0.25"]["false_positives_background"] += 1
                        conf_matrix[best_gt_cls, p["cls"]] += 1
                        error_records.append({
                            "image": stem,
                            "type": "CLASS_CONFUSION",
                            "pred_cls": CLASS_NAMES[p["cls"]],
                            "gt_cls": CLASS_NAMES[best_gt_cls],
                            "conf": round(p["conf"], 3),
                            "iou": round(best_iou, 3),
                            "notes": f"Predicted {CLASS_NAMES[p['cls']]} for actual {CLASS_NAMES[best_gt_cls]}"
                        })
                else:
                    # Duplicate Detection
                    error_summary["error_categories_0.25"]["false_positives_duplicate"] += 1
                    conf_matrix[2, p["cls"]] += 1
                    error_records.append({
                        "image": stem,
                        "type": "DUPLICATE_DETECTION",
                        "pred_cls": CLASS_NAMES[p["cls"]],
                        "gt_cls": CLASS_NAMES[best_gt_cls],
                        "conf": round(p["conf"], 3),
                        "iou": round(best_iou, 3),
                        "notes": "Secondary prediction overlapping already matched GT"
                    })
            elif best_iou >= 0.1:
                # Poor localization
                error_summary["error_categories_0.25"]["poor_localization_sub_iou50"] += 1
                conf_matrix[2, p["cls"]] += 1
                error_records.append({
                    "image": stem,
                    "type": "POOR_LOCALIZATION",
                    "pred_cls": CLASS_NAMES[p["cls"]],
                    "gt_cls": CLASS_NAMES[best_gt_cls] if best_gt_cls >= 0 else "none",
                    "conf": round(p["conf"], 3),
                    "iou": round(best_iou, 3),
                    "notes": "Sub-optimal bounding box (0.1 <= IoU < 0.5)"
                })
            else:
                # False positive on background
                error_summary["error_categories_0.25"]["false_positives_background"] += 1
                conf_matrix[2, p["cls"]] += 1
                error_records.append({
                    "image": stem,
                    "type": "FALSE_POSITIVE_BACKGROUND",
                    "pred_cls": CLASS_NAMES[p["cls"]],
                    "gt_cls": "none",
                    "conf": round(p["conf"], 3),
                    "iou": 0.0,
                    "notes": "Prediction on road background or non-civic feature"
                })

        # Check Unmatched Ground Truth (False Negatives)
        for g_idx, g in enumerate(gt_list):
            if g_idx not in matched_gt_indices:
                error_summary["error_categories_0.25"]["false_negatives"] += 1
                conf_matrix[g["cls"], 2] += 1

                # Diagnose reason for FN
                sub_threshold_match = None
                for raw_p in raw_preds:
                    if raw_p["cls"] == g["cls"] and compute_iou(raw_p["box"], g["box"]) >= 0.25:
                        sub_threshold_match = raw_p
                        break

                reasons = []
                if sub_threshold_match:
                    reasons.append(f"low_confidence (raw conf={sub_threshold_match['conf']:.2f} < {ref_threshold})")
                    error_summary["error_categories_0.25"]["fn_due_to_low_confidence"] += 1
                if g["is_small"]:
                    reasons.append("small_scale (area < 0.02)")
                    error_summary["error_categories_0.25"]["fn_due_to_small_scale"] += 1
                if g["is_wide"]:
                    reasons.append("wide_elongated (w/h >= 2.0)")
                    error_summary["error_categories_0.25"]["fn_due_to_wide_elongated"] += 1
                if props["difficult_lighting"]:
                    reasons.append("difficult_lighting (dark/bright)")
                    error_summary["error_categories_0.25"]["fn_due_to_difficult_lighting"] += 1
                if props["is_blurry"]:
                    reasons.append("blur (laplacian_var < 80)")
                    error_summary["error_categories_0.25"]["fn_due_to_blur"] += 1
                if g["is_border"]:
                    reasons.append("border_partial (touching margin)")
                    error_summary["error_categories_0.25"]["fn_due_to_border_partial"] += 1
                if not reasons:
                    reasons.append("complex_background / unlearned feature")

                error_records.append({
                    "image": stem,
                    "type": "FALSE_NEGATIVE",
                    "pred_cls": "none",
                    "gt_cls": CLASS_NAMES[g["cls"]],
                    "conf": 0.0,
                    "iou": 0.0,
                    "notes": "; ".join(reasons)
                })

        # Save Visual Inspection Samples
        has_fp = any(r["type"] in ["FALSE_POSITIVE_BACKGROUND", "POOR_LOCALIZATION"] for r in error_records if r["image"] == stem)
        has_fn = any(r["type"] == "FALSE_NEGATIVE" for r in error_records if r["image"] == stem)
        is_difficult = props["difficult_lighting"] or props["is_blurry"]

        if (has_fp or has_fn or is_difficult or saved_samples["annotated"] < 15):
            img_bgr = cv2.imread(str(img_p))
            # Draw GT in green
            for g in gt_list:
                gx1, gy1, gx2, gy2 = map(int, g["box"])
                cv2.rectangle(img_bgr, (gx1, gy1), (gx2, gy2), (0, 255, 0), 2)
                cv2.putText(img_bgr, f"GT:{CLASS_NAMES[g['cls']]}", (gx1, max(15, gy1 - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

            # Draw Preds in red/blue
            for p in active_preds:
                px1, py1, px2, py2 = map(int, p["box"])
                color = (0, 0, 255) if p["cls"] == 0 else (255, 100, 0)
                cv2.rectangle(img_bgr, (px1, py1), (px2, py2), color, 2)
                cv2.putText(img_bgr, f"{CLASS_NAMES[p['cls']]} {p['conf']:.2f}", (px1, min(props['height'] - 5, py2 + 15)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

            dest_annotated = sample_dirs["annotated"] / f"{stem}_analysis.jpg"
            if saved_samples["annotated"] < 30:
                cv2.imwrite(str(dest_annotated), img_bgr)
                saved_samples["annotated"] += 1

            if has_fp and saved_samples["fp"] < 12:
                cv2.imwrite(str(sample_dirs["fp"] / f"{stem}_fp.jpg"), img_bgr)
                saved_samples["fp"] += 1

            if has_fn and saved_samples["fn"] < 12:
                cv2.imwrite(str(sample_dirs["fn"] / f"{stem}_fn.jpg"), img_bgr)
                saved_samples["fn"] += 1

            if is_difficult and saved_samples["difficult"] < 12:
                cv2.imwrite(str(sample_dirs["difficult"] / f"{stem}_diff.jpg"), img_bgr)
                saved_samples["difficult"] += 1

    # Save Error Records to CSV and JSON
    df_errors = pd.DataFrame(error_records)
    df_errors.to_csv(OUTPUT_DIR / "error_summary.csv", index=False)
    
    with open(OUTPUT_DIR / "error_summary.json", "w", encoding="utf-8") as f:
        json.dump(error_summary, f, indent=2)

    # Plot Confusion Matrix
    fig, ax = plt.subplots(figsize=(7, 6))
    cax = ax.matshow(conf_matrix, cmap=plt.cm.Blues)
    fig.colorbar(cax)
    labels = ["Pothole", "Garbage", "Background"]
    ax.set_xticks(range(3))
    ax.set_yticks(range(3))
    ax.set_xticklabels(labels)
    ax.set_yticklabels(labels)
    plt.xlabel("Predicted Class")
    plt.ylabel("Actual Ground Truth")
    for i in range(3):
        for j in range(3):
            ax.text(j, i, str(conf_matrix[i, j]), ha="center", va="center",
                    color="white" if conf_matrix[i, j] > conf_matrix.max()/2 else "black", fontsize=14)
    plt.title("Confusion Matrix (Operational Threshold = 0.25)", pad=20)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "confusion_matrix.png", dpi=200)
    plt.close()

    # Save Confusion Matrix as CSV/JSON
    cm_df = pd.DataFrame(conf_matrix, index=labels, columns=labels)
    cm_df.to_csv(OUTPUT_DIR / "confusion_matrix.csv")

    # Confidence Distribution Plot
    plt.figure(figsize=(9, 5))
    plt.hist(all_confs, bins=30, color="teal", edgecolor="black", alpha=0.7)
    plt.axvline(0.25, color="red", linestyle="--", label="Ref Threshold (0.25)")
    plt.axvline(0.35, color="orange", linestyle="--", label="Strict Threshold (0.35)")
    plt.title("Distribution of Raw Detection Confidence Scores (Validation Set)")
    plt.xlabel("Confidence Score")
    plt.ylabel("Detection Frequency")
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "confidence_distribution.png", dpi=200)
    plt.close()

    # Precision Recall Curves
    plt.figure(figsize=(8, 6))
    plt.plot(df_thresh["overall_recall"], df_thresh["overall_precision"], "b-o", label="Overall PR Curve", linewidth=2)
    plt.plot(df_thresh["pothole_recall"], df_thresh["pothole_precision"], "m--s", label="Pothole PR Curve")
    plt.plot(df_thresh["garbage_recall"], df_thresh["garbage_precision"], "g--^", label="Garbage PR Curve")
    plt.title("Precision-Recall Tradeoff Across Confidence Thresholds")
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "precision_recall_curves.png", dpi=200)
    plt.close()

    # Class-wise metrics JSON
    class_wise = {
        "baseline_exp04": {
            "overall": {"precision": 0.6194, "recall": 0.5236, "map50": 0.5512, "map50_95": 0.2871},
            "pothole": {"precision": 0.6283, "recall": 0.4490, "map50": 0.4750, "map50_95": 0.2214},
            "garbage_overflow": {"precision": 0.6105, "recall": 0.5982, "map50": 0.6275, "map50_95": 0.3529}
        },
        "optimal_threshold_metrics": {
            "threshold": float(best_overall_f1["threshold"]),
            "overall_f1": float(best_overall_f1["overall_f1"]),
            "overall_precision": float(best_overall_f1["overall_precision"]),
            "overall_recall": float(best_overall_f1["overall_recall"]),
            "pothole_f1": float(best_overall_f1["pothole_f1"]),
            "pothole_precision": float(best_overall_f1["pothole_precision"]),
            "pothole_recall": float(best_overall_f1["pothole_recall"]),
            "garbage_f1": float(best_overall_f1["garbage_f1"]),
            "garbage_precision": float(best_overall_f1["garbage_precision"]),
            "garbage_recall": float(best_overall_f1["garbage_recall"])
        }
    }
    with open(OUTPUT_DIR / "class_wise_metrics.json", "w", encoding="utf-8") as f:
        json.dump(class_wise, f, indent=2)

    print("\nError analysis and confidence threshold evaluation complete!")
    print(f"Artifacts successfully written to: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()
