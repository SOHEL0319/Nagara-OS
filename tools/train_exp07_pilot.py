r"""
CivicFix AI — EXP07 Safe 3-Epoch Pilot Training Script
Strictly enforces:
- Exactly 3 epochs
- Starting checkpoint: models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt
- Dedicated output directory: models/CivicFix_Enhanced_EXP07
- Protected assets invariant checks before and after training
"""

import sys
import os
import time
import json
import hashlib
from pathlib import Path
import torch
from ultralytics import YOLO

BASE_DIR = Path(r"C:\CivicFix_AI")

# Baseline invariants
EXPECTED_EXP04_HASH = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
EXPECTED_EXP01_HASH = "8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B"
EXPECTED_HOLDOUT_IMG_HASH = "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
EXPECTED_HOLDOUT_LBL_HASH = "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
EXPECTED_DB_HASH = "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
EXPECTED_DB_SIZE = 94208
EXPECTED_UPLOADS_COUNT = 71
EXPECTED_ANNOTATED_COUNT = 87

def get_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def verify_invariants(tag="BEFORE"):
    print(f"[{tag}] Verifying baseline invariants...")
    exp04_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
    exp01_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP01" / "weights" / "best.pt"
    h_img_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
    h_lbl_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "labels" / "real_pothole_001.txt"
    db_p = BASE_DIR / "storage" / "civicfix.db"

    assert get_sha256(exp04_p) == EXPECTED_EXP04_HASH, "EXP04 checkpoint modified!"
    assert get_sha256(exp01_p) == EXPECTED_EXP01_HASH, "EXP01 checkpoint modified!"
    assert get_sha256(h_img_p) == EXPECTED_HOLDOUT_IMG_HASH, "Holdout image modified!"
    assert get_sha256(h_lbl_p) == EXPECTED_HOLDOUT_LBL_HASH, "Holdout label modified!"
    assert get_sha256(db_p) == EXPECTED_DB_HASH, "SQLite DB modified!"
    assert db_p.stat().st_size == EXPECTED_DB_SIZE, "SQLite DB size changed!"
    
    cnt_uploads = len(list((BASE_DIR / "storage" / "uploads").glob("*")))
    cnt_ann = len(list((BASE_DIR / "storage" / "annotated").glob("*")))
    assert cnt_uploads == EXPECTED_UPLOADS_COUNT, f"Uploads count mismatch: {cnt_uploads} vs {EXPECTED_UPLOADS_COUNT}"
    assert cnt_ann == EXPECTED_ANNOTATED_COUNT, f"Annotated count mismatch: {cnt_ann} vs {EXPECTED_ANNOTATED_COUNT}"
    print(f"[{tag}] All baseline invariants verified successfully.")

