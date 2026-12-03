import os
import sys
import csv
import json
import hashlib
from pathlib import Path
from PIL import Image

def compute_dhash(img_path, hash_size=8):
    try:
        with Image.open(img_path) as img:
            img = img.convert('L').resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
            pixels = list(img.getdata())
        diff = []
        for row in range(hash_size):
            for col in range(hash_size):
                p_left = pixels[row * (hash_size + 1) + col]
                p_right = pixels[row * (hash_size + 1) + col + 1]
                diff.append(p_left > p_right)
        decimal_val = 0
        for bit in diff:
            decimal_val = (decimal_val << 1) | int(bit)
        return f"{decimal_val:016X}"
    except Exception as e:
        return "0000000000000000"

def hamming_distance(h1, h2):
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count('1')
    except Exception:
        return 64

def main():
    root = Path("c:/CivicFix_AI")
    staging_root = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    
    cats = {
        'water_filled_potholes': 'CAND_A',
        'vehicle_wheel_negatives': 'CAND_B',
        'municipal_utility_negatives': 'CAND_C'
    }

    candidates = {}
    for cat, prefix in cats.items():
        cat_dir = staging_root / cat
        for f in sorted(cat_dir.glob("*.*")):
            cid = f.stem
            ext = f.suffix.lower()
            with Image.open(f) as im:
                w, h = im.size
                mode = im.mode
            dh = compute_dhash(f)
            candidates[cid] = {
                'cid': cid,
                'cat': cat,
                'path': f,
                'ext': ext,
                'dims': f"{w}x{h}",
                'size': f.stat().st_size,
                'mode': mode,
                'dhash': dh
            }
            
    print(f"Total candidates loaded: {len(candidates)}")
    
    # Pairwise dHash
    cids = sorted(list(candidates.keys()))
    pairs = []
    min_dist = 64
    max_dist = 0
    close_pairs = [] # <= 10
    
    for i in range(len(cids)):
        for j in range(i + 1, len(cids)):
            c1 = cids[i]
            c2 = cids[j]
            dh1 = candidates[c1]['dhash']
            dh2 = candidates[c2]['dhash']
            dist = hamming_distance(dh1, dh2)
            if dist < min_dist:
                min_dist = dist
            if dist > max_dist:
                max_dist = dist
            pairs.append((c1, c2, dist, candidates[c1]['cat'], candidates[c2]['cat']))
            if dist <= 10:
                close_pairs.append((c1, c2, dist, candidates[c1]['cat'], candidates[c2]['cat']))

    print(f"\n--- PAIRWISE DHASH RESULTS ---")
    print(f"Total pairs evaluated: {len(pairs)}")
    print(f"Min pairwise distance: {min_dist}")
    print(f"Max pairwise distance: {max_dist}")
    
    dist_le_4 = [p for p in pairs if p[2] <= 4]
    print(f"Pairs with Hamming distance <= 4: {len(dist_le_4)}")
    for p in dist_le_4:
        print(f"  CRITICAL: {p[0]} ({p[3]}) vs {p[1]} ({p[4]}): dist={p[2]}")
        
    print(f"\nPairs with Hamming distance <= 10 (total {len(close_pairs)}):")
    for p in sorted(close_pairs, key=lambda x: x[2]):
        print(f"  {p[0]} vs {p[1]} (dist={p[2]}): {p[3]} / {p[4]}")

if __name__ == '__main__':
    main()

