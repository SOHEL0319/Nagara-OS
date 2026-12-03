"""
Diagnostic Script for Pothole Miss Investigation (Tasks 1, 2, 3)
"""
import os
import time
from pathlib import Path
import cv2
import torch
from ultralytics import YOLO
from PIL import Image

IMAGE_PATH = Path(r"C:\CivicFix_AI\storage\uploads\scan_598da86a5c05.webp")
MODEL_PATH = Path(r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt")
OUTPUT_DIR = Path(r"C:\CivicFix_AI\reports\annotated_diagnostic")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 70)
print("CIVICFIX AI — DEEP DIAGNOSTIC: POTHOLE INVESTIGATION")
print("=" * 70)

# Task 1 details
im_pil = Image.open(IMAGE_PATH)
orig_w, orig_h = im_pil.size
img_bgr = cv2.imread(str(IMAGE_PATH))

print(f"Source image: {IMAGE_PATH}")
print(f"Original resolution: {orig_w}x{orig_h} (Width={orig_w}, Height={orig_h})")
print(f"Active model: {MODEL_PATH}")
model = YOLO(str(MODEL_PATH))
print(f"Device: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'}")
print(f"Class names: {model.names}")
print()

# Task 2: Raw Confidence Investigation
print("=" * 70)
print("TASK 2: RAW CONFIDENCE INVESTIGATION (imgsz=640)")
print("=" * 70)

conf_levels = [0.01, 0.05, 0.10, 0.15, 0.20, 0.25]
task2_results = {}

for c in conf_levels:
    res = model.predict(
        source=img_bgr,
        imgsz=640,
        conf=c,
        device=0,
        verbose=False
    )[0]
    
    # Save annotated
    ann_img = res.plot(pil=False)
    out_file = OUTPUT_DIR / f"diagnostic_conf_{int(c*100):02d}.jpg"
    cv2.imwrite(str(out_file), ann_img)
    
    dets = []
    for box in res.boxes:
        cls_id = int(box.cls[0].item())
        cls_name = model.names[cls_id]
        conf_val = float(box.conf[0].item())
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        bw = x2 - x1
        bh = y2 - y1
        dets.append({
            "class": cls_name,
            "cls_id": cls_id,
            "confidence": conf_val,
            "xyxy": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
            "width": round(bw, 1),
            "height": round(bh, 1)
        })
    task2_results[c] = dets
    print(f"\n--- CONFIDENCE LEVEL: {c:.2f} (Total Detections: {len(dets)}) ---")
    print(f"Annotated saved to: {out_file}")
    if not dets:
        print("  NO DETECTIONS FOUND")
    for i, d in enumerate(dets, 1):
        print(f"  {i:2d}. Class: {d['class']} | Conf: {d['confidence']:.4f} | BBox: {d['xyxy']} | W={d['width']:.1f}, H={d['height']:.1f}")

# Task 3: Multi-Resolution Test (conf=0.01)
print("\n" + "=" * 70)
print("TASK 3: MULTI-RESOLUTION TEST (conf=0.01)")
print("=" * 70)

resolutions = [640, 800, 960]
task3_results = {}

for r in resolutions:
    # Warmup
    _ = model.predict(source=img_bgr, imgsz=r, conf=0.01, device=0, verbose=False)
    
    # Measure timing over 5 passes
    times = []
    res_last = None
    for _ in range(5):
        t0 = time.perf_counter()
        res_last = model.predict(source=img_bgr, imgsz=r, conf=0.01, device=0, verbose=False)[0]
        times.append((time.perf_counter() - t0) * 1000.0)
    avg_latency = sum(times) / len(times)
    
    pothole_boxes = []
    for box in res_last.boxes:
        cls_id = int(box.cls[0].item())
        if cls_id == 0:  # pothole
            conf_val = float(box.conf[0].item())
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            bw = x2 - x1
            bh = y2 - y1
            pothole_boxes.append({
                "conf": conf_val,
                "xyxy": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                "width": round(bw, 1),
                "height": round(bh, 1)
            })
    
    highest_conf = max([b["conf"] for b in pothole_boxes]) if pothole_boxes else 0.0
    highest_box = max(pothole_boxes, key=lambda b: b["conf"]) if pothole_boxes else None
    
    task3_results[r] = {
        "latency_ms": round(avg_latency, 2),
        "total_detections": len(res_last.boxes),
        "pothole_count": len(pothole_boxes),
        "highest_pothole_conf": round(highest_conf, 4),
        "highest_box": highest_box
    }
    
    # Save multi-res annotated
    res_ann = res_last.plot(pil=False)
    res_out = OUTPUT_DIR / f"diagnostic_res_{r}.jpg"
    cv2.imwrite(str(res_out), res_ann)
    
    print(f"\n--- Resolution: {r}x{r} ---")
    print(f"Avg Inference Latency: {avg_latency:.2f} ms")
    print(f"Total Detections (conf>=0.01): {len(res_last.boxes)}")
    print(f"Pothole Detections: {len(pothole_boxes)}")
    print(f"Highest Pothole Conf: {highest_conf:.4f}")
    if highest_box:
        print(f"Highest Box: Conf={highest_box['conf']:.4f}, W={highest_box['width']}, H={highest_box['height']}, BBox={highest_box['xyxy']}")

print("\n" + "=" * 70)
print("DIAGNOSTIC DATA COLLECTION COMPLETED")
print("=" * 70)
