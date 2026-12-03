"""
EXP09 Investigation Script:
- Analyzes all real-world test images and GT annotations.
- Classifies each missed pothole into failure categories.
- Tests empirical variations (higher resolution imgsz=1280, lower confidence floors, TTA, CLAHE).
- Inspects training set characteristics and false positives.
"""

import os
import sys
import json
import csv
from pathlib import Path
import cv2
import numpy as np
import torch
from ultralytics import YOLO

root = Path("c:/CivicFix_AI").resolve()
model_path = root / "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt"
assert model_path.exists(), f"Missing model: {model_path}"

device = 0 if torch.cuda.is_available() else "cpu"
model = YOLO(str(model_path))

# Helper IoU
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

# 1. Inspect all 25 real-world images
rw_suites = [
    ("5-image", root / "dataset/real_world_val_5img/val/images", root / "dataset/real_world_val_5img/val/labels"),
    ("20-image", root / "dataset/EXP03_RealWorld_Staging/val/images", root / "dataset/EXP03_RealWorld_Staging/val/labels")
]

image_profiles = []
all_gt_potholes = []

for suite_name, img_dir, lbl_dir in rw_suites:
    img_files = sorted(list(img_dir.glob("*.jpg")) + list(img_dir.glob("*.png")))
    for img_p in img_files:
        lbl_p = lbl_dir / f"{img_p.stem}.txt"
        img = cv2.imread(str(img_p))
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        v_mean = float(np.mean(hsv[:, :, 2]))
        v_std = float(np.std(hsv[:, :, 2]))
        
        gt_boxes = []
        if lbl_p.exists():
            for line in lbl_p.read_text().strip().splitlines():
                line = line.strip()
                if not line: continue
                parts = line.split()
                cid = int(parts[0])
                xc, yc, bw, bh = map(float, parts[1:5])
                x1 = (xc - bw / 2) * w
                y1 = (yc - bh / 2) * h
                x2 = (xc + bw / 2) * w
                y2 = (yc + bh / 2) * h
                area_norm = bw * bh
                gt_boxes.append({
                    "cls_id": cid,
                    "bbox_norm": [xc, yc, bw, bh],
                    "bbox_xyxy": [x1, y1, x2, y2],
                    "area_norm": area_norm
                })
        
        image_profiles.append({
            "suite": suite_name,
            "filename": img_p.name,
            "width": w,
            "height": h,
            "aspect_ratio": round(w / h, 2),
            "laplacian_blur": round(lap_var, 1),
            "brightness_mean": round(v_mean, 1),
            "brightness_std": round(v_std, 1),
            "gt_count": len(gt_boxes),
            "pothole_gt_count": sum(1 for g in gt_boxes if g["cls_id"] == 0)
        })
        
        for idx, g in enumerate(gt_boxes):
            if g["cls_id"] == 0:
                all_gt_potholes.append({
                    "suite": suite_name,
                    "image": img_p.name,
                    "gt_id": f"{suite_name}_{img_p.stem}_gt_{idx+1}",
                    "bbox_xyxy": g["bbox_xyxy"],
                    "bbox_norm": g["bbox_norm"],
                    "area_norm": g["area_norm"],
                    "img_w": w,
                    "img_h": h,
                    "img_blur": lap_var,
                    "img_brightness": v_mean
                })

print(f"Total Real-World Images Analyzed: {len(image_profiles)}")
print(f"Total Ground-Truth Potholes: {len(all_gt_potholes)} (5 in 5-image suite, 46 in 20-image holdout)")

# Save image profiles
with open(root / "reports/image_profiles_rw.json", "w", encoding="utf-8") as f:
    json.dump(image_profiles, f, indent=2)

# 2. Test Empirical Configurations:
# Configurations to compare:
# - Baseline: imgsz=640, conf=0.25
# - Lower conf: imgsz=640, conf=0.18 (production threshold)
# - Lower conf: imgsz=640, conf=0.10
# - Lower conf: imgsz=640, conf=0.05 (internal search floor)
# - High res: imgsz=1280, conf=0.25
# - High res + prod conf: imgsz=1280, conf=0.18
# - High res + low conf: imgsz=1280, conf=0.10
# - TTA baseline: imgsz=640, conf=0.25, augment=True
# - TTA high res: imgsz=1280, conf=0.18, augment=True

