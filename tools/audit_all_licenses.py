import re
from pathlib import Path

root = Path("c:/CivicFix_AI")

ws1 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/license_evidence"
ws2 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/license_evidence"
ws3 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/license_evidence"

lic_files = []
for p in sorted(ws1.glob("*.md")): lic_files.append((p.stem.replace("_license", ""), "Initial Phase 2", p))
for p in sorted(ws2.glob("*.md")): lic_files.append((p.stem.replace("_license", ""), "Corrective Phase 2", p))
for p in sorted(ws3.glob("*.md")): lic_files.append((p.stem.replace("_license", ""), "FinalA Phase 2", p))

print(f"Total license evidence files found: {len(lic_files)}")

audit_results = []
for cid, rnd, p in lic_files:
    text = p.read_text(encoding='utf-8', errors='replace')
    
    # Extract creator, license, source url, license url
    creator = "UNKNOWN"
    lic = "UNKNOWN"
    src_url = ""
    lic_url = ""
    attr = ""
    
    for line in text.splitlines():
        line_s = line.strip()
        if any(k in line_s.lower() for k in ["creator", "photographer", "artist"]):
            creator = line_s.split(":", 1)[1].strip().strip('`*')
        elif "license:" in line_s.lower() or "license name" in line_s.lower():
            lic = line_s.split(":", 1)[1].strip().strip('`*')
        elif "source page:" in line_s.lower() or "original source" in line_s.lower():
            src_url = line_s.split(":", 1)[1].strip().strip('`*[]()')
        elif "license url:" in line_s.lower() or "deed url:" in line_s.lower():
            lic_url = line_s.split(":", 1)[1].strip().strip('`*[]()')
        elif "attribution text:" in line_s.lower() or "attribution requirements:" in line_s.lower():
            attr = line_s.split(":", 1)[1].strip().strip('`*')
            
    is_permissive = any(k in lic.lower() for k in ["cc0", "cc by", "cc-by", "public domain", "cc by-sa", "cc-by-sa"])
    has_creator = bool(creator and "no machine" not in creator.lower() and "unknown" not in creator.lower())
    
    status = "VERIFIED_PERMISSIVE"
    notes = "Full provenance verified"
    if not has_creator:
        status = "FLAGGED_WEAK_PROVENANCE"
        notes = "Weak/assumed creator metadata"
    elif not is_permissive:
        status = "NON_PERMISSIVE"
        notes = "License may restrict reuse"
        
    audit_results.append({
        'cid': cid,
        'round': rnd,
        'creator': creator,
        'license': lic,
        'status': status,
        'notes': notes,
        'path': p
    })

print(f"Verified {len(audit_results)} licenses.")
flagged = [a for a in audit_results if a['status'] != "VERIFIED_PERMISSIVE"]
print(f"Flagged license files count: {len(flagged)}")
for f in flagged:
    print(f"  {f['cid']}: {f['status']} | Creator: {f['creator']} | Lic: {f['license']} | Notes: {f['notes']}")

