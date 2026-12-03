#!/usr/bin/env python3
"""
CivicFix AI - Automated Dataset Validator
Validates YOLO dataset integrity, annotations, images, and split consistency.
Outputs JSON, TXT, and CSV validation reports.
"""

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

# Ensure stdout and stderr handle utf-8 safely on Windows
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

# Supported image extensions
VALID_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VALID_LABEL_EXTS = {".txt"}

# Allowed classes
CLASS_NAMES = {
    0: "pothole",
    1: "garbage_overflow"
}


def parse_args():
    parser = argparse.ArgumentParser(description="CivicFix AI - Dataset Validator")
    parser.add_argument(
        "--dataset",
        type=str,
        default=r"C:\CivicFix_AI\dataset\CivicFix_V2",
        help="Path to dataset root folder"
    )
    parser.add_argument(
        "--reports-dir",
        type=str,
        default=r"C:\CivicFix_AI\reports",
        help="Directory to save validation reports"
    )
    parser.add_argument(
        "--strict-bounds",
        action="store_true",
        help="Enforce strict bounding box bounds without epsilon tolerance"
    )
    return parser.parse_args()


def validate_image_file(image_path: Path):
    """
    Check if an image can be opened and verified by PIL.
    Returns (is_valid, width, height, error_message).
    """
    try:
        with Image.open(image_path) as img:
            img.verify()
        with Image.open(image_path) as img:
            width, height = img.size
            return True, width, height, None
    except Exception as e:
        return False, 0, 0, str(e)


def validate_yolo_line(line_num: int, line_text: str, filename: str, strict: bool = False):
    """
    Validates a single line of a YOLO format label file.
    Returns (is_valid, class_id, box_dict, error_message).
    Format: <class_id> <x_center> <y_center> <width> <height>
    """
    tokens = line_text.strip().split()
    if not tokens:
        return None, None, None, None  # Empty line

    if len(tokens) != 5:
        return False, None, None, f"Expected 5 values, found {len(tokens)}: '{line_text.strip()}'"

    # Class ID validation
    try:
        class_id = int(tokens[0])
    except ValueError:
        return False, None, None, f"Non-integer class ID '{tokens[0]}'"

    if class_id not in CLASS_NAMES:
        return False, class_id, None, f"Invalid class ID {class_id}. Allowed classes: {list(CLASS_NAMES.keys())}"

    # Coordinate validation
    try:
        x_center = float(tokens[1])
        y_center = float(tokens[2])
        width = float(tokens[3])
        height = float(tokens[4])
    except ValueError as e:
        return False, class_id, None, f"Non-float coordinate: {e}"

    eps = 0.0 if strict else 1e-4

    if not (-eps <= x_center <= 1.0 + eps):
        return False, class_id, None, f"x_center {x_center} is outside [0, 1]"
    if not (-eps <= y_center <= 1.0 + eps):
        return False, class_id, None, f"y_center {y_center} is outside [0, 1]"
    if width <= 0 or width > 1.0 + eps:
        return False, class_id, None, f"width {width} must be in (0, 1]"
    if height <= 0 or height > 1.0 + eps:
        return False, class_id, None, f"height {height} must be in (0, 1]"

    # Boundary check: box should not substantially extend outside [0, 1]
    x_min = x_center - width / 2.0
    x_max = x_center + width / 2.0
    y_min = y_center - height / 2.0
    y_max = y_center + height / 2.0

    boundary_eps = 0.005 if not strict else 0.0
    if x_min < -boundary_eps or x_max > 1.0 + boundary_eps or y_min < -boundary_eps or y_max > 1.0 + boundary_eps:
        return False, class_id, None, (
            f"Box extends beyond image boundaries: "
            f"x_min={x_min:.4f}, x_max={x_max:.4f}, y_min={y_min:.4f}, y_max={y_max:.4f}"
        )

    box = {
        "class_id": class_id,
        "class_name": CLASS_NAMES[class_id],
        "x_center": x_center,
        "y_center": y_center,
        "width": width,
        "height": height
    }
    return True, class_id, box, None