test_configs = [
    {"name": "Baseline (640px, conf=0.25)", "imgsz": 640, "conf": 0.25, "tta": False, "clahe": False},
    {"name": "Production Tier (640px, conf=0.18)", "imgsz": 640, "conf": 0.18, "tta": False, "clahe": False},
    {"name": "Low Conf (640px, conf=0.10)", "imgsz": 640, "conf": 0.10, "tta": False, "clahe": False},
    {"name": "Floor Conf (640px, conf=0.05)", "imgsz": 640, "conf": 0.05, "tta": False, "clahe": False},
    {"name": "High Res (1280px, conf=0.25)", "imgsz": 1280, "conf": 0.25, "tta": False, "clahe": False},
    {"name": "High Res + Prod (1280px, conf=0.18)", "imgsz": 1280, "conf": 0.18, "tta": False, "clahe": False},
    {"name": "High Res + Low (1280px, conf=0.10)", "imgsz": 1280, "conf": 0.10, "tta": False, "clahe": False},
    {"name": "TTA (640px, conf=0.18, augment=True)", "imgsz": 640, "conf": 0.18, "tta": True, "clahe": False},
    {"name": "CLAHE + 640px (conf=0.18)", "imgsz": 640, "conf": 0.18, "tta": False, "clahe": True},
    {"name": "CLAHE + 1280px (conf=0.18)", "imgsz": 1280, "conf": 0.18, "tta": False, "clahe": True}
]

config_results = []

for cfg in test_configs:
    total_tp = 0
    total_fp = 0
    total_clean_fa = 0
    total_preds = 0
    
    # Track per-suite TP
    suite_tp = {"5-image": 0, "20-image": 0}
    
    for suite_name, img_dir, lbl_dir in rw_suites:
        img_files = sorted(list(img_dir.glob("*.jpg")) + list(img_dir.glob("*.png")))
        for img_p in img_files:
            lbl_p = lbl_dir / f"{img_p.stem}.txt"
            img = cv2.imread(str(img_p))
            h, w = img.shape[:2]
            
            if cfg["clahe"]:
                lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                lab[:, :, 0] = clahe.apply(lab[:, :, 0])
                img = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
            
            # Ground truth
            gt_boxes = []
            if lbl_p.exists():
                for line in lbl_p.read_text().strip().splitlines():
                    line = line.strip()
                    if not line: continue
                    parts = line.split()
                    cid = int(parts[0])
                    xc, yc, bw, bh = map(float, parts[1:5])
                    gt_boxes.append({
                        "cls_id": cid,
                        "bbox": [(xc - bw/2)*w, (yc - bh/2)*h, (xc + bw/2)*w, (yc + bh/2)*h],
                        "matched": False
                    })
            
            pothole_gt = [g for g in gt_boxes if g["cls_id"] == 0]
            
            # Predict
            res = model.predict(
                source=img,
                imgsz=cfg["imgsz"],
                conf=cfg["conf"],
                augment=cfg["tta"],
                device=device,
                verbose=False
            )[0]
            
            preds = []
            for b in res.boxes:
                cid = int(b.cls[0].item())
                cval = float(b.conf[0].item())
                xyxy = b.xyxy[0].tolist()
                preds.append({"cls_id": cid, "conf": cval, "bbox": xyxy, "matched": False})
            
            pothole_preds = [p for p in preds if p["cls_id"] == 0]
            total_preds += len(pothole_preds)
            
            if len(pothole_gt) == 0 and len(pothole_preds) > 0:
                total_clean_fa += len(pothole_preds)
            
            # Greedy IoU matching (IoU >= 0.50)
            pothole_preds.sort(key=lambda x: x["conf"], reverse=True)
            for gt in pothole_gt:
                best_iou = 0.0
                best_p = None
                for p in pothole_preds:
                    if not p["matched"]:
                        iou = box_iou(p["bbox"], gt["bbox"])
                        if iou > best_iou:
                            best_iou = iou
                            best_p = p
                if best_iou >= 0.50 and best_p is not None:
                    best_p["matched"] = True
                    gt["matched"] = True
                    total_tp += 1
                    suite_tp[suite_name] += 1
                else:
                    pass
            
            fp = sum(1 for p in pothole_preds if not p["matched"])
            total_fp += fp

    recall_5 = suite_tp["5-image"] / 5.0
    recall_20 = suite_tp["20-image"] / 46.0
    recall_total = (suite_tp["5-image"] + suite_tp["20-image"]) / 51.0
    prec = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
    
    config_results.append({
        "config_name": cfg["name"],
        "imgsz": cfg["imgsz"],
        "conf": cfg["conf"],
        "tta": cfg["tta"],
        "clahe": cfg["clahe"],
        "total_preds": total_preds,
        "total_tp": total_tp,
        "total_fp": total_fp,
        "clean_road_fa": total_clean_fa,
        "tp_5img": suite_tp["5-image"],
        "recall_5img": round(recall_5 * 100, 2),
        "tp_20img": suite_tp["20-image"],
        "recall_20img": round(recall_20 * 100, 2),
        "total_recall": round(recall_total * 100, 2),
        "precision": round(prec * 100, 2)
    })
    print(f"[{cfg['name']}] TP={total_tp}/51 (5-img: {suite_tp['5-image']}/5, 20-img: {suite_tp['20-image']}/46) | FP={total_fp} (Clean FA={total_clean_fa}) | Rec={recall_total*100:.1f}%, Prec={prec*100:.1f}%")

with open(root / "reports/empirical_config_comparison.json", "w", encoding="utf-8") as f:
    json.dump(config_results, f, indent=2)

print("\nSaved empirical config comparison to reports/empirical_config_comparison.json")
