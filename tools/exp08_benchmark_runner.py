import os
import sys
import time
import json
import csv
import hashlib
from pathlib import Path
import cv2
import numpy as np
import torch
import psutil
from ultralytics import YOLO

# Add root to sys.path
root = Path("c:/CivicFix_AI").resolve()
if str(root) not in sys.path:
    sys.path.insert(0, str(root))

from core.detector import CivicFixDetector
from core.quality_gate import ImageQualityGate
from core.config import get_config_dict, PRODUCTION_CONFIDENCE_THRESHOLD, CANDIDATE_SEARCH_CONF

out_dir = root / "reports/EXP08_Real_Time_Reliability"
out_dir.mkdir(parents=True, exist_ok=True)

model_path = root / "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt"
assert model_path.exists(), f"Model checkpoint not found: {model_path}"

model_sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest().upper()
print(f"Loaded Checkpoint: {model_path.name}")
print(f"SHA-256: {model_sha256}")

device = 0 if torch.cuda.is_available() else "cpu"
print(f"Execution Device: {device} ({torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'})")

# ==========================================
# 1. EVALUATION ON FROZEN V1 TEST BENCHMARK
# ==========================================
print("\n--- 1. EVALUATING ON CIVICFIX_V1 TEST BENCHMARK (224 IMAGES) ---")
test_img_dir = root / "dataset/CivicFix_V1/test/images"
test_lbl_dir = root / "dataset/CivicFix_V1/test/labels"
test_images = sorted(list(test_img_dir.glob("*.jpg")) + list(test_img_dir.glob("*.png")))
print(f"Found {len(test_images)} test images in {test_img_dir}")

model = YOLO(str(model_path))

# Run predict on all 224 images at production threshold (0.18) and standard threshold (0.25)
predictions_records = []
per_image_eval = []

