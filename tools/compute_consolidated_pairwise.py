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

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

root = Path("c:/CivicFix_AI")

ws1 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2"
ws2 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
ws3 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"

cands = []

# Load initial (30)
with open(ws1 / "metadata/candidate_acquisition_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['screening_result'] == 'CANDIDATE_SCREENED':
            cid = row['candidate_id']
            fn = row['staged_filename']
            fp = ws1 / fn
            sha = compute_sha256(fp)
            dh = compute_dhash(fp)
            cands.append({
                'id': cid,
                'round': 'Initial Phase 2',
                'category': row['category'],
                'staged_fn': fn,
                'path': fp,
                'sha': sha,
                'dhash': dh,
                'manifest_row': row
            })

# Load corrective (15)
with open(ws2 / "metadata/corrective_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cid = row['candidate_id']
        fn = row['staged_filename']
        fp = ws2 / fn
        sha = compute_sha256(fp)
        dh = compute_dhash(fp)
        cands.append({
            'id': cid,
            'round': 'Corrective Phase 2',
            'category': row['category'],
            'staged_fn': fn,
            'path': fp,
            'sha': sha,
            'dhash': dh,
            'manifest_row': row
        })

# Load finalA (3)
with open(ws3 / "metadata/finalA_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cid = row['candidate_id']
        fn = row['staged_filename']
        fp = ws3 / "water_filled_potholes" / fn
        sha = compute_sha256(fp)
        dh = compute_dhash(fp)
        cands.append({
            'id': cid,
            'round': 'FinalA Phase 2',
            'category': 'water_filled_potholes',
            'staged_fn': f"water_filled_potholes/{fn}",
            'path': fp,
            'sha': sha,
            'dhash': dh,
            'manifest_row': row
        })

print(f"Total candidates loaded: {len(cands)}")

# Load exclusion registry
exclusion_assets = []
with open(root / "dataset/CivicFix_EXP07_Challenge_V1/metadata/exclusion_registry.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        sha = row['sha256'].strip().upper()
        dh = row['dhash'].strip().upper()
        rel = row.get('relative_path', '')
        if len(dh) == 16:
            exclusion_assets.append((sha, dh, rel))

print(f"Total exclusion assets loaded: {len(exclusion_assets)}")

# Check SHA collisions with exclusion
sha_exclusion_collisions = []
for c in cands:
    for esha, edh, erel in exclusion_assets:
        if c['sha'] == esha:
            sha_exclusion_collisions.append((c['id'], erel))

print(f"SHA collisions with exclusion registry: {len(sha_exclusion_collisions)}")

# Compute min dHash distance to exclusion
for c in cands:
    min_dist = 64
    nearest_asset = ""
    for esha, edh, erel in exclusion_assets:
        d = hamming_distance(c['dhash'], edh)
        if d < min_dist:
            min_dist = d
            nearest_asset = erel
    c['min_exclusion_dist'] = min_dist
    c['nearest_exclusion_asset'] = nearest_asset

# Pairwise comparisons
pairwise_results = []
dist_buckets = {
    '0': [],
    '1_4': [],
    '5_10': [],
    '11_20': [],
    '21_plus': []
}

for i in range(len(cands)):
    for j in range(i + 1, len(cands)):
        c1 = cands[i]
        c2 = cands[j]
        d = hamming_distance(c1['dhash'], c2['dhash'])
        comp_type = f"{c1['round']} vs {c2['round']}"
        pair_data = (c1['id'], c2['id'], d, comp_type, c1['dhash'], c2['dhash'])
        pairwise_results.append(pair_data)
        
        if d == 0:
            dist_buckets['0'].append(pair_data)
        elif d <= 4:
            dist_buckets['1_4'].append(pair_data)
        elif d <= 10:
            dist_buckets['5_10'].append(pair_data)
        elif d <= 20:
            dist_buckets['11_20'].append(pair_data)
        else:
            dist_buckets['21_plus'].append(pair_data)

print(f"Total pairwise comparisons: {len(pairwise_results)}")
print(f"  Exact duplicates (d=0): {len(dist_buckets['0'])}")
print(f"  Near-duplicates (1<=d<=4): {len(dist_buckets['1_4'])}")
print(f"  Suspicious pairs (5<=d<=10): {len(dist_buckets['5_10'])}")
print(f"  Safe diversity (11<=d<=20): {len(dist_buckets['11_20'])}")
print(f"  High diversity (d>20): {len(dist_buckets['21_plus'])}")

if dist_buckets['5_10']:
    print("\nSuspicious pairs (5 <= d <= 10):")
    for c1, c2, d, comp, dh1, dh2 in dist_buckets['5_10']:
        print(f"  {c1:<10} vs {c2:<10} | dist = {d:2d} | {comp} | dh1={dh1} dh2={dh2}")

print("\n--- Summary Distances by Subsets ---")
# Initial internal (435)
init_internal = [d for c1, c2, d, comp, _, _ in pairwise_results if comp == "Initial Phase 2 vs Initial Phase 2"]
print(f"Initial Phase 2 internal min: {min(init_internal)} (pair: {[p for p in pairwise_results if p[2] == min(init_internal) and p[3] == 'Initial Phase 2 vs Initial Phase 2'][0][:2]})")

# Corrective internal (105)
corr_internal = [d for c1, c2, d, comp, _, _ in pairwise_results if comp == "Corrective Phase 2 vs Corrective Phase 2"]
print(f"Corrective Phase 2 internal min: {min(corr_internal)} (pair: {[p for p in pairwise_results if p[2] == min(corr_internal) and p[3] == 'Corrective Phase 2 vs Corrective Phase 2'][0][:2]})")

# FinalA internal (3)
finala_internal = [d for c1, c2, d, comp, _, _ in pairwise_results if comp == "FinalA Phase 2 vs FinalA Phase 2"]
print(f"FinalA Phase 2 internal min: {min(finala_internal)} (pairs: {[(p[0], p[1], p[2]) for p in pairwise_results if p[3] == 'FinalA Phase 2 vs FinalA Phase 2']})")

# Corrective vs Initial (450)
corr_vs_init = [d for c1, c2, d, comp, _, _ in pairwise_results if "Initial" in comp and "Corrective" in comp]
print(f"Corrective vs Initial min: {min(corr_vs_init)} (pair: {[p for p in pairwise_results if p[2] == min(corr_vs_init) and 'Initial' in p[3] and 'Corrective' in p[3]][0][:2]})")

# FinalA vs Initial (90)
finala_vs_init = [d for c1, c2, d, comp, _, _ in pairwise_results if "FinalA" in comp and "Initial" in comp]
print(f"FinalA vs Initial min: {min(finala_vs_init)} (pair: {[p for p in pairwise_results if p[2] == min(finala_vs_init) and 'FinalA' in p[3] and 'Initial' in p[3]][0][:2]})")

# FinalA vs Corrective (45)
finala_vs_corr = [d for c1, c2, d, comp, _, _ in pairwise_results if "FinalA" in comp and "Corrective" in comp]
print(f"FinalA vs Corrective min: {min(finala_vs_corr)} (pair: {[p for p in pairwise_results if p[2] == min(finala_vs_corr) and 'FinalA' in p[3] and 'Corrective' in p[3]][0][:2]})")

