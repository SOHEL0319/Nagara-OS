#!/usr/bin/env python3
r"""
CivicFix AI - Real-World Dataset Ingestion Tool
Safely ingests external real-world road damage imagery into a staged repository.
Computes SHA256 hashes, deduplicates, validates image integrity, assigns uniform filenames,
and logs complete metadata into manifest.csv.
"""

import argparse
import csv
import hashlib
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

# Supported image extensions
VALID_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

MANIFEST_COLUMNS = [
    "id",
    "original_filename",
    "stored_filename",
    "source",
    "sha256",
    "width",
    "height",
    "file_size",
    "split",
    "annotation_status",
    "quality_status",
    "notes",
    "created_at"
]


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


def load_manifest(manifest_path: Path) -> tuple[list[dict], set[str], int]:
    """Loads existing manifest entries and known SHA256 hashes."""
    records = []
    known_hashes = set()
    max_id = 0

    if not manifest_path.exists():
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with open(manifest_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(MANIFEST_COLUMNS)
        return records, known_hashes, max_id

    try:
        with open(manifest_path, "r", newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                records.append(row)
                if row.get("sha256"):
                    known_hashes.add(row["sha256"])
                try:
                    cur_id = int(row.get("id", 0))
                    if cur_id > max_id:
                        max_id = cur_id
                except (ValueError, TypeError):
                    pass
    except Exception as e:
        print(f"Warning: Could not read manifest: {e}", file=sys.stderr)

    return records, known_hashes, max_id


def append_manifest_row(manifest_path: Path, row: dict):
    with open(manifest_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        writer.writerow(row)


def validate_image(image_path: Path) -> tuple[bool, int, int, str]:
    """
    Validates image readability and dimensions.
    Returns (is_valid, width, height, error_message).
    """
    if image_path.stat().st_size == 0:
        return False, 0, 0, "Zero-byte file"

    try:
        with Image.open(image_path) as img:
            img.verify()
        with Image.open(image_path) as img:
            w, h = img.size
            if w <= 0 or h <= 0:
                return False, 0, 0, f"Invalid dimensions {w}x{h}"
            return True, w, h, ""
    except Exception as e:
        return False, 0, 0, f"Corrupt/unreadable image: {e}"


def get_holdout_challenge_hashes() -> set[str]:
    """Computes SHA256 for the permanent holdout challenge image to prevent contamination."""
    holdout_hashes = set()
    challenge_img = Path(r"C:\CivicFix_AI\dataset\CivicFix_V2\test\images\real_pothole_001.jpg")
    if challenge_img.exists():
        holdout_hashes.add(compute_sha256(challenge_img))
    return holdout_hashes


def parse_args():
    parser = argparse.ArgumentParser(description="CivicFix AI - Real-World Dataset Ingestion")
    parser.add_argument(
        "--source",
        type=str,
        required=True,
        help="Source directory or image file to import from"
    )
    parser.add_argument(
        "--target-dir",
        type=str,
        default=r"C:\CivicFix_AI\real_world_data",
        help="Root real_world_data directory"
    )
    parser.add_argument(
        "--split",
        type=str,
        choices=["incoming", "train", "val", "test"],
        default="incoming",
        help="Destination split folder (incoming, train, val, or test)"
    )
    parser.add_argument(
        "--notes",
        type=str,
        default="",
        help="Optional provenance or descriptive notes for this batch"
    )
    parser.add_argument(
        "--copy-labels",
        action="store_true",
        default=True,
        help="If a .txt label exists alongside source image, copy it too"
    )
    return parser.parse_args()


def main():
    setup_console_encoding()
    args = parse_args()

    source_path = Path(args.source)
    target_root = Path(args.target_dir)
    split = args.split
    notes = args.notes

    if not source_path.exists():
        print(f"ERROR: Source path does not exist: {source_path}", file=sys.stderr)
        sys.exit(1)

    # Prepare directory layout
    manifest_path = target_root / "metadata" / "manifest.csv"
    rejected_dir = target_root / "rejected"
    rejected_dir.mkdir(parents=True, exist_ok=True)

    if split == "incoming":
        dest_img_dir = target_root / "incoming"
        dest_lbl_dir = None
    else:
        dest_img_dir = target_root / split / "images"
        dest_lbl_dir = target_root / split / "labels"
        dest_lbl_dir.mkdir(parents=True, exist_ok=True)

    dest_img_dir.mkdir(parents=True, exist_ok=True)

    # Load existing manifest state
    records, known_hashes, next_id = load_manifest(manifest_path)
    challenge_hashes = get_holdout_challenge_hashes()

    # Discover candidate files
    if source_path.is_file():
        candidates = [source_path]
    else:
        candidates = [f for f in source_path.rglob("*") if f.is_file()]

    # Tracking counters
    stats = {
        "scanned": len(candidates),
        "imported": 0,
        "rejected_corrupt": 0,
        "rejected_duplicate": 0,
        "rejected_unsupported": 0,
        "rejected_challenge_holdout": 0,
        "annotated": 0,
        "unannotated": 0
    }

    print("=" * 70)
    print("CIVICFIX AI - REAL-WORLD DATA INGESTION")
    print("=" * 70)
    print(f"Source        : {source_path}")
    print(f"Target Split  : {split}")
    print(f"Destination   : {dest_img_dir}")
    print(f"Files Scanned : {len(candidates)}")
    print("-" * 70)

    for src_file in candidates:
        ext = src_file.suffix.lower()

        # 1. Extension check
        if ext not in VALID_IMAGE_EXTS:
            stats["rejected_unsupported"] += 1
            # We don't move unrelated non-image files, just log
            continue

        file_size = src_file.stat().st_size
        if file_size == 0:
            stats["rejected_corrupt"] += 1
            rej_dest = rejected_dir / f"zero_byte_{src_file.name}"
            shutil.copy2(src_file, rej_dest)
            next_id += 1
            append_manifest_row(manifest_path, {
                "id": next_id,
                "original_filename": src_file.name,
                "stored_filename": rej_dest.name,
                "source": str(src_file),
                "sha256": "",
                "width": 0,
                "height": 0,
                "file_size": 0,
                "split": "rejected",
                "annotation_status": "none",
                "quality_status": "rejected_zero_byte",
                "notes": notes,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            continue

        # 2. SHA256 calculation
        file_hash = compute_sha256(src_file)

        # 3. Check against permanent challenge holdout
        if file_hash in challenge_hashes:
            stats["rejected_challenge_holdout"] += 1
            print(f"  [REJECT] {src_file.name} is identical to permanent holdout real_pothole_001.jpg!")
            rej_dest = rejected_dir / f"holdout_{src_file.name}"
            shutil.copy2(src_file, rej_dest)
            next_id += 1
            append_manifest_row(manifest_path, {
                "id": next_id,
                "original_filename": src_file.name,
                "stored_filename": rej_dest.name,
                "source": str(src_file),
                "sha256": file_hash,
                "width": 0,
                "height": 0,
                "file_size": file_size,
                "split": "rejected",
                "annotation_status": "none",
                "quality_status": "rejected_challenge_holdout",
                "notes": "Matches real_pothole_001 holdout",
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            continue

        # 4. Check for duplicate SHA256 in existing dataset
        if file_hash in known_hashes:
            stats["rejected_duplicate"] += 1
            print(f"  [DUPLICATE] {src_file.name} (SHA256: {file_hash[:12]}...) already ingested.")
            next_id += 1
            append_manifest_row(manifest_path, {
                "id": next_id,
                "original_filename": src_file.name,
                "stored_filename": "skipped_duplicate",
                "source": str(src_file),
                "sha256": file_hash,
                "width": 0,
                "height": 0,
                "file_size": file_size,
                "split": "rejected",
                "annotation_status": "none",
                "quality_status": "rejected_duplicate",
                "notes": f"Duplicate of existing hash {file_hash[:12]}",
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            continue

        # 5. Integrity check
        is_valid, width, height, err_msg = validate_image(src_file)
        if not is_valid:
            stats["rejected_corrupt"] += 1
            print(f"  [CORRUPT] {src_file.name}: {err_msg}")
            rej_dest = rejected_dir / f"corrupt_{src_file.name}"
            shutil.copy2(src_file, rej_dest)
            next_id += 1
            append_manifest_row(manifest_path, {
                "id": next_id,
                "original_filename": src_file.name,
                "stored_filename": rej_dest.name,
                "source": str(src_file),
                "sha256": file_hash,
                "width": 0,
                "height": 0,
                "file_size": file_size,
                "split": "rejected",
                "annotation_status": "none",
                "quality_status": f"rejected_corrupt: {err_msg}",
                "notes": notes,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            continue

        # 6. Generate unique filename and copy image
        next_id += 1
        stored_filename = f"rw_{split}_{next_id:05d}_{file_hash[:8]}{ext}"
        stored_path = dest_img_dir / stored_filename

        # Ensure no collision
        while stored_path.exists():
            unique_suffix = uuid.uuid4().hex[:6]
            stored_filename = f"rw_{split}_{next_id:05d}_{unique_suffix}{ext}"
            stored_path = dest_img_dir / stored_filename

        shutil.copy2(src_file, stored_path)
        known_hashes.add(file_hash)

        # 7. Check for associated YOLO label file
        annotation_status = "unannotated"
        if args.copy_labels and dest_lbl_dir is not None:
            # Check for same stem .txt in source dir or parent's labels dir
            src_lbl = src_file.parent / f"{src_file.stem}.txt"
            if not src_lbl.exists():
                src_lbl = src_file.parent.parent / "labels" / f"{src_file.stem}.txt"

            if src_lbl.exists():
                dest_lbl_path = dest_lbl_dir / f"{stored_path.stem}.txt"
                shutil.copy2(src_lbl, dest_lbl_path)
                annotation_status = "annotated"
                stats["annotated"] += 1
            else:
                stats["unannotated"] += 1
        else:
            stats["unannotated"] += 1

        stats["imported"] += 1

        # 8. Record in manifest
        append_manifest_row(manifest_path, {
            "id": next_id,
            "original_filename": src_file.name,
            "stored_filename": stored_filename,
            "source": str(src_file),
            "sha256": file_hash,
            "width": width,
            "height": height,
            "file_size": file_size,
            "split": split,
            "annotation_status": annotation_status,
            "quality_status": "accepted",
            "notes": notes,
            "created_at": datetime.now(timezone.utc).isoformat()
        })

        print(f"  [OK] {src_file.name} -> {stored_filename} ({width}x{height}, {annotation_status})")

    print("-" * 70)
    print("INGESTION SUMMARY:")
    print(f"  Total Scanned        : {stats['scanned']}")
    print(f"  Successfully Ingested: {stats['imported']} (Annotated: {stats['annotated']}, Unannotated: {stats['unannotated']})")
    print(f"  Duplicates Skipped   : {stats['rejected_duplicate']}")
    print(f"  Corrupt/Zero-Byte    : {stats['rejected_corrupt']}")
    print(f"  Unsupported Exts     : {stats['rejected_unsupported']}")
    print(f"  Holdout Collisions   : {stats['rejected_challenge_holdout']}")
    print(f"  Manifest Path        : {manifest_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
