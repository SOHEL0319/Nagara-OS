#!/usr/bin/env python3
r"""
CivicFix AI - Real-World Dataset Integration Tool (Dry-Run & Safe Merge)
Safely integrates staged real-world road damage data into CivicFix_V2.
Defaults to DRY-RUN mode. Never alters CivicFix_V1 or the challenge holdout real_pothole_001.
"""

import argparse
import hashlib
import os
import shutil
import sys
from pathlib import Path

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


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def validate_yolo_label(lbl_path: Path):
    """Returns (is_valid, object_count, error_msg)."""
    if not lbl_path.exists():
        return False, 0, "Label file does not exist"
    try:
        content = lbl_path.read_text(encoding="utf-8-sig", errors="replace").strip()
    except Exception as e:
        return False, 0, f"Cannot read label: {e}"

    lines = [l.strip() for l in content.splitlines() if l.strip()]
    if len(lines) == 0:
        # Negative sample (verified 0 objects)
        return True, 0, None

    for idx, line in enumerate(lines, 1):
        parts = line.split()
        if len(parts) != 5:
            return False, 0, f"Line {idx}: expected 5 values, got {len(parts)}"
        try:
            cid = int(parts[0])
            xc = float(parts[1])
            yc = float(parts[2])
            w = float(parts[3])
            h = float(parts[4])
        except ValueError as ve:
            return False, 0, f"Line {idx}: non-float value: {ve}"

        if cid not in CLASS_NAMES:
            return False, 0, f"Line {idx}: invalid class {cid}"
        if not (0.0 <= xc <= 1.0) or not (0.0 <= yc <= 1.0) or w <= 0 or w > 1.0 or h <= 0 or h > 1.0:
            return False, 0, f"Line {idx}: coordinates out of range"

    return True, len(lines), None


def parse_args():
    parser = argparse.ArgumentParser(description="CivicFix AI - Real-World Dataset Integration")
    parser.add_argument(
        "--source-dir",
        type=str,
        default=r"C:\CivicFix_AI\real_world_data\prepared",
        help="Source directory containing prepared splits"
    )
    parser.add_argument(
        "--fallback-dir",
        type=str,
        default=r"C:\CivicFix_AI\real_world_data",
        help="Fallback staging root if prepared is empty"
    )
    parser.add_argument(
        "--target-v2",
        type=str,
        default=r"C:\CivicFix_AI\dataset\CivicFix_V2",
        help="Path to CivicFix_V2 dataset root"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Explicitly apply the merge (DEFAULT IS DRY-RUN ONLY)"
    )
    return parser.parse_args()


