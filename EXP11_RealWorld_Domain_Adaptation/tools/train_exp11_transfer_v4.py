"""
CivicFix AI — EXP11 Run 4 Transfer Fine-Tuning Runner
Model: CivicFix_EXP11_Transfer_V4
Base Checkpoint: EXP11_RealWorld_Domain_Adaptation/models/CivicFix_EXP11_Transfer_V2/weights/best.pt
Dataset: EXP11_RealWorld_Domain_Adaptation/configs/civicfix_v7.yaml
Hyperparameters:
  epochs=45, imgsz=800, batch=6, lr0=0.0008, lrf=0.01
  box=8.5, cls=0.6, mosaic=0.5, close_mosaic=10, scale=0.5, hsv_v=0.35, fliplr=0.5
"""

import os
import sys
import hashlib
from pathlib import Path
from ultralytics import YOLO

REPO_ROOT = Path("C:/CivicFix_AI").resolve()
EXP11_ROOT = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation"
RUN2_CHECKPOINT = EXP11_ROOT / "models" / "CivicFix_EXP11_Transfer_V2" / "weights" / "best.pt"
EXPECTED_RUN2_SHA256 = "E157B4BCF0B64F61E40738B837CF715685B5C41BAE06E8768C82C0C586D699A6"

def verify_run2_checkpoint():
    if not RUN2_CHECKPOINT.exists():
        raise FileNotFoundError(f"Run 2 checkpoint missing at: {RUN2_CHECKPOINT}")
    h = hashlib.sha256(open(RUN2_CHECKPOINT, "rb").read()).hexdigest().upper()
    if h != EXPECTED_RUN2_SHA256:
        raise ValueError(f"Run 2 checkpoint hash mismatch! Expected {EXPECTED_RUN2_SHA256}, got {h}")
    print(f"[PRE-FLIGHT] Run 2 base checkpoint verified: {h}")

def main():
    verify_run2_checkpoint()
    
    data_yaml = EXP11_ROOT / "configs" / "civicfix_v7.yaml"
    project_dir = EXP11_ROOT / "models"
    
    print(f"[TRAIN] Loading Run 2 checkpoint from: {RUN2_CHECKPOINT}")
    model = YOLO(str(RUN2_CHECKPOINT))
    
    print("[TRAIN] Starting EXP11 Run 4 fine-tuning (45 epochs, imgsz=800, batch=6, device=0)...")
    results = model.train(
        data=str(data_yaml),
        epochs=45,
        imgsz=800,
        batch=6,
        lr0=0.0008,
        lrf=0.01,
        box=8.5,
        cls=0.6,
        mosaic=0.5,
        close_mosaic=10,
        scale=0.5,
        hsv_v=0.35,
        fliplr=0.5,
        project=str(project_dir),
        name="CivicFix_EXP11_Transfer_V4",
        device=0,
        workers=2,
        plots=True,
        exist_ok=True
    )
    
    print("\n[TRAIN] Training complete!")
    best_pt = project_dir / "CivicFix_EXP11_Transfer_V4" / "weights" / "best.pt"
    if best_pt.exists():
        best_hash = hashlib.sha256(open(best_pt, "rb").read()).hexdigest().upper()
        print(f"[SUCCESS] Best checkpoint produced: {best_pt} (SHA-256: {best_hash})")
    else:
        print("[WARNING] best.pt not found at expected path!")

if __name__ == "__main__":
    main()
