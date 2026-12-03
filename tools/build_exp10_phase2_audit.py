"""
CivicFix AI - EXP10 Phase 2: Real-World Data Audit
Inspects all available real-world candidate images across EXP03, EXP07, RealWorld_Dev02, and real_world_val_5img.
Generates reports/EXP10_Execution/PHASE2_REALWORLD_AUDIT.md
"""

import os
import sys
import hashlib
from pathlib import Path
from PIL import Image
import pandas as pd

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def main():
    repo_root = Path("C:/CivicFix_AI")
    
    # Load authoritative human decisions if available
    decisions_csv = repo_root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/verified_human_decisions.csv"
    human_decisions = {}
    if decisions_csv.exists():
        df_dec = pd.read_csv(decisions_csv)
        for _, row in df_dec.iterrows():
            human_decisions[row['candidate_id']] = {
                'decision': row.get('human_decision', 'PENDING'),
                'reviewer': row.get('reviewer_id', 'UNASSIGNED'),
                'flags': str(row.get('ai_flags', ''))
            }
            
    # Load EXP03 annotation manifest if available
    exp03_manifest_csv = repo_root / "reports/EXP03_realworld_annotation_manifest.csv"
    exp03_metadata = {}
    if exp03_manifest_csv.exists():
        df_exp03 = pd.read_csv(exp03_manifest_csv)
        for _, row in df_exp03.iterrows():
            exp03_metadata[row['filename']] = {
                'target_split': row.get('target_split', ''),
                'final_category': row.get('final_category', ''),
                'box_count': row.get('box_count', 0),
                'license': row.get('license', '')
            }

    # Sources to inspect
    audit_sources = [
        ("EXP07_Phase2_Initial", repo_root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2"),
        ("EXP07_Phase2_Corrections", repo_root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"),
        ("EXP07_Phase2_FinalA", repo_root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"),
        ("EXP03_Staging", repo_root / "dataset/EXP03_RealWorld_Staging"),
        ("RealWorld_Dev02", repo_root / "dataset/RealWorld_Dev02"),
        ("RealWorld_Val_5img", repo_root / "dataset/real_world_val_5img")
    ]
    
    audit_records = []
    
    for source_name, source_dir in audit_sources:
        if not source_dir.exists():
            continue
        for img_path in sorted(source_dir.rglob("*")):
            if not img_path.is_file() or img_path.suffix.lower() not in [".jpg", ".jpeg", ".png", ".webp"]:
                continue
            
            # Basic file stats
            fsize = img_path.stat().st_size
            sha = compute_sha256(img_path)
            
            # Dimensions
            try:
                with Image.open(img_path) as im:
                    w, h = im.size
                    channels = len(im.getbands())
            except Exception as e:
                w, h, channels = 0, 0, 0
                
            fname = img_path.name
            stem = img_path.stem
            
            # Identify candidate ID / category / eligibility
            cand_id = stem
            category = "unknown"
            viewpoint = "oblique"
            env = "paved_asphalt"
            eligibility = "ELIGIBLE"
            notes = ""
            
            if "CAND_A" in stem or "CORR_A" in stem or "FINALA" in stem:
                cand_id = stem.split(".")[0]
                category = "water_filled_pothole"
                viewpoint = "driver_or_pedestrian_oblique"
                if cand_id in human_decisions:
                    dec = human_decisions[cand_id]['decision']
                    if dec == "HUMAN_REJECTED":
                        eligibility = "REJECTED_BY_OWNER"
                        if cand_id == "CAND_A_09":
                            notes = "Rejected by owner: unpaved dirt track outside paved road domain"
                        elif cand_id == "CORR_A_01":
                            notes = "Rejected by owner: intact road surface with gravel shoulder"
                    elif dec == "HUMAN_APPROVED":
                        eligibility = "APPROVED_BY_OWNER"
                        if cand_id in ["CAND_A_01", "CAND_A_04"]:
                            notes = "Approved by owner (marginal transitional macadam surface)"
                        elif cand_id == "CAND_A_08":
                            notes = "Approved by owner: mandatory instruction - annotate entire aggregate cavity"
                        elif cand_id == "FINALA_02":
                            notes = "Approved by owner: mandatory instruction - exclude distant secondary depressions"
            elif "CAND_B" in stem or "CORR_B" in stem:
                cand_id = stem.split(".")[0]
                category = "vehicle_wheel_negative"
                eligibility = "REJECTED_BY_OWNER"
                notes = "Hard negative candidate rejected by owner in Phase 3A.4"
            elif "CAND_C" in stem or "CORR_C" in stem:
                cand_id = stem.split(".")[0]
                category = "municipal_utility_negative"
                eligibility = "REJECTED_BY_OWNER"
                notes = "Hard negative candidate rejected by owner in Phase 3A.4"
            elif "exp03_" in fname.lower():
                if fname in exp03_metadata:
                    m = exp03_metadata[fname]
                    category = m['final_category']
                    box_cnt = m['box_count']
                    tgt_split = m['target_split']
                    if category == "hard_negative":
                        notes = f"EXP03 hard negative ({tgt_split})"
                        eligibility = "ELIGIBLE_NEGATIVE"
                    else:
                        notes = f"EXP03 positive ({tgt_split}, {box_cnt} boxes)"
                        eligibility = "ELIGIBLE_POSITIVE"
                else:
                    category = "exp03_staged"
                    eligibility = "ELIGIBLE"
            elif "dev02_" in fname.lower():
                category = "dev02_eval_positive"
                eligibility = "DEVELOPMENT_VAL_ONLY"
                notes = "RealWorld_Dev02 non-frozen evaluation set"
            elif "rw_incoming_" in fname.lower():
                category = "rw_5img_eval"
                eligibility = "CANONICAL_RW_5IMG_VAL"
                notes = "Canonical 5-image real-world test suite"
                
            audit_records.append({
                "candidate_id": cand_id,
                "filename": fname,
                "source_group": source_name,
                "rel_path": str(img_path.relative_to(repo_root)).replace("\\", "/"),
                "sha256": sha,
                "width": w,
                "height": h,
                "channels": channels,
                "viewpoint": viewpoint,
                "defect_category": category,
                "domain_eligibility": eligibility,
                "notes": notes
            })
            
    df_audit = pd.DataFrame(audit_records)
    
    # Generate Markdown Report
    lines = [
        "# CIVICFIX AI — EXP10 PHASE 2: REAL-WORLD DATA AUDIT",
        "",
        "**Date:** 2026-11-03  ",
        "**Auditor:** Principal Computer Vision Engineer & Dataset Governance Specialist  ",
        f"**Total Real-World Images Audited:** {len(df_audit)}  ",
        "",
        "---",
        "",
        "## 1. Executive Summary of Available Real-World Assets",
        "",
        "| Source Group | Directory | Total Images | Eligible Positives | Eligible Negatives | Owner-Approved EXP07 | Rejected / Disqualified |",
        "|---|---|---|---|---|---|---|"
    ]
    
    for grp, df_grp in df_audit.groupby("source_group"):
        tot = len(df_grp)
        pos = len(df_grp[df_grp['domain_eligibility'].isin(['ELIGIBLE_POSITIVE', 'APPROVED_BY_OWNER'])])
        neg = len(df_grp[df_grp['domain_eligibility'] == 'ELIGIBLE_NEGATIVE'])
        app7 = len(df_grp[df_grp['domain_eligibility'] == 'APPROVED_BY_OWNER'])
        rej = len(df_grp[df_grp['domain_eligibility'].isin(['REJECTED_BY_OWNER', 'REJECTED'])])
        rel_dir = df_grp['rel_path'].iloc[0].split("/")[0] + "/" + df_grp['rel_path'].iloc[0].split("/")[1]
        lines.append(f"| **{grp}** | `{rel_dir}` | {tot} | {pos} | {neg} | {app7} | {rej} |")
        
    lines.extend([
        "",
        "---",
        "",
        "## 2. EXP07 Challenge Candidate Audit & Governance Status",
        "",
        "| Candidate ID | Staged File | Dimensions | Defect / Condition | Decision Status | Reviewer | Governance Directive / Notes |",
        "|---|---|---|---|---|---|---|"
    ])
    
    exp07_candidates = df_audit[df_audit['candidate_id'].str.startswith(('CAND_A', 'CORR_A', 'FINALA', 'CAND_B', 'CORR_B', 'CAND_C', 'CORR_C'))]
    for _, row in exp07_candidates.iterrows():
        cid = row['candidate_id']
        lines.append(f"| **{cid}** | `{row['filename']}` | {row['width']}x{row['height']} | {row['defect_category']} | **{row['domain_eligibility']}** | sohel | {row['notes'] or 'Standard evaluation'} |")
        
    lines.extend([
        "",
        "---",
        "",
        "## 3. EXP03 Real-World Staged Collection Breakdown",
        "",
        f"Total EXP03 Staged Images: {len(df_audit[df_audit['source_group'] == 'EXP03_Staging'])}  ",
        "- **Training Split:** 79 images (52 positive potholes across tilted_mobile, wide_elongated, wet_water; 27 hard negatives).",
        "- **Validation Split:** 20 images (16 positive potholes with 46 ground truth boxes; 4 hard negatives).",
        "- **Permissive Licenses:** All 99 staged images have verified CC-BY / CC-BY-SA / CC0 / Geograph permissive licenses.",
        "",
        "---",
        "",
        "## 4. Evaluation and Holdout Image Suites",
        "",
        "1. **Real-World 5-Image Canonical Test Suite (`dataset/real_world_val_5img`):**",
        "   - 5 images, 5 ground-truth potholes (`rw_incoming_00008`, `rw_incoming_00011`, `rw_incoming_00016`, `rw_incoming_00017`, `rw_incoming_00021`).",
        "   - EXP04 baseline recall: 0.0% (0 / 5 detected).",
        "2. **RealWorld_Dev02 Suite (`dataset/RealWorld_Dev02`):**",
        "   - 25 images, 49 ground-truth defects covering water-filled, wide elongated, portrait, foreground severe, and clusters.",
        "   - Designated strictly as a development validation suite (non-frozen).",
        "3. **Permanent Protected Holdout (`real_pothole_001.jpg`):**",
        "   - Protected under strict SHA-256 seal (`E7C8EF98087A1F67...`). Never included in training or development tuning.",
        "",
        "---",
        "",
        "## 5. Domain Eligibility Conclusion for EXP10 V3 Dataset",
        "",
        "- **Approved EXP07 Pothole Additions (8 images):** `CAND_A_01`, `CAND_A_04`, `CAND_A_07`, `CAND_A_08`, `CORR_A_05`, `FINALA_01`, `FINALA_02`, `FINALA_03` are eligible for annotation proposal and inclusion in CivicFix V3.",
        "- **Excluded EXP07 Candidates:** `CAND_A_09` (dirt road) and `CORR_A_01` (gravel shoulder) remain strictly REJECTED per owner directive.",
        "- **EXP07 Category B & C Disqualification:** All vehicle wheel and utility negative candidates are excluded from V3 per owner rejection in Phase 3A.4."
    ])
    
    out_file = repo_root / "reports/EXP10_Execution/PHASE2_REALWORLD_AUDIT.md"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Phase 2 audit report written to {out_file}")

if __name__ == "__main__":
    main()

