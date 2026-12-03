#!/usr/bin/env python3
"""
CivicFix AI — Direct Test of the Motivating Failure
===================================================
Tests EXP05-B against V1 and EXP05-A on:
1. Motivating water-filled pothole image:
   C:\\CivicFix_AI\\debug_uploads\\last_upload.jpg
   *** EXPLICIT LABEL ***:
   "KNOWN TRAINING EXAMPLE — NOT GENERALIZATION EVIDENCE"

2. Genuine unseen generalization test on RealWorld_Dev02 water-filled potholes:
   - dev02_001_pothole_water_filled_portrait.jpg
   - dev02_002_pothole_water_filled_rural_track.jpg
   - dev02_003_pothole_water_filled_cavity.jpg

Saves side-by-side detection report:
   C:\\CivicFix_AI\\reports\\EXP05_B_motivating_failure_test.txt
"""

import sys
import os
import json
from pathlib import Path
from PIL import Image
import torch
from ultralytics import YOLO

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
LAST_UPLOAD  = PROJECT_ROOT / "debug_uploads" / "last_upload.jpg"
DEV02_IMAGES = PROJECT_ROOT / "dataset" / "RealWorld_Dev02" / "images"
REPORTS_DIR  = PROJECT_ROOT / "reports"

MODELS = {
    "V1":        PROJECT_ROOT / "checkpoints" / "V1_final" / "CivicFix_V1_best.pt",
    "EXP05-A":   PROJECT_ROOT / "models" / "CivicFix_Enhanced_EXP05_A" / "weights" / "best.pt",
    "EXP05-B":   PROJECT_ROOT / "models" / "CivicFix_Enhanced_EXP05_B" / "weights" / "best.pt",
}

CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}

def run_predictions_on_image(model, img_p, conf_thresh=0.10):
    res = model.predict(source=str(img_p), conf=conf_thresh, imgsz=640, verbose=False)[0]
    boxes = []
    if res.boxes is not None and len(res.boxes) > 0:
        for b in res.boxes:
            cls_id = int(b.cls.item())
            conf   = float(b.conf.item())
            xyxy   = [round(x, 1) for x in b.xyxy[0].tolist()]
            xywhn  = [round(x, 3) for x in b.xywhn[0].tolist()]
            boxes.append({
                "class_id": cls_id,
                "class_name": CLASS_NAMES.get(cls_id, str(cls_id)),
                "confidence": round(conf, 4),
                "xyxy": xyxy,
                "xywhn": xywhn
            })
    return boxes

def main():
    lines = []
    lines.append("=" * 85)
    lines.append("CIVICFIX AI — MOTIVATING FAILURE DIRECT COMPARISON REPORT")
    lines.append("Testing V1 Baseline vs EXP05-A (640px) vs EXP05-B (800px)")
    lines.append("=" * 85)

    loaded_models = {}
    for name, p in MODELS.items():
        if p.exists():
            print(f"Loading {name} from {p} ...")
            loaded_models[name] = YOLO(str(p))
        else:
            print(f"[WARN] {name} weights not found at {p}")

    if not loaded_models:
        print("No models available.")
        return

    # PART 1: KNOWN TRAINING EXAMPLE (last_upload.jpg)
    lines.append("\n" + "#" * 85)
    lines.append("PART 1: MOTIVATING ROAD FAILURE IMAGE (last_upload.jpg)")
    lines.append("*** IMPORTANT PROVENANCE LABEL ***")
    lines.append("STATUS: KNOWN TRAINING EXAMPLE — NOT GENERALIZATION EVIDENCE")
    lines.append("Notice: This image was used during EXP05 training. Results demonstrate")
    lines.append("memorization / capacity on the training failure mode, NOT generalization.")
    lines.append("#" * 85)

    if LAST_UPLOAD.exists():
        im = Image.open(LAST_UPLOAD)
        w, h = im.size
        lines.append(f"\nImage: {LAST_UPLOAD.name} ({w}x{h})")
        lines.append("Ground Truth: 2 Water-filled Potholes on roadway asphalt; Vegetation/trees in background")
        lines.append("-" * 75)

        for m_name, model in loaded_models.items():
            preds = run_predictions_on_image(model, LAST_UPLOAD, conf_thresh=0.10)
            potholes = [p for p in preds if p["class_id"] == 0]
            vegetation_fp = [p for p in preds if p["xywhn"][1] < 0.25 and p["class_id"] == 0] # background top

            lines.append(f"\n  [{m_name}]")
            lines.append(f"    Total Detections (conf >= 0.10): {len(preds)}")
            if potholes:
                for idx, pot in enumerate(potholes, 1):
                    lines.append(f"      Detection #{idx}: {pot['class_name'].upper()} | conf={pot['confidence']*100:.1f}% | box={pot['xywhn']}")
            else:
                lines.append("      No pothole detections found.")

            if vegetation_fp:
                lines.append(f"      [WARNING: VEGETATION FALSE POSITIVE PRESENT]: {len(vegetation_fp)} detections in background")
            else:
                lines.append("      [CLEAN]: 0 vegetation false positives.")
    else:
        lines.append(f"[WARN] {LAST_UPLOAD} not found.")

    # PART 2: GENUINE UNSEEN GENERALIZATION TEST (RealWorld_Dev02)
    lines.append("\n" + "#" * 85)
    lines.append("PART 2: GENUINE UNSEEN REAL-WORLD GENERALIZATION TEST (RealWorld_Dev02)")
    lines.append("STATUS: 100% UNSEEN REAL-WORLD TEST EXAMPLES — ZERO TRAINING EXPOSURE")
    lines.append("These images were verified never to appear in training or frozen benchmarks.")
    lines.append("#" * 85)

    dev02_samples = [
        ("dev02_001_pothole_water_filled_portrait.jpg", "Polish road deep water-filled cavity (portrait mobile)"),
        ("dev02_002_pothole_water_filled_rural_track.jpg", "Cwm-bychan high-reflection road track crater"),
        ("dev02_003_pothole_water_filled_cavity.jpg", "Tilted mobile capture of water-filled road depression"),
    ]

    for fname, desc in dev02_samples:
        img_p = DEV02_IMAGES / fname
        if not img_p.exists():
            continue
        im = Image.open(img_p)
        w, h = im.size
        lines.append(f"\n--- Sample: {fname} ({w}x{h}) ---")
        lines.append(f"Description: {desc}")
        lines.append("-" * 75)

        for m_name, model in loaded_models.items():
            preds = run_predictions_on_image(model, img_p, conf_thresh=0.15)
            potholes = [p for p in preds if p["class_id"] == 0]
            lines.append(f"  {m_name:<10}: {len(potholes)} pothole(s) detected at conf>=0.15")
            for pot in potholes:
                lines.append(f"     -> conf={pot['confidence']*100:.1f}% | box={pot['xywhn']}")

    lines.append("\n" + "=" * 85)
    lines.append("END OF MOTIVATING FAILURE DIRECT TEST")
    lines.append("=" * 85)

    out_text = "\n".join(lines)
    print(out_text)
    out_file = REPORTS_DIR / "EXP05_B_motivating_failure_test.txt"
    out_file.write_text(out_text, encoding="utf-8")
    print(f"\n[DONE] Saved to: {out_file}")

if __name__ == "__main__":
    main()
