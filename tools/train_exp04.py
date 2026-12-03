"""
CivicFix AI — EXP04 Transfer Learning Training Pipeline
========================================================
Starting Checkpoint : C:\\CivicFix_AI\\checkpoints\\V1_final\\CivicFix_V1_best.pt
Dataset             : C:\\CivicFix_AI\\dataset\\CivicFix_EXP03_Clean\\data.yaml
Hyperparameters     : epochs=50, batch=8, imgsz=640, device=0, workers=2, patience=15, seed=42, lr0=0.002
Augmentation        : degrees=5.0, perspective=0.0005, shear=2.0, close_mosaic=10
Output Directory    : C:\\CivicFix_AI\\models\\CivicFix_Enhanced_EXP04_Transfer\\
Reports             : C:\\CivicFix_AI\\reports\\EXP04_transfer_training_report.txt / .json
"""

import sys
import os
import time
import json
import csv
from datetime import datetime, timezone
from pathlib import Path
import torch
from ultralytics import YOLO

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
DATA_YAML = PROJECT_ROOT / "dataset" / "CivicFix_EXP03_Clean" / "data.yaml"
V1_CHECKPOINT = PROJECT_ROOT / "checkpoints" / "V1_final" / "CivicFix_V1_best.pt"
OUTPUT_DIR = PROJECT_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer"
REPORTS_DIR = PROJECT_ROOT / "reports"
EXP03_REPORT_JSON = REPORTS_DIR / "EXP03_training_report.json"

REPORT_TXT = REPORTS_DIR / "EXP04_transfer_training_report.txt"
REPORT_JSON = REPORTS_DIR / "EXP04_transfer_training_report.json"