def main():
    setup_console_encoding()
    args = parse_args()

    source_root = Path(args.source_dir)
    fallback_root = Path(args.fallback_dir)
    target_v2 = Path(args.target_v2)
    is_dry_run = not args.apply

    # Determine which source directory has data
    splits_to_check = ["train", "val", "test"]
    has_prepared_data = any((source_root / s / "images").exists() and list((source_root / s / "images").glob("*")) for s in splits_to_check)

    active_source = source_root if has_prepared_data else fallback_root

    print("=" * 70)
    mode_str = "DRY-RUN (SIMULATION ONLY - NO FILES MODIFIED)" if is_dry_run else "LIVE MERGE (APPLYING CHANGES)"
    print(f"CIVICFIX AI - V2 DATASET INTEGRATION [{mode_str}]")
    print("=" * 70)
    print(f"Staging Source : {active_source}")
    print(f"Destination V2 : {target_v2}")
    print("-" * 70)

    # Build existing target V2 index to prevent duplicate filenames or SHA256 collisions
    existing_v2_hashes = set()
    existing_v2_stems = set()
    for s in splits_to_check:
        img_dir = target_v2 / s / "images"
        if img_dir.exists():
            for f in img_dir.iterdir():
                if f.is_file() and f.suffix.lower() in VALID_IMAGE_EXTS:
                    existing_v2_stems.add(f.stem.lower())
                    existing_v2_hashes.add(compute_sha256(f))

    # Holdout test check
    holdout_stem = "real_pothole_001"

    report = {
        "source": str(active_source),
        "target": str(target_v2),
        "is_dry_run": is_dry_run,
        "splits": {},
        "duplicates_skipped": 0,
        "invalid_annotations": 0,
        "missing_labels": 0,
        "holdout_collisions_prevented": 0,
        "ready_to_integrate": 0
    }

    total_images_to_add = 0
    total_labels_to_add = 0
    total_objects_to_add = 0

    for split in splits_to_check:
        src_img_dir = active_source / split / "images"
        src_lbl_dir = active_source / split / "labels"

        split_report = {
            "candidate_images": 0,
            "images_to_add": 0,
            "labels_to_add": 0,
            "objects_to_add": 0,
            "duplicates": 0,
            "invalid_labels": 0,
            "missing_labels": 0
        }

        if src_img_dir.exists():
            candidate_imgs = [f for f in src_img_dir.iterdir() if f.is_file() and f.suffix.lower() in VALID_IMAGE_EXTS]
            split_report["candidate_images"] = len(candidate_imgs)

            for img_file in candidate_imgs:
                # 1. Check holdout protection
                if img_file.stem.lower() == holdout_stem:
                    report["holdout_collisions_prevented"] += 1
                    print(f"  [PROTECTED] Attempted override of challenge holdout {img_file.name} blocked.")
                    continue

                # 2. Check filename and SHA256 duplicate
                img_hash = compute_sha256(img_file)
                if img_hash in existing_v2_hashes or img_file.stem.lower() in existing_v2_stems:
                    split_report["duplicates"] += 1
                    report["duplicates_skipped"] += 1
                    continue

                # 3. Label check
                lbl_file = src_lbl_dir / f"{img_file.stem}.txt" if src_lbl_dir.exists() else None
                if not lbl_file or not lbl_file.exists():
                    split_report["missing_labels"] += 1
                    report["missing_labels"] += 1
                    continue

                # 4. Annotation validity check
                valid, obj_count, err = validate_yolo_label(lbl_file)
                if not valid:
                    split_report["invalid_labels"] += 1
                    report["invalid_annotations"] += 1
                    print(f"  [INVALID] {lbl_file.name}: {err}")
                    continue

                # Passed all checks
                split_report["images_to_add"] += 1
                split_report["labels_to_add"] += 1
                split_report["objects_to_add"] += obj_count

                if not is_dry_run:
                    dest_img = target_v2 / split / "images" / img_file.name
                    dest_lbl = target_v2 / split / "labels" / lbl_file.name
                    shutil.copy2(img_file, dest_img)
                    shutil.copy2(lbl_file, dest_lbl)
                    existing_v2_stems.add(img_file.stem.lower())
                    existing_v2_hashes.add(img_hash)

        report["splits"][split] = split_report
        total_images_to_add += split_report["images_to_add"]
        total_labels_to_add += split_report["labels_to_add"]
        total_objects_to_add += split_report["objects_to_add"]

    report["ready_to_integrate"] = total_images_to_add

    print("INTEGRATION ASSESSMENT:")
    for split in splits_to_check:
        sr = report["splits"].get(split, {})
        print(f"  Split '{split:5s}' -> Candidate: {sr.get('candidate_images', 0):3d} | Addable: {sr.get('images_to_add', 0):3d} | Objects: {sr.get('objects_to_add', 0):3d} | Duplicates: {sr.get('duplicates', 0):2d} | Missing/Invalid Labels: {sr.get('missing_labels', 0) + sr.get('invalid_labels', 0):2d}")

    print("-" * 70)
    print(f"Total Images to Add        : {total_images_to_add}")
    print(f"Total Labels to Add        : {total_labels_to_add}")
    print(f"Total Objects to Add       : {total_objects_to_add}")
    print(f"Duplicate Images Skipped   : {report['duplicates_skipped']}")
    print(f"Invalid Annotations Found  : {report['invalid_annotations']}")
    print(f"Missing Labels (Unannotated): {report['missing_labels']}")
    print(f"Holdout Collisions Prevented: {report['holdout_collisions_prevented']}")
    print("-" * 70)

    if is_dry_run:
        print("STATUS: DRY-RUN COMPLETED. ZERO changes were written to CivicFix_V2.")
        print("To apply verified changes after user approval, run with '--apply'.")
    else:
        print("STATUS: LIVE MERGE COMPLETED. Staged images successfully integrated into CivicFix_V2.")

    print("=" * 70)


if __name__ == "__main__":
    main()
