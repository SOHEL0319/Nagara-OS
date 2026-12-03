import hashlib
import csv
from pathlib import Path
from PIL import Image

def compute_dhash(img_path, hash_size=8):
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

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

root = Path("c:/CivicFix_AI")

ws1 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2"
ws2 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
ws3 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"

# Verify all staged image files exist on disk
staged_files = []

# Initial Phase 2 (30)
with open(ws1 / "metadata/candidate_acquisition_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['screening_result'] == 'CANDIDATE_SCREENED':
            cid = row['candidate_id']
            fn = row['staged_filename']
            fp = ws1 / fn
            assert fp.exists(), f"Missing file: {fp}"
            sha = compute_sha256(fp)
            assert sha == row['sha256'].upper(), f"SHA mismatch on {cid}"
            dh = compute_dhash(fp)
            staged_files.append((cid, "Initial Phase 2", row['category'], fn, fp, sha, dh, row))

# Corrective Phase 2 (15)
with open(ws2 / "metadata/corrective_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cid = row['candidate_id']
        fn = row['staged_filename']
        fp = ws2 / fn
        assert fp.exists(), f"Missing file: {fp}"
        sha = compute_sha256(fp)
        assert sha == row['sha256'].upper(), f"SHA mismatch on {cid}"
        dh = compute_dhash(fp)
        staged_files.append((cid, "Corrective Phase 2", row['category'], fn, fp, sha, dh, row))

# FinalA Phase 2 (3)
with open(ws3 / "metadata/finalA_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cid = row['candidate_id']
        fn = row['staged_filename']
        fp = ws3 / "water_filled_potholes" / fn
        assert fp.exists(), f"Missing file: {fp}"
        sha = compute_sha256(fp)
        assert sha == row['sha256'].upper(), f"SHA mismatch on {cid}"
        dh = compute_dhash(fp)
        staged_files.append((cid, "FinalA Phase 2", row['category'], f"water_filled_potholes/{fn}", fp, sha, dh, row))

print(f"Total verified staged candidates: {len(staged_files)}")
for cid, rnd, cat, fn, fp, sha, dh, row in staged_files:
    with Image.open(fp) as im:
        w, h = im.size
    print(f"{cid:<12} | {rnd:<18} | {cat:<28} | {w}x{h:<6} | {sha[:16]}... | {dh}")

