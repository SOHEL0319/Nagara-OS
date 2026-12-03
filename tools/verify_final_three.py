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

three_cands = [
    ("FINALA_01", root / "scratch/pothole_tests/Sutton_Park.jpg", "Potholed car park, Sutton Park - geograph.org.uk - 7372311.jpg", "Robin Stott", "CC BY-SA 2.0", "https://upload.wikimedia.org/wikipedia/commons/d/d2/Potholed_car_park%2C_Sutton_Park_-_geograph.org.uk_-_7372311.jpg"),
    ("FINALA_02", root / "scratch/pothole_tests/candidates/Letfern.jpg", "Pothole along Letfern Road - geograph.org.uk - 7727044.jpg", "Kenneth  Allen", "CC BY-SA 2.0", "https://upload.wikimedia.org/wikipedia/commons/6/6f/Pothole_along_Letfern_Road_-_geograph.org.uk_-_7727044.jpg"),
    ("FINALA_03", root / "scratch/pothole_tests/batch2/Ballynahatty.jpg", "Pothole along Ballynahatty Road - geograph.org.uk - 7731090.jpg", "Kenneth  Allen", "CC BY-SA 2.0", "https://upload.wikimedia.org/wikipedia/commons/6/66/Pothole_along_Ballynahatty_Road_-_geograph.org.uk_-_7731090.jpg")
]

cand_info = []
for cid, p, orig_title, artist, lic, url in three_cands:
    b = p.read_bytes()
    sha = hashlib.sha256(b).hexdigest().upper()
    dh = compute_dhash(p)
    assert sha not in all_prior_hashes, f"COLLISION on {cid}: {sha}"
    
    min_ex = min(hamming_distance(dh, edh) for edh in exclusion_dhashes)
    min_orig = min(hamming_distance(dh, odh) for odh, _ in orig_dhashes)
    min_corr = min(hamming_distance(dh, cdh) for cdh, _ in corr_dhashes)
    
    with Image.open(p) as img:
        dims = f"{img.width}x{img.height}"
        w, h = img.size
        
    cand_info.append({
        'cid': cid,
        'sha': sha,
        'dhash': dh,
        'dims': dims,
        'w': w,
        'h': h,
        'size': len(b),
        'min_ex': min_ex,
        'min_orig': min_orig,
        'min_corr': min_corr,
        'orig_title': orig_title,
        'artist': artist,
        'license': lic,
        'url': url,
        'path': p
    })
    print(f"[{cid}] {p.name:<18} | SHA: {sha} | dHash: {dh} | Dims: {dims} | MinEx: {min_ex} | MinOrig: {min_orig} | MinCorr: {min_corr}")

print("\n--- Internal Pairwise Distances Between FinalA Candidates ---")
for i in range(len(cand_info)):
    for j in range(i + 1, len(cand_info)):
        c1 = cand_info[i]
        c2 = cand_info[j]
        d = hamming_distance(c1['dhash'], c2['dhash'])
        print(f"{c1['cid']} ({c1['orig_title'][:25]}) vs {c2['cid']} ({c2['orig_title'][:25]}): Hamming distance = {d}")

