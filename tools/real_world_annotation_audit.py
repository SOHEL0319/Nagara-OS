#!/usr/bin/env python3
r"""
CivicFix AI - Real-World Annotation Audit Tool
Audits annotation health, class distributions, box dimensions, and negative images
for real-world data staged in C:\CivicFix_AI\real_world_data.
Generates JSON, TXT, and CSV audit reports.
"""

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

# Supported image extensions
VALID_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CLASS_NAMES = {0: "pothole", 1: "garbage_overflow"}


def setup_console_encoding():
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


def parse_args():
    parser = argparse.ArgumentParser(description="CivicFix AI - Real-World Annotation Audit")
    parser.add_argument(
        "--data-dir",
        type=str,
        default=r"C:\CivicFix_AI\real_world_data",
        help="Path to real_world_data directory"
    )
    parser.add_argument(
        "--reports-dir",
        type=str,
        default=r"C:\CivicFix_AI\reports",
        help="Path to reports directory"
    )
    parser.add_argument(
        "--large-box-threshold",
        type=float,
        default=0.85,
        help="Dimension threshold (fraction of image) to flag unusually large boxes"
    )
    return parser.parse_args()


def audit_real_world(root_dir: Path, large_box_thresh: float):
    # Splits to inspect
    splits = ["train", "val", "test", "incoming", "prepared/train", "prepared/val", "prepared/test"]

    audit_data = {
        "data_root": str(root_dir),
        "total_images": 0,
        "annotated_images": 0,
        "unannotated_images": 0,
        "negative_images": 0,
        "both_classes_images": 0,
        "pothole_count": 0,
        "garbage_overflow_count": 0,
        "total_objects": 0,
        "box_statistics": {
            "avg_width": 0.0,
            "avg_height": 0.0,
            "min_width": 0.0,
            "min_height": 0.0,
            "max_width": 0.0,
            "max_height": 0.0
        },
        "unusually_large_boxes": [],
        "invalid_labels": [],
        "split_breakdown": {}
    }

    all_widths = []
    all_heights = []

    for split in splits:
        split_dir = root_dir / split
        if not split_dir.exists():
            continue

        # Look for images and labels subdirectories, or direct files (e.g. in incoming)
        img_dir = split_dir / "images" if (split_dir / "images").exists() else split_dir
        lbl_dir = split_dir / "labels" if (split_dir / "labels").exists() else None

        images = [f for f in img_dir.iterdir() if f.is_file() and f.suffix.lower() in VALID_IMAGE_EXTS]
        if not images:
            continue

        split_stat = {
            "images": len(images),
            "annotated": 0,
            "unannotated": 0,
            "negative": 0,
            "both_classes": 0,
            "potholes": 0,
            "garbage_overflow": 0,
            "objects": 0
        }

        audit_data["total_images"] += len(images)

        for img_path in images:
            lbl_file = (lbl_dir / f"{img_path.stem}.txt") if lbl_dir else (split_dir / f"{img_path.stem}.txt")

            if not lbl_file or not lbl_file.exists():
                audit_data["unannotated_images"] += 1
                split_stat["unannotated"] += 1
                continue

            try:
                content = lbl_file.read_text(encoding="utf-8-sig", errors="replace").strip()
            except Exception as e:
                audit_data["invalid_labels"].append({
                    "split": split,
                    "image": img_path.name,
                    "label": lbl_file.name,
                    "error": f"Failed reading file: {e}"
                })
                continue

            lines = [l.strip() for l in content.splitlines() if l.strip()]

            # Negative image check: 0 byte / empty label file intentionally signifies negative sample
            if len(lines) == 0:
                audit_data["annotated_images"] += 1
                audit_data["negative_images"] += 1
                split_stat["annotated"] += 1
                split_stat["negative"] += 1
                continue

            # Annotated image with objects
            audit_data["annotated_images"] += 1
            split_stat["annotated"] += 1

            has_pothole = False
            has_garbage = False

            for l_idx, line in enumerate(lines, 1):
                parts = line.split()
                if len(parts) != 5:
                    audit_data["invalid_labels"].append({
                        "split": split,
                        "image": img_path.name,
                        "label": lbl_file.name,
                        "line": l_idx,
                        "error": f"Invalid field count: expected 5, got {len(parts)}"
                    })
                    continue

                try:
                    cls_id = int(parts[0])
                    xc = float(parts[1])
                    yc = float(parts[2])
                    w = float(parts[3])
                    h = float(parts[4])
                except ValueError as ve:
                    audit_data["invalid_labels"].append({
                        "split": split,
                        "image": img_path.name,
                        "label": lbl_file.name,
                        "line": l_idx,
                        "error": f"Non-numeric values: {ve}"
                    })
                    continue

                if cls_id not in CLASS_NAMES:
                    audit_data["invalid_labels"].append({
                        "split": split,
                        "image": img_path.name,
                        "label": lbl_file.name,
                        "line": l_idx,
                        "error": f"Invalid class ID: {cls_id}"
                    })
                    continue

                # Valid box
                audit_data["total_objects"] += 1
                split_stat["objects"] += 1
                all_widths.append(w)
                all_heights.append(h)

                if cls_id == 0:
                    has_pothole = True
                    audit_data["pothole_count"] += 1
                    split_stat["potholes"] += 1
                elif cls_id == 1:
                    has_garbage = True
                    audit_data["garbage_overflow_count"] += 1
                    split_stat["garbage_overflow"] += 1

                # Check for unusually large box
                if w >= large_box_thresh or h >= large_box_thresh:
                    audit_data["unusually_large_boxes"].append({
                        "split": split,
                        "image": img_path.name,
                        "label": lbl_file.name,
                        "line": l_idx,
                        "class_id": cls_id,
                        "class_name": CLASS_NAMES[cls_id],
                        "width": round(w, 4),
                        "height": round(h, 4)
                    })

            if has_pothole and has_garbage:
                audit_data["both_classes_images"] += 1
                split_stat["both_classes"] += 1

        audit_data["split_breakdown"][split] = split_stat

    # Compute aggregate box metrics
    if all_widths:
        audit_data["box_statistics"] = {
            "avg_width": round(sum(all_widths) / len(all_widths), 4),
            "avg_height": round(sum(all_heights) / len(all_heights), 4),
            "min_width": round(min(all_widths), 4),
            "min_height": round(min(all_heights), 4),
            "max_width": round(max(all_widths), 4),
            "max_height": round(max(all_heights), 4)
        }

    return audit_data


