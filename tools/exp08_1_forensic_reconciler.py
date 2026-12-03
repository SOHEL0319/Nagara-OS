"""
Forensic reconciliation script for EXP08.1.
Inspects raw CSVs, ground-truth label files, timing logs, and dataset splits.
"""

import os
import sys
import json
import csv
import hashlib
from pathlib import Path
import cv2
import numpy as np
import torch
from ultralytics import YOLO

root = Path("c:/CivicFix_AI").resolve()
out_dir = root / "reports/EXP08_Real_Time_Reliability"
rec_dir = out_dir / "EXP08_1_RECONCILIATION"
rec_dir.mkdir(parents=True, exist_ok=True)

print("Starting EXP08.1 Forensic Reconciliation...")

# ==========================================
# 1. VERIFY DETECTION COUNTS & LABELS
# ==========================================
test_img_dir = root / "dataset/CivicFix_V1/test/images"
test_lbl_dir = root / "dataset/CivicFix_V1/test/labels"
test_images = sorted(list(test_img_dir.glob("*.jpg")) + list(test_img_dir.glob("*.png")))

print(f"\n[SECTION 1] Analyzing Canonical Test Set ({len(test_images)} images)...")

# Parse all GT labels directly
all_gt = {0: [], 1: []}
gt_per_img = {}
for img_p in test_images:
    lbl_p = test_lbl_dir / f"{img_p.stem}.txt"
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    img_gt = []
    if lbl_p.exists():
        for line in lbl_p.read_text().strip().splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            cls_id = int(parts[0])
            xc, yc, bw, bh = map(float, parts[1:5])
            x1 = (xc - bw / 2) * w
            y1 = (yc - bh / 2) * h
            x2 = (xc + bw / 2) * w
            y2 = (yc + bh / 2) * h
            area_norm = bw * bh
            img_gt.append({
                "image": img_p.name,
                "cls_id": cls_id,
                "bbox_xyxy": [x1, y1, x2, y2],
                "bbox_norm": [xc, yc, bw, bh],
                "area_norm": area_norm,
                "w_px": w,
                "h_px": h
            })
            all_gt[cls_id].append(img_gt[-1])
    gt_per_img[img_p.name] = img_gt

print(f"Direct Ground Truth Count: Pothole (0) = {len(all_gt[0])}, Garbage (1) = {len(all_gt[1])}, Total = {len(all_gt[0]) + len(all_gt[1])}")

