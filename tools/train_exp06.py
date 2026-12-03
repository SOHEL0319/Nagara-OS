#!/usr/bin/env python3
r"""
CivicFix AI — EXP06 Controlled Experiment Training Script
=========================================================
Architecture  : YOLO26s (10M parameters)
Input Size    : imgsz=800
Starting Base : yolo26s.pt (official pretrained base weights at 's' scale)
Dataset       : C:\CivicFix_AI\dataset\CivicFix_EXP05\data.yaml (EXP05-A dataset, unchanged)
Output Run    : C:\CivicFix_AI\models\CivicFix_Enhanced_EXP06
Batch Size    : 8 (optimal for RTX 4050 6GB VRAM, peak ~3.0GB)
Epochs        : 60 (patience 15)
Device        : 0 (CUDA GPU)
"""

import sys
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import torch
from ultralytics import YOLO

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
STARTING_MODEL = "yolo26s.pt"
DATA_YAML = PROJECT_ROOT / "dataset" / "CivicFix_EXP05" / "data.yaml"
OUTPUT_PROJECT = PROJECT_ROOT / "models"
RUN_NAME = "CivicFix_Enhanced_EXP06"

def main():
    print("=" * 80)
    print("CIVICFIX AI — EXP06 CONTROLLED EXPERIMENT TRAINING (YOLO26s @ 800px)")
    print("=" * 80)
    print(f"Timestamp          : {datetime.now(timezone.utc).isoformat()}")
    print(f"CUDA Available     : {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU Device         : {torch.cuda.get_device_name(0)}")
        print(f"Total VRAM         : {torch.cuda.get_device_properties(0).total_memory / (1024**3):.2f} GB")
    print(f"Model Architecture : YOLO26s ({STARTING_MODEL})")
    print(f"Dataset YAML       : {DATA_YAML}")
    print(f"Image Resolution   : 800")
    print(f"Batch Size         : 8")
    print(f"Run Output         : {OUTPUT_PROJECT / RUN_NAME}")
    print("=" * 80)

    assert DATA_YAML.exists(), f"Dataset YAML missing: {DATA_YAML}"

    # Load starting model
    model = YOLO(STARTING_MODEL)
    print(f"Loaded {STARTING_MODEL} with {sum(p.numel() for p in model.model.parameters()):,} parameters.")

    start_time = time.time()
    print("\nStarting EXP06 training loop...\n")

    results = model.train(
        data=str(DATA_YAML),
        epochs=60,
        patience=15,
        batch=8,
        imgsz=800,
        device=0,
        workers=2,
        seed=42,
        amp=True,
        cache=False,
        project=str(OUTPUT_PROJECT),
        name=RUN_NAME,
        exist_ok=True,
        lr0=0.002,
        lrf=0.01,
        warmup_epochs=3.0,
        close_mosaic=10,
        degrees=5.0,
        perspective=0.0005,
        shear=2.0,
        scale=0.2,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        flipud=0.0,
        fliplr=0.5,
        mosaic=1.0,
        mixup=0.0,
        copy_paste=0.0,
        val=True,
        save=True,
        save_period=-1,
        plots=True,
        verbose=True
    )

    elapsed_sec = time.time() - start_time
    print("\n" + "=" * 80)
    print(f"EXP06 TRAINING COMPLETED IN {elapsed_sec / 60:.2f} MINUTES ({elapsed_sec:.1f}s)")
    print(f"Best Weights Saved At: {OUTPUT_PROJECT / RUN_NAME / 'weights' / 'best.pt'}")
    print("=" * 80)

if __name__ == "__main__":
    main()