def run_validation(dataset_root: Path, strict: bool = False):
    splits = ["train", "val", "test"]

    report_data = {
        "dataset_path": str(dataset_root),
        "status": "PASS",
        "summary": {
            "total_images": 0,
            "total_labels": 0,
            "total_objects": 0,
            "pothole_count": 0,
            "garbage_overflow_count": 0,
            "train_counts": {},
            "val_counts": {},
            "test_counts": {},
            "invalid_annotation_count": 0,
            "missing_label_count": 0,
            "missing_image_count": 0,
            "corrupt_image_count": 0,
            "duplicate_filename_count": 0,
            "unsupported_file_count": 0,
            "empty_label_count": 0
        },
        "splits": {},
        "issues": {
            "invalid_annotations": [],
            "missing_labels": [],
            "missing_images": [],
            "corrupt_images": [],
            "duplicate_filenames": [],
            "unsupported_files": [],
            "empty_labels": []
        }
    }

    seen_stems = defaultdict(list)

    for split in splits:
        split_dir = dataset_root / split
        img_dir = split_dir / "images"
        lbl_dir = split_dir / "labels"

        split_stats = {
            "image_count": 0,
            "label_count": 0,
            "object_count": 0,
            "class_distribution": {name: 0 for name in CLASS_NAMES.values()},
            "empty_labels": 0,
            "corrupt_images": 0,
            "orphan_images": 0,
            "orphan_labels": 0,
            "unsupported_files": 0
        }

        # Inspect image directory
        img_files_map = {}
        if img_dir.exists():
            for f in img_dir.iterdir():
                if f.is_dir():
                    continue
                ext = f.suffix.lower()
                if ext in VALID_IMAGE_EXTS:
                    img_files_map[f.stem] = f
                    split_stats["image_count"] += 1
                    report_data["summary"]["total_images"] += 1
                    seen_stems[f.stem].append(f"{split}/images/{f.name}")

                    # Check image integrity
                    is_valid, w, h, err = validate_image_file(f)
                    if not is_valid:
                        split_stats["corrupt_images"] += 1
                        report_data["summary"]["corrupt_image_count"] += 1
                        report_data["issues"]["corrupt_images"].append({
                            "split": split,
                            "path": str(f),
                            "error": err
                        })
                else:
                    split_stats["unsupported_files"] += 1
                    report_data["summary"]["unsupported_file_count"] += 1
                    report_data["issues"]["unsupported_files"].append({
                        "split": split,
                        "location": "images",
                        "file": f.name,
                        "path": str(f)
                    })

        # Inspect label directory
        lbl_files_map = {}
        if lbl_dir.exists():
            for f in lbl_dir.iterdir():
                if f.is_dir():
                    continue
                ext = f.suffix.lower()
                if ext in VALID_LABEL_EXTS:
                    lbl_files_map[f.stem] = f
                    split_stats["label_count"] += 1
                    report_data["summary"]["total_labels"] += 1
                    seen_stems[f.stem].append(f"{split}/labels/{f.name}")

                    # Read and validate label lines
                    try:
                        content = f.read_text(encoding="utf-8-sig", errors="replace")
                        lines = [line.strip() for line in content.splitlines() if line.strip()]
                    except Exception as e:
                        lines = []
                        report_data["summary"]["invalid_annotation_count"] += 1
                        report_data["issues"]["invalid_annotations"].append({
                            "split": split,
                            "file": f.name,
                            "line": 0,
                            "error": f"Failed reading file: {e}"
                        })

                    if len(lines) == 0:
                        split_stats["empty_labels"] += 1
                        report_data["summary"]["empty_label_count"] += 1
                        report_data["issues"]["empty_labels"].append({
                            "split": split,
                            "file": f.name,
                            "path": str(f)
                        })
                    else:
                        for l_idx, line in enumerate(lines, 1):
                            valid, cid, box, err = validate_yolo_line(l_idx, line, f.name, strict=strict)
                            if valid is True:
                                split_stats["object_count"] += 1
                                report_data["summary"]["total_objects"] += 1
                                cname = box["class_name"]
                                split_stats["class_distribution"][cname] += 1
                                if cname == "pothole":
                                    report_data["summary"]["pothole_count"] += 1
                                elif cname == "garbage_overflow":
                                    report_data["summary"]["garbage_overflow_count"] += 1
                            elif valid is False:
                                split_stats["invalid_annotation_count"] = split_stats.get("invalid_annotation_count", 0) + 1
                                report_data["summary"]["invalid_annotation_count"] += 1
                                report_data["issues"]["invalid_annotations"].append({
                                    "split": split,
                                    "file": f.name,
                                    "line": l_idx,
                                    "content": line,
                                    "error": err
                                })
                else:
                    split_stats["unsupported_files"] += 1
                    report_data["summary"]["unsupported_file_count"] += 1
                    report_data["issues"]["unsupported_files"].append({
                        "split": split,
                        "location": "labels",
                        "file": f.name,
                        "path": str(f)
                    })

        # Pairwise matching (Images <-> Labels)
        # 1. Images without labels
        for stem, img_path in img_files_map.items():
            if stem not in lbl_files_map:
                split_stats["orphan_images"] += 1
                report_data["summary"]["missing_label_count"] += 1
                report_data["issues"]["missing_labels"].append({
                    "split": split,
                    "image": img_path.name,
                    "expected_label": f"{stem}.txt"
                })

        # 2. Labels without images
        for stem, lbl_path in lbl_files_map.items():
            if stem not in img_files_map:
                split_stats["orphan_labels"] += 1
                report_data["summary"]["missing_image_count"] += 1
                report_data["issues"]["missing_images"].append({
                    "split": split,
                    "label": lbl_path.name,
                    "expected_image_stem": stem
                })

        report_data["splits"][split] = split_stats
        report_data["summary"][f"{split}_counts"] = {
            "images": split_stats["image_count"],
            "labels": split_stats["label_count"],
            "objects": split_stats["object_count"],
            "potholes": split_stats["class_distribution"]["pothole"],
            "garbage_overflow": split_stats["class_distribution"]["garbage_overflow"]
        }

    # Duplicate stems check
    for stem, locations in seen_stems.items():
        img_locs = [loc for loc in locations if "/images/" in loc]
        lbl_locs = [loc for loc in locations if "/labels/" in loc]
        if len(img_locs) > 1:
            report_data["summary"]["duplicate_filename_count"] += (len(img_locs) - 1)
            report_data["issues"]["duplicate_filenames"].append({
                "type": "image",
                "stem": stem,
                "occurrences": img_locs
            })
        if len(lbl_locs) > 1:
            report_data["summary"]["duplicate_filename_count"] += (len(lbl_locs) - 1)
            report_data["issues"]["duplicate_filenames"].append({
                "type": "label",
                "stem": stem,
                "occurrences": lbl_locs
            })

    # Overall Status determination
    has_critical_error = (
        report_data["summary"]["invalid_annotation_count"] > 0
        or report_data["summary"]["missing_label_count"] > 0
        or report_data["summary"]["missing_image_count"] > 0
        or report_data["summary"]["corrupt_image_count"] > 0
        or report_data["summary"]["unsupported_file_count"] > 0
    )

    report_data["status"] = "FAIL" if has_critical_error else "PASS"

    return report_data


