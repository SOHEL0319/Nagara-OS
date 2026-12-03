#!/usr/bin/env python3
r"""
CivicFix AI - Controlled Experiment Training Runner
Executes reproducible training experiments on NVIDIA RTX 4050 Laptop GPU,
records training dynamics, monitors VRAM usage, and outputs structured reports.
"""

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import torch
from ultralytics import YOLO

# Ensure console encoding on Windows handles UTF-8
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
MODELS_ROOT = PROJECT_ROOT / "models"
REPORTS_ROOT = PROJECT_ROOT / "reports"
CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}


def parse_args():
    parser = argparse.ArgumentParser(description="CivicFix AI - Experiment Trainer")
    parser.add_argument("--model", type=str, default="yolo26n.pt", help="Starting weights or model spec")
    parser.add_argument("--data", type=str, default=r"C:/CivicFix_AI/dataset/CivicFix_Enhanced/data.yaml", help="Path to data.yaml")
    parser.add_argument("--epochs", type=int, default=50, help="Number of training epochs")
    parser.add_argument("--imgsz", type=int, default=640, help="Image resolution")
    parser.add_argument("--batch", type=int, default=8, help="Batch size")
    parser.add_argument("--device", type=str, default="0", help="GPU device ID")
    parser.add_argument("--workers", type=int, default=2, help="Data loader workers")
    parser.add_argument("--patience", type=int, default=20, help="Early stopping patience")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument("--project", type=str, default=str(MODELS_ROOT), help="Project output directory")
    parser.add_argument("--name", type=str, default="CivicFix_Enhanced_EXP01", help="Experiment name")
    parser.add_argument("--report-name", type=str, default="EXP01", help="Prefix for report files")
    parser.add_argument("--lr0", type=float, default=None, help="Initial learning rate")
    parser.add_argument("--lrf", type=float, default=None, help="Final learning rate fraction")
    parser.add_argument("--degrees", type=float, default=0.0, help="Rotation degrees augmentation")
    parser.add_argument("--perspective", type=float, default=0.0, help="Perspective distortion factor")
    parser.add_argument("--shear", type=float, default=0.0, help="Shear angle augmentation in degrees")
    parser.add_argument("--close_mosaic", type=int, default=10, help="Disable mosaic augmentation in final N epochs")
    return parser.parse_args()


