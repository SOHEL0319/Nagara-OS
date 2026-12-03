"""
CivicFix AI - Image Hash Computation Utility
Computes cryptographic SHA-256 and perceptual dHash (difference hash)
using standard library and PIL/NumPy.
"""

import sys
import hashlib
import argparse
from pathlib import Path
from PIL import Image
import numpy as np

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def compute_dhash(filepath, hash_size=8):
    """
    Computes difference hash (dHash) by resizing to (hash_size + 1, hash_size)
    in grayscale and computing horizontal adjacent pixel differences.
    Returns 16-character hex string for 64-bit hash.
    """
    try:
        with Image.open(filepath) as img:
            img = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = np.array(img, dtype=np.int32)
            # Compare adjacent pixels: pixels[:, 1:] > pixels[:, :-1]
            diff = pixels[:, 1:] > pixels[:, :-1]
            # Convert boolean array to integer
            bits = diff.flatten()
            val = 0
            for b in bits:
                val = (val << 1) | int(b)
            return f"{val:016X}"
    except Exception as e:
        return f"ERROR_{str(e)[:10]}"

def compute_hashes_for_file(filepath):
    p = Path(filepath)
    if not p.exists() or not p.is_file():
        return None, None
    sha = compute_sha256(p)
    dhash = compute_dhash(p)
    return sha, dhash

def main():
    parser = argparse.ArgumentParser(description="Compute SHA-256 and dHash for images")
    parser.add_argument("path", help="Path to image or directory")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    target = Path(args.path)
    if target.is_file():
        sha, dhash = compute_hashes_for_file(target)
        print(f"File: {target.name}")
        print(f"  SHA-256: {sha}")
        print(f"  dHash:   {dhash}")
    elif target.is_dir():
        imgs = [f for f in target.glob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]]
        print(f"Found {len(imgs)} images in {target}")
        for img in imgs[:10]:
            sha, dhash = compute_hashes_for_file(img)
            print(f"  {img.name} -> SHA: {sha[:16]}... | dHash: {dhash}")
        if len(imgs) > 10:
            print(f"  ... and {len(imgs) - 10} more.")

if __name__ == "__main__":
    main()