def generate_reports(audit: dict, reports_dir: Path):
    reports_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / "real_world_annotation_audit.json"
    txt_path = reports_dir / "real_world_annotation_audit.txt"
    csv_path = reports_dir / "real_world_annotation_audit.csv"

    # 1. JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    # 2. TXT
    bs = audit["box_statistics"]
    txt_lines = [
        "=" * 70,
        "CIVICFIX AI - REAL-WORLD ANNOTATION AUDIT REPORT",
        "=" * 70,
        f"Data Root               : {audit['data_root']}",
        f"Total Images Scanned    : {audit['total_images']}",
        f"  Annotated Images      : {audit['annotated_images']}",
        f"  Unannotated Images    : {audit['unannotated_images']}",
        f"  Negative (Zero-Damage): {audit['negative_images']}",
        f"  Dual-Class Images     : {audit['both_classes_images']}",
        "-" * 70,
        "OBJECT CLASS DISTRIBUTION",
        f"  Total Target Objects  : {audit['total_objects']}",
        f"  Potholes (Class 0)    : {audit['pothole_count']}",
        f"  Garbage Overflow (1)  : {audit['garbage_overflow_count']}",
        "-" * 70,
        "BOUNDING BOX DIMENSIONS (Normalized [0, 1])",
        f"  Average Box Dimensions: {bs['avg_width']:.4f} W x {bs['avg_height']:.4f} H",
        f"  Minimum Box Dimensions: {bs['min_width']:.4f} W x {bs['min_height']:.4f} H",
        f"  Maximum Box Dimensions: {bs['max_width']:.4f} W x {bs['max_height']:.4f} H",
        f"  Unusually Large Boxes : {len(audit['unusually_large_boxes'])}",
        "-" * 70,
        "QUALITY & INTEGRITY",
        f"  Invalid Labels        : {len(audit['invalid_labels'])}",
        "-" * 70,
        "SPLIT BREAKDOWN:"
    ]

    for sp, st in audit["split_breakdown"].items():
        txt_lines.append(
            f"  [{sp}] Imgs: {st['images']}, Annotated: {st['annotated']}, "
            f"Unannotated: {st['unannotated']}, Potholes: {st['potholes']}, Garbage: {st['garbage_overflow']}"
        )

    if audit["unusually_large_boxes"]:
        txt_lines.append("\nUNUSUALLY LARGE BOXES (>0.85):")
        for b in audit["unusually_large_boxes"][:15]:
            txt_lines.append(f"  * {b['image']} (line {b['line']}): {b['class_name']} ({b['width']} x {b['height']})")

    if audit["invalid_labels"]:
        txt_lines.append("\nINVALID LABELS:")
        for err in audit["invalid_labels"][:15]:
            txt_lines.append(f"  * {err['image']}: {err.get('error')}")

    txt_lines.append("=" * 70)

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(txt_lines) + "\n")

    # 3. CSV Summary
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["data_root", audit["data_root"]])
        writer.writerow(["total_images", audit["total_images"]])
        writer.writerow(["annotated_images", audit["annotated_images"]])
        writer.writerow(["unannotated_images", audit["unannotated_images"]])
        writer.writerow(["negative_images", audit["negative_images"]])
        writer.writerow(["both_classes_images", audit["both_classes_images"]])
        writer.writerow(["total_objects", audit["total_objects"]])
        writer.writerow(["pothole_count", audit["pothole_count"]])
        writer.writerow(["garbage_overflow_count", audit["garbage_overflow_count"]])
        writer.writerow(["avg_box_width", bs["avg_width"]])
        writer.writerow(["avg_box_height", bs["avg_height"]])
        writer.writerow(["min_box_width", bs["min_width"]])
        writer.writerow(["min_box_height", bs["min_height"]])
        writer.writerow(["max_box_width", bs["max_width"]])
        writer.writerow(["max_box_height", bs["max_height"]])
        writer.writerow(["unusually_large_boxes_count", len(audit["unusually_large_boxes"])])
        writer.writerow(["invalid_labels_count", len(audit["invalid_labels"])])
        for sp, st in audit["split_breakdown"].items():
            for k, v in st.items():
                writer.writerow([f"split_{sp}_{k}", v])

    return json_path, txt_path, csv_path


