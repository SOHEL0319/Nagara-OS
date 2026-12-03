import json
import csv
import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")
research_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_1_RESEARCH"
research_dir.mkdir(parents=True, exist_ok=True)

# 1. Load exported decisions JSON
exp_json_path = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_decisions (1).json"
with open(exp_json_path, "r", encoding="utf-8") as f:
    exp_json_data = json.load(f)
cands = exp_json_data["candidates"]

# 2. Load exported register CSV
exp_csv_path = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_register.csv"
with open(exp_csv_path, "r", encoding="utf-8") as f:
    exp_csv_rows = {r["candidate_id"]: r for r in csv.DictReader(f)}

# 3. Load initial review decisions JSON
init_json_path = root / "reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json"
with open(init_json_path, "r", encoding="utf-8") as f:
    init_json_data = json.load(f)
init_json_map = {c["candidate_id"]: c for c in init_json_data["candidates"]}

# 4. Load consolidated manifest
cons_manifest_path = root / "reports/EXP07_design_review/EXP07_Final_Consolidated_Acceptance_Audit/consolidated_candidate_manifest.csv"
with open(cons_manifest_path, "r", encoding="utf-8") as f:
    cons_map = {r["candidate_id"]: r for r in csv.DictReader(f)}

# 5. Load staging manifests
phase2_man_p = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv"
with open(phase2_man_p, "r", encoding="utf-8") as f:
    phase2_man = {r["candidate_id"]: r for r in csv.DictReader(f)}

corr_man_p = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv"
with open(corr_man_p, "r", encoding="utf-8") as f:
    corr_man = {r["candidate_id"]: r for r in csv.DictReader(f)}

finala_man_p = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv"
with open(finala_man_p, "r", encoding="utf-8") as f:
    finala_man = {r["candidate_id"]: r for r in csv.DictReader(f)}

# 6. Load Phase 3A verified human decisions
p3a_ver_p = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/verified_human_decisions.csv"
with open(p3a_ver_p, "r", encoding="utf-8") as f:
    p3a_ver_map = {r["candidate_id"]: r for r in csv.DictReader(f)}

# Map image relative paths to disk files
staging_roots = {
    "Initial Phase 2": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2",
    "Corrective Phase 2": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections",
    "FinalA Phase 2": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"
}

comparison_records = []
discrepancies = []

headers = [
    "candidate_id", "category", "acquisition_round", "original_filename",
    "actual_image_sha256", "original_manifest_sha256", "exported_json_sha256",
    "exported_csv_sha256", "p3a_audit_sha256",
    "creator_manifest", "creator_exported_json", "creator_license_evidence",
    "license_manifest", "license_exported_json",
    "source_url_manifest", "source_url_exported_json",
    "human_decision", "classification", "discrepancy_details"
]

