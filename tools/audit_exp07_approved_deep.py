"""
Find all images, hashes, and dossier info for the 8 approved candidates.
"""

import csv
import json
import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI").resolve()
audit_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT"
csv_p = audit_dir / "human_review_register.csv"

approved_ids = ["CAND_A_01", "CAND_A_04", "CAND_A_07", "CAND_A_08", "CORR_A_05", "FINALA_01", "FINALA_02", "FINALA_03"]

records = {}
with open(csv_p, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        cid = r["candidate_id"]
        if cid in approved_ids or r.get("human_decision") == "HUMAN_APPROVED":
            records[cid] = r

print(f"Loaded {len(records)} approved records from register CSV.")

for cid, r in records.items():
    print("=" * 80)
    print(f"ID: {cid} | Category: {r.get('category')} | Decision: {r.get('human_decision')}")
    print(f"Register SHA-256: {r.get('image_sha256')}")
    print(f"Review Rationale: {r.get('review_rationale')}")
    
    # Locate image file across repository
    sha_target = r.get("image_sha256")
    found_paths = []
    for p in root.glob(f"**/*{cid}*"):
        if p.is_file() and p.suffix.lower() in [".jpg", ".png", ".jpeg"]:
            h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
            found_paths.append((p, h, h == sha_target))
            
    print(f"Image matches found ({len(found_paths)}):")
    for fp, fh, match in found_paths:
        print(f"  {fp} -> Hash Match: {match} ({fh[:16]}...)")
        
    # Read dossier
    dossier_p = root / f"reports/EXP07_design_review/EXP07_Human_Review/category_A_review/{cid}_review.md"
    if dossier_p.exists():
        d_text = dossier_p.read_text(encoding="utf-8")
        # Extract defect description or bounding box lines
        print(f"Dossier snippet ({dossier_p.name}):")
        lines = [l for l in d_text.splitlines() if any(k in l.lower() for k in ["bounding", "defect", "cavity", "water", "dimension", "coordinate", "decision"])]
        for l in lines[:8]:
            print(f"    {l[:100]}")
    else:
        print(f"Dossier MISSING: {dossier_p}")

