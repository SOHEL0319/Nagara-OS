"""
CivicFix AI - Near Duplicate & Perceptual Hash Screening Tool
Detects near-duplicates, re-encodings, and burst captures using dHash Hamming distance.
"""

import sys
import argparse
from pathlib import Path
from PIL import Image
import numpy as np

def compute_dhash_int(filepath, hash_size=8):
    try:
        with Image.open(filepath) as img:
            img = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = np.array(img, dtype=np.int32)
            diff = pixels[:, 1:] > pixels[:, :-1]
            bits = diff.flatten()
            val = 0
            for b in bits:
                val = (val << 1) | int(b)
            return val
    except Exception:
        return None

def hamming_distance(h1, h2):
    if h1 is None or h2 is None:
        return 64
    x = h1 ^ h2
    return bin(x).count("1")

def find_near_duplicates(image_paths, threshold=10, dry_run=False):
    """
    Groups images by perceptual similarity (Hamming distance <= threshold).
    Returns list of clusters.
    """
    hashes = {}
    for p in image_paths:
        h = compute_dhash_int(p)
        if h is not None:
            hashes[p] = h

    clusters = []
    visited = set()
    paths = list(hashes.keys())

    for i in range(len(paths)):
        p1 = paths[i]
        if p1 in visited:
            continue
        group = [p1]
        visited.add(p1)
        for j in range(i + 1, len(paths)):
            p2 = paths[j]
            if p2 in visited:
                continue
            dist = hamming_distance(hashes[p1], hashes[p2])
            if dist <= threshold:
                group.append(p2)
                visited.add(p2)
        if len(group) > 1:
            clusters.append({
                "group_id": f"NEAR_DUP_GRP_{len(clusters) + 1:04d}",
                "images": [str(g) for g in group],
                "lead_image": str(group[0])
            })
    return clusters

def main():
    parser = argparse.ArgumentParser(description="Find near-duplicate image groups")
    parser.add_argument("folder", help="Folder containing images")
    parser.add_argument("--threshold", type=int, default=10, help="Max Hamming distance (default 10)")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    target = Path(args.folder)
    if not target.exists():
        print(f"Folder not found: {target}")
        sys.exit(1)

    imgs = [f for f in target.rglob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]]
    print(f"Analyzing {len(imgs)} images in {target} (Hamming threshold: {args.threshold})...")
    clusters = find_near_duplicates(imgs, threshold=args.threshold, dry_run=args.dry_run)
    print(f"Found {len(clusters)} near-duplicate / burst clusters.")
    for c in clusters[:10]:
        print(f"  {c['group_id']}: {len(c['images'])} images (Lead: {Path(c['lead_image']).name})")

if __name__ == "__main__":
    main()

