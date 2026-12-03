#!/usr/bin/env python3
r"""
CivicFix AI — EXP05-B Robust Training Execution Script (imgsz=800)
==================================================================
Executes EXP05-B training:
- Starting Checkpoint: C:\CivicFix_AI\checkpoints\V1_final\CivicFix_V1_best.pt (SAME as EXP05-A)
- Dataset YAML       : C:\CivicFix_AI\dataset\CivicFix_EXP05\data.yaml (SAME as EXP05-A)
- Image Size         : 800 (ONLY CHANGE)
- Batch Size         : 8
- Device             : 0 (RTX 4050 Laptop GPU)
- Epochs             : 60 (patience 15)
- Seed               : 42
- AMP                : True
- Cache              : False
- Augmentations      : close_mosaic=10, degrees=5.0, perspective=0.0005, shear=2.0, scale=0.2, hsv_h=0.015, hsv_s=0.4, hsv_v=0.4
- Learning Rate      : lr0=0.002, lrf=0.01, warmup_epochs=3.0 (SAME as EXP05-A)
- Output Model       : C:\CivicFix_AI\models\CivicFix_Enhanced_EXP05_B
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
STARTING_CHECKPOINT = PROJECT_ROOT / "checkpoints" / "V1_final" / "CivicFix_V1_best.pt"
DATA_YAML = PROJECT_ROOT / "dataset" / "CivicFix_EXP05" / "data.yaml"
OUTPUT_PROJECT = PROJECT_ROOT / "models"
RUN_NAME = "CivicFix_Enhanced_EXP05_B"

def main():
    print("=" * 80)
    print("CIVICFIX AI — EXP05-B REAL-WORLD ROBUSTNESS TRAINING (imgsz=800)")
    print("=" * 80)
    print(f"Timestamp          : {datetime.now(timezone.utc).isoformat()}")
    print(f"CUDA Available     : {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU Device         : {torch.cuda.get_device_name(0)}")
        print(f"Total VRAM         : {torch.cuda.get_device_properties(0).total_memory / (1024**3):.2f} GB")
    print(f"Starting Weights   : {STARTING_CHECKPOINT}")
    print(f"Dataset YAML       : {DATA_YAML}")
    print(f"Image Resolution   : 800 (EXP05-A used 640)")
    print(f"Run Output         : {OUTPUT_PROJECT / RUN_NAME}")
    print("=" * 80)

    assert STARTING_CHECKPOINT.exists(), f"Starting checkpoint missing: {STARTING_CHECKPOINT}"
    assert DATA_YAML.exists(), f"Dataset YAML missing: {DATA_YAML}"

    # Initialize model with starting checkpoint
    model = YOLO(str(STARTING_CHECKPOINT))

    start_time = time.time()
    print("\nStarting EXP05-B training loop...\n")

    results = model.train(
        data=str(DATA_YAML),
        epochs=60,
        patience=15,
        batch=8,
        imgsz=800,  # ONLY CHANGE: 800px instead of 640px
        device=0,
        workers=2,
        seed=42,
        amp=True,
        cache=False,
        project=str(OUTPUT_PROJECT),
        name=RUN_NAME,
        exist_ok=True,
        # Conservative transfer fine-tuning hyperparameters (exact same as EXP05-A)
        lr0=0.002,
        lrf=0.01,
        warmup_epochs=3.0,
        # Conservative real-world augmentations (exact same as EXP05-A)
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
    print(f"EXP05-B TRAINING COMPLETED IN {elapsed_sec/60:.2f} MINUTES")
    best_weights = OUTPUT_PROJECT / RUN_NAME / "weights" / "best.pt"
    print(f"Best Weights: {best_weights} (exists: {best_weights.exists()})")
    print("=" * 80)

if __name__ == "__main__":
    main()
