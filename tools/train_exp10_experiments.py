"""
CivicFix AI - EXP10 Training Suite (Phases 11A through 11E)
Conducts controlled transfer-learning runs on RTX 4050 starting from EXP04.
"""

import sys
import time
import json
import shutil
import hashlib
from pathlib import Path
import torch
import pandas as pd
from ultralytics import YOLO

repo_root = Path("C:/CivicFix_AI")
dataset_yaml = repo_root / "dataset/CivicFix_V3_RealWorld/data.yaml"
starting_weights = repo_root / "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt"

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def run_experiment(exp_name, overrides):
    print(f"\n=================================================================")
    print(f"=== LAUNCHING EXPERIMENT: {exp_name} ===")
    print(f"=================================================================")
    print(f"Starting weights: {starting_weights}")
    print(f"Overrides: {overrides}")
    
    out_dir = repo_root / f"models/{exp_name}"
    if out_dir.exists():
        print(f"Directory {out_dir} already exists. Cleaning for fresh run...")
        shutil.rmtree(out_dir)
        
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.init()
        try:
            torch.cuda.reset_peak_memory_stats()
        except Exception:
            pass
    
    # Base arguments conforming to EXP04
    base_args = {
        "data": str(dataset_yaml),
        "epochs": 35,
        "patience": 12,
        "batch": 8,
        "imgsz": 640,
        "workers": 2,
        "device": 0,
        "amp": True,
        "project": str(repo_root / "models"),
        "name": exp_name,
        "exist_ok": True,
        "save": True,
        "save_period": 5,
        "plots": True,
        "verbose": True,
        # Baseline EXP04 augmentations
        "degrees": 5.0,
        "perspective": 0.0005,
        "shear": 2.0,
        "mosaic": 1.0,
        "close_mosaic": 10,
        "erasing": 0.4,
        "multi_scale": 0.0
    }
    
    # Apply overrides
    base_args.update(overrides)
    
    start_time = time.time()
    model = YOLO(str(starting_weights))
    
    # Train
    results = model.train(**base_args)
    duration = time.time() - start_time
    
    peak_alloc = torch.cuda.max_memory_allocated() / (1024 * 1024) if torch.cuda.is_available() else 0
    peak_res = torch.cuda.max_memory_reserved() / (1024 * 1024) if torch.cuda.is_available() else 0
    
    best_pt = out_dir / "weights/best.pt"
    last_pt = out_dir / "weights/last.pt"
    best_sha = compute_sha256(best_pt) if best_pt.exists() else "MISSING"
    last_sha = compute_sha256(last_pt) if last_pt.exists() else "MISSING"
    
    # Parse results.csv for best metrics
    results_csv = out_dir / "results.csv"
    best_metrics = {}
    if results_csv.exists():
        df_res = pd.read_csv(results_csv)
        df_res.columns = df_res.columns.str.strip()
        if "metrics/mAP50(B)" in df_res.columns:
            best_idx = df_res["metrics/mAP50(B)"].idxmax()
            best_row = df_res.loc[best_idx]
            best_metrics = {
                "best_epoch": int(best_row.get("epoch", best_idx + 1)),
                "precision": float(best_row.get("metrics/precision(B)", 0.0)),
                "recall": float(best_row.get("metrics/recall(B)", 0.0)),
                "mAP50": float(best_row.get("metrics/mAP50(B)", 0.0)),
                "mAP50_95": float(best_row.get("metrics/mAP50-95(B)", 0.0))
            }
            
    summary = {
        "experiment_name": exp_name,
        "duration_sec": round(duration, 2),
        "peak_allocated_mb": round(peak_alloc, 2),
        "peak_reserved_mb": round(peak_res, 2),
        "best_checkpoint": str(best_pt.relative_to(repo_root)).replace("\\", "/"),
        "best_sha256": best_sha,
        "last_sha256": last_sha,
        "metrics": best_metrics,
        "training_args": base_args
    }
    
    summary_json = out_dir / "training_summary.json"
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        
    print(f"\nCompleted {exp_name} in {duration:.1f}s!")
    print(f"Best mAP50: {best_metrics.get('mAP50', 'N/A')} at epoch {best_metrics.get('best_epoch', 'N/A')}")
    print(f"Best SHA-256: {best_sha}")
    return summary

def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "EXP10_A"
    
    experiments = {
        "EXP10_A": ("EXP10_A_Data_Baseline", {}),
        "EXP10_B": ("EXP10_B_Perspective", {"perspective": 0.006, "epochs": 25, "patience": 8}),
        "EXP10_C": ("EXP10_C_Mosaic", {"mosaic": 0.5, "close_mosaic": 15, "epochs": 25, "patience": 8}),
        "EXP10_D": ("EXP10_D_Multiscale", {"multi_scale": 0.25, "epochs": 25, "patience": 8}),
        "EXP10_E": ("EXP10_E_Combined", {"perspective": 0.006, "mosaic": 0.5, "close_mosaic": 15, "multi_scale": 0.25, "epochs": 30, "patience": 10})
    }
    
    if target in experiments:
        name, overrides = experiments[target]
        run_experiment(name, overrides)
    elif target == "ALL":
        for k in ["EXP10_A", "EXP10_B", "EXP10_C", "EXP10_D", "EXP10_E"]:
            name, overrides = experiments[k]
            run_experiment(name, overrides)
    else:
        print(f"Unknown target: {target}")

if __name__ == "__main__":
    main()
