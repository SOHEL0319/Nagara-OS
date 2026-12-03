import csv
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
    corr_dir = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
    orig_dir = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_corrections"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Load 15 corrective candidates
    corr_manifest = corr_dir / "metadata" / "corrective_candidate_manifest.csv"
    corr_cands = []
    with open(corr_manifest, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            corr_cands.append(row)
            
    print(f"Loaded {len(corr_cands)} corrective candidates.")
    
    # 2. Load 30 original candidates
    orig_manifest = orig_dir / "metadata" / "candidate_acquisition_manifest.csv"
    orig_cands = []
    with open(orig_manifest, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row['screening_result'] == 'CANDIDATE_SCREENED':
                orig_cands.append(row)
                
    print(f"Loaded {len(orig_cands)} original Phase 2 candidates.")

    report_rows = []
    
    # A. Corrective Internal (15 * 14 / 2 = 105 pairs)
    min_internal_dist = 64
    max_internal_dist = 0
    internal_le_4 = 0
    
    for i in range(len(corr_cands)):
        for j in range(i + 1, len(corr_cands)):
            c1 = corr_cands[i]
            c2 = corr_cands[j]
            d = hamming_distance(c1['dhash'], c2['dhash'])
            if d < min_internal_dist: min_internal_dist = d
            if d > max_internal_dist: max_internal_dist = d
            if d <= 4: internal_le_4 += 1
            report_rows.append({
                'candidate_1': c1['candidate_id'],
                'category_1': c1['category'],
                'candidate_2': c2['candidate_id'],
                'category_2': c2['category'],
                'comparison_type': 'CORRECTIVE_INTERNAL',
                'dhash_1': c1['dhash'],
                'dhash_2': c2['dhash'],
                'hamming_distance': d,
                'is_collision_le_4': 'YES' if d <= 4 else 'NO'
            })
            
    # B. Corrective vs Original (15 * 30 = 450 pairs)
    min_cross_dist = 64
    max_cross_dist = 0
    cross_le_4 = 0
    
    for c1 in corr_cands:
        for c2 in orig_cands:
            d = hamming_distance(c1['dhash'], c2['dhash'])
            if d < min_cross_dist: min_cross_dist = d
            if d > max_cross_dist: max_cross_dist = d
            if d <= 4: cross_le_4 += 1
            report_rows.append({
                'candidate_1': c1['candidate_id'],
                'category_1': c1['category'],
                'candidate_2': c2['candidate_id'],
                'category_2': c2['category'],
                'comparison_type': 'CORRECTIVE_VS_ORIGINAL_PHASE2',
                'dhash_1': c1['dhash'],
                'dhash_2': c2['dhash'],
                'hamming_distance': d,
                'is_collision_le_4': 'YES' if d <= 4 else 'NO'
            })
            
    out_csv = out_dir / "pairwise_similarity_report.csv"
    with open(out_csv, 'w', newline='', encoding='utf-8') as f:
        fieldnames = ['candidate_1', 'category_1', 'candidate_2', 'category_2', 'comparison_type', 'dhash_1', 'dhash_2', 'hamming_distance', 'is_collision_le_4']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(report_rows)
        
    print(f"\nWritten {len(report_rows)} pairwise comparison rows to {out_csv}")
    print(f"Corrective Internal Pairs (105): min={min_internal_dist}, max={max_internal_dist}, collisions_le_4={internal_le_4}")
    print(f"Corrective vs Original Pairs (450): min={min_cross_dist}, max={max_cross_dist}, collisions_le_4={cross_le_4}")

if __name__ == '__main__':
    main()

