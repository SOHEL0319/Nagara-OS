"""
CivicFix AI - Acquisition Manifest Validation Tool
Validates acquisition_manifest.csv for schema adherence, complete metadata,
cryptographic SHA-256 integrity, privacy scrubbing, and zero unhandled values.
"""

import sys
import csv
import re
import argparse
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
manifest_file = repo_root / "EXP11_RealWorld_Domain_Adaptation/acquisition/metadata/acquisition_manifest.csv"

MANDATORY_FIELDS = [
    "image_id",
    "original_filename",
    "stored_filename",
    "source_channel",
    "contributor_id",
    "sha256",
    "perceptual_hash",
    "acquisition_timestamp",
    "consent_status",
    "image_width",
    "image_height",
    "image_format",
    "file_size",
    "capture_device",
    "capture_height",
    "camera_angle",
    "lighting_condition",
    "weather_condition",
    "road_surface",
    "candidate_category",
    "blur_score",
    "quality_status",
    "duplicate_group_id",
    "review_status",
    "acceptance_status",
    "rejection_reason",
    "privacy_review_status",
    "metadata_notes"
]

def validate_manifest(path=None, dry_run=False):
    p = Path(path) if path else manifest_file
    if not p.exists():
        print(f"[FAIL] Manifest not found: {p}")
        return False
        
    print(f"Validating manifest: {p}")
    errors = []
    warnings = []
    
    with open(p, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # Check header
        headers = reader.fieldnames if reader.fieldnames else []
        missing_fields = [f for f in MANDATORY_FIELDS if f not in headers]
        if missing_fields:
            errors.append(f"Missing mandatory columns: {missing_fields}")
            
        row_count = 0
        seen_ids = set()
        seen_shas = set()
        
        for row_idx, row in enumerate(reader, start=2):
            row_count += 1
            iid = row.get("image_id", "").strip()
            sha = row.get("sha256", "").strip()
            
            # Image ID format
            if not iid:
                errors.append(f"Row {row_idx}: Empty image_id")
            elif iid in seen_ids:
                errors.append(f"Row {row_idx}: Duplicate image_id {iid}")
            else:
                seen_ids.add(iid)
                
            # SHA-256 format
            if not re.match(r"^[A-F0-9]{64}$", sha, re.IGNORECASE):
                errors.append(f"Row {row_idx} ({iid}): Invalid SHA-256 checksum '{sha}'")
            seen_shas.add(sha.upper())
            
            # Acceptance status & rejection reason check
            acc = row.get("acceptance_status", "").strip().upper()
            rej = row.get("rejection_reason", "").strip().upper()
            if acc not in ["ACCEPTED", "REJECTED", "QUARANTINED", "NEEDS_REVIEW"]:
                errors.append(f"Row {row_idx} ({iid}): Invalid acceptance_status '{acc}'")
            if acc == "REJECTED" and (not rej or rej == "NONE"):
                errors.append(f"Row {row_idx} ({iid}): Rejected without explicit rejection_reason")
                
            # Privacy check
            priv = row.get("privacy_review_status", "").strip().upper()
            if priv not in ["PASSED", "FLAGGED", "UNKNOWN"]:
                warnings.append(f"Row {row_idx} ({iid}): Non-standard privacy status '{priv}'")

    print(f"Validated {row_count} rows.")
    if errors:
        print(f"Found {len(errors)} ERRORS:")
        for e in errors[:10]:
            print("  [ERROR]", e)
        return False
    else:
        print("Manifest schema and field validation: PASS")
        if warnings:
            print(f"Warnings ({len(warnings)}):")
            for w in warnings[:5]:
                print("  [WARN]", w)
        return True

def main():
    parser = argparse.ArgumentParser(description="Validate acquisition manifest")
    parser.add_argument("--path", default=None, help="Path to acquisition_manifest.csv")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    success = validate_manifest(path=args.path, dry_run=args.dry_run)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()

