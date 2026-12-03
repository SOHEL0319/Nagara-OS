import csv
from pathlib import Path

root = Path("c:/CivicFix_AI")

m1 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv"
m2 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv"
m3 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv"

def inspect_manifest(p, round_name):
    print(f"=== {round_name} Manifest ===")
    with open(p, 'r', encoding='utf-8', errors='replace') as f:
        reader = list(csv.DictReader(f))
    for r in reader:
        cid = r.get('candidate_id', '')
        cat = r.get('category', '')
        fn = r.get('staged_filename', '')
        res = r.get('screening_result', '')
        print(f"  {cid:<15} | {cat:<28} | {fn:<25} | {res}")
    return reader

r1 = inspect_manifest(m1, "Initial Phase 2")
r2 = inspect_manifest(m2, "Corrective Phase 2")
r3 = inspect_manifest(m3, "FinalA Phase 2")