def print_console_summary(audit: dict, json_p: Path, txt_p: Path, csv_p: Path):
    bs = audit["box_statistics"]
    print("\n" + "=" * 70)
    print("CIVICFIX AI - REAL-WORLD ANNOTATION AUDIT SUMMARY")
    print("=" * 70)
    print(f"Data Root         : {audit['data_root']}")
    print(f"Total Images      : {audit['total_images']}")
    print(f"  Annotated       : {audit['annotated_images']} (Negatives: {audit['negative_images']})")
    print(f"  Unannotated     : {audit['unannotated_images']}")
    print(f"Target Objects    : {audit['total_objects']} (Potholes: {audit['pothole_count']}, Garbage: {audit['garbage_overflow_count']})")
    print(f"Avg Box Size      : {bs['avg_width']:.4f} W x {bs['avg_height']:.4f} H")
    print(f"Large Boxes (>0.85): {len(audit['unusually_large_boxes'])}")
    print(f"Invalid Labels    : {len(audit['invalid_labels'])}")
    print("-" * 70)
    print("Split Breakdown:")
    for sp, st in audit["split_breakdown"].items():
        print(f"  {sp:15s} -> Imgs: {st['images']:3d} | Annotated: {st['annotated']:3d} | Unannotated: {st['unannotated']:3d} | Potholes: {st['potholes']:3d} | Garbage: {st['garbage_overflow']:3d}")
    print("-" * 70)
    print("Reports Generated:")
    print(f"  JSON: {json_p}")
    print(f"  TXT : {txt_p}")
    print(f"  CSV : {csv_p}")
    print("=" * 70 + "\n")


def main():
    setup_console_encoding()
    args = parse_args()
    data_dir = Path(args.data_dir)
    reports_dir = Path(args.reports_dir)

    if not data_dir.exists():
        print(f"ERROR: Data directory does not exist: {data_dir}", file=sys.stderr)
        sys.exit(1)

    audit = audit_real_world(data_dir, args.large_box_threshold)
    json_p, txt_p, csv_p = generate_reports(audit, reports_dir)
    print_console_summary(audit, json_p, txt_p, csv_p)


if __name__ == "__main__":
    main()
