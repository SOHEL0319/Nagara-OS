"""
CivicFix AI - Exact Duplicate Detection Tool
Identifies byte-for-byte SHA-256 duplicates across existing project datasets
and incoming candidate directories.
"""

import sys
import hashlib
import argparse
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")

EXISTING_DATASET_DIRS = [
    "dataset/CivicFix_V1/train/images",
    "dataset/CivicFix_V1/val/images",
    "dataset/CivicFix_V1/test/images",
    "dataset/CivicFix_V2/test/images",
    "dataset/CivicFix_EXP03_Clean/train/images",
    "dataset/CivicFix_EXP03_Clean/val/images",
    "dataset/CivicFix_EXP07_Challenge_Staging_Phase2",
    "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections",
    "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA",
    "dataset/real_world_val_5img/val/images",
    "dataset/EXP03_RealWorld_Staging/val/images",
    "dataset/RealWorld_Dev02/images"
]

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def build_existing_hash_index():
    index = {}
    for rel_d in EXISTING_DATASET_DIRS:
        d = repo_root / rel_d
        if not d.exists():
            continue
        for img_p in d.rglob("*"):
            if img_p.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"] and img_p.is_file():
                sha = compute_sha256(img_p)
                if sha not in index:
                    index[sha] = []
                index[sha].append(str(img_p.relative_to(repo_root)).replace("\\", "/"))
    return index

def scan_for_duplicates(incoming_dir, dry_run=False):
    print(f"Building SHA-256 index of existing baseline datasets...")
    baseline_index = build_existing_hash_index()
    print(f"Indexed {sum(len(v) for v in baseline_index.values())} baseline images ({len(baseline_index)} unique hashes).")
    
    inc_p = Path(incoming_dir)
    if not inc_p.exists():
        print(f"Directory not found: {incoming_dir}")
        return []

    inc_imgs = [f for f in inc_p.rglob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"] and f.is_file()]
    print(f"Scanning {len(inc_imgs)} incoming candidate images in {incoming_dir}...")
    
    duplicates = []
    seen_in_batch = {}
    
    for img in inc_imgs:
        sha = compute_sha256(img)
        # Check against baseline datasets
        if sha in baseline_index:
            duplicates.append({
                "incoming_file": str(img),
                "sha256": sha,
                "type": "COLLISION_WITH_EXISTING_DATASET",
                "matched_sources": baseline_index[sha]
            })
        # Check within current batch
        elif sha in seen_in_batch:
            duplicates.append({
                "incoming_file": str(img),
                "sha256": sha,
                "type": "INTRA_BATCH_DUPLICATE",
                "matched_sources": [seen_in_batch[sha]]
            })
        else:
            seen_in_batch[sha] = str(img)
            
    print(f"Scan complete. Found {len(duplicates)} exact SHA-256 duplicate occurrences.")
    return duplicates

def main():
    parser = argparse.ArgumentParser(description="Scan incoming images for exact SHA-256 duplicates")
    parser.add_argument("--incoming", default="EXP11_RealWorld_Domain_Adaptation/acquisition/incoming", help="Path to incoming folder")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    dups = scan_for_duplicates(args.incoming, dry_run=args.dry_run)
    for d in dups[:15]:
        print(f"  [DUP] {Path(d['incoming_file']).name} ({d['type']}) -> matches {d['matched_sources']}")

if __name__ == "__main__":
    main()