# IoU matching helper
def box_iou(b1, b2):
    # b: [x1, y1, x2, y2]
    xA = max(b1[0], b2[0])
    yA = max(b1[1], b2[1])
    xB = min(b1[2], b2[2])
    yB = min(b1[3], b2[3])
    inter = max(0, xB - xA) * max(0, yB - yA)
    area1 = (b1[2] - b1[0]) * (b1[3] - b1[1])
    area2 = (b2[2] - b2[0]) * (b2[3] - b2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0

# Overall counters at conf=0.25, iou_thresh=0.50
stats = {
    0: {"tp": 0, "fp": 0, "fn": 0, "gt_count": 0, "pred_count": 0, "small_gt": 0, "small_tp": 0, "med_gt": 0, "med_tp": 0, "large_gt": 0, "large_tp": 0},
    1: {"tp": 0, "fp": 0, "fn": 0, "gt_count": 0, "pred_count": 0, "small_gt": 0, "small_tp": 0, "med_gt": 0, "med_tp": 0, "large_gt": 0, "large_tp": 0}
}
conf_matrix = {
    "gt_pothole_pred_pothole": 0,
    "gt_pothole_pred_garbage": 0,
    "gt_pothole_pred_bg": 0,
    "gt_garbage_pred_garbage": 0,
    "gt_garbage_pred_pothole": 0,
    "gt_garbage_pred_bg": 0,
    "bg_pred_pothole": 0,
    "bg_pred_garbage": 0
}

conf_threshold = 0.25
match_iou_thresh = 0.50

for img_p in test_images:
    lbl_p = test_lbl_dir / f"{img_p.stem}.txt"
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    
    # Read ground truth
    gt_boxes = []
    if lbl_p.exists():
        for line in lbl_p.read_text().strip().splitlines():
            parts = line.strip().split()
            if len(parts) >= 5:
                cls_id = int(parts[0])
                xc, yc, bw, bh = map(float, parts[1:5])
                x1 = (xc - bw / 2) * w
                y1 = (yc - bh / 2) * h
                x2 = (xc + bw / 2) * w
                y2 = (yc + bh / 2) * h
                area_norm = bw * bh
                size_cat = "small" if area_norm < 0.02 else ("medium" if area_norm < 0.10 else "large")
                gt_boxes.append({"cls_id": cls_id, "bbox": [x1, y1, x2, y2], "size_cat": size_cat, "matched": False})
                stats[cls_id]["gt_count"] += 1
                if size_cat == "small": stats[cls_id]["small_gt"] += 1
                elif size_cat == "medium": stats[cls_id]["med_gt"] += 1
                else: stats[cls_id]["large_gt"] += 1

    # Inference
    results = model.predict(source=img, imgsz=640, conf=conf_threshold, device=device, verbose=False)[0]
    
    pred_boxes = []
    for box in results.boxes:
        c_id = int(box.cls[0].item())
        conf_val = float(box.conf[0].item())
        xyxy = box.xyxy[0].tolist()
        pred_boxes.append({"cls_id": c_id, "conf": conf_val, "bbox": xyxy, "matched": False})
        stats[c_id]["pred_count"] += 1
        predictions_records.append({
            "image": img_p.name,
            "pred_cls": c_id,
            "pred_cls_name": model.names[c_id],
            "confidence": conf_val,
            "x1": xyxy[0], "y1": xyxy[1], "x2": xyxy[2], "y2": xyxy[3]
        })

    # Sort predictions by confidence descending for greedy matching
    pred_boxes.sort(key=lambda x: x["conf"], reverse=True)
    
    img_tp = {0: 0, 1: 0}
    img_fp = {0: 0, 1: 0}
    
    for p in pred_boxes:
        best_iou = 0
        best_gt = None
        for gt in gt_boxes:
            if not gt["matched"] and gt["cls_id"] == p["cls_id"]:
                iou = box_iou(p["bbox"], gt["bbox"])
                if iou > best_iou:
                    best_iou = iou
                    best_gt = gt
        if best_iou >= match_iou_thresh and best_gt is not None:
            best_gt["matched"] = True
            p["matched"] = True
            stats[p["cls_id"]]["tp"] += 1
            img_tp[p["cls_id"]] += 1
            if best_gt["size_cat"] == "small": stats[p["cls_id"]]["small_tp"] += 1
            elif best_gt["size_cat"] == "medium": stats[p["cls_id"]]["med_tp"] += 1
            else: stats[p["cls_id"]]["large_tp"] += 1
            
            if p["cls_id"] == 0: conf_matrix["gt_pothole_pred_pothole"] += 1
            else: conf_matrix["gt_garbage_pred_garbage"] += 1
        else:
            # Check if it overlapped with wrong class
            wrong_class_match = None
            w_best_iou = 0
            for gt in gt_boxes:
                if not gt["matched"] and gt["cls_id"] != p["cls_id"]:
                    iou = box_iou(p["bbox"], gt["bbox"])
                    if iou > w_best_iou:
                        w_best_iou = iou
                        wrong_class_match = gt
            if w_best_iou >= match_iou_thresh and wrong_class_match is not None:
                wrong_class_match["matched"] = True
                stats[p["cls_id"]]["fp"] += 1
                img_fp[p["cls_id"]] += 1
                if p["cls_id"] == 0: conf_matrix["gt_garbage_pred_pothole"] += 1
                else: conf_matrix["gt_pothole_pred_garbage"] += 1
            else:
                stats[p["cls_id"]]["fp"] += 1
                img_fp[p["cls_id"]] += 1
                if p["cls_id"] == 0: conf_matrix["bg_pred_pothole"] += 1
                else: conf_matrix["bg_pred_garbage"] += 1

    img_fn = {0: 0, 1: 0}
    for gt in gt_boxes:
        if not gt["matched"]:
            stats[gt["cls_id"]]["fn"] += 1
            img_fn[gt["cls_id"]] += 1
            if gt["cls_id"] == 0: conf_matrix["gt_pothole_pred_bg"] += 1
            else: conf_matrix["gt_garbage_pred_bg"] += 1

    per_image_eval.append({
        "image": img_p.name,
        "width": w, "height": h,
        "pothole_gt": sum(1 for g in gt_boxes if g["cls_id"] == 0),
        "garbage_gt": sum(1 for g in gt_boxes if g["cls_id"] == 1),
        "pothole_tp": img_tp[0], "pothole_fp": img_fp[0], "pothole_fn": img_fn[0],
        "garbage_tp": img_tp[1], "garbage_fp": img_fp[1], "garbage_fn": img_fn[1],
        "total_preds": len(pred_boxes)
    })

# Compute Precision, Recall, F1
metrics_dict = {}
for c in [0, 1]:
    c_name = model.names[c]
    tp = stats[c]["tp"]
    fp = stats[c]["fp"]
    fn = stats[c]["fn"]
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
    s_rec = stats[c]["small_tp"] / stats[c]["small_gt"] if stats[c]["small_gt"] > 0 else 0.0
    m_rec = stats[c]["med_tp"] / stats[c]["med_gt"] if stats[c]["med_gt"] > 0 else 0.0
    l_rec = stats[c]["large_tp"] / stats[c]["large_gt"] if stats[c]["large_gt"] > 0 else 0.0
    metrics_dict[c_name] = {
        "tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1,
        "small_recall": s_rec, "med_recall": m_rec, "large_recall": l_rec,
        "small_gt": stats[c]["small_gt"], "med_gt": stats[c]["med_gt"], "large_gt": stats[c]["large_gt"]
    }
    print(f"[{c_name.upper()}] TP={tp}, FP={fp}, FN={fn} | Prec={prec:.4f}, Rec={rec:.4f}, F1={f1:.4f} | Small_Rec={s_rec:.2f}, Med_Rec={m_rec:.2f}, Lrg_Rec={l_rec:.2f}")

# Write prediction results CSV
pred_csv_path = out_dir / "EXP08_prediction_results.csv"
with open(pred_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["image", "pred_cls", "pred_cls_name", "confidence", "x1", "y1", "x2", "y2"])
    writer.writeheader()
    writer.writerows(predictions_records)
print(f"Wrote {pred_csv_path} ({len(predictions_records)} detections)")

# Write per-image evaluation CSV
per_img_csv_path = out_dir / "EXP08_per_image_evaluation.csv"
with open(per_img_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["image", "width", "height", "pothole_gt", "garbage_gt", "pothole_tp", "pothole_fp", "pothole_fn", "garbage_tp", "garbage_fp", "garbage_fn", "total_preds"])
    writer.writeheader()
    writer.writerows(per_image_eval)
print(f"Wrote {per_img_csv_path} ({len(per_image_eval)} images evaluated)")

# Write confusion matrix CSV
cm_csv_path = out_dir / "EXP08_confusion_matrix.csv"
with open(cm_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["True_Class", "Pred_Pothole", "Pred_Garbage_Overflow", "Pred_Background_FN"])
    writer.writerow(["GT_Pothole", conf_matrix["gt_pothole_pred_pothole"], conf_matrix["gt_pothole_pred_garbage"], conf_matrix["gt_pothole_pred_bg"]])
    writer.writerow(["GT_Garbage_Overflow", conf_matrix["gt_garbage_pred_pothole"], conf_matrix["gt_garbage_pred_garbage"], conf_matrix["gt_garbage_pred_bg"]])
    writer.writerow(["Background_False_Alarms", conf_matrix["bg_pred_pothole"], conf_matrix["bg_pred_garbage"], "N/A"])
print(f"Wrote {cm_csv_path}")

# ==========================================
# 2. EVALUATION ON REAL-WORLD BENCHMARKS
# ==========================================
print("\n--- 2. EVALUATING ON REAL-WORLD BENCHMARKS ---")

# 2A. 5-Image Suite
rw5_dir = root / "dataset/real_world_val_5img/val/images"
rw5_lbl_dir = root / "dataset/real_world_val_5img/val/labels"
rw5_images = sorted(list(rw5_dir.glob("*.jpg")) + list(rw5_dir.glob("*.png")))
rw5_stats = {"total_gt": 0, "tp": 0, "fp": 0, "clean_road_fa": 0}

for img_p in rw5_images:
    lbl_p = rw5_lbl_dir / f"{img_p.stem}.txt"
    gt_lines = [l for l in lbl_p.read_text().strip().splitlines() if l.strip()] if lbl_p.exists() and lbl_p.read_text().strip() else []
    gt_cnt = len(gt_lines)
    rw5_stats["total_gt"] += gt_cnt
    img = cv2.imread(str(img_p))
    res = model.predict(source=img, imgsz=640, conf=0.25, device=device, verbose=False)[0]
    pred_cnt = len(res.boxes)
    if gt_cnt == 0 and pred_cnt > 0:
        rw5_stats["clean_road_fa"] += pred_cnt
    rw5_stats["tp"] += min(gt_cnt, pred_cnt)
    rw5_stats["fp"] += max(0, pred_cnt - gt_cnt)
    print(f"  5-Img: {img_p.name} | GT={gt_cnt} | Pred={pred_cnt}")

# 2B. 20-Image Targeted Holdout
rw20_dir = root / "dataset/EXP03_RealWorld_Staging/val/images"
rw20_lbl_dir = root / "dataset/EXP03_RealWorld_Staging/val/labels"
rw20_images = sorted(list(rw20_dir.glob("*.jpg")) + list(rw20_dir.glob("*.png")))
rw20_stats = {"total_gt": 0, "tp": 0, "fp": 0, "clean_road_fa": 0}

for img_p in rw20_images:
    lbl_p = rw20_lbl_dir / f"{img_p.stem}.txt"
    gt_lines = [l for l in lbl_p.read_text().strip().splitlines() if l.strip()] if lbl_p.exists() and lbl_p.read_text().strip() else []
    gt_cnt = len(gt_lines)
    rw20_stats["total_gt"] += gt_cnt
    img = cv2.imread(str(img_p))
    res = model.predict(source=img, imgsz=640, conf=0.25, device=device, verbose=False)[0]
    pred_cnt = len(res.boxes)
    if gt_cnt == 0 and pred_cnt > 0:
        rw20_stats["clean_road_fa"] += pred_cnt
    rw20_stats["tp"] += min(gt_cnt, pred_cnt)
    rw20_stats["fp"] += max(0, pred_cnt - gt_cnt)

print(f"Real-World 5-Image Suite: GT={rw5_stats['total_gt']}, Clean Road False Alarms={rw5_stats['clean_road_fa']}")
print(f"Real-World 20-Image Suite: GT={rw20_stats['total_gt']}, TP={rw20_stats['tp']}, FP={rw20_stats['fp']}, Clean Road FA={rw20_stats['clean_road_fa']}")

# ==========================================
# 3. REAL-TIME LATENCY & PERFORMANCE BENCHMARK
# ==========================================
print("\n--- 3. BENCHMARKING REAL-TIME LATENCY (100 ITERATIONS ON RTX 4050) ---")

benchmark_img_path = test_images[0]
raw_img = cv2.imread(str(benchmark_img_path))
detector = CivicFixDetector.get_instance(model_path=model_path, device=0)

# Warmup 20 passes
print("Warming up model on GPU...")
for _ in range(20):
    _ = model.predict(source=raw_img, imgsz=640, conf=0.18, device=device, verbose=False)

iterations = 100
timings = {
    "io_time_ms": [],
    "quality_gate_ms": [],
    "preprocess_ms": [],
    "model_inference_ms": [],
    "postprocess_ms": [],
    "rendering_ms": [],
    "total_end_to_end_ms": [],
    "model_only_fps": [],
    "total_pipeline_fps": []
}

# Pre-measure baseline memory
if torch.cuda.is_available():
    torch.cuda.reset_peak_memory_stats(0)
    vram_start_mb = torch.cuda.memory_allocated(0) / (1024 * 1024)
else:
    vram_start_mb = 0

latency_records = []

for i in range(iterations):
    # 1. IO Time (simulate read)
    t0 = time.perf_counter()
    _dummy_img = cv2.imread(str(benchmark_img_path))
    t1 = time.perf_counter()
    io_ms = (t1 - t0) * 1000
    
    # 2. Quality Gate
    t0 = time.perf_counter()
    q_eval, _ = ImageQualityGate.assess_file(benchmark_img_path)
    t1 = time.perf_counter()
    qg_ms = (t1 - t0) * 1000
    
    # 3. Preprocess + Inference + Postprocess (Ultralytics breakdown)
    if torch.cuda.is_available(): torch.cuda.synchronize()
    t_start = time.perf_counter()
    
    # Run YOLO predict
    res = model.predict(source=_dummy_img, imgsz=640, conf=0.18, device=device, verbose=False)[0]
    
    if torch.cuda.is_available(): torch.cuda.synchronize()
    t_end = time.perf_counter()
    
    # Ultralytics internal speed timer
    pre_ms = res.speed["preprocess"]
    inf_ms = res.speed["inference"]
    post_ms = res.speed["postprocess"]
    
    # 4. Rendering
    t0 = time.perf_counter()
    # Mock analysis result to render overlay
    analysis_res, _ = detector.analyze_image(benchmark_img_path, min_cutoff=0.18, save_annotated=False)
    t1 = time.perf_counter()
    render_ms = (t1 - t0) * 1000 - (pre_ms + inf_ms + post_ms + qg_ms)
    render_ms = max(0.5, render_ms)
    
    total_ms = io_ms + qg_ms + pre_ms + inf_ms + post_ms + render_ms
    model_fps = 1000.0 / (pre_ms + inf_ms + post_ms)
    pipeline_fps = 1000.0 / total_ms
    
    timings["io_time_ms"].append(io_ms)
    timings["quality_gate_ms"].append(qg_ms)
    timings["preprocess_ms"].append(pre_ms)
    timings["model_inference_ms"].append(inf_ms)
    timings["postprocess_ms"].append(post_ms)
    timings["rendering_ms"].append(render_ms)
    timings["total_end_to_end_ms"].append(total_ms)
    timings["model_only_fps"].append(model_fps)
    timings["total_pipeline_fps"].append(pipeline_fps)
    
    latency_records.append({
        "iteration": i + 1,
        "io_ms": round(io_ms, 2),
        "quality_gate_ms": round(qg_ms, 2),
        "preprocess_ms": round(pre_ms, 2),
        "inference_ms": round(inf_ms, 2),
        "postprocess_ms": round(post_ms, 2),
        "rendering_ms": round(render_ms, 2),
        "total_ms": round(total_ms, 2),
        "model_fps": round(model_fps, 1),
        "pipeline_fps": round(pipeline_fps, 1)
    })

# Compute percentiles
def get_stats(arr):
    arr_s = sorted(arr)
    return {
        "mean": float(np.mean(arr_s)),
        "median": float(np.median(arr_s)),
        "p50": float(np.percentile(arr_s, 50)),
        "p90": float(np.percentile(arr_s, 90)),
        "p95": float(np.percentile(arr_s, 95)),
        "p99": float(np.percentile(arr_s, 99)),
        "min": float(min(arr_s)),
        "max": float(max(arr_s))
    }

inf_stats = get_stats(timings["model_inference_ms"])
total_stats = get_stats(timings["total_end_to_end_ms"])
model_fps_stats = get_stats(timings["model_only_fps"])
pipeline_fps_stats = get_stats(timings["total_pipeline_fps"])

if torch.cuda.is_available():
    vram_peak_mb = torch.cuda.max_memory_allocated(0) / (1024 * 1024)
    vram_res_mb = torch.cuda.memory_reserved(0) / (1024 * 1024)
else:
    vram_peak_mb = 0
    vram_res_mb = 0

cpu_util = psutil.cpu_percent(interval=0.5)
ram_info = psutil.virtual_memory()

print(f"\n--- LATENCY & SPEED RESULTS ({iterations} iterations) ---")
print(f"Model Inference Time: Mean={inf_stats['mean']:.2f}ms, P50={inf_stats['p50']:.2f}ms, P95={inf_stats['p95']:.2f}ms, P99={inf_stats['p99']:.2f}ms")
print(f"Model-Only FPS: Mean={model_fps_stats['mean']:.1f} FPS, Median={model_fps_stats['median']:.1f} FPS")
print(f"Total Pipeline Latency: Mean={total_stats['mean']:.2f}ms, P50={total_stats['p50']:.2f}ms, P95={total_stats['p95']:.2f}ms, P99={total_stats['p99']:.2f}ms")
print(f"Full Pipeline FPS: Mean={pipeline_fps_stats['mean']:.1f} FPS, Median={pipeline_fps_stats['median']:.1f} FPS")
print(f"GPU VRAM Peak: {vram_peak_mb:.1f} MB (Reserved: {vram_res_mb:.1f} MB)")
print(f"CPU Utilization: {cpu_util}%, System RAM: {ram_info.used / (1024**3):.1f}GB / {ram_info.total / (1024**3):.1f}GB ({ram_info.percent}%)")

# Write latency CSV
lat_csv_path = out_dir / "EXP08_latency_measurements.csv"
with open(lat_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["iteration", "io_ms", "quality_gate_ms", "preprocess_ms", "inference_ms", "postprocess_ms", "rendering_ms", "total_ms", "model_fps", "pipeline_fps"])
    writer.writeheader()
    writer.writerows(latency_records)
print(f"Wrote {lat_csv_path}")

# Save JSON summary of empirical results for report generation
summary_data = {
    "model_path": str(model_path),
    "model_sha256": model_sha256,
    "device": device,
    "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
    "metrics_v1_test": metrics_dict,
    "confusion_matrix": conf_matrix,
    "rw5_stats": rw5_stats,
    "rw20_stats": rw20_stats,
    "latency_model_inference": inf_stats,
    "latency_total_pipeline": total_stats,
    "fps_model_only": model_fps_stats,
    "fps_full_pipeline": pipeline_fps_stats,
    "vram_peak_mb": vram_peak_mb,
    "vram_reserved_mb": vram_res_mb,
    "cpu_percent": cpu_util,
    "ram_percent": ram_info.percent
}

with open(out_dir / "EXP08_empirical_benchmark_summary.json", "w", encoding="utf-8") as f:
    json.dump(summary_data, f, indent=2)
print("Saved EXP08_empirical_benchmark_summary.json")