def generate_reports(report_data: dict, reports_dir: Path):
    reports_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / "dataset_validation_report.json"
    txt_path = reports_dir / "dataset_validation_report.txt"
    csv_path = reports_dir / "dataset_validation_summary.csv"

    # 1. JSON Report
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    # 2. TXT Report
    s = report_data["summary"]
    txt_lines = [
        "=" * 70,
        "CIVICFIX AI - DATASET VALIDATION REPORT",
        "=" * 70,
        f"Dataset Path : {report_data['dataset_path']}",
        f"Overall Status: {report_data['status']}",
        "-" * 70,
        "DATASET METRICS & COUNTS",
        f"  Total Images                : {s['total_images']}",
        f"  Total Labels                : {s['total_labels']}",
        f"  Total Objects Annotated     : {s['total_objects']}",
        f"  - Potholes (Class 0)        : {s['pothole_count']}",
        f"  - Garbage Overflow (Class 1): {s['garbage_overflow_count']}",
        "",
        "SPLIT BREAKDOWN",
        f"  Train: {s['train_counts'].get('images', 0)} images, {s['train_counts'].get('labels', 0)} labels, {s['train_counts'].get('objects', 0)} objects (P: {s['train_counts'].get('potholes', 0)}, G: {s['train_counts'].get('garbage_overflow', 0)})",
        f"  Val  : {s['val_counts'].get('images', 0)} images, {s['val_counts'].get('labels', 0)} labels, {s['val_counts'].get('objects', 0)} objects (P: {s['val_counts'].get('potholes', 0)}, G: {s['val_counts'].get('garbage_overflow', 0)})",
        f"  Test : {s['test_counts'].get('images', 0)} images, {s['test_counts'].get('labels', 0)} labels, {s['test_counts'].get('objects', 0)} objects (P: {s['test_counts'].get('potholes', 0)}, G: {s['test_counts'].get('garbage_overflow', 0)})",
        "-" * 70,
        "INTEGRITY & ERROR CHECKS",
        f"  Invalid Annotations         : {s['invalid_annotation_count']}",
        f"  Missing Labels (Orphan Img) : {s['missing_label_count']}",
        f"  Missing Images (Orphan Lbl) : {s['missing_image_count']}",
        f"  Corrupt Images              : {s['corrupt_image_count']}",
        f"  Duplicate Filenames         : {s['duplicate_filename_count']}",
        f"  Unsupported Files           : {s['unsupported_file_count']}",
        f"  Empty Label Files           : {s['empty_label_count']}",
        "=" * 70
    ]

    issues = report_data["issues"]
    if any(issues.values()):
        txt_lines.append("\nDETAILED ISSUE LOG:")
        for category, item_list in issues.items():
            if item_list:
                txt_lines.append(f"\n[{category.upper()}] ({len(item_list)} items)")
                for item in item_list[:25]:
                    txt_lines.append(f"  * {item}")
                if len(item_list) > 25:
                    txt_lines.append(f"  ... and {len(item_list) - 25} more (see JSON report)")
    else:
        txt_lines.append("\nNO INTEGRITY ISSUES DETECTED. Dataset is fully consistent.")

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(txt_lines) + "\n")

    # 3. CSV Summary
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Overall Status", report_data["status"]])
        writer.writerow(["Dataset Path", report_data["dataset_path"]])
        for k, v in s.items():
            if isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    writer.writerow([f"{k}_{sub_k}", sub_v])
            else:
                writer.writerow([k, v])

    return json_path, txt_path, csv_path


