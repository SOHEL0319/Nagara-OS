import json
import csv
import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")

# Let's inspect CORR_A_05 and FINALA_01 across all sources
for cid in ["CORR_A_05", "FINALA_01"]:
    print(f"=== INVESTIGATING {cid} ===")
    
    # 1. human_review_decisions.json (initial)
    p_init = root / "reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json"
    if p_init.exists():
        with open(p_init, encoding="utf-8") as f:
            d = json.load(f)
        match = next((c for c in d["candidates"] if c["candidate_id"] == cid), None)
        if match:
            print("1. Initial JSON:", match.get("creator"), match.get("sha256")[:16], match.get("staged_filename"), match.get("source_url"))
            
    # 2. human_review_decisions (1).json (exported)
    p_exp = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_decisions (1).json"
    if p_exp.exists():
        with open(p_exp, encoding="utf-8") as f:
            d = json.load(f)
        match = next((c for c in d["candidates"] if c["candidate_id"] == cid), None)
        if match:
            print("2. Exported JSON:", match.get("creator"), match.get("sha256")[:16], match.get("staged_filename"), match.get("source_url"))
            
    # 3. Consolidated manifest
    p_cons = root / "reports/EXP07_design_review/EXP07_Final_Consolidated_Acceptance_Audit/consolidated_candidate_manifest.csv"
    if p_cons.exists():
        with open(p_cons, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("candidate_id") == cid or cid in r.get("staged_filename", ""):
                    print("3. Consolidated manifest:", r.get("candidate_id"), r.get("creator"), (r.get("image_sha256") or r.get("sha256") or "")[:16], r.get("staged_filename"), r.get("source_url"))

    # 4. Corrective manifest
    p_corr = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv"
    if p_corr.exists():
        with open(p_corr, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("candidate_id") == cid or cid in r.get("staged_filename", ""):
                    print("4. Corrective manifest:", r.get("candidate_id"), r.get("creator"), (r.get("image_sha256") or r.get("sha256") or "")[:16], r.get("staged_filename"), r.get("source_url"))
                
    # 5. FinalA manifest
    p_finala = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv"
    if p_finala.exists():
        with open(p_finala, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("candidate_id") == cid or cid in r.get("staged_filename", ""):
                    print("5. FinalA manifest:", r.get("candidate_id"), r.get("creator"), (r.get("image_sha256") or r.get("sha256") or "")[:16], r.get("staged_filename"), r.get("source_url"))
                
    # 6. Check files on disk
    for staging_dir in [
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2",
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections",
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"
    ]:
        for p in (root / staging_dir).glob(f"**/*{cid}*"):
            if p.is_file() and p.suffix.lower() in [".jpg", ".png", ".jpeg"]:
                h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
                print(f"6. File on disk: {p.relative_to(root)} -> {h[:16]} (size: {p.stat().st_size})")

    # 7. Check Phase 3A verified decisions CSV
    p_p3a = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/approved_candidates.csv"
    if p_p3a.exists():
        with open(p_p3a, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("candidate_id") == cid:
                    print("7. Phase 3A approved CSV:", r.get("candidate_id"), r.get("creator"), (r.get("image_sha256") or r.get("sha256") or "")[:16], r.get("staged_filename"), r.get("source_url"))

    print()

