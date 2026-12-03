import hashlib
import csv
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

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

def hamming_distance(h1, h2):
    return bin(int(h1, 16) ^ int(h2, 16)).count('1')

root = Path("c:/CivicFix_AI")

# Load exclusion
exclusion_hashes = set()
exclusion_dhashes = []
with open(root / "dataset/CivicFix_EXP07_Challenge_V1/metadata/exclusion_registry.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        exclusion_hashes.add(row['sha256'].strip().upper())
        if len(row['dhash'].strip()) == 16:
            exclusion_dhashes.append(row['dhash'].strip().upper())

# Load original Phase 2
orig_hashes = set()
orig_dhashes = []
with open(root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['screening_result'] == 'CANDIDATE_SCREENED':
            orig_hashes.add(row['sha256'].strip().upper())
            if len(row['dhash'].strip()) == 16:
                orig_dhashes.append((row['dhash'].strip().upper(), row['candidate_id']))

# Load corrective Phase 2
corr_hashes = set()
corr_dhashes = []
with open(root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        corr_hashes.add(row['sha256'].strip().upper())
        if len(row['dhash'].strip()) == 16:
            corr_dhashes.append((row['dhash'].strip().upper(), row['candidate_id']))

all_prior_hashes = exclusion_hashes | orig_hashes | corr_hashes
print(f"Total prior hashes: {len(all_prior_hashes)}")

cands_dir = root / "scratch/pothole_tests/candidates"
cand_files = sorted(list(cands_dir.glob("*.jpg")))

print("\n--- SCREENING CANDIDATES ---")
for p in cand_files:
    b = p.read_bytes()
    sha = hashlib.sha256(b).hexdigest().upper()
    in_prior = sha in all_prior_hashes
    dh = compute_dhash(p)
    min_ex = min(hamming_distance(dh, edh) for edh in exclusion_dhashes)
    min_orig = min(hamming_distance(dh, odh) for odh, _ in orig_dhashes)
    min_corr = min(hamming_distance(dh, cdh) for cdh, _ in corr_dhashes)
    
    with Image.open(p) as img:
        dims = f"{img.width}x{img.height}"
    
    print(f"File: {p.name:<25} | SHA: {sha[:16]}... | in_prior={in_prior} | dHash={dh} | Dims={dims:<10} | MinEx={min_ex:2d} | MinOrig={min_orig:2d} | MinCorr={min_corr:2d}")

# Create preview contact sheet
items = [root / "scratch/pothole_tests/Sutton_Park.jpg"] + cand_files
cols = 3
rows = (len(items) + cols - 1) // cols
cell_w, cell_h = 480, 360
sheet = Image.new('RGB', (cols * cell_w, rows * cell_h), (30, 30, 30))
draw = ImageDraw.Draw(sheet)

for idx, item in enumerate(items):
    c = idx % cols
    r = idx // cols
    x = c * cell_w
    y = r * cell_h
    with Image.open(item) as im:
        im_thumb = im.copy()
        im_thumb.thumbnail((cell_w - 20, cell_h - 40))
        tx = x + (cell_w - im_thumb.width) // 2
        ty = y + 30 + (cell_h - 40 - im_thumb.height) // 2
        sheet.paste(im_thumb, (tx, ty))
    name = "Sutton_Park (APPROVED)" if item.name == "Sutton_Park.jpg" else item.stem
    draw.text((x + 10, y + 8), f"#{idx+1}: {name}", fill=(255, 255, 255))

preview_path = root / "scratch/pothole_tests/candidate_review_grid.jpg"
sheet.save(preview_path, quality=90)
print(f"\nSaved preview sheet to {preview_path}")