# Inspect EXP08_prediction_results.csv
pred_csv_path = out_dir / "EXP08_prediction_results.csv"
preds_by_img = {}
pred_counts = {0: 0, 1: 0}
with open(pred_csv_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        c_id = int(r["pred_cls"])
        pred_counts[c_id] += 1
        img_name = r["image"]
        if img_name not in preds_by_img:
            preds_by_img[img_name] = []
        preds_by_img[img_name].append({
            "cls_id": c_id,
            "cls_name": r["pred_cls_name"],
            "conf": float(r["confidence"]),
            "bbox": [float(r["x1"]), float(r["y1"]), float(r["x2"]), float(r["y2"])]
        })

print(f"EXP08_prediction_results.csv: Pothole Preds = {pred_counts[0]}, Garbage Preds = {pred_counts[1]}, Total = {sum(pred_counts.values())}")

# Inspect EXP08_per_image_evaluation.csv
per_img_csv_path = out_dir / "EXP08_per_image_evaluation.csv"
eval_sums = {
    "pothole_gt": 0, "garbage_gt": 0,
    "pothole_tp": 0, "pothole_fp": 0, "pothole_fn": 0,
    "garbage_tp": 0, "garbage_fp": 0, "garbage_fn": 0,
    "total_preds": 0
}
with open(per_img_csv_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        for k in eval_sums:
            eval_sums[k] += int(r[k])

print("EXP08_per_image_evaluation.csv Sums:", eval_sums)

# Inspect EXP08_confusion_matrix.csv
cm_csv_path = out_dir / "EXP08_confusion_matrix.csv"
with open(cm_csv_path, "r", encoding="utf-8") as f:
    cm_rows = list(csv.reader(f))
print("EXP08_confusion_matrix.csv:")
for row in cm_rows:
    print(" ", row)

# Recalculate metrics strictly
def calc_metrics(tp, fp, fn):
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
    return prec, rec, f1

p_prec, p_rec, p_f1 = calc_metrics(eval_sums["pothole_tp"], eval_sums["pothole_fp"], eval_sums["pothole_fn"])
g_prec, g_rec, g_f1 = calc_metrics(eval_sums["garbage_tp"], eval_sums["garbage_fp"], eval_sums["garbage_fn"])
tot_tp = eval_sums["pothole_tp"] + eval_sums["garbage_tp"]
tot_fp = eval_sums["pothole_fp"] + eval_sums["garbage_fp"]
tot_fn = eval_sums["pothole_fn"] + eval_sums["garbage_fn"]
tot_prec, tot_rec, tot_f1 = calc_metrics(tot_tp, tot_fp, tot_fn)

print("\nRecalculated Metrics:")
print(f"Pothole: TP={eval_sums['pothole_tp']}, FP={eval_sums['pothole_fp']}, FN={eval_sums['pothole_fn']} -> Prec={p_prec:.4f}, Rec={p_rec:.4f}, F1={p_f1:.4f}")
print(f"Garbage: TP={eval_sums['garbage_tp']}, FP={eval_sums['garbage_fp']}, FN={eval_sums['garbage_fn']} -> Prec={g_prec:.4f}, Rec={g_rec:.4f}, F1={g_f1:.4f}")
print(f"Total:   TP={tot_tp}, FP={tot_fp}, FN={tot_fn} -> Prec={tot_prec:.4f}, Rec={tot_rec:.4f}, F1={tot_f1:.4f}")


# ==========================================
# 2. INVESTIGATE GARBAGE SIZE BREAKDOWN
# ==========================================
print("\n[SECTION 2] Investigating Garbage Size Breakdown Discrepancy...")

# Examine area distributions for pothole and garbage
def categorize_size(area_norm):
    if area_norm < 0.02:
        return "small"
    elif area_norm < 0.10:
        return "medium"
    else:
        return "large"

gt_size_counts = {
    0: {"small": 0, "medium": 0, "large": 0},
    1: {"small": 0, "medium": 0, "large": 0}
}
for c_id in [0, 1]:
    for obj in all_gt[c_id]:
        cat = categorize_size(obj["area_norm"])
        gt_size_counts[c_id][cat] += 1

print(f"Calculated GT Size Distribution:")
print(f"  Potholes: {gt_size_counts[0]} (Sum = {sum(gt_size_counts[0].values())})")
print(f"  Garbage:  {gt_size_counts[1]} (Sum = {sum(gt_size_counts[1].values())})")

# Let's see what happens if area is defined differently (e.g. max(w, h) or pixel area or pixel sqrt)
# Standard YOLO/COCO area definition:
# Small: area < 32^2 px (1024 px^2), Med: 32^2 <= area < 96^2 px (9216 px^2), Large: area >= 96^2 px
coco_size_counts = {
    0: {"small": 0, "medium": 0, "large": 0},
    1: {"small": 0, "medium": 0, "large": 0}
}
for c_id in [0, 1]:
    for obj in all_gt[c_id]:
        # Pixel area normalized to 640x640: area_px = area_norm * 640 * 640
        area_640 = obj["area_norm"] * 640 * 640
        if area_640 < (32 * 32):
            cat = "small"
        elif area_640 < (96 * 96):
            cat = "medium"
        else:
            cat = "large"
        coco_size_counts[c_id][cat] += 1

print(f"COCO Pixel Area Distribution (32^2 / 96^2 on 640x640):")
print(f"  Potholes: {coco_size_counts[0]}")
print(f"  Garbage:  {coco_size_counts[1]}")

# Let's also check native image pixel area
native_coco_size_counts = {
    0: {"small": 0, "medium": 0, "large": 0},
    1: {"small": 0, "medium": 0, "large": 0}
}
for c_id in [0, 1]:
    for obj in all_gt[c_id]:
        bw_px = obj["bbox_norm"][2] * obj["w_px"]
        bh_px = obj["bbox_norm"][3] * obj["h_px"]
        native_area = bw_px * bh_px
        if native_area < (32 * 32):
            cat = "small"
        elif native_area < (96 * 96):
            cat = "medium"
        else:
            cat = "large"
        native_coco_size_counts[c_id][cat] += 1

print(f"Native COCO Pixel Area Distribution:")
print(f"  Potholes: {native_coco_size_counts[0]}")
print(f"  Garbage:  {native_coco_size_counts[1]}")


# Now let's trace matching by size category
def box_iou(b1, b2):
    xA = max(b1[0], b2[0])
    yA = max(b1[1], b2[1])
    xB = min(b1[2], b2[2])
    yB = min(b1[3], b2[3])
    inter = max(0, xB - xA) * max(0, yB - yA)
    area1 = (b1[2] - b1[0]) * (b1[3] - b1[1])
    area2 = (b2[2] - b2[0]) * (b2[3] - b2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0

# Reproduce the exact matching from exp08_benchmark_runner.py
tp_by_size = {
    0: {"small": 0, "medium": 0, "large": 0},
    1: {"small": 0, "medium": 0, "large": 0}
}
matched_gt_details = []

for img_p in test_images:
    gt_list = [dict(g) for g in gt_per_img[img_p.name]]
    for g in gt_list:
        g["size_cat"] = categorize_size(g["area_norm"])
        g["matched"] = False
    
    preds = preds_by_img.get(img_p.name, [])
    preds_sorted = sorted(preds, key=lambda x: x["conf"], reverse=True)
    
    for p in preds_sorted:
        best_iou = 0
        best_gt = None
        for gt in gt_list:
            if not gt["matched"] and gt["cls_id"] == p["cls_id"]:
                iou = box_iou(p["bbox"], gt["bbox_xyxy"])
                if iou > best_iou:
                    best_iou = iou
                    best_gt = gt
        if best_iou >= 0.50 and best_gt is not None:
            best_gt["matched"] = True
            tp_by_size[p["cls_id"]][best_gt["size_cat"]] += 1
            matched_gt_details.append({
                "image": img_p.name,
                "cls_id": p["cls_id"],
                "size_cat": best_gt["size_cat"],
                "area_norm": best_gt["area_norm"],
                "conf": p["conf"],
                "iou": best_iou
            })

print(f"\nReproduced TP by Size (Normalized Area thresholds: < 0.02, < 0.10, >= 0.10):")
print(f"  Potholes TP: {tp_by_size[0]} -> Sum = {sum(tp_by_size[0].values())}")
print(f"  Garbage TP:  {tp_by_size[1]} -> Sum = {sum(tp_by_size[1].values())}")


# ==========================================
# 3. INVESTIGATE FPS AND LATENCY
# ==========================================
print("\n[SECTION 3] Investigating Latency & FPS Discrepancy...")
lat_csv_path = out_dir / "EXP08_latency_measurements.csv"
lat_rows = []
with open(lat_csv_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        lat_rows.append({k: float(v) for k, v in r.items()})

total_ms_list = [r["total_ms"] for r in lat_rows]
inf_ms_list = [r["inference_ms"] for r in lat_rows]
pipeline_fps_list = [r["pipeline_fps"] for r in lat_rows]
model_fps_list = [r["model_fps"] for r in lat_rows]

n_iter = len(lat_rows)
sum_total_ms = sum(total_ms_list)
mean_total_ms = sum_total_ms / n_iter
median_total_ms = float(np.median(total_ms_list))

mean_pipe_fps = sum(pipeline_fps_list) / n_iter
median_pipe_fps = float(np.median(pipeline_fps_list))

true_wall_clock_fps = (n_iter * 1000.0) / sum_total_ms
harmonic_mean_pipe_fps = n_iter / sum(1.0 / x for x in pipeline_fps_list)

print(f"Iterations: {n_iter}")
print(f"Sum of total pipeline time: {sum_total_ms:.2f} ms ({sum_total_ms / 1000.0:.3f} seconds)")
print(f"Mean Pipeline Latency:   {mean_total_ms:.2f} ms")
print(f"Median Pipeline Latency: {median_total_ms:.2f} ms")
print(f"Reported Throughput:     {mean_pipe_fps:.1f} FPS (Arithmetic Mean of individual FPS)")
print(f"Reported Median FPS:     {median_pipe_fps:.1f} FPS")
print(f"True Wall-Clock Throughput (1000 / Mean_Latency): {true_wall_clock_fps:.2f} FPS")
print(f"Harmonic Mean of FPS:    {harmonic_mean_pipe_fps:.2f} FPS")


# ==========================================
# 4. INVESTIGATE REAL-WORLD RECALL
# ==========================================
print("\n[SECTION 4] Investigating Real-World Recall (5-image & 20-image suites)...")

model_path = root / "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt"
model = YOLO(str(model_path))
device = 0 if torch.cuda.is_available() else "cpu"

# 4A. 5-Image Suite Detailed Matching
rw5_img_dir = root / "dataset/real_world_val_5img/val/images"
rw5_lbl_dir = root / "dataset/real_world_val_5img/val/labels"
rw5_imgs = sorted(list(rw5_img_dir.glob("*.jpg")) + list(rw5_img_dir.glob("*.png")))

rw5_results = []
for img_p in rw5_imgs:
    lbl_p = rw5_lbl_dir / f"{img_p.stem}.txt"
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    
    gt_boxes = []
    if lbl_p.exists():
        for line in lbl_p.read_text().strip().splitlines():
            line = line.strip()
            if not line: continue
            parts = line.split()
            c_id = int(parts[0])
            xc, yc, bw, bh = map(float, parts[1:5])
            x1 = (xc - bw / 2) * w
            y1 = (yc - bh / 2) * h
            x2 = (xc + bw / 2) * w
            y2 = (yc + bh / 2) * h
            gt_boxes.append({
                "cls_id": c_id,
                "bbox_norm": [xc, yc, bw, bh],
                "bbox_xyxy": [x1, y1, x2, y2],
                "matched": False
            })
    
    res = model.predict(source=img, imgsz=640, conf=0.25, device=device, verbose=False)[0]
    preds = []
    for b in res.boxes:
        c_id = int(b.cls[0].item())
        conf = float(b.conf[0].item())
        xyxy = b.xyxy[0].tolist()
        preds.append({"cls_id": c_id, "conf": conf, "bbox": xyxy, "matched": False})
    
    # Matching
    preds.sort(key=lambda x: x["conf"], reverse=True)
    for gt_idx, gt in enumerate(gt_boxes):
        best_iou = 0.0
        best_pred = None
        for p in preds:
            iou = box_iou(p["bbox"], gt["bbox_xyxy"])
            if iou > best_iou:
                best_iou = iou
                best_pred = p
        
        status = "MISS"
        if best_iou >= 0.50 and best_pred is not None and best_pred["cls_id"] == gt["cls_id"]:
            status = "MATCH (IoU>=0.50)"
            best_pred["matched"] = True
            gt["matched"] = True
        
        rw5_results.append({
            "suite": "5-image",
            "image": img_p.name,
            "gt_id": f"rw5_{img_p.stem}_gt_{gt_idx+1}",
            "gt_cls": gt["cls_id"],
            "gt_box": [round(x, 1) for x in gt["bbox_xyxy"]],
            "pred_box": [round(x, 1) for x in best_pred["bbox"]] if best_pred else None,
            "conf": round(best_pred["conf"], 4) if best_pred else None,
            "iou": round(best_iou, 4),
            "status": status
        })

print(f"5-Image Suite GT Count: {len(rw5_results)}")
for r in rw5_results:
    print(f"  {r['image']} | GT={r['gt_id']} | IoU={r['iou']} | Conf={r['conf']} | Status={r['status']}")


# 4B. 20-Image Holdout Detailed Matching
rw20_img_dir = root / "dataset/EXP03_RealWorld_Staging/val/images"
rw20_lbl_dir = root / "dataset/EXP03_RealWorld_Staging/val/labels"
rw20_imgs = sorted(list(rw20_img_dir.glob("*.jpg")) + list(rw20_img_dir.glob("*.png")))

rw20_results = []
rw20_all_preds = []

for img_p in rw20_imgs:
    lbl_p = rw20_lbl_dir / f"{img_p.stem}.txt"
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    
    gt_boxes = []
    if lbl_p.exists():
        for line in lbl_p.read_text().strip().splitlines():
            line = line.strip()
            if not line: continue
            parts = line.split()
            c_id = int(parts[0])
            xc, yc, bw, bh = map(float, parts[1:5])
            x1 = (xc - bw / 2) * w
            y1 = (yc - bh / 2) * h
            x2 = (xc + bw / 2) * w
            y2 = (yc + bh / 2) * h
            gt_boxes.append({
                "cls_id": c_id,
                "bbox_norm": [xc, yc, bw, bh],
                "bbox_xyxy": [x1, y1, x2, y2],
                "matched": False
            })
    
    res = model.predict(source=img, imgsz=640, conf=0.25, device=device, verbose=False)[0]
    preds = []
    for b in res.boxes:
        c_id = int(b.cls[0].item())
        conf = float(b.conf[0].item())
        xyxy = b.xyxy[0].tolist()
        pred_item = {"image": img_p.name, "cls_id": c_id, "conf": conf, "bbox": xyxy, "matched": False}
        preds.append(pred_item)
        rw20_all_preds.append(pred_item)
    
    # 1-to-1 Greedy IoU Matching
    preds.sort(key=lambda x: x["conf"], reverse=True)
    for gt_idx, gt in enumerate(gt_boxes):
        best_iou = 0.0
        best_pred = None
        for p in preds:
            if not p["matched"] and p["cls_id"] == gt["cls_id"]:
                iou = box_iou(p["bbox"], gt["bbox_xyxy"])
                if iou > best_iou:
                    best_iou = iou
                    best_pred = p
        
        status = "MISS"
        if best_iou >= 0.50 and best_pred is not None:
            status = "MATCH (IoU>=0.50)"
            best_pred["matched"] = True
            gt["matched"] = True
        elif best_iou > 0.0:
            status = f"PARTIAL_OVERLAP (IoU={best_iou:.3f} < 0.50)"
        
        rw20_results.append({
            "suite": "20-image",
            "image": img_p.name,
            "gt_id": f"rw20_{img_p.stem}_gt_{gt_idx+1}",
            "gt_cls": gt["cls_id"],
            "gt_box": [round(x, 1) for x in gt["bbox_xyxy"]],
            "pred_box": [round(x, 1) for x in best_pred["bbox"]] if best_pred else None,
            "conf": round(best_pred["conf"], 4) if best_pred else None,
            "iou": round(best_iou, 4),
            "status": status
        })

rw20_strict_tp = sum(1 for r in rw20_results if "MATCH" in r["status"])
rw20_total_gt = len(rw20_results)
print(f"\n20-Image Holdout Analysis:")
print(f"Total Ground Truth Potholes: {rw20_total_gt}")
print(f"Total Raw Predictions: {len(rw20_all_preds)}")
print(f"Strict IoU >= 0.50 Matches (TP): {rw20_strict_tp}")
print(f"Strict Recall: {rw20_strict_tp / rw20_total_gt:.4f} ({rw20_strict_tp}/{rw20_total_gt} = {rw20_strict_tp / rw20_total_gt * 100:.2f}%)")


# ==========================================
# 5. DATASET INDEPENDENCE & LEAKAGE AUDIT
# ==========================================
print("\n[SECTION 5] Analyzing Dataset Independence & Image Overlap...")

dataset_splits = {
    "EXP03_train": root / "dataset/CivicFix_EXP03_Clean/train/images",
    "EXP03_val": root / "dataset/CivicFix_EXP03_Clean/val/images",
    "V1_train": root / "dataset/CivicFix_V1/train/images",
    "V1_val": root / "dataset/CivicFix_V1/val/images",
    "V1_test": root / "dataset/CivicFix_V1/test/images",
    "real_world_5img": root / "dataset/real_world_val_5img/val/images",
    "real_world_20img": root / "dataset/EXP03_RealWorld_Staging/val/images",
    "V2_test": root / "dataset/CivicFix_V2/test/images"
}

hash_map = {} # sha256 -> list of (split_name, img_path)
file_counts = {}

for split_name, s_dir in dataset_splits.items():
    if not s_dir.exists():
        continue
    img_files = sorted(list(s_dir.glob("*.jpg")) + list(s_dir.glob("*.png")) + list(s_dir.glob("*.jpeg")))
    file_counts[split_name] = len(img_files)
    for p in img_files:
        sha = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        if sha not in hash_map:
            hash_map[sha] = []
        hash_map[sha].append((split_name, p.name))

print("Split Image Counts:", file_counts)

# Check overlaps between training sets and test/real-world sets
train_splits = ["EXP03_train", "V1_train"]
test_splits = ["V1_test", "real_world_5img", "real_world_20img", "V2_test"]

leakage_found = []
for sha, entries in hash_map.items():
    splits_present = set(e[0] for e in entries)
    has_train = any(s in train_splits for s in splits_present)
    has_test = any(s in test_splits for s in splits_present)
    if has_train and has_test:
        leakage_found.append({"sha": sha, "entries": entries})

print(f"\nExact SHA-256 Duplicates between Train and Test: {len(leakage_found)}")
for l in leakage_found:
    print("  Leakage item:", l)

# Also check val vs test overlap
val_test_overlap = []
val_splits = ["EXP03_val", "V1_val"]
for sha, entries in hash_map.items():
    splits_present = set(e[0] for e in entries)
    has_val = any(s in val_splits for s in splits_present)
    has_test = any(s in test_splits for s in splits_present)
    if has_val and has_test:
        val_test_overlap.append({"sha": sha, "entries": entries})

print(f"Exact SHA-256 Overlap between Val and Test: {len(val_test_overlap)}")

# Save all intermediate data to JSON for report generation
reconciliation_summary = {
    "ground_truth_counts": {
        "pothole": len(all_gt[0]),
        "garbage": len(all_gt[1]),
        "total": len(all_gt[0]) + len(all_gt[1])
    },
    "prediction_csv_counts": pred_counts,
    "per_image_eval_sums": eval_sums,
    "metrics_recalculated": {
        "pothole": {"precision": p_prec, "recall": p_rec, "f1": p_f1},
        "garbage": {"precision": g_prec, "recall": g_rec, "f1": g_f1},
        "combined": {"precision": tot_prec, "recall": tot_rec, "f1": tot_f1}
    },
    "gt_size_distribution": gt_size_counts,
    "tp_by_size": tp_by_size,
    "latency_analysis": {
        "n_iter": n_iter,
        "sum_total_ms": sum_total_ms,
        "mean_latency_ms": mean_total_ms,
        "median_latency_ms": median_total_ms,
        "reported_fps_arithmetic": mean_pipe_fps,
        "reported_median_fps": median_pipe_fps,
        "true_throughput_fps": true_wall_clock_fps,
        "harmonic_fps": harmonic_mean_pipe_fps
    },
    "real_world_5img_details": rw5_results,
    "real_world_20img_details": rw20_results,
    "real_world_20img_strict_tp": rw20_strict_tp,
    "real_world_20img_total_gt": rw20_total_gt,
    "real_world_20img_total_preds": len(rw20_all_preds),
    "dataset_split_counts": file_counts,
    "train_test_leakage_count": len(leakage_found),
    "val_test_overlap_count": len(val_test_overlap)
}

with open(rec_dir / "reconciliation_raw_data.json", "w", encoding="utf-8") as f:
    json.dump(reconciliation_summary, f, indent=2)

print(f"\nSaved raw reconciliation data to {rec_dir / 'reconciliation_raw_data.json'}")
print("Forensic Reconciliation Complete.")