def inspect_results_csv(results_csv_path: Path):
    """Parses results.csv to find best epoch and metrics progression."""
    if not results_csv_path.exists():
        return None, None, []

    rows = []
    with open(results_csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            clean_r = {k.strip(): v.strip() for k, v in r.items() if k is not None}
            rows.append(clean_r)

    if not rows:
        return None, None, []

    # Find best epoch by metrics/mAP50(B)
    best_row = None
    best_map50 = -1.0
    for r in rows:
        try:
            val = float(r.get("metrics/mAP50(B)", 0.0))
            if val > best_map50:
                best_map50 = val
                best_row = r
        except ValueError:
            continue

    final_row = rows[-1]
    return best_row, final_row, rows


def main():
    args = parse_args()
    print("=" * 75)
    print(f"CIVICFIX AI — CONTROLLED EXPERIMENT TRAINING: {args.name}")
    print("=" * 75)

    # 1. GPU Environment Verification
    print("Verifying GPU and Runtime Environment:")
    cuda_available = torch.cuda.is_available()
    print(f"  CUDA Available     : {cuda_available}")
    if not cuda_available:
        print("CRITICAL ERROR: CUDA is not available! Refusing to train on CPU.", file=sys.stderr)
        sys.exit(1)

    device_name = torch.cuda.get_device_name(0)
    device_props = torch.cuda.get_device_properties(0)
    total_vram_gb = device_props.total_memory / (1024 ** 3)
    print(f"  Device Name        : {device_name}")
    print(f"  Total VRAM         : {total_vram_gb:.3f} GB")
    print(f"  PyTorch Version    : {torch.__version__}")
    print(f"  CUDA Version       : {torch.version.cuda}")

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats(0)
    initial_allocated = torch.cuda.memory_allocated(0) / (1024 ** 2)
    print(f"  Initial Allocated  : {initial_allocated:.2f} MB")
    print("-" * 75)

    # 2. Experiment Setup
    exp_dir = Path(args.project) / args.name
    print(f"Experiment Output Directory : {exp_dir}")
    print(f"Data Configuration File     : {args.data}")
    print(f"Starting Backbone / Weights : {args.model}")
    print(f"Epochs                      : {args.epochs}")
    print(f"Batch Size                  : {args.batch}")
    print(f"Image Resolution            : {args.imgsz}")
    print(f"Workers                     : {args.workers}")
    print(f"Random Seed                 : {args.seed}")
    print(f"Patience                    : {args.patience}")
    print(f"Augmentation Parameters     :")
    print(f"  degrees                   : {args.degrees}")
    print(f"  perspective               : {args.perspective}")
    print(f"  shear                     : {args.shear}")
    print(f"  close_mosaic              : {args.close_mosaic}")
    print("-" * 75)

    train_kwargs = {
        "data": args.data,
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "device": args.device,
        "workers": args.workers,
        "pretrained": True,
        "amp": True,
        "cache": False,
        "patience": args.patience,
        "save": True,
        "plots": True,
        "project": args.project,
        "name": args.name,
        "seed": args.seed,
        "deterministic": True,
        "verbose": True,
        "degrees": args.degrees,
        "perspective": args.perspective,
        "shear": args.shear,
        "close_mosaic": args.close_mosaic
    }

    if args.lr0 is not None:
        train_kwargs["lr0"] = args.lr0
    if args.lrf is not None:
        train_kwargs["lrf"] = args.lrf

    # 3. Model Loading & Training Execution with OOM Safeguard
    model = YOLO(args.model)
    start_time = time.time()
    batch_adjusted = False
    actual_batch = args.batch

    print("\nStarting model training...")
    try:
        model.train(**train_kwargs)
    except torch.cuda.OutOfMemoryError as oom:
        print(f"\nWARNING: CUDA Out Of Memory encountered with batch={actual_batch}: {oom}")
        print("Safely reducing batch size from 8 to 4 and retrying...")
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(0)
        actual_batch = 4
        train_kwargs["batch"] = actual_batch
        batch_adjusted = True
        model = YOLO(args.model)
        model.train(**train_kwargs)
    except RuntimeError as re:
        if "out of memory" in str(re).lower():
            print(f"\nWARNING: CUDA Out Of Memory runtime error with batch={actual_batch}: {re}")
            print("Safely reducing batch size from 8 to 4 and retrying...")
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats(0)
            actual_batch = 4
            train_kwargs["batch"] = actual_batch
            batch_adjusted = True
            model = YOLO(args.model)
            model.train(**train_kwargs)
        else:
            raise re

    training_duration_sec = time.time() - start_time
    duration_min = training_duration_sec / 60.0

    peak_allocated_mb = torch.cuda.max_memory_allocated(0) / (1024 ** 2)
    peak_reserved_mb = torch.cuda.max_memory_reserved(0) / (1024 ** 2)
    print("\n" + "=" * 75)
    print(f"TRAINING COMPLETED IN {duration_min:.2f} MINUTES ({training_duration_sec:.1f}s)")
    print(f"Peak VRAM Allocated: {peak_allocated_mb:.2f} MB ({peak_allocated_mb / 1024:.2f} GB)")
    print(f"Peak VRAM Reserved : {peak_reserved_mb:.2f} MB ({peak_reserved_mb / 1024:.2f} GB)")
    print("=" * 75)

    # 4. Checkpoint Verification
    best_ckpt = exp_dir / "weights" / "best.pt"
    last_ckpt = exp_dir / "weights" / "last.pt"
    results_csv = exp_dir / "results.csv"

    if not best_ckpt.exists():
        print(f"ERROR: Best checkpoint missing at {best_ckpt}", file=sys.stderr)
        sys.exit(1)
    if not last_ckpt.exists():
        print(f"ERROR: Last checkpoint missing at {last_ckpt}", file=sys.stderr)
        sys.exit(1)

    print(f"Best Checkpoint: {best_ckpt} ({best_ckpt.stat().st_size} bytes)")
    print(f"Last Checkpoint: {last_ckpt} ({last_ckpt.stat().st_size} bytes)")

    # 5. Parse Training Progression from results.csv
    best_row, final_row, all_rows = inspect_results_csv(results_csv)
    total_epochs_run = len(all_rows)
    best_epoch_num = int(best_row.get("epoch", total_epochs_run)) if best_row else total_epochs_run
    early_stopped = (total_epochs_run < args.epochs)

    # 6. Run Normal Validation on Best Checkpoint (using validation split only)
    print("\nRunning official post-training validation on best checkpoint...")
    best_model = YOLO(str(best_ckpt))
    val_results = best_model.val(
        data=args.data,
        split="val",
        device=args.device,
        project=args.project,
        name=f"{args.name}_val",
        exist_ok=True,
        plots=True,
        verbose=True
    )

    # Extract metrics
    # Overall
    precision = float(val_results.box.mp)
    recall = float(val_results.box.mr)
    map50 = float(val_results.box.map50)
    map50_95 = float(val_results.box.map)

    # Per-class metrics
    per_class = {}
    for idx, cname in CLASS_NAMES.items():
        if idx < len(val_results.box.p):
            p = float(val_results.box.p[idx])
            r = float(val_results.box.r[idx])
            ap50 = float(val_results.box.ap50[idx])
            ap = float(val_results.box.ap[idx])
        else:
            p, r, ap50, ap = 0.0, 0.0, 0.0, 0.0

        per_class[cname] = {
            "class_id": idx,
            "precision": round(p, 4),
            "recall": round(r, 4),
            "map50": round(ap50, 4),
            "map50_95": round(ap, 4)
        }

    # 7. Generate Reports
    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    report_json_path = REPORTS_ROOT / f"{args.report_name}_training_report.json"
    report_txt_path = REPORTS_ROOT / f"{args.report_name}_training_report.txt"

    report_payload = {
        "experiment_name": args.name,
        "status": "COMPLETED",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model_architecture": "YOLO26n",
        "starting_weights": args.model,
        "dataset_yaml": args.data,
        "hyperparameters": {
            "epochs_requested": args.epochs,
            "epochs_completed": total_epochs_run,
            "best_epoch": best_epoch_num,
            "early_stopping_triggered": early_stopped,
            "batch_size_initial": args.batch,
            "batch_size_actual": actual_batch,
            "batch_adjusted_for_oom": batch_adjusted,
            "imgsz": args.imgsz,
            "random_seed": args.seed,
            "patience": args.patience,
            "amp": True,
            "workers": args.workers,
            "device": args.device
        },
        "exact_augmentations": {
            "degrees": args.degrees,
            "perspective": args.perspective,
            "shear": args.shear,
            "close_mosaic": args.close_mosaic,
            "translate": 0.1,
            "scale": 0.5,
            "flipud": 0.0,
            "fliplr": 0.5,
            "mosaic": 1.0,
            "mixup": 0.0,
            "cutmix": 0.0,
            "copy_paste": 0.0,
            "erasing": 0.4
        },
        "hardware_and_memory": {
            "gpu_name": device_name,
            "total_vram_gb": round(total_vram_gb, 3),
            "peak_vram_allocated_mb": round(peak_allocated_mb, 2),
            "peak_vram_allocated_gb": round(peak_allocated_mb / 1024, 2),
            "peak_vram_reserved_mb": round(peak_reserved_mb, 2),
            "peak_vram_reserved_gb": round(peak_reserved_mb / 1024, 2),
            "vram_headroom_gb": round(total_vram_gb - (peak_reserved_mb / 1024), 2),
            "pytorch_version": torch.__version__,
            "cuda_version": torch.version.cuda,
            "oom_occurred": batch_adjusted
        },
        "checkpoints": {
            "best_checkpoint": str(best_ckpt),
            "last_checkpoint": str(last_ckpt),
            "results_csv": str(results_csv)
        },
        "training_duration": {
            "seconds": round(training_duration_sec, 2),
            "minutes": round(duration_min, 2),
            "hours": round(duration_min / 60.0, 3)
        },
        "best_validation_metrics": {
            "overall": {
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "map50": round(map50, 4),
                "map50_95": round(map50_95, 4)
            },
            "per_class": per_class
        },
        "reference_comparisons": {
            "v1_baseline_val": {
                "precision": 0.6143,
                "recall": 0.5910,
                "map50": 0.6115,
                "map50_95": 0.3290
            },
            "exp01_val": {
                "precision": 0.7011,
                "recall": 0.5571,
                "map50": 0.6174,
                "map50_95": 0.3434,
                "pothole_precision": 0.7562,
                "pothole_recall": 0.4800,
                "pothole_map50": 0.5727,
                "pothole_map50_95": 0.2829,
                "garbage_precision": 0.6450,
                "garbage_recall": 0.6343,
                "garbage_map50": 0.6621,
                "garbage_map50_95": 0.4039
            },
            "deltas_vs_exp01": {
                "precision_delta": round(precision - 0.7011, 4),
                "recall_delta": round(recall - 0.5571, 4),
                "map50_delta": round(map50 - 0.6174, 4),
                "map50_95_delta": round(map50_95 - 0.3434, 4),
                "pothole_recall_delta": round(per_class["pothole"]["recall"] - 0.4800, 4),
                "pothole_map50_delta": round(per_class["pothole"]["map50"] - 0.5727, 4)
            }
        }
    }

    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2)

    txt_lines = [
        "=" * 75,
        f"CIVICFIX AI — {args.report_name} TRAINING REPORT",
        "=" * 75,
        f"Experiment Name         : {args.name}",
        f"Status                  : COMPLETED",
        f"Completed At            : {report_payload['timestamp']}",
        f"Best Checkpoint         : {best_ckpt}",
        f"Last Checkpoint         : {last_ckpt}",
        "-" * 75,
        "EXACT AUGMENTATION CONFIGURATION:",
        f"  degrees               : {args.degrees} (EXP01=0.0)",
        f"  perspective           : {args.perspective} (EXP01=0.0)",
        f"  shear                 : {args.shear} (EXP01=0.0)",
        f"  close_mosaic          : {args.close_mosaic} (EXP01=10)",
        "  translate             : 0.1 (standard)",
        "  scale                 : 0.5 (standard)",
        "  fliplr                : 0.5 (standard)",
        "  mosaic                : 1.0 (standard)",
        "  erasing               : 0.4 (standard)",
        "-" * 75,
        "TRAINING EXECUTION DYNAMICS:",
        f"  Total Duration        : {duration_min:.2f} minutes ({training_duration_sec:.1f} seconds / {duration_min/60.0:.3f} hours)",
        f"  Epochs Requested      : {args.epochs}",
        f"  Epochs Run            : {total_epochs_run}",
        f"  Best Epoch            : {best_epoch_num}",
        f"  Early Stopping        : {'YES' if early_stopped else 'NO'}",
        f"  Batch Size            : {actual_batch} {'(Adjusted from 8)' if batch_adjusted else '(Unmodified)'}",
        f"  Peak VRAM Allocated   : {peak_allocated_mb:.1f} MB ({peak_allocated_mb/1024:.2f} GB / {total_vram_gb:.2f} GB)",
        f"  Peak VRAM Reserved    : {peak_reserved_mb:.1f} MB ({peak_reserved_mb/1024:.2f} GB)",
        f"  VRAM Headroom         : ~{total_vram_gb - (peak_reserved_mb/1024):.2f} GB available",
        "-" * 75,
        "OVERALL VALIDATION PERFORMANCE (Best Checkpoint on CivicFix_Enhanced Val):",
        f"  Precision (B)         : {precision:.4f}",
        f"  Recall (B)            : {recall:.4f}",
        f"  mAP50 (B)             : {map50:.4f}",
        f"  mAP50-95 (B)          : {map50_95:.4f}",
        "-" * 75,
        "PER-CLASS PERFORMANCE BREAKDOWN:",
        f"  Class 0 (Pothole)     : Precision={per_class['pothole']['precision']:.4f} | Recall={per_class['pothole']['recall']:.4f} | mAP50={per_class['pothole']['map50']:.4f} | mAP50-95={per_class['pothole']['map50_95']:.4f}",
        f"  Class 1 (Garbage)     : Precision={per_class['garbage_overflow']['precision']:.4f} | Recall={per_class['garbage_overflow']['recall']:.4f} | mAP50={per_class['garbage_overflow']['map50']:.4f} | mAP50-95={per_class['garbage_overflow']['map50_95']:.4f}",
        "-" * 75,
        "COMPARATIVE BENCHMARK DELTAS ON VALIDATION SPLIT:",
        f"  vs EXP01 (Epoch 36)   : P={precision - 0.7011:+.4f} | R={recall - 0.5571:+.4f} | mAP50={map50 - 0.6174:+.4f} | mAP50-95={map50_95 - 0.3434:+.4f}",
        f"    Pothole Recall Delta: {per_class['pothole']['recall'] - 0.4800:+.4f} (EXP01=0.4800 -> EXP02={per_class['pothole']['recall']:.4f})",
        f"    Pothole mAP50 Delta : {per_class['pothole']['map50'] - 0.5727:+.4f} (EXP01=0.5727 -> EXP02={per_class['pothole']['map50']:.4f})",
        f"  vs Baseline V1 (Ep 50): P={precision - 0.6143:+.4f} | R={recall - 0.5910:+.4f} | mAP50={map50 - 0.6115:+.4f} | mAP50-95={map50_95 - 0.3290:+.4f}",
        "=" * 75,
        f"Reports Generated:\n  JSON: {report_json_path}\n  TXT : {report_txt_path}",
        "=" * 75
    ]

    txt_content = "\n".join(txt_lines) + "\n"
    with open(report_txt_path, "w", encoding="utf-8") as f:
        f.write(txt_content)

    print(txt_content)


if __name__ == "__main__":
    main()
