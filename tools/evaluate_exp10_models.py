"""
CivicFix AI - EXP10 Model Evaluation Suite
Performs rigorous, reproducible, per-class evaluations across canonical test
and real-world benchmark suites with Wilson CIs and Image-Clustered Bootstrap (B=2,000).
"""

import sys
import json
import csv
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from PIL import Image
from ultralytics import YOLO

repo_root = Path("C:/CivicFix_AI")

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def box_iou_xyxy(box1, box2):
    xA = max(box1[0], box2[0])
    yA = max(box1[1], box2[1])
    xB = min(box1[2], box2[2])
    yB = min(box1[3], box2[3])
    inter = max(0.0, xB - xA) * max(0.0, yB - yA)
    area1 = max(0.0, box1[2] - box1[0]) * max(0.0, box1[3] - box1[1])
    area2 = max(0.0, box2[2] - box2[0]) * max(0.0, box2[3] - box2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0.0 else 0.0

def wilson_ci(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z**2) / n
    center = (p + (z**2) / (2 * n)) / denom
    diff = (z * np.sqrt((p * (1.0 - p) / n) + ((z**2) / (4 * n**2)))) / denom
    return (max(0.0, center - diff), min(1.0, center + diff))

def evaluate_suite(model, suite_name, img_dir, lbl_dir, conf_thresh=0.25, iou_thresh=0.50):
    img_files = sorted([f for f in Path(img_dir).glob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]])
    
    per_image_results = []
    all_predictions = []
    
    # Class-level counters
    stats = {
        0: {"tp": 0, "fp": 0, "fn": 0, "gt": 0, "pred": 0},
        1: {"tp": 0, "fp": 0, "fn": 0, "gt": 0, "pred": 0}
    }
    
    clean_images_count = 0
    clean_images_with_fp = 0
    clean_total_fp = 0
    
    for img_p in img_files:
        with Image.open(img_p) as im:
            w, h = im.size
            
        lbl_p = Path(lbl_dir) / f"{img_p.stem}.txt"
        gt_boxes = {0: [], 1: []}
        if lbl_p.exists():
            for line in lbl_p.read_text(encoding="utf-8").strip().splitlines():
                parts = line.strip().split()
                if len(parts) >= 5:
                    cid, xc, yc, bw, bh = int(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
                    x1 = (xc - bw / 2.0) * w
                    y1 = (yc - bh / 2.0) * h
                    x2 = (xc + bw / 2.0) * w
                    y2 = (yc + bh / 2.0) * h
                    if cid in gt_boxes:
                        gt_boxes[cid].append([x1, y1, x2, y2])
                        
        total_gt = len(gt_boxes[0]) + len(gt_boxes[1])
        is_clean_image = (total_gt == 0)
        if is_clean_image:
            clean_images_count += 1
            
        stats[0]["gt"] += len(gt_boxes[0])
        stats[1]["gt"] += len(gt_boxes[1])
        
        # Inference
        results = model.predict(source=str(img_p), conf=conf_thresh, imgsz=640, device=0, verbose=False)[0]
        
        preds = {0: [], 1: []}
        for b in results.boxes:
            cid = int(b.cls[0].item())
            conf = float(b.conf[0].item())
            xyxy = b.xyxy[0].tolist()
            if cid in preds:
                preds[cid].append({"box": xyxy, "conf": conf})
                stats[cid]["pred"] += 1
                all_predictions.append({
                    "image": img_p.name,
                    "class_id": cid,
                    "conf": conf,
                    "box": xyxy
                })
                
        # Matching per class
        img_tp = {0: 0, 1: 0}
        img_fp = {0: 0, 1: 0}
        img_fn = {0: 0, 1: 0}
        
        for cid in [0, 1]:
            gts = gt_boxes[cid]
            prs = sorted(preds[cid], key=lambda x: x["conf"], reverse=True)
            matched_gt = set()
            
            for p in prs:
                best_iou = 0.0
                best_gt_idx = -1
                for g_idx, g_box in enumerate(gts):
                    if g_idx in matched_gt:
                        continue
                    iou = box_iou_xyxy(p["box"], g_box)
                    if iou > best_iou:
                        best_iou = iou
                        best_gt_idx = g_idx
                if best_iou >= iou_thresh and best_gt_idx >= 0:
                    matched_gt.add(best_gt_idx)
                    stats[cid]["tp"] += 1
                    img_tp[cid] += 1
                else:
                    stats[cid]["fp"] += 1
                    img_fp[cid] += 1
            fn_cnt = len(gts) - len(matched_gt)
            stats[cid]["fn"] += fn_cnt
            img_fn[cid] += fn_cnt
            
        total_img_fp = img_fp[0] + img_fp[1]
        if is_clean_image:
            clean_total_fp += total_img_fp
            if total_img_fp > 0:
                clean_images_with_fp += 1
                
        per_image_results.append({
            "image": img_p.name,
            "is_clean": is_clean_image,
            "c0_gt": len(gt_boxes[0]),
            "c0_tp": img_tp[0],
            "c0_fp": img_fp[0],
            "c0_fn": img_fn[0],
            "c1_gt": len(gt_boxes[1]),
            "c1_tp": img_tp[1],
            "c1_fp": img_fp[1],
            "c1_fn": img_fn[1]
        })
        
    # Calculate Metrics & CIs
    metrics = {}
    for cid, cname in [(0, "pothole"), (1, "garbage_overflow")]:
        tp = stats[cid]["tp"]
        fp = stats[cid]["fp"]
        fn = stats[cid]["fn"]
        gt = stats[cid]["gt"]
        pred = stats[cid]["pred"]
        
        prec = tp / pred if pred > 0 else 0.0
        rec = tp / gt if gt > 0 else 0.0
        f1 = (2.0 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        
        prec_ci = wilson_ci(tp, pred)
        rec_ci = wilson_ci(tp, gt)
        
        metrics[cname] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "gt": gt,
            "pred": pred,
            "precision": round(prec, 4),
            "precision_ci": (round(prec_ci[0], 4), round(prec_ci[1], 4)),
            "recall": round(rec, 4),
            "recall_ci": (round(rec_ci[0], 4), round(rec_ci[1], 4)),
            "f1": round(f1, 4)
        }
        
    far_clean = (clean_images_with_fp / clean_images_count) if clean_images_count > 0 else 0.0
    fppi_clean = (clean_total_fp / clean_images_count) if clean_images_count > 0 else 0.0
    
    # Image-Clustered Bootstrap (B=2,000, seed=42)
    df_imgs = pd.DataFrame(per_image_results)
    n_imgs = len(df_imgs)
    rng = np.random.default_rng(42)
    boot_metrics = {0: {"prec": [], "rec": []}, 1: {"prec": []}, 1: {"prec": [], "rec": []}}
    
    if n_imgs > 1:
        indices = np.arange(n_imgs)
        for _ in range(2000):
            sample_idx = rng.choice(indices, size=n_imgs, replace=True)
            sample_df = df_imgs.iloc[sample_idx]
            
            for cid, cname in [(0, "pothole"), (1, "garbage_overflow")]:
                b_tp = sample_df[f"c{cid}_tp"].sum()
                b_fp = sample_df[f"c{cid}_fp"].sum()
                b_gt = sample_df[f"c{cid}_gt"].sum()
                b_pred = b_tp + b_fp
                
                b_prec = b_tp / b_pred if b_pred > 0 else 0.0
                b_rec = b_tp / b_gt if b_gt > 0 else 0.0
                boot_metrics[cid]["prec"].append(b_prec)
                boot_metrics[cid]["rec"].append(b_rec)
                
        for cid, cname in [(0, "pothole"), (1, "garbage_overflow")]:
            metrics[cname]["bootstrap_precision_ci"] = (
                round(float(np.percentile(boot_metrics[cid]["prec"], 2.5)), 4),
                round(float(np.percentile(boot_metrics[cid]["prec"], 97.5)), 4)
            )
            metrics[cname]["bootstrap_recall_ci"] = (
                round(float(np.percentile(boot_metrics[cid]["rec"], 2.5)), 4),
                round(float(np.percentile(boot_metrics[cid]["rec"], 97.5)), 4)
            )
            
    summary = {
        "suite_name": suite_name,
        "total_images": len(img_files),
        "clean_images": clean_images_count,
        "clean_far": round(far_clean, 4),
        "clean_fppi": round(fppi_clean, 4),
        "class_metrics": metrics
    }
    return summary, per_image_results

def evaluate_checkpoint(checkpoint_path, model_label):
    checkpoint_p = Path(checkpoint_path)
    print(f"\n=============================================================")
    print(f"=== EVALUATING MODEL: {model_label} ===")
    print(f"Path: {checkpoint_p}")
    assert checkpoint_p.exists(), f"Checkpoint not found: {checkpoint_p}"
    
    sha = compute_sha256(checkpoint_p)
    print(f"SHA-256: {sha}")
    
    model = YOLO(str(checkpoint_p))
    
    suites = {
        "canonical_test": (
            repo_root / "dataset/CivicFix_EXP03_Clean/test/images" if (repo_root / "dataset/CivicFix_EXP03_Clean/test/images").exists() else repo_root / "dataset/CivicFix_V1/test/images",
            repo_root / "dataset/CivicFix_EXP03_Clean/test/labels" if (repo_root / "dataset/CivicFix_EXP03_Clean/test/labels").exists() else repo_root / "dataset/CivicFix_V1/test/labels"
        ),
        "real_world_5img": (
            repo_root / "dataset/real_world_val_5img/val/images",
            repo_root / "dataset/real_world_val_5img/val/labels"
        ),
        "real_world_20img_holdout": (
            repo_root / "dataset/EXP03_RealWorld_Staging/val/images",
            repo_root / "dataset/EXP03_RealWorld_Staging/val/labels"
        ),
        "real_world_dev02": (
            repo_root / "dataset/RealWorld_Dev02/images",
            repo_root / "dataset/RealWorld_Dev02/labels"
        )
    }
    
    eval_results = {"model_label": model_label, "sha256": sha, "suites": {}}
    
    for s_name, (img_d, lbl_d) in suites.items():
        if img_d.exists() and lbl_d.exists():
            print(f"\nEvaluating suite: {s_name} ({img_d})...")
            suite_summary, per_img = evaluate_suite(model, s_name, img_d, lbl_d)
            eval_results["suites"][s_name] = suite_summary
            print(f"  [{s_name}] Pothole Recall: {suite_summary['class_metrics']['pothole']['recall']:.2%} | Precision: {suite_summary['class_metrics']['pothole']['precision']:.2%}")
            if "garbage_overflow" in suite_summary["class_metrics"] and suite_summary["class_metrics"]["garbage_overflow"]["gt"] > 0:
                print(f"  [{s_name}] Garbage Recall: {suite_summary['class_metrics']['garbage_overflow']['recall']:.2%} | Precision: {suite_summary['class_metrics']['garbage_overflow']['precision']:.2%}")
                
    out_json = repo_root / f"reports/EXP10_Execution/eval_{model_label}.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2)
    print(f"Saved evaluation results to {out_json}")
    return eval_results

if __name__ == "__main__":
    ckpt = sys.argv[1] if len(sys.argv) > 1 else "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt"
    lbl = sys.argv[2] if len(sys.argv) > 2 else "EXP04_Baseline"
    evaluate_checkpoint(ckpt, lbl)

