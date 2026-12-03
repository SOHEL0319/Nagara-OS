"""
CivicFix AI — Canonical Evaluator
==================================
Single source of truth for ALL model benchmarking.

CANONICAL PROTOCOL (see reports/EVALUATION_RECONCILIATION.txt for full rationale):
  model.val(data=..., split=..., imgsz=640, device=..., verbose=False, plots=False)
    - conf:  NOT passed  (Ultralytics sweeps conf internally for AP; default 0.001)
    - iou:   NOT passed  (use Ultralytics default NMS IoU = 0.45)
  Object-level per-image TP/FP: model.predict(..., conf=0.25)

Supported Benchmarks:
  1. Frozen V1 test (224 images / 243 objects)
  2. Frozen Real-World 5-Image (3 positive / 2 negative clean road)
  3. Frozen 20-Image Holdout (15 positive / 5 hard negative)
  4. RealWorld_Dev02 Development Holdout (25 images: 14 positive / 11 hard negative)

Usage:
  python tools/evaluate_canonical.py [--models all|v1|exp04|exp05a|exp05b]
                                     [--benchmarks all|v1test|rw5|holdout20|dev02]
                                     [--out-prefix OPTIONAL_PREFIX]
"""

import os
import sys
import json
import time
import argparse
from datetime import datetime, timezone
from pathlib import Path

import torch
from ultralytics import YOLO

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT  = Path(r"C:\CivicFix_AI")
DATASET_ROOT  = PROJECT_ROOT / "dataset"
REPORTS_ROOT  = PROJECT_ROOT / "reports"
MODELS_ROOT   = PROJECT_ROOT / "models"
CKPTS_ROOT    = PROJECT_ROOT / "checkpoints"

V1_DATA_YAML         = DATASET_ROOT / "CivicFix_V1"            / "data.yaml"
RW5_DATA_YAML        = DATASET_ROOT / "real_world_val_5img"     / "data.yaml"
HOLDOUT20_DATA_YAML  = DATASET_ROOT / "EXP03_RealWorld_Staging" / "data.yaml"
DEV02_DATA_YAML      = DATASET_ROOT / "RealWorld_Dev02"         / "data.yaml"

V1_TEST_IMG_DIR  = DATASET_ROOT / "CivicFix_V1"            / "test"  / "images"
V1_TEST_LBL_DIR  = DATASET_ROOT / "CivicFix_V1"            / "test"  / "labels"
RW5_IMG_DIR      = DATASET_ROOT / "real_world_val_5img"     / "val"   / "images"
RW5_LBL_DIR      = DATASET_ROOT / "real_world_val_5img"     / "val"   / "labels"
H20_IMG_DIR      = DATASET_ROOT / "EXP03_RealWorld_Staging" / "val"   / "images"
H20_LBL_DIR      = DATASET_ROOT / "EXP03_RealWorld_Staging" / "val"   / "labels"
DEV02_IMG_DIR    = DATASET_ROOT / "RealWorld_Dev02"         / "images"
DEV02_LBL_DIR    = DATASET_ROOT / "RealWorld_Dev02"         / "labels"

# ---------------------------------------------------------------------------
# Model registry
# ---------------------------------------------------------------------------
ALL_MODELS = {
    "v1": {
        "label": "V1 Baseline",
        "path":  CKPTS_ROOT / "V1_final" / "CivicFix_V1_best.pt",
    },
    "exp01": {
        "label": "EXP01",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP01" / "weights" / "best.pt",
    },
    "exp02": {
        "label": "EXP02",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP02" / "weights" / "best.pt",
    },
    "exp03": {
        "label": "EXP03",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP03" / "weights" / "best.pt",
    },
    "exp04": {
        "label": "EXP04",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt",
    },
    "exp05a": {
        "label": "EXP05-A",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP05_A" / "weights" / "best.pt",
    },
    "exp05b": {
        "label": "EXP05-B",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP05_B" / "weights" / "best.pt",
    },
    "exp06": {
        "label": "EXP06",
        "path":  MODELS_ROOT / "CivicFix_Enhanced_EXP06" / "weights" / "best.pt",
    },
}

CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def box_iou(b1, b2):
    """b = [x1, y1, x2, y2] in normalised coords."""
    x1 = max(b1[0], b2[0]); y1 = max(b1[1], b2[1])
    x2 = min(b1[2], b2[2]); y2 = min(b1[3], b2[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    a1 = (b1[2] - b1[0]) * (b1[3] - b1[1])
    a2 = (b2[2] - b2[0]) * (b2[3] - b2[1])
    union = a1 + a2 - inter
    return inter / union if union > 0 else 0.0


def canonical_val(model, data_yaml, split="test", imgsz=640, device=0):
    """
    CANONICAL model.val() call — do NOT add conf= or iou= here.
    See EVALUATION_RECONCILIATION.txt for the rationale.
    """
    return model.val(
        data=str(data_yaml),
        split=split,
        imgsz=imgsz,
        device=device,
        verbose=False,
        plots=False,
    )


def extract_metrics(val_obj):
    """Extract standard metrics dict from a Ultralytics val result."""
    map50    = float(val_obj.box.map50)
    map5095  = float(val_obj.box.map)
    mp       = float(val_obj.box.mp)
    mr       = float(val_obj.box.mr)
    per_cls  = {}
    for idx, cname in CLASS_NAMES.items():
        if idx < len(val_obj.box.p):
            per_cls[cname] = {
                "precision":  round(float(val_obj.box.p[idx]),   4),
                "recall":     round(float(val_obj.box.r[idx]),   4),
                "map50":      round(float(val_obj.box.ap50[idx]),4),
                "map5095":    round(float(val_obj.box.ap[idx]),  4),
            }
        else:
            per_cls[cname] = {"precision": 0.0, "recall": 0.0, "map50": 0.0, "map5095": 0.0}
    return {
        "map50":    round(map50,   4),
        "map5095":  round(map5095, 4),
        "precision":round(mp,     4),
        "recall":   round(mr,     4),
        "per_class": per_cls,
    }


def load_gt_boxes(lbl_dir, class_id):
    """Return dict {stem: [boxes xyxy normalised]} for class_id."""
    result = {}
    for lf in Path(lbl_dir).glob("*.txt"):
        boxes = []
        for line in lf.read_text(encoding="utf-8", errors="replace").splitlines():
            p = line.strip().split()
            if len(p) == 5 and int(p[0]) == class_id:
                xc, yc, w, h = map(float, p[1:])
                boxes.append([xc - w/2, yc - h/2, xc + w/2, yc + h/2])
        result[lf.stem] = boxes
    return result


def object_level_eval(model, img_dir, lbl_dir, class_id=0, conf=0.25, iou_thresh=0.45, imgsz=640, device=0):
    """
    Per-image TP/FP/FN at conf threshold using model.predict().
    Returns aggregated counts, duplicate predictions, latency, and per-image breakdown.
    """
    gt_map = load_gt_boxes(lbl_dir, class_id)
    t0 = time.time()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats(0)

    pred_results = model.predict(
        source=str(img_dir), conf=conf, imgsz=imgsz,
        device=device, verbose=False
    )
    t1 = time.time()
    n_images = len(pred_results)
    latency_ms = ((t1 - t0) / n_images * 1000) if n_images > 0 else 0.0
    peak_vram_mb = (torch.cuda.max_memory_allocated(0) / (1024**2)) if torch.cuda.is_available() else 0.0

    total_tp = total_fp = total_fn = duplicate_preds = 0
    per_image = []
    for r in pred_results:
        stem = Path(r.path).stem
        gt_boxes  = gt_map.get(stem, [])
        pred_boxes = []
        if r.boxes is not None and len(r.boxes) > 0:
            for b in r.boxes:
                cls = int(b.cls.item())
                if cls == class_id:
                    xywhn = b.xywhn[0].tolist()
                    xc, yc, w, h = xywhn
                    pred_boxes.append([xc - w/2, yc - h/2, xc + w/2, yc + h/2])

        # Check for duplicate predictions among preds themselves (IoU >= 0.70)
        for i in range(len(pred_boxes)):
            for j in range(i + 1, len(pred_boxes)):
                if box_iou(pred_boxes[i], pred_boxes[j]) >= 0.70:
                    duplicate_preds += 1

        matched_gt  = set()
        matched_pred = set()
        for pi, pb in enumerate(pred_boxes):
            best_iou = 0.0; best_gi = -1
            for gi, gb in enumerate(gt_boxes):
                if gi in matched_gt: continue
                iou = box_iou(pb, gb)
                if iou > best_iou:
                    best_iou = iou; best_gi = gi
            if best_iou >= iou_thresh:
                matched_gt.add(best_gi)
                matched_pred.add(pi)

        tp = len(matched_pred)
        fp = len(pred_boxes) - tp
        fn = len(gt_boxes) - len(matched_gt)
        total_tp += tp; total_fp += fp; total_fn += fn
        per_image.append({
            "image": Path(r.path).name,
            "gt": len(gt_boxes), "tp": tp, "fp": fp, "fn": fn,
            "pred_count": len(pred_boxes),
        })

    recall    = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
    return {
        "total_tp": total_tp, "total_fp": total_fp, "total_fn": total_fn,
        "recall": round(recall, 4), "precision": round(precision, 4),
        "duplicates": duplicate_preds,
        "latency_ms": round(latency_ms, 2),
        "peak_vram_mb": round(peak_vram_mb, 1),
        "per_image": per_image,
    }


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def sep(char="=", width=90):
    return char * width

def h(title, char="="):
    return f"\n{sep(char)}\n{title}\n{sep(char)}"

def fmt_table_row(label, metrics, ref=None):
    m = metrics
    diff = ""
    if ref is not None:
        d = m["map50"] - ref["map50"]
        diff = f"  ({d:+.4f})"
    return (f"  {label:<12} mAP50={m['map50']:.4f}{diff}  mAP50-95={m['map5095']:.4f}"
            f"  Prec={m['precision']:.4f}  Rec={m['recall']:.4f}"
            f"  Pot-Rec={m['per_class']['pothole']['recall']:.4f}"
            f"  Pot-mAP50={m['per_class']['pothole']['map50']:.4f}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="CivicFix AI Canonical Evaluator")
    parser.add_argument("--models", default="all",
                        help="Comma-separated model keys or 'all'. "
                             "Keys: v1,exp01,exp02,exp03,exp04,exp05a,exp05b")
    parser.add_argument("--benchmarks", default="all",
                        help="Comma-separated benchmark keys or 'all'. "
                             "Keys: v1test,rw5,holdout20,dev02")
    parser.add_argument("--out-prefix", default="canonical",
                        help="Prefix for output report filenames.")
    args = parser.parse_args()

    # Resolve model keys
    if args.models.strip().lower() == "all":
        model_keys = list(ALL_MODELS.keys())
    else:
        model_keys = [k.strip().lower() for k in args.models.split(",")]

    # Resolve benchmark keys
    bench_all = ["v1test", "rw5", "holdout20", "dev02"]
    if args.benchmarks.strip().lower() == "all":
        bench_keys = bench_all
    else:
        bench_keys = [k.strip().lower() for k in args.benchmarks.split(",")]

    device = 0 if torch.cuda.is_available() else "cpu"
    ts     = datetime.now(timezone.utc)
    ts_str = ts.strftime("%Y%m%dT%H%M%SZ")
    prefix = f"{args.out_prefix}_{ts_str}"

    lines = []
    lines.append(sep())
    lines.append("CIVICFIX AI -- CANONICAL MASTER EVALUATION REPORT")
    lines.append(f"Protocol    : Canonical Ultralytics Default (no iou= in model.val; imgsz=640)")
    lines.append(f"Timestamp   : {ts.isoformat()}")
    lines.append(f"Device      : {device}" + (f" ({torch.cuda.get_device_name(0)})" if device == 0 else ""))
    lines.append(f"Models      : {', '.join(model_keys)}")
    lines.append(f"Benchmarks  : {', '.join(bench_keys)}")
    lines.append(sep())

    print("\n".join(lines))

    # -------------------------------------------------------------------
    # Load models
    # -------------------------------------------------------------------
    loaded = {}
    for key in model_keys:
        info = ALL_MODELS.get(key)
        if info is None:
            print(f"[WARN] Unknown model key '{key}', skipping.")
            continue
        if not info["path"].exists():
            print(f"[WARN] Checkpoint not found for {key}: {info['path']}, skipping.")
            continue
        print(f"Loading {key} ({info['label']}) from {info['path']} ...")
        loaded[key] = {"label": info["label"], "model": YOLO(str(info["path"]))}

    if not loaded:
        print("[ERROR] No models loaded. Exiting.")
        sys.exit(1)

    results = {}

    # -------------------------------------------------------------------
    # BENCHMARK: V1 Test (224 images, 243 objects)
    # -------------------------------------------------------------------
    if "v1test" in bench_keys:
        lines.append(h("BENCHMARK 1: FROZEN V1 TEST SET (224 images / 243 objects)"))
        lines.append(f"  Dataset: {V1_DATA_YAML}  split=test")
        lines.append("")
        ref_m = None
        for key, info in loaded.items():
            print(f"  V1-Test: evaluating {key} ...")
            m = extract_metrics(canonical_val(info["model"], V1_DATA_YAML, split="test", device=device))
            results.setdefault(key, {})["v1test_ap"] = m
            row = fmt_table_row(f"{key}({info['label']})", m, ref_m if ref_m else None)
            lines.append(row)
            print(f"  {row}")
            if ref_m is None and key == "v1":
                ref_m = m

        # Object-level pothole analysis at conf=0.25
        lines.append("")
        lines.append("  Per-model object-level analysis at conf=0.25, IoU-thresh=0.45:")
        lines.append(f"  {'MODEL':<12} {'TP':>5} {'FP':>5} {'FN':>5} {'Prec':>7} {'Rec':>7} {'Dup':>5} {'Lat(ms)':>8} {'VRAM':>7}")
        for key, info in loaded.items():
            print(f"  V1-Test object-level: {key} ...")
            ol = object_level_eval(
                info["model"], V1_TEST_IMG_DIR, V1_TEST_LBL_DIR,
                class_id=0, conf=0.25, iou_thresh=0.45, device=device
            )
            results[key]["v1test_obj"] = ol
            row = (f"  {key:<12} {ol['total_tp']:>5} {ol['total_fp']:>5} {ol['total_fn']:>5}"
                   f" {ol['precision']:>7.4f} {ol['recall']:>7.4f} {ol['duplicates']:>5}"
                   f" {ol['latency_ms']:>8.1f} {ol['peak_vram_mb']:>7.1f}")
            lines.append(row); print(row)

    # -------------------------------------------------------------------
    # BENCHMARK: Real-World 5-Image
    # -------------------------------------------------------------------
    if "rw5" in bench_keys:
        lines.append(h("BENCHMARK 2: FROZEN REAL-WORLD 5-IMAGE SET"))
        lines.append(f"  Dataset: {RW5_DATA_YAML}  (3 positive / 2 clean-road negative)")
        lines.append("")
        for key, info in loaded.items():
            print(f"  RW-5: evaluating {key} ...")
            m = extract_metrics(canonical_val(info["model"], RW5_DATA_YAML, split="val", device=device))
            results.setdefault(key, {})["rw5_ap"] = m
            ol = object_level_eval(
                info["model"], RW5_IMG_DIR, RW5_LBL_DIR,
                class_id=0, conf=0.25, iou_thresh=0.45, device=device
            )
            results[key]["rw5_obj"] = ol
            row = (f"  {key:<10}  mAP50={m['map50']:.4f}  "
                   f"TP={ol['total_tp']}  FP={ol['total_fp']}  FN={ol['total_fn']}"
                   f"  Rec={ol['recall']:.4f}  Dup={ol['duplicates']}")
            lines.append(row); print(row)

        lines.append("")
        lines.append("  Clean-road false alarms (images with GT=0):")
        for key, info in loaded.items():
            fa = sum(
                1 for row in results[key]["rw5_obj"]["per_image"]
                if row["gt"] == 0 and row["pred_count"] > 0
            )
            line = f"    {key:<10}  clean-road FA = {fa}"
            lines.append(line); print(line)

    # -------------------------------------------------------------------
    # BENCHMARK: 20-Image Holdout
    # -------------------------------------------------------------------
    if "holdout20" in bench_keys:
        lines.append(h("BENCHMARK 3: FROZEN 20-IMAGE REAL-WORLD HOLDOUT"))
        lines.append(f"  Dataset: {HOLDOUT20_DATA_YAML}  split=val  (15 positive / 5 hard-neg)")
        lines.append("")
        lines.append(f"  {'MODEL':<12} {'TP':>5} {'FP':>5} {'FN':>5} {'Rec':>8} {'mAP50':>8} {'CleanFA':>8} {'Dup':>5}")
        for key, info in loaded.items():
            print(f"  Holdout-20: evaluating {key} ...")
            m = extract_metrics(canonical_val(info["model"], HOLDOUT20_DATA_YAML, split="val", device=device))
            results.setdefault(key, {})["h20_ap"] = m
            ol = object_level_eval(
                info["model"], H20_IMG_DIR, H20_LBL_DIR,
                class_id=0, conf=0.25, iou_thresh=0.45, device=device
            )
            results[key]["h20_obj"] = ol
            clean_fa = sum(
                1 for r in ol["per_image"]
                if r["gt"] == 0 and r["pred_count"] > 0
            )
            results[key]["h20_clean_fa"] = clean_fa
            row = (f"  {key:<12} {ol['total_tp']:>5} {ol['total_fp']:>5} {ol['total_fn']:>5}"
                   f" {ol['recall']:>8.4f} {m['per_class']['pothole']['map50']:>8.4f} {clean_fa:>8} {ol['duplicates']:>5}")
            lines.append(row); print(row)

    # -------------------------------------------------------------------
    # BENCHMARK: RealWorld_Dev02 Development Holdout
    # -------------------------------------------------------------------
    if "dev02" in bench_keys:
        lines.append(h("BENCHMARK 4: RealWorld_Dev02 DEVELOPMENT HOLDOUT (25 IMAGES)"))
        lines.append(f"  Dataset: {DEV02_DATA_YAML}  (14 positive / 11 hard negative)")
        lines.append("")
        lines.append(f"  {'MODEL':<12} {'TP':>5} {'FP':>5} {'FN':>5} {'Prec':>7} {'Rec':>7} {'mAP50':>8} {'HardNegFA':>10}")
        for key, info in loaded.items():
            print(f"  Dev02: evaluating {key} ...")
            m = extract_metrics(canonical_val(info["model"], DEV02_DATA_YAML, split="val", device=device))
            results.setdefault(key, {})["dev02_ap"] = m
            ol = object_level_eval(
                info["model"], DEV02_IMG_DIR, DEV02_LBL_DIR,
                class_id=0, conf=0.25, iou_thresh=0.45, device=device
            )
            results[key]["dev02_obj"] = ol
            hard_neg_fa = sum(
                1 for r in ol["per_image"]
                if r["gt"] == 0 and r["pred_count"] > 0
            )
            results[key]["dev02_hard_neg_fa"] = hard_neg_fa
            row = (f"  {key:<12} {ol['total_tp']:>5} {ol['total_fp']:>5} {ol['total_fn']:>5}"
                   f" {ol['precision']:>7.4f} {ol['recall']:>7.4f} {m['per_class']['pothole']['map50']:>8.4f} {hard_neg_fa:>10}")
            lines.append(row); print(row)

        # Taxonomic Breakdown on Dev02
        lines.append("")
        lines.append("  Taxonomic Sub-category Breakdown on Dev02 (at conf=0.25):")
        # Define taxonomic buckets
        buckets = {
            "Water-filled / Wet": ["dev02_001", "dev02_002", "dev02_003"],
            "Wide & Elongated":   ["dev02_004", "dev02_005"],
            "Close Foreground":   ["dev02_006", "dev02_014"],
            "Small & Distant":    ["dev02_007", "dev02_008"],
            "Multiple / Clustered": ["dev02_009", "dev02_010", "dev02_011"],
            "Border-touching":    ["dev02_012", "dev02_013"],
            "Hard Neg: Manholes": ["dev02_015", "dev02_016", "dev02_017", "dev02_018", "dev02_019"],
            "Hard Neg: Puddles/Shadows": ["dev02_020", "dev02_021", "dev02_022", "dev02_023", "dev02_024", "dev02_025"],
        }
        for bname, img_prefixes in buckets.items():
            lines.append(f"\n    [{bname}]")
            for key, info in loaded.items():
                b_gt = b_tp = b_fp = 0
                for r in results[key]["dev02_obj"]["per_image"]:
                    if any(r["image"].startswith(pfx) for pfx in img_prefixes):
                        b_gt += r["gt"]
                        b_tp += r["tp"]
                        b_fp += r["fp"]
                rec = (b_tp / b_gt * 100) if b_gt > 0 else 0.0
                line = f"      {key:<10} -> GT={b_gt} | TP={b_tp} | FP={b_fp} | Recall={rec:.1f}%"
                lines.append(line); print(line)

    # -------------------------------------------------------------------
    # Write outputs
    # -------------------------------------------------------------------
    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    txt_path  = REPORTS_ROOT / f"{prefix}.txt"
    json_path = REPORTS_ROOT / f"{prefix}.json"

    lines.append("")
    lines.append(sep())
    lines.append("END OF CANONICAL EVALUATION REPORT")
    lines.append(sep())

    report_text = "\n".join(lines)
    txt_path.write_text(report_text, encoding="utf-8")
    print(f"\n[DONE] Master Report written to: {txt_path}")

    json_data = {
        "timestamp": ts.isoformat(),
        "protocol": "canonical (no iou= in model.val; imgsz=640)",
        "models": model_keys,
        "benchmarks": bench_keys,
        "results": {k: {bk: v for bk, v in bv.items() if not bk.endswith("_fa")}
                    for k, bv in results.items()},
    }
    json_path.write_text(json.dumps(json_data, indent=2), encoding="utf-8")
    print(f"[DONE] Master JSON written to:   {json_path}")


if __name__ == "__main__":
    main()