def main():
    print("======================================================================")
    print("CIVICFIX AI — EXP07 SAFE 3-EPOCH PILOT EXECUTION")
    print("======================================================================")
    
    # Pre-training verification
    verify_invariants("PRE-TRAINING")
    
    # Environment info
    import ultralytics
    print(f"Ultralytics Version: {ultralytics.__version__}")
    print(f"PyTorch Version: {torch.__version__}")
    print(f"CUDA Available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"CUDA Device: {torch.cuda.get_device_name(0)}")
        print(f"Total VRAM: {round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2)} GB")
    
    start_checkpoint = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
    dataset_yaml = BASE_DIR / "dataset" / "CivicFix_EXP07" / "data.yaml"
    output_project = BASE_DIR / "models"
    output_name = "CivicFix_Enhanced_EXP07"
    
    assert start_checkpoint.exists(), f"Starting checkpoint {start_checkpoint} not found!"
    assert dataset_yaml.exists(), f"Dataset config {dataset_yaml} not found!"
    
    # Strictly lock epochs to 3
    EPOCHS = 3
    BATCH = 8
    IMGSZ = 640
    DEVICE = 0
    WORKERS = 2
    LR0 = 0.001
    SEED = 42
    
    print("\nTraining Parameters:")
    print(f"  Starting Weights: {start_checkpoint}")
    print(f"  Dataset:          {dataset_yaml}")
    print(f"  Epochs:           {EPOCHS} (LOCKED PILOT CONSTRAINT)")
    print(f"  Batch Size:       {BATCH}")
    print(f"  Image Size:       {IMGSZ}")
    print(f"  Device:           {DEVICE}")
    print(f"  Initial LR (lr0): {LR0}")
    print(f"  Seed:             {SEED}")
    print(f"  Output Dir:       {output_project / output_name}")
    print("======================================================================\n")
    
    # Reset peak memory stats
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
        
    start_time = time.time()
    
    # Initialize YOLO from EXP04 best weights
    model = YOLO(str(start_checkpoint))
    
    # Run 3-epoch pilot training
    print("Starting YOLO.train()...")
    train_results = model.train(
        data=str(dataset_yaml),
        epochs=EPOCHS,
        batch=BATCH,
        imgsz=IMGSZ,
        device=DEVICE,
        workers=WORKERS,
        project=str(output_project),
        name=output_name,
        exist_ok=True,
        save=True,
        lr0=LR0,
        seed=SEED,
        plots=True,
        amp=True,
        verbose=True
    )
    
    elapsed_time = time.time() - start_time
    peak_vram = round(torch.cuda.max_memory_allocated(0) / 1e9, 2) if torch.cuda.is_available() else 0.0
    print("\n======================================================================")
    print(f"TRAINING COMPLETE IN {round(elapsed_time, 2)}s ({round(elapsed_time / 60, 2)} min)")
    print(f"Peak VRAM Allocated: {peak_vram} GB")
    print("======================================================================\n")
    
    # Post-training invariant check
    verify_invariants("POST-TRAINING")
    
    # Verify EXP07 checkpoint outputs
    exp07_best = output_project / output_name / "weights" / "best.pt"
    exp07_last = output_project / output_name / "weights" / "last.pt"
    csv_path = output_project / output_name / "results.csv"
    
    assert exp07_best.exists(), f"EXP07 best.pt not found at {exp07_best}!"
    assert exp07_last.exists(), f"EXP07 last.pt not found at {exp07_last}!"
    assert csv_path.exists(), f"results.csv not found at {csv_path}!"
    
    best_hash = get_sha256(exp07_best)
    best_size = exp07_best.stat().st_size
    print(f"EXP07 best.pt created successfully:")
    print(f"  Path: {exp07_best}")
    print(f"  Size: {best_size} bytes")
    print(f"  SHA256: {best_hash}")
    
    # Parse results.csv
    csv_lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    header = [h.strip() for h in csv_lines[0].split(",")]
    epoch_records = []
    for line in csv_lines[1:]:
        vals = [v.strip() for v in line.split(",")]
        record = dict(zip(header, vals))
        epoch_records.append(record)
        print(f"Epoch {record.get('epoch', '?')}: "
              f"train/box_loss={record.get('train/box_loss', '?')}, "
              f"train/cls_loss={record.get('train/cls_loss', '?')}, "
              f"val/box_loss={record.get('val/box_loss', '?')}, "
              f"val/cls_loss={record.get('val/cls_loss', '?')}, "
              f"metrics/mAP50(B)={record.get('metrics/mAP50(B)', '?')}")

    summary = {
        "status": "SUCCESS",
        "experiment": "CivicFix_Enhanced_EXP07",
        "epochs_completed": len(epoch_records),
        "target_epochs": EPOCHS,
        "elapsed_seconds": round(elapsed_time, 2),
        "peak_vram_gb": peak_vram,
        "starting_checkpoint": str(start_checkpoint),
        "starting_checkpoint_hash": EXPECTED_EXP04_HASH,
        "best_checkpoint": str(exp07_best),
        "best_checkpoint_hash": best_hash,
        "best_checkpoint_size": best_size,
        "epochs": epoch_records
    }
    
    out_summary_path = BASE_DIR / "reports" / "EXP07_pilot_training_summary.json"
    out_summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nTraining summary written to: {out_summary_path}")

if __name__ == "__main__":
    main()