def print_console_summary(report_data: dict, json_p: Path, txt_p: Path, csv_p: Path):
    s = report_data["summary"]
    status_str = f"[{report_data['status']}]"
    print("\n" + "=" * 70)
    print(f"CIVICFIX AI - DATASET VALIDATION SUMMARY {status_str}")
    print("=" * 70)
    print(f"Dataset Root: {report_data['dataset_path']}")
    print(f"Total Images: {s['total_images']} | Total Labels: {s['total_labels']}")
    print(f"Total Objects: {s['total_objects']} (Potholes: {s['pothole_count']}, Garbage Overflow: {s['garbage_overflow_count']})")
    print("-" * 70)
    print("Split Breakdown:")
    for split in ["train", "val", "test"]:
        sc = s.get(f"{split}_counts", {})
        print(f"  {split.upper():5s} -> Images: {sc.get('images', 0):4d} | Labels: {sc.get('labels', 0):4d} | Objects: {sc.get('objects', 0):4d} (Potholes: {sc.get('potholes', 0):4d}, Garbage: {sc.get('garbage_overflow', 0):4d})")
    print("-" * 70)
    print("Integrity Status:")
    print(f"  Invalid Annotations : {s['invalid_annotation_count']}")
    print(f"  Missing Labels      : {s['missing_label_count']}")
    print(f"  Missing Images      : {s['missing_image_count']}")
    print(f"  Corrupt Images      : {s['corrupt_image_count']}")
    print(f"  Duplicate Filenames : {s['duplicate_filename_count']}")
    print(f"  Unsupported Files   : {s['unsupported_file_count']}")
    print(f"  Empty Labels        : {s['empty_label_count']}")
    print("-" * 70)
    print(f"Reports Generated:")
    print(f"  JSON: {json_p}")
    print(f"  TXT : {txt_p}")
    print(f"  CSV : {csv_p}")
    print("=" * 70 + "\n")


def main():
    args = parse_args()
    dataset_path = Path(args.dataset)
    reports_dir = Path(args.reports_dir)

    if not dataset_path.exists():
        print(f"ERROR: Dataset path does not exist: {dataset_path}", file=sys.stderr)
        sys.exit(1)

    report_data = run_validation(dataset_path, strict=args.strict_bounds)
    json_p, txt_p, csv_p = generate_reports(report_data, reports_dir)
    print_console_summary(report_data, json_p, txt_p, csv_p)

    if report_data["status"] == "FAIL":
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
