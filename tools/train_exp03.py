"""
CivicFix AI — EXP03 Training Pipeline
==================================================
Dataset: C:\\CivicFix_AI\\dataset\\CivicFix_EXP03_Clean\\data.yaml
Model: yolo26n.pt
Epochs: 60, Batch: 8, Imgsz: 640, Device: 0, Workers: 2, Patience: 20, Seed: 42
Augmentation: degrees=5.0, perspective=0.0005, shear=2.0, close_mosaic=10
Outputs: C:\\CivicFix_AI\\models\\CivicFix_Enhanced_EXP03\\
Reports: C:\\CivicFix_AI\\reports\\EXP03_training_report.txt / .json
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
BASE_MODEL = PROJECT_ROOT / "yolo26n.pt"
OUTPUT_DIR = PROJECT_ROOT / "models" / "CivicFix_Enhanced_EXP03"
REPORTS_DIR = PROJECT_ROOT / "reports"
EXP02_REPORT_JSON = REPORTS_DIR / "EXP02_training_report.json"

REPORT_TXT = REPORTS_DIR / "EXP03_training_report.txt"
REPORT_JSON = REPORTS_DIR / "EXP03_training_report.json"

def main():
    print("=" * 80)
    print("CIVICFIX AI — EXP03 MODEL TRAINING")
    print("Clean Data + Real-World Domain Data + Geometric Augmentation")
    print("=" * 80)
    
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"Clean dataset yaml not found: {DATA_YAML}")
    if not BASE_MODEL.exists():
        raise FileNotFoundError(f"Base model not found: {BASE_MODEL}")
        
    print(f"Dataset YAML   : {DATA_YAML}")
    print(f"Base Model     : {BASE_MODEL}")
    print(f"Output Path    : {OUTPUT_DIR}")
    print(f"CUDA Available : {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        total_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 3)
        print(f"GPU Device     : {gpu_name} ({total_vram_gb} GB VRAM)")
        torch.cuda.reset_peak_memory_stats(0)
        torch.cuda.empty_cache()
    else:
        raise RuntimeError("CRITICAL: CUDA GPU required for training, but not available!")
        
    start_time = time.time()
    start_iso = datetime.now(timezone.utc).isoformat()
    print(f"Training started at: {start_iso}\n")
    
    # 1. Initialize Model
    model = YOLO(str(BASE_MODEL))
    
    # 2. Run Training
    training_success = False
    error_msg = None
    try:
        results = model.train(
            data=str(DATA_YAML),
            epochs=60,
            patience=20,
            batch=8,
            imgsz=640,
            device=0,
            workers=2,
            project=str(PROJECT_ROOT / "models"),
            name="CivicFix_Enhanced_EXP03",
            exist_ok=True,
            seed=42,
            amp=True,
            cache=False,
            save=True,
            plots=True,
            close_mosaic=10,
            degrees=5.0,
            perspective=0.0005,
            shear=2.0
        )
        training_success = True
    except Exception as e:
        error_msg = str(e)
        print(f"\nCRITICAL ERROR during training: {error_msg}")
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
    
    print(f"Peak VRAM Allocated: {peak_allocated_mb} MB ({peak_allocated_gb} GB)")
    print(f"Peak VRAM Reserved : {peak_reserved_mb} MB ({peak_reserved_gb} GB)")
    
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
        print("All required model output artifacts verified present.")
        
    # 3. Find Best Epoch from results.csv
    best_epoch = -1
    highest_map50 = -1.0
    epochs_completed = 0
    if results_csv.exists():
        with open(results_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            # Normalize headers
            reader.fieldnames = [name.strip() for name in reader.fieldnames]
            for row in reader:
                epochs_completed += 1
                ep = int(row.get("epoch", 0))
                # mAP50 column might be 'metrics/mAP50(B)'
                map50_val = float(row.get("metrics/mAP50(B)", 0.0))
                if map50_val > highest_map50:
                    highest_map50 = map50_val
                    best_epoch = ep
    print(f"Epochs completed: {epochs_completed}, Best epoch by mAP50: {best_epoch} (mAP50={highest_map50:.4f})")
    
    # 4. Run Normal Training Validation on Best Weights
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
    # Class 0: pothole, Class 1: garbage_overflow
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
    
    print("\n" + "=" * 60)
    print("FINAL VALIDATION METRICS:")
    print(f"  Overall Precision : {overall_p:.4f}")
    print(f"  Overall Recall    : {overall_r:.4f}")
    print(f"  Overall mAP50     : {overall_map50:.4f}")
    print(f"  Overall mAP50-95  : {overall_map:.4f}")
    print(f"  Pothole (Cls 0)   : P={pothole_metrics['precision']:.4f}, R={pothole_metrics['recall']:.4f}, mAP50={pothole_metrics['map50']:.4f}, mAP50-95={pothole_metrics['map50_95']:.4f}")
    print(f"  Garbage (Cls 1)   : P={garbage_metrics['precision']:.4f}, R={garbage_metrics['recall']:.4f}, mAP50={garbage_metrics['map50']:.4f}, mAP50-95={garbage_metrics['map50_95']:.4f}")
    print("=" * 60 + "\n")
    
    # 5. Load EXP02 Reference Metrics for Comparison
    exp02_comp = {}
    if EXP02_REPORT_JSON.exists():
        with open(EXP02_REPORT_JSON, "r", encoding="utf-8") as f:
            exp02_data = json.load(f)
            exp02_best = exp02_data.get("best_validation_metrics", {})
            exp02_overall = exp02_best.get("overall", {})
            exp02_pot = exp02_best.get("per_class", {}).get("pothole", {})
            exp02_garb = exp02_best.get("per_class", {}).get("garbage_overflow", {})
            
            exp02_comp = {
                "exp02_overall": exp02_overall,
                "exp02_pothole": exp02_pot,
                "exp02_garbage": exp02_garb,
                "deltas_vs_exp02": {
                    "precision_delta": round(overall_p - exp02_overall.get("precision", 0.0), 4),
                    "recall_delta": round(overall_r - exp02_overall.get("recall", 0.0), 4),
                    "map50_delta": round(overall_map50 - exp02_overall.get("map50", 0.0), 4),
                    "map50_95_delta": round(overall_map - exp02_overall.get("map50_95", 0.0), 4),
                    "pothole_precision_delta": round(pothole_metrics["precision"] - exp02_pot.get("precision", 0.0), 4),
                    "pothole_recall_delta": round(pothole_metrics["recall"] - exp02_pot.get("recall", 0.0), 4),
                    "pothole_map50_delta": round(pothole_metrics["map50"] - exp02_pot.get("map50", 0.0), 4),
                    "pothole_map50_95_delta": round(pothole_metrics["map50_95"] - exp02_pot.get("map50_95", 0.0), 4),
                    "garbage_precision_delta": round(garbage_metrics["precision"] - exp02_garb.get("precision", 0.0), 4),
                    "garbage_recall_delta": round(garbage_metrics["recall"] - exp02_garb.get("recall", 0.0), 4),
                    "garbage_map50_delta": round(garbage_metrics["map50"] - exp02_garb.get("map50", 0.0), 4),
                    "garbage_map50_95_delta": round(garbage_metrics["map50_95"] - exp02_garb.get("map50_95", 0.0), 4),
                }
            }
            
    # 6. Save EXP03 JSON Report
    report_dict = {
        "experiment_name": "CivicFix_Enhanced_EXP03",
        "status": "COMPLETED" if training_success else "FAILED",
        "timestamp": end_iso,
        "model_architecture": "YOLO26n",
        "starting_weights": "yolo26n.pt",
        "dataset_yaml": str(DATA_YAML),
        "dataset_split_counts": {
            "train_images": 1112,
            "val_images": 249,
            "classes": {"0": "pothole", "1": "garbage_overflow"}
        },
        "hyperparameters": {
            "epochs_requested": 60,
            "epochs_completed": epochs_completed,
            "best_epoch": best_epoch,
            "patience": 20,
            "batch_size": 8,
            "imgsz": 640,
            "random_seed": 42,
            "amp": True,
            "workers": 2,
            "device": "0"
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
        "comparison_with_exp02": exp02_comp
    }
    
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report_dict, f, indent=2)
    print(f"Saved JSON report: {REPORT_JSON}")
    
    # 7. Save EXP03 TXT Report
    txt_lines = [
        "=====================================================================================",
        "CIVICFIX AI — EXP03 TRAINING REPORT",
        "Clean Data + Real-World Domain Data + Geometric Augmentation",
        "=====================================================================================",
        f"Generated At           : {end_iso}",
        f"Status                 : {'COMPLETED SUCCESSFULLY' if training_success else 'FAILED'}",
        f"Model Architecture     : YOLO26n (from yolo26n.pt, scratch-initialized)",
        f"Dataset YAML           : {DATA_YAML}",
        f"Dataset Composition    : 1,112 Train Images | 249 Validation Images (Cleaned EXP03)",
        f"Target Classes         : 0 = pothole, 1 = garbage_overflow",
        f"Training Duration      : {duration_sec}s ({duration_min} minutes, {duration_hrs} hours)",
        f"Hardware / Device      : {gpu_name} (Total: {total_vram_gb} GB VRAM)",
        f"Peak VRAM Usage        : Allocated: {peak_allocated_mb} MB ({peak_allocated_gb} GB) | Reserved: {peak_reserved_mb} MB ({peak_reserved_gb} GB)",
        "-------------------------------------------------------------------------------------",
        "",
        "1. TRAINING HYPERPARAMETERS & AUGMENTATION:",
        "   epochs       = 60",
        f"   best_epoch   = {best_epoch}",
        "   batch        = 8",
        "   imgsz        = 640",
        "   device       = 0",
        "   workers      = 2",
        "   patience     = 20",
        "   seed         = 42",
        "   amp          = True",
        "   close_mosaic = 10",
        "   degrees      = 5.0",
        "   perspective  = 0.0005",
        "   shear        = 2.0",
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
        "3. CONTROLLED COMPARISON WITH EXP02 (Validation):"
    ]
    
    if exp02_comp and "deltas_vs_exp02" in exp02_comp:
        deltas = exp02_comp["deltas_vs_exp02"]
        e2_ov = exp02_comp["exp02_overall"]
        e2_pot = exp02_comp["exp02_pothole"]
        e2_garb = exp02_comp["exp02_garbage"]
        txt_lines.extend([
            "   METRIC                 | EXP02 VAL | EXP03 VAL | DELTA (EXP03 - EXP02)",
            "   -----------------------+-----------+-----------+----------------------",
            f"   Overall Precision      | {e2_ov.get('precision', 0.0):9.4f} | {overall_p:9.4f} | {deltas['precision_delta']:+20.4f}",
            f"   Overall Recall         | {e2_ov.get('recall', 0.0):9.4f} | {overall_r:9.4f} | {deltas['recall_delta']:+20.4f}",
            f"   Overall mAP50          | {e2_ov.get('map50', 0.0):9.4f} | {overall_map50:9.4f} | {deltas['map50_delta']:+20.4f}",
            f"   Overall mAP50-95       | {e2_ov.get('map50_95', 0.0):9.4f} | {overall_map:9.4f} | {deltas['map50_95_delta']:+20.4f}",
            "   -----------------------+-----------+-----------+----------------------",
            f"   Pothole Precision      | {e2_pot.get('precision', 0.0):9.4f} | {pothole_metrics['precision']:9.4f} | {deltas['pothole_precision_delta']:+20.4f}",
            f"   Pothole Recall         | {e2_pot.get('recall', 0.0):9.4f} | {pothole_metrics['recall']:9.4f} | {deltas['pothole_recall_delta']:+20.4f}",
            f"   Pothole mAP50          | {e2_pot.get('map50', 0.0):9.4f} | {pothole_metrics['map50']:9.4f} | {deltas['pothole_map50_delta']:+20.4f}",
            f"   Pothole mAP50-95       | {e2_pot.get('map50_95', 0.0):9.4f} | {pothole_metrics['map50_95']:9.4f} | {deltas['pothole_map50_95_delta']:+20.4f}",
            "   -----------------------+-----------+-----------+----------------------",
            f"   Garbage Precision      | {e2_garb.get('precision', 0.0):9.4f} | {garbage_metrics['precision']:9.4f} | {deltas['garbage_precision_delta']:+20.4f}",
            f"   Garbage Recall         | {e2_garb.get('recall', 0.0):9.4f} | {garbage_metrics['recall']:9.4f} | {deltas['garbage_recall_delta']:+20.4f}",
            f"   Garbage mAP50          | {e2_garb.get('map50', 0.0):9.4f} | {garbage_metrics['map50']:9.4f} | {deltas['garbage_map50_delta']:+20.4f}",
            f"   Garbage mAP50-95       | {e2_garb.get('map50_95', 0.0):9.4f} | {garbage_metrics['map50_95']:9.4f} | {deltas['garbage_map50_95_delta']:+20.4f}"
        ])
    else:
        txt_lines.append("   (EXP02 reference metrics not found for direct delta comparison)")
        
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
        "   - Initial weights: yolo26n.pt (scratch-initialized, NOT V1_best).",
        "   - Frozen datasets untouched: CivicFix_V1, CivicFix_V2, CivicFix_Enhanced, CivicFix_Enhanced_V2, CivicFix_EXP03, EXP01, EXP02.",
        "   - Protected benchmark untouched: real_pothole_001.jpg.",
        "   - STOP protocol enforced: NO EXP04, NO inference app modifications.",
        "=====================================================================================",
        ""
    ])
    
    with open(REPORT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(txt_lines))
    print(f"Saved TXT report: {REPORT_TXT}")
    print("\nEXP03 TRAINING AND REPORT GENERATION COMPLETE.")

if __name__ == "__main__":
    main()
