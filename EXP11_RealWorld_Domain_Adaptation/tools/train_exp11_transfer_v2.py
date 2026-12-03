"""
CivicFix AI — EXP11 Run 2 Transfer Fine-Tuning Runner
Model: CivicFix_EXP11_Transfer_V2
Base Checkpoint: models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt
Dataset: EXP11_RealWorld_Domain_Adaptation/configs/civicfix_v5.yaml
Hyperparameters:
  epochs=60, imgsz=640, batch=8, lr0=0.0015, lrf=0.01
  mosaic=0.6, close_mosaic=12, scale=0.5, hsv_v=0.4, fliplr=0.5
"""

import os
import sys
import hashlib
from pathlib import Path
from ultralytics import YOLO

REPO_ROOT = Path("C:/CivicFix_AI").resolve()
BASE_CHECKPOINT = REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
EXPECTED_BASE_SHA256 = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"

def verify_base_checkpoint():
    h = hashlib.sha256(open(BASE_CHECKPOINT, "rb").read()).hexdigest().upper()
    if h != EXPECTED_BASE_SHA256:
        raise ValueError(f"Base checkpoint mutated! Expected {EXPECTED_BASE_SHA256}, got {h}")
    print(f"[PRE-FLIGHT] Base checkpoint verified: {h}")

def main():
    verify_base_checkpoint()
    
    data_yaml = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "configs" / "civicfix_v5.yaml"
    project_dir = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "models"
    
    print(f"[TRAIN] Loading base checkpoint from: {BASE_CHECKPOINT}")
    model = YOLO(str(BASE_CHECKPOINT))
    
    print("[TRAIN] Starting EXP11 Run 2 transfer training (60 epochs, imgsz=640, batch=8, device=0)...")
    results = model.train(
        data=str(data_yaml),
        epochs=60,
        imgsz=640,
        batch=8,
        lr0=0.0015,
        lrf=0.01,
        mosaic=0.6,
        close_mosaic=12,
        scale=0.5,
        hsv_v=0.4,
        fliplr=0.5,
        project=str(project_dir),
        name="CivicFix_EXP11_Transfer_V2",
        device=0,
        workers=2,
        plots=True,
        exist_ok=True
    )
    
    print("\n[TRAIN] Training complete!")
    best_pt = project_dir / "CivicFix_EXP11_Transfer_V2" / "weights" / "best.pt"
    if best_pt.exists():
        best_hash = hashlib.sha256(open(best_pt, "rb").read()).hexdigest().upper()
        print(f"[SUCCESS] Best checkpoint produced: {best_pt} (SHA-256: {best_hash})")
    else:
        print("[WARNING] best.pt not found at expected path!")

if __name__ == "__main__":
    main()