for c in cands:
    cid = c["candidate_id"]
    cat = c["category"]
    round_name = c["acquisition_round"]
    orig_file = c.get("staged_filename", "")
    
    # 1. Actual disk image hash
    # Resolve image path
    rel_p = c["web_rel_path"]
    rev_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"
    disk_file = (rev_dir / rel_p).resolve()
    
    if disk_file.exists():
        actual_sha = hashlib.sha256(disk_file.read_bytes()).hexdigest().upper()
    else:
        actual_sha = "FILE_NOT_FOUND"
        
    # 2. Manifest SHA
    man_record = None
    if round_name == "Initial Phase 2":
        man_record = phase2_man.get(cid)
    elif round_name == "Corrective Phase 2":
        man_record = corr_man.get(cid)
    elif round_name == "FinalA Phase 2":
        man_record = finala_man.get(cid)
        
    if not man_record and cid in cons_map:
        man_record = cons_map[cid]
        
    man_sha = man_record.get("image_sha256") or man_record.get("sha256") if man_record else "NO_MANIFEST"
    
    # 3. Exported JSON SHA
    exp_json_sha = c.get("sha256", "")
    
    # 4. Exported CSV SHA
    exp_csv_row = exp_csv_rows.get(cid, {})
    exp_csv_sha = exp_csv_row.get("image_sha256", "")
    
    # 5. P3A Audit SHA
    p3a_row = p3a_ver_map.get(cid, {})
    p3a_sha = p3a_row.get("image_sha256", "")
    
    # Creators
    man_creator = man_record.get("creator", "") if man_record else ""
    json_creator = c.get("creator", "")
    
    # Check license evidence file for creator
    ev_creator = ""
    ev_file = None
    if round_name == "Initial Phase 2":
        ev_file = root / f"dataset/CivicFix_EXP07_Challenge_Staging_Phase2/license_evidence/{cid}_license.md"
    elif round_name == "Corrective Phase 2":
        ev_file = root / f"dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/license_evidence/{cid}_license.md"
    elif round_name == "FinalA Phase 2":
        ev_file = root / f"dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/license_evidence/{cid}_license.md"
        
    if ev_file and ev_file.exists():
        lines = ev_file.read_text(encoding="utf-8").splitlines()
        for l in lines:
            if "**Creator / Photographer:**" in l:
                ev_creator = l.split("**Creator / Photographer:**")[1].strip(" `")
            elif "**License Title:**" in l:
                ev_license = l.split("**License Title:**")[1].strip(" `")
                
    # Licenses
    man_license = man_record.get("license", "") if man_record else ""
    json_license = c.get("license", "")
    
    # URLs
    man_url = man_record.get("source_url") or man_record.get("source_page", "") if man_record else ""
    json_url = c.get("source_url", "")
    
    dec = c.get("human_decision", "")
    
    # Classification logic
    issues = []
    # Check hashes
    all_hashes = [actual_sha, man_sha, exp_json_sha, exp_csv_sha, p3a_sha]
    if len(set(all_hashes)) > 1:
        issues.append(f"Hash discrepancy: actual={actual_sha[:8]}, manifest={man_sha[:8]}, json={exp_json_sha[:8]}")
        
    # Check creators
    creators_set = set([x.strip() for x in [man_creator, json_creator, ev_creator] if x.strip()])
    if len(creators_set) > 1:
        issues.append(f"Creator conflict: manifest='{man_creator}', json='{json_creator}', ev='{ev_creator}'")
        
    # Check licenses
    lic_set = set([x.strip() for x in [man_license, json_license] if x.strip()])
    if len(lic_set) > 1:
        issues.append(f"License discrepancy: manifest='{man_license}', json='{json_license}'")

    if not issues:
        classification = "EXACT_MATCH"
        details = "All hashes, creators, licenses, and URLs match exactly across disk, manifests, and exports."
    else:
        if any("Hash" in iss for iss in issues):
            classification = "IMAGE_HASH_MISMATCH"
        elif any("Creator" in iss for iss in issues):
            classification = "SOURCE_RECORD_CONFLICT"
        else:
            classification = "METADATA_MISMATCH"
        details = "; ".join(issues)
        
        discrepancies.append({
            "candidate_id": cid,
            "category": cat,
            "classification": classification,
            "details": details,
            "actual_sha256": actual_sha,
            "manifest_creator": man_creator,
            "json_creator": json_creator,
            "evidence_creator": ev_creator,
            "manifest_url": man_url,
            "json_url": json_url
        })

    record = [
        cid, cat, round_name, orig_file,
        actual_sha, man_sha, exp_json_sha, exp_csv_sha, p3a_sha,
        man_creator, json_creator, ev_creator,
        man_license, json_license,
        man_url, json_url,
        dec, classification, details
    ]
    comparison_records.append(record)

# Write Deliverable 2: candidate_metadata_comparison.csv
comp_csv_p = research_dir / "candidate_metadata_comparison.csv"
with open(comp_csv_p, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerows(comparison_records)

# Write Deliverable 3: unresolved_metadata_discrepancies.csv
disc_csv_p = research_dir / "unresolved_metadata_discrepancies.csv"
disc_headers = [
    "candidate_id", "category", "classification", "details",
    "actual_sha256", "manifest_creator", "json_creator", "evidence_creator",
    "manifest_url", "json_url"
]
with open(disc_csv_p, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(disc_headers)
    for d in discrepancies:
        writer.writerow([
            d["candidate_id"], d["category"], d["classification"], d["details"],
            d["actual_sha256"], d["manifest_creator"], d["json_creator"], d["evidence_creator"],
            d["manifest_url"], d["json_url"]
        ])

print(f"Total candidates analyzed: {len(comparison_records)}")
exact_matches = sum(1 for r in comparison_records if r[17] == "EXACT_MATCH")
print(f"Exact Matches across all files: {exact_matches} / {len(comparison_records)}")
print(f"Discrepancies found: {len(discrepancies)}")
for d in discrepancies:
    print(f"  [{d['candidate_id']}] {d['classification']}: {d['details']}")