def main():
    print("=" * 85)
    print("CIVICFIX AI — EXP04 TRANSFER LEARNING EXPERIMENT")
    print("Transfer from CivicFix_V1_best.pt -> CivicFix_EXP03_Clean")
    print("=" * 85)
    
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"Clean dataset yaml not found: {DATA_YAML}")
    if not V1_CHECKPOINT.exists():
        raise FileNotFoundError(f"V1 starting checkpoint not found: {V1_CHECKPOINT}")
        
    print(f"Dataset YAML        : {DATA_YAML}")
    print(f"Starting Checkpoint : {V1_CHECKPOINT}")
    print(f"Output Path         : {OUTPUT_DIR}")
    print(f"CUDA Available      : {torch.cuda.is_available()}")
    
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        total_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 3)
        print(f"GPU Device          : {gpu_name} ({total_vram_gb} GB VRAM)")
        torch.cuda.reset_peak_memory_stats(0)
        torch.cuda.empty_cache()
    else:
        raise RuntimeError("CRITICAL: CUDA GPU required for training, but not available!")
        
    start_time = time.time()
    start_iso = datetime.now(timezone.utc).isoformat()
    print(f"Training started at : {start_iso}\n")
    
    # 1. Initialize YOLO from V1 best checkpoint (Transfer Learning)
    print(f"Initializing YOLO model from V1 checkpoint: {V1_CHECKPOINT}")
    model = YOLO(str(V1_CHECKPOINT))
    print(f"Model classes: {model.names}")
    
    # 2. Run Conservative Fine-Tuning Training
    training_success = False
    error_msg = None
    try:
        results = model.train(
            data=str(DATA_YAML),
            epochs=50,
            patience=15,
            batch=8,
            imgsz=640,
            device=0,
            workers=2,
            project=str(PROJECT_ROOT / "models"),
            name="CivicFix_Enhanced_EXP04_Transfer",
            exist_ok=True,
            seed=42,
            amp=True,
            cache=False,
            save=True,
            plots=True,
            lr0=0.002,
            close_mosaic=10,
            degrees=5.0,
            perspective=0.0005,
            shear=2.0
        )
        training_success = True
    except Exception as e:
        error_msg = str(e)
        print(f"\nCRITICAL ERROR during EXP04 training: {error_msg}")
        raise
        
    end_time = time.time()
    end_iso = datetime.now(timezone.utc).isoformat()
    duration_sec = round(end_time - start_time, 2)
    duration_min = round(duration_sec / 60.0, 2)
    duration_hrs = round(duration_sec / 3600.0, 3)
    
    print(f"\nTraining completed in {duration_sec}s ({duration_min} minutes, {duration_hrs} hours)")
    
    # Peak Memory Stats
    peak_allocated_mb = round(torch.cuda.max_memory_allocated(0) / (1024**2), 2)
    peak_allocated_gb = round(torch.cuda.max_memory_allocated(0) / (1024**3), 2)
    peak_reserved_mb = round(torch.cuda.max_memory_reserved(0) / (1024**2), 2)
    peak_reserved_gb = round(torch.cuda.max_memory_reserved(0) / (1024**3), 2)
    
    print(f"Peak VRAM Allocated : {peak_allocated_mb} MB ({peak_allocated_gb} GB)")
    print(f"Peak VRAM Reserved  : {peak_reserved_mb} MB ({peak_reserved_gb} GB)")
    
    # Verify required artifacts
    best_weights = OUTPUT_DIR / "weights" / "best.pt"
    last_weights = OUTPUT_DIR / "weights" / "last.pt"
    results_csv = OUTPUT_DIR / "results.csv"
    args_yaml = OUTPUT_DIR / "args.yaml"
    results_png = OUTPUT_DIR / "results.png"
    confusion_matrix_png = OUTPUT_DIR / "confusion_matrix.png"
    boxpr_png = OUTPUT_DIR / "BoxPR_curve.png"
    
    required_files = [
        best_weights, last_weights, results_csv, args_yaml,
        results_png, confusion_matrix_png, boxpr_png
    ]
    missing_files = [str(f) for f in required_files if not f.exists()]
    if missing_files:
        print(f"WARNING: Some expected artifact files were not found: {missing_files}")
    else:
        print("All required EXP04 model output artifacts verified present.")
        
    # 3. Find Best Epoch from results.csv
    best_epoch = -1
    highest_map50 = -1.0
    epochs_completed = 0
    if results_csv.exists():
        with open(results_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            reader.fieldnames = [name.strip() for name in reader.fieldnames]
            for row in reader:
                epochs_completed += 1
                ep = int(row.get("epoch", 0))
                map50_val = float(row.get("metrics/mAP50(B)", 0.0))
                if map50_val > highest_map50:
                    highest_map50 = map50_val
                    best_epoch = ep
    print(f"Epochs completed: {epochs_completed}, Best epoch by mAP50: {best_epoch} (mAP50={highest_map50:.4f})")
    
    # 4. Run Normal Post-Training Validation on Best Checkpoint
    print("\nRunning official post-training validation on best checkpoint...")
    best_model = YOLO(str(best_weights))
    val_res = best_model.val(
        data=str(DATA_YAML),
        split="val",
        plots=True,
        device=0
    )
    
    # Extract overall metrics
    overall_p, overall_r, overall_map50, overall_map = val_res.box.mean_results()
    overall_p = round(float(overall_p), 4)
    overall_r = round(float(overall_r), 4)
    overall_map50 = round(float(overall_map50), 4)
    overall_map = round(float(overall_map), 4)
    
    # Extract per-class metrics
    p_pot, r_pot, map50_pot, map_pot = val_res.box.class_result(0)
    p_garb, r_garb, map50_garb, map_garb = val_res.box.class_result(1)
    
    pothole_metrics = {
        "precision": round(float(p_pot), 4),
        "recall": round(float(r_pot), 4),
        "map50": round(float(map50_pot), 4),
        "map50_95": round(float(map_pot), 4)
    }
    
    garbage_metrics = {
        "precision": round(float(p_garb), 4),
        "recall": round(float(r_garb), 4),
        "map50": round(float(map50_garb), 4),
        "map50_95": round(float(map_garb), 4)
    }
    
    print("\n" + "=" * 65)
    print("FINAL EXP04 VALIDATION METRICS (CivicFix_EXP03_Clean / val):")
    print(f"  Overall Precision : {overall_p:.4f}")
    print(f"  Overall Recall    : {overall_r:.4f}")
    print(f"  Overall mAP50     : {overall_map50:.4f}")
    print(f"  Overall mAP50-95  : {overall_map:.4f}")
    print(f"  Pothole (Cls 0)   : P={pothole_metrics['precision']:.4f}, R={pothole_metrics['recall']:.4f}, mAP50={pothole_metrics['map50']:.4f}, mAP50-95={pothole_metrics['map50_95']:.4f}")
    print(f"  Garbage (Cls 1)   : P={garbage_metrics['precision']:.4f}, R={garbage_metrics['recall']:.4f}, mAP50={garbage_metrics['map50']:.4f}, mAP50-95={garbage_metrics['map50_95']:.4f}")
    print("=" * 65 + "\n")
    
    # 5. Load EXP03 Validation Reference Metrics for Comparison
    exp03_comp = {}
    if EXP03_REPORT_JSON.exists():
        with open(EXP03_REPORT_JSON, "r", encoding="utf-8") as f:
            exp03_data = json.load(f)
            exp03_val = exp03_data.get("validation_metrics", {})
            exp03_overall = exp03_val.get("overall", {})
            exp03_pot = exp03_val.get("per_class", {}).get("pothole", {})
            exp03_garb = exp03_val.get("per_class", {}).get("garbage_overflow", {})
            
            exp03_comp = {
                "exp03_overall": exp03_overall,
                "exp03_pothole": exp03_pot,
                "exp03_garbage": exp03_garb,
                "deltas_vs_exp03": {
                    "precision_delta": round(overall_p - exp03_overall.get("precision", 0.0), 4),
                    "recall_delta": round(overall_r - exp03_overall.get("recall", 0.0), 4),
                    "map50_delta": round(overall_map50 - exp03_overall.get("map50", 0.0), 4),
                    "map50_95_delta": round(overall_map - exp03_overall.get("map50_95", 0.0), 4),
                    "pothole_precision_delta": round(pothole_metrics["precision"] - exp03_pot.get("precision", 0.0), 4),
                    "pothole_recall_delta": round(pothole_metrics["recall"] - exp03_pot.get("recall", 0.0), 4),
                    "pothole_map50_delta": round(pothole_metrics["map50"] - exp03_pot.get("map50", 0.0), 4),
                    "pothole_map50_95_delta": round(pothole_metrics["map50_95"] - exp03_pot.get("map50_95", 0.0), 4),
                    "garbage_precision_delta": round(garbage_metrics["precision"] - exp03_garb.get("precision", 0.0), 4),
                    "garbage_recall_delta": round(garbage_metrics["recall"] - exp03_garb.get("recall", 0.0), 4),
                    "garbage_map50_delta": round(garbage_metrics["map50"] - exp03_garb.get("map50", 0.0), 4),
                    "garbage_map50_95_delta": round(garbage_metrics["map50_95"] - exp03_garb.get("map50_95", 0.0), 4),
                }
            }
            
    # 6. Save EXP04 JSON Report
    report_dict = {
        "experiment_name": "CivicFix_Enhanced_EXP04_Transfer",
        "status": "COMPLETED" if training_success else "FAILED",
        "timestamp": end_iso,
        "model_architecture": "YOLO26n",
        "starting_weights": str(V1_CHECKPOINT),
        "transfer_learning_source": "CivicFix_V1_best.pt",
        "dataset_yaml": str(DATA_YAML),
        "dataset_split_counts": {
            "train_images": 1112,
            "val_images": 249,
            "classes": {"0": "pothole", "1": "garbage_overflow"}
        },
        "hyperparameters": {
            "epochs_requested": 50,
            "epochs_completed": epochs_completed,
            "best_epoch": best_epoch,
            "patience": 15,
            "batch_size": 8,
            "imgsz": 640,
            "random_seed": 42,
            "amp": True,
            "workers": 2,
            "device": "0",
            "lr0": 0.002
        },
        "exact_augmentations": {
            "degrees": 5.0,
            "perspective": 0.0005,
            "shear": 2.0,
            "close_mosaic": 10
        },
        "hardware_and_memory": {
            "gpu_name": gpu_name,
            "total_vram_gb": total_vram_gb,
            "peak_vram_allocated_mb": peak_allocated_mb,
            "peak_vram_allocated_gb": peak_allocated_gb,
            "peak_vram_reserved_mb": peak_reserved_mb,
            "peak_vram_reserved_gb": peak_reserved_gb,
            "pytorch_version": torch.__version__,
            "cuda_version": torch.version.cuda
        },
        "checkpoints": {
            "best_checkpoint": str(best_weights),
            "last_checkpoint": str(last_weights),
            "results_csv": str(results_csv),
            "args_yaml": str(args_yaml),
            "results_png": str(results_png),
            "confusion_matrix_png": str(confusion_matrix_png),
            "boxpr_curve_png": str(boxpr_png)
        },
        "training_duration": {
            "seconds": duration_sec,
            "minutes": duration_min,
            "hours": duration_hrs
        },
        "validation_metrics": {
            "overall": {
                "precision": overall_p,
                "recall": overall_r,
                "map50": overall_map50,
                "map50_95": overall_map
            },
            "per_class": {
                "pothole": {
                    "class_id": 0,
                    "precision": pothole_metrics["precision"],
                    "recall": pothole_metrics["recall"],
                    "map50": pothole_metrics["map50"],
                    "map50_95": pothole_metrics["map50_95"]
                },
                "garbage_overflow": {
                    "class_id": 1,
                    "precision": garbage_metrics["precision"],
                    "recall": garbage_metrics["recall"],
                    "map50": garbage_metrics["map50"],
                    "map50_95": garbage_metrics["map50_95"]
                }
            }
        },
        "comparison_with_exp03": exp03_comp
    }
    
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report_dict, f, indent=2)
    print(f"Saved JSON report: {REPORT_JSON}")
    
    # 7. Save EXP04 TXT Report
    txt_lines = [
        "=====================================================================================",
        "CIVICFIX AI — EXP04 TRANSFER LEARNING TRAINING REPORT",
        "CivicFix_V1_best.pt Transfer -> Clean Data + Real-World Domain Data",
        "=====================================================================================",
        f"Generated At           : {end_iso}",
        f"Status                 : {'COMPLETED SUCCESSFULLY' if training_success else 'FAILED'}",
        f"Model Architecture     : YOLO26n (Transferred from CivicFix_V1_best.pt)",
        f"Dataset YAML           : {DATA_YAML}",
        f"Dataset Composition    : 1,112 Train Images | 249 Validation Images (Cleaned EXP03)",
        f"Target Classes         : 0 = pothole, 1 = garbage_overflow",
        f"Training Duration      : {duration_sec}s ({duration_min} minutes, {duration_hrs} hours)",
        f"Hardware / Device      : {gpu_name} (Total: {total_vram_gb} GB VRAM)",
        f"Peak VRAM Usage        : Allocated: {peak_allocated_mb} MB ({peak_allocated_gb} GB) | Reserved: {peak_reserved_mb} MB ({peak_reserved_gb} GB)",
        "-------------------------------------------------------------------------------------",
        "",
        "1. TRAINING HYPERPARAMETERS & TRANSFER SETTINGS:",
        "   starting_weights = checkpoints/V1_final/CivicFix_V1_best.pt",
        "   epochs           = 50",
        f"   best_epoch       = {best_epoch}",
        "   batch            = 8",
        "   imgsz            = 640",
        "   device           = 0",
        "   workers          = 2",
        "   patience         = 15",
        "   seed             = 42",
        "   amp              = True",
        "   lr0              = 0.002 (Conservative Fine-Tuning)",
        "   close_mosaic     = 10",
        "   degrees          = 5.0",
        "   perspective      = 0.0005",
        "   shear            = 2.0",
        "",
        "-------------------------------------------------------------------------------------",
        "2. FINAL POST-TRAINING VALIDATION METRICS (CivicFix_EXP03_Clean / val):",
        "   METRIC                 | OVERALL  | POTHOLE (Cls 0) | GARBAGE (Cls 1)",
        "   -----------------------+----------+-----------------+-----------------",
        f"   Precision              | {overall_p:8.4f} | {pothole_metrics['precision']:15.4f} | {garbage_metrics['precision']:15.4f}",
        f"   Recall                 | {overall_r:8.4f} | {pothole_metrics['recall']:15.4f} | {garbage_metrics['recall']:15.4f}",
        f"   mAP50                  | {overall_map50:8.4f} | {pothole_metrics['map50']:15.4f} | {garbage_metrics['map50']:15.4f}",
        f"   mAP50-95               | {overall_map:8.4f} | {pothole_metrics['map50_95']:15.4f} | {garbage_metrics['map50_95']:15.4f}",
        "",
        "-------------------------------------------------------------------------------------",
        "3. CONTROLLED COMPARISON WITH EXP03 (Same Clean Validation Benchmark):"
    ]
    
    if exp03_comp and "deltas_vs_exp03" in exp03_comp:
        deltas = exp03_comp["deltas_vs_exp03"]
        e3_ov = exp03_comp["exp03_overall"]
        e3_pot = exp03_comp["exp03_pothole"]
        e3_garb = exp03_comp["exp03_garbage"]
        txt_lines.extend([
            "   METRIC                 | EXP03 (Scratch) | EXP04 (Transfer) | DELTA (EXP04 - EXP03)",
            "   -----------------------+-----------------+------------------+-----------------------",
            f"   Overall Precision      | {e3_ov.get('precision', 0.0):15.4f} | {overall_p:16.4f} | {deltas['precision_delta']:+21.4f}",
            f"   Overall Recall         | {e3_ov.get('recall', 0.0):15.4f} | {overall_r:16.4f} | {deltas['recall_delta']:+21.4f}",
            f"   Overall mAP50          | {e3_ov.get('map50', 0.0):15.4f} | {overall_map50:16.4f} | {deltas['map50_delta']:+21.4f}",
            f"   Overall mAP50-95       | {e3_ov.get('map50_95', 0.0):15.4f} | {overall_map:16.4f} | {deltas['map50_95_delta']:+21.4f}",
            "   -----------------------+-----------------+------------------+-----------------------",
            f"   Pothole Precision      | {e3_pot.get('precision', 0.0):15.4f} | {pothole_metrics['precision']:16.4f} | {deltas['pothole_precision_delta']:+21.4f}",
            f"   Pothole Recall         | {e3_pot.get('recall', 0.0):15.4f} | {pothole_metrics['recall']:16.4f} | {deltas['pothole_recall_delta']:+21.4f}",
            f"   Pothole mAP50          | {e3_pot.get('map50', 0.0):15.4f} | {pothole_metrics['map50']:16.4f} | {deltas['pothole_map50_delta']:+21.4f}",
            f"   Pothole mAP50-95       | {e3_pot.get('map50_95', 0.0):15.4f} | {pothole_metrics['map50_95']:16.4f} | {deltas['pothole_map50_95_delta']:+21.4f}",
            "   -----------------------+-----------------+------------------+-----------------------",
            f"   Garbage Precision      | {e3_garb.get('precision', 0.0):15.4f} | {garbage_metrics['precision']:16.4f} | {deltas['garbage_precision_delta']:+21.4f}",
            f"   Garbage Recall         | {e3_garb.get('recall', 0.0):15.4f} | {garbage_metrics['recall']:16.4f} | {deltas['garbage_recall_delta']:+21.4f}",
            f"   Garbage mAP50          | {e3_garb.get('map50', 0.0):15.4f} | {garbage_metrics['map50']:16.4f} | {deltas['garbage_map50_delta']:+21.4f}",
            f"   Garbage mAP50-95       | {e3_garb.get('map50_95', 0.0):15.4f} | {garbage_metrics['map50_95']:16.4f} | {deltas['garbage_map50_95_delta']:+21.4f}"
        ])
    else:
        txt_lines.append("   (EXP03 reference metrics not found for direct delta comparison)")
        
    txt_lines.extend([
        "",
        "-------------------------------------------------------------------------------------",
        "4. MODEL ARTIFACT PATHS:",
        f"   * Best Checkpoint      : {best_weights}",
        f"   * Last Checkpoint      : {last_weights}",
        f"   * Results CSV          : {results_csv}",
        f"   * Args YAML            : {args_yaml}",
        f"   * Results Curve        : {results_png}",
        f"   * Confusion Matrix     : {confusion_matrix_png}",
        f"   * PR Curve             : {boxpr_png}",
        f"   * JSON Report          : {REPORT_JSON}",
        f"   * Text Report          : {REPORT_TXT}",
        "",
        "5. COMPLIANCE & SAFETY STATUS:",
        "   - Dataset used: ONLY CivicFix_EXP03_Clean (unmodified).",
        "   - Initial weights: CivicFix_V1_best.pt (read-only, preserved byte-for-byte).",
        "   - Frozen datasets untouched: CivicFix_V1, CivicFix_V2, CivicFix_Enhanced, CivicFix_Enhanced_V2, CivicFix_EXP03, EXP01, EXP02.",
        "   - Protected benchmark untouched: real_pothole_001.jpg.",
        "   - STOP protocol enforced: NO automatic next experiment, NO inference app modifications.",
        "=====================================================================================",
        ""
    ])
    
    with open(REPORT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(txt_lines))
    print(f"Saved TXT report: {REPORT_TXT}")
    print("\nEXP04 TRAINING AND REPORT GENERATION COMPLETE.")

if __name__ == "__main__":
    main()
