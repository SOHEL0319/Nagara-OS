import hashlib
import csv
import json
import shutil
from datetime import datetime, timezone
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

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

root = Path("c:/CivicFix_AI")
out_dir = root / "reports/EXP07_design_review/EXP07_Final_Consolidated_Acceptance_Audit"
out_dir.mkdir(parents=True, exist_ok=True)

ws1 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2"
ws2 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
ws3 = root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"

# Load exclusion registry
exclusion_assets = []
with open(root / "dataset/CivicFix_EXP07_Challenge_V1/metadata/exclusion_registry.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        sha = row['sha256'].strip().upper()
        dh = row['dhash'].strip().upper()
        rel = row.get('relative_path', '')
        if len(dh) == 16:
            exclusion_assets.append((sha, dh, rel))

# 48 Candidates Definitions & Decisions
# We define each candidate with its audit decision, previous decision, and detailed reasons
candidate_specs = [
    # --- Category A: Water-Filled Potholes (18) ---
    {
        "id": "CAND_A_01", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_01.jpg", "ws": ws1,
        "prev_dec": "FLAG / HOLD", "final_dec": "HOLD",
        "reason": "Water ruts along unpaved/deteriorating rural road. Lacks crisp asphalt boundary; redundant with CAND_A_02. Suitable as secondary candidate only."
    },
    {
        "id": "CAND_A_02", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_02.jpg", "ws": ws1,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Road-spanning flood puddle rather than a localized pothole cavity. Same scene as CAND_A_01."
    },
    {
        "id": "CAND_A_03", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_03.jpg", "ws": ws1,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Flooded street scene with backhoe machinery and muddy runoff. No clearly segmentable pothole boundary."
    },
    {
        "id": "CAND_A_04", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_04.png", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "HOLD",
        "reason": "Distinct water depression with visible cavity, but road surface is unpaved macadam/gravel forest track. Retained on hold."
    },
    {
        "id": "CAND_A_05", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_05.png", "ws": ws1,
        "prev_dec": "FLAG (Redundant)", "final_dec": "REJECT",
        "reason": "Unpaved macadam surface; redundant series duplicate of CAND_A_04 by same photographer UuMUfQ."
    },
    {
        "id": "CAND_A_06", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_06.png", "ws": ws1,
        "prev_dec": "FLAG (Redundant)", "final_dec": "REJECT",
        "reason": "Unpaved macadam surface; third redundant duplicate in Lauterbach forest track series."
    },
    {
        "id": "CAND_A_07", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_07.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Authentic water-filled pothole cavities on paved asphalt roadway in industrial estate. Clear pavement surface."
    },
    {
        "id": "CAND_A_08", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_08.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Exemplary water-filled pothole cavity right in middle of paved asphalt road carriageway. High contrast and depth."
    },
    {
        "id": "CAND_A_09", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_09.jpg", "ws": ws1,
        "prev_dec": "ACCEPT / HOLD", "final_dec": "HOLD",
        "reason": "Puddle/pothole on roadside asphalt/dirt shoulder transition. Cavity discernible but marginal edge framing."
    },
    {
        "id": "CAND_A_10", "round": "Initial Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CAND_A_10.jpg", "ws": ws1,
        "prev_dec": "REJECT (Fatal)", "final_dec": "REJECT",
        "reason": "Fatal defect: oil/diesel spill on flat pavement with thin-film optical interference rainbow colors. Zero physical cavity."
    },
    {
        "id": "CORR_A_01", "round": "Corrective Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CORR_A_01.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Paved asphalt road carriageway with deep cavity filled with standing water and sharp fractured asphalt rim."
    },
    {
        "id": "CORR_A_02", "round": "Corrective Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CORR_A_02.jpg", "ws": ws2,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Fatal defect: desert sandstone rock arches in Utah (Double Arch, Arches National Park). Zero road or pothole."
    },
    {
        "id": "CORR_A_03", "round": "Corrective Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CORR_A_03.jpg", "ws": ws2,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Shallow surface water dampness without an excavated physical pothole cavity."
    },
    {
        "id": "CORR_A_04", "round": "Corrective Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CORR_A_04.jpg", "ws": ws2,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Fatal defect: natural lake and wetlands landscape in Oregon (Hart Lake). Zero road or pothole."
    },
    {
        "id": "CORR_A_05", "round": "Corrective Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/CORR_A_05.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Asphalt road carriageway with prominent physical pothole cavity filled with standing rainwater. Sharp asphalt border."
    },
    {
        "id": "FINALA_01", "round": "FinalA Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/FINALA_01.jpg", "ws": ws3,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Paved asphalt car park carriageway, prominent physical cavity filled with standing water reflecting sky, sharp fracture edge."
    },
    {
        "id": "FINALA_02", "round": "FinalA Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/FINALA_02.jpg", "ws": ws3,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Asphalt rural road carriageway at Seskinore, deep gouged cavity filled with standing muddy water, sharp broken tarmac rim."
    },
    {
        "id": "FINALA_03", "round": "FinalA Phase 2", "cat": "water_filled_potholes",
        "staged_rel": "water_filled_potholes/FINALA_03.jpg", "ws": ws3,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Paved asphalt road carriageway at Ballynahatty, circular physical cavity filled with standing water pool reflecting sky."
    },

    # --- Category B: Vehicle-Wheel Hard Negatives (15) ---
    {
        "id": "CAND_B_01", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_01.jpg", "ws": ws1,
        "prev_dec": "ACCEPT / HOLD", "final_dec": "HOLD",
        "reason": "Full vehicle shot in parking lot; front wheel is visible on asphalt, but small in frame; redundant car with CAND_B_04."
    },
    {
        "id": "CAND_B_02", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_02.jpg", "ws": ws1,
        "prev_dec": "REJECT (Fatal)", "final_dec": "REJECT",
        "reason": "Fatal defect: shows front headlight, grille, and bumper chrome. Zero wheels or tires visible in frame."
    },
    {
        "id": "CAND_B_03", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_03.jpg", "ws": ws1,
        "prev_dec": "REJECT (Fatal)", "final_dec": "REJECT",
        "reason": "Fatal defect: close-up of circular 'AMX' logo badge on painted sheet metal. Zero wheels or tires."
    },
    {
        "id": "CAND_B_04", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_04.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Direct high-resolution shot of rear wheel and redline tire on asphalt pavement. Outstanding classic muscle car hard negative."
    },
    {
        "id": "CAND_B_05", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_05.jpg", "ws": ws1,
        "prev_dec": "REJECT (Fatal)", "final_dec": "REJECT",
        "reason": "Fatal defect: shows rear taillight and '343 V8' fender badge. Zero wheels or tires visible in frame."
    },
    {
        "id": "CAND_B_06", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_06.jpg", "ws": ws1,
        "prev_dec": "REJECT (Fatal)", "final_dec": "REJECT",
        "reason": "Fatal defect: shows hood racing stripes and American Motors badge on metal body. Zero wheels or tires."
    },
    {
        "id": "CAND_B_07", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_07.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Front three-quarter view of rally car; front wheel and racing tire visible on pavement."
    },
    {
        "id": "CAND_B_08", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_08.jpg", "ws": ws1,
        "prev_dec": "FLAG (Redundant)", "final_dec": "REJECT",
        "reason": "Rear three-quarter view of exact same BMW M3 rally car at same show. Redundant duplicate series of CAND_B_07."
    },
    {
        "id": "CAND_B_09", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_09.jpg", "ws": ws1,
        "prev_dec": "FLAG (Redundant)", "final_dec": "REJECT",
        "reason": "Side profile of exact same BMW M3 rally car. Third redundant photo of same vehicle in series."
    },
    {
        "id": "CAND_B_10", "round": "Initial Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CAND_B_10.jpeg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Close-up of rear right tire and black alloy rim of Corvette directly on asphalt road. Outstanding realistic hard negative."
    },
    {
        "id": "CORR_B_01", "round": "Corrective Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CORR_B_01.jpeg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Close-up of bicycle wheel and pneumatic tire on paved surface (Brompton folding bike). Diverse non-motor vehicle class."
    },
    {
        "id": "CORR_B_02", "round": "Corrective Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CORR_B_02.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Heavy commercial transit bus wheel and thick tire on asphalt road (Mercedes-Benz Citaro)."
    },
    {
        "id": "CORR_B_03", "round": "Corrective Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CORR_B_03.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Construction road roller cylindrical steel compactor drum wheel on asphalt pavement (Caterpillar). Distinct cylindrical wheel geometry."
    },
    {
        "id": "CORR_B_04", "round": "Corrective Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CORR_B_04.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Multi-axle heavy commercial crane truck wheels and tires on pavement."
    },
    {
        "id": "CORR_B_05", "round": "Corrective Phase 2", "cat": "vehicle_wheel_negatives",
        "staged_rel": "vehicle_wheel_negatives/CORR_B_05.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Modern electric passenger car alloy wheel and radial tire on asphalt (Nissan Leaf)."
    },

    # --- Category C: Municipal Utility Hard Negatives (15) ---
    {
        "id": "CAND_C_01", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_01.jpg", "ws": ws1,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Catastrophic earthquake liquefaction disaster scene with destroyed ground. Unverified author provenance ('No machine-readable author provided')."
    },
    {
        "id": "CAND_C_02", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_02.jpg", "ws": ws1,
        "prev_dec": "REJECT", "final_dec": "REJECT",
        "reason": "Highway bridge sidewalk; lacks identifiable municipal utility structure in traversable road bed."
    },
    {
        "id": "CAND_C_03", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_03.jpg", "ws": ws1,
        "prev_dec": "FLAG / HOLD", "final_dec": "HOLD",
        "reason": "Manhole cover is partially cropped at bottom-right corner of wide driveway scene. Suboptimal framing."
    },
    {
        "id": "CAND_C_04", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_04.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Top-down view of ornate circular cast-iron manhole cover embedded in asphalt pavement (Dusseldorf). Exceptional quality."
    },
    {
        "id": "CAND_C_05", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_05.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Top-down view of circular cast-iron manhole cover in asphalt and stone sett roadway (Berlin). High quality."
    },
    {
        "id": "CAND_C_06", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_06.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Circular cast-iron utility cover in asphalt street (London, Ontario). Sharp circular geometric distractor."
    },
    {
        "id": "CAND_C_07", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_07.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Ornate circular cast-iron manhole in pavement (Viborg). Excellent circular distractor."
    },
    {
        "id": "CAND_C_08", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_08.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Rectangular cast-iron utility/drain box cover in pavement (Waterford). Strong non-circular geometric distractor."
    },
    {
        "id": "CAND_C_09", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_09.jpg", "ws": ws1,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Ornate circular manhole on tiled pavement (Baku 01). Clear circular features."
    },
    {
        "id": "CAND_C_10", "round": "Initial Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CAND_C_10.jpg", "ws": ws1,
        "prev_dec": "ACCEPT / HOLD", "final_dec": "HOLD",
        "reason": "Second Baku manhole on tiled pavement (Baku 02). High quality, but minor series redundancy with CAND_C_09."
    },
    {
        "id": "CORR_C_01", "round": "Corrective Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CORR_C_01.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Circular cast-iron sanitary sewer manhole cover in asphalt road carriageway."
    },
    {
        "id": "CORR_C_02", "round": "Corrective Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CORR_C_02.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Rectangular slotted iron storm-drain grating in asphalt road gutter."
    },
    {
        "id": "CORR_C_03", "round": "Corrective Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CORR_C_03.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Square modular telecommunications chamber cover in paved road verge."
    },
    {
        "id": "CORR_C_04", "round": "Corrective Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CORR_C_04.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Water meter / stopcock valve surface box embedded in road asphalt."
    },
    {
        "id": "CORR_C_05", "round": "Corrective Phase 2", "cat": "municipal_utility_negatives",
        "staged_rel": "municipal_utility_negatives/CORR_C_05.jpg", "ws": ws2,
        "prev_dec": "ACCEPT", "final_dec": "ACCEPT",
        "reason": "Linear slotted drainage trench channel grate embedded in asphalt pavement."
    }
]

# Read manifest rows to map metadata
manifest_data = {}

with open(ws1 / "metadata/candidate_acquisition_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        manifest_data[row['candidate_id']] = row

with open(ws2 / "metadata/corrective_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        manifest_data[row['candidate_id']] = row

with open(ws3 / "metadata/finalA_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        manifest_data[row['candidate_id']] = row

# Process all 48 candidates
consolidated_manifest_rows = []
sha_audit_rows = []
license_audit_rows = []

for spec in candidate_specs:
    cid = spec["id"]
    rnd = spec["round"]
    cat = spec["cat"]
    fp = spec["ws"] / spec["staged_rel"]
    assert fp.exists(), f"File does not exist: {fp}"
    
    sha = compute_sha256(fp)
    dh = compute_dhash(fp)
    sz = fp.stat().st_size
    with Image.open(fp) as im:
        dims = f"{im.width}x{im.height}"
        
    m_row = manifest_data.get(cid, {})
    src_url = m_row.get("original_source_url", "")
    direct_url = m_row.get("direct_download_url", "")
    creator = m_row.get("creator", "")
    lic = m_row.get("exact_license_name_version", "")
    lic_url = m_row.get("license_url", "")
    attr = m_row.get("attribution_requirements", "")
    
    # License evidence file path
    lic_ev_rel = f"license_evidence/{cid}_license.md"
    lic_ev_full = spec["ws"] / lic_ev_rel
    
    # Exclusion dHash
    min_ex_dist = 64
    nearest_ex_asset = ""
    for esha, edh, erel in exclusion_assets:
        d = hamming_distance(dh, edh)
        if d < min_ex_dist:
            min_ex_dist = d
            nearest_ex_asset = erel
            
    # SHA exclusion collision check
    sha_ex_collision = any(sha == esha for esha, _, _ in exclusion_assets)
    
    # License provenance audit
    is_permissive = any(k in lic.lower() for k in ["cc0", "cc by", "public domain", "cc by-sa"])
    is_provenance_verified = bool(creator and "no machine" not in creator.lower() and "unknown" not in creator.lower())
    
    lic_status = "VERIFIED_PERMISSIVE" if (is_permissive and is_provenance_verified) else ("FLAGGED_WEAK_PROVENANCE" if not is_provenance_verified else "FLAGGED_NON_PERMISSIVE")
    lic_notes = "Full machine-verifiable legal deed and attribution" if lic_status == "VERIFIED_PERMISSIVE" else "Weak or assumed creator metadata"
    
    c_row = {
        "candidate_id": cid,
        "acquisition_round": rnd,
        "category": cat,
        "staged_filename": spec["staged_rel"],
        "full_file_path": str(fp),
        "sha256": sha,
        "dhash": dh,
        "image_dimensions": dims,
        "file_size": sz,
        "original_source_url": src_url,
        "direct_download_url": direct_url,
        "creator": creator,
        "exact_license_name_version": lic,
        "license_url": lic_url,
        "attribution_requirements": attr,
        "license_evidence_path": str(lic_ev_full),
        "previous_audit_decision": spec["prev_dec"],
        "final_consolidated_decision": spec["final_dec"],
        "decision_reason": spec["reason"],
        "min_exclusion_hamming_distance": min_ex_dist,
        "nearest_exclusion_asset": nearest_ex_asset
    }
    consolidated_manifest_rows.append(c_row)
    
    sha_audit_rows.append({
        "candidate_id": cid,
        "acquisition_round": rnd,
        "category": cat,
        "staged_filename": spec["staged_rel"],
        "sha256": sha,
        "exclusion_collision": "COLLISION" if sha_ex_collision else "NONE",
        "audit_status": "PASS" if not sha_ex_collision else "FAIL"
    })
    
    license_audit_rows.append({
        "candidate_id": cid,
        "acquisition_round": rnd,
        "category": cat,
        "creator": creator,
        "exact_license_name_version": lic,
        "license_url": lic_url,
        "attribution_requirements": attr,
        "is_permissive": "TRUE" if is_permissive else "FALSE",
        "is_provenance_verified": "TRUE" if is_provenance_verified else "FALSE",
        "licensing_audit_status": lic_status,
        "audit_notes": lic_notes
    })

# Write consolidated_candidate_manifest.csv
manifest_headers = list(consolidated_manifest_rows[0].keys())
with open(out_dir / "consolidated_candidate_manifest.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=manifest_headers)
    writer.writeheader()
    writer.writerows(consolidated_manifest_rows)

# Subsets: accepted, held, rejected
accepted_rows = [r for r in consolidated_manifest_rows if r["final_consolidated_decision"] == "ACCEPT"]
held_rows = [r for r in consolidated_manifest_rows if r["final_consolidated_decision"] == "HOLD"]
rejected_rows = [r for r in consolidated_manifest_rows if r["final_consolidated_decision"] == "REJECT"]

with open(out_dir / "accepted_candidates.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=manifest_headers)
    writer.writeheader()
    writer.writerows(accepted_rows)

with open(out_dir / "held_candidates.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=manifest_headers)
    writer.writeheader()
    writer.writerows(held_rows)

with open(out_dir / "rejected_candidates.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=manifest_headers)
    writer.writeheader()
    writer.writerows(rejected_rows)

print(f"Wrote consolidated manifests: Total={len(consolidated_manifest_rows)}, Accept={len(accepted_rows)}, Hold={len(held_rows)}, Reject={len(rejected_rows)}")

# Write consolidated_sha256_audit.csv
with open(out_dir / "consolidated_sha256_audit.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(sha_audit_rows[0].keys()))
    writer.writeheader()
    writer.writerows(sha_audit_rows)

# Write consolidated_license_audit.csv
with open(out_dir / "consolidated_license_audit.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(license_audit_rows[0].keys()))
    writer.writeheader()
    writer.writerows(license_audit_rows)

# Compute full pairwise similarity matrix (1,128 pairs)
pairwise_rows = []
for i in range(len(consolidated_manifest_rows)):
    for j in range(i + 1, len(consolidated_manifest_rows)):
        c1 = consolidated_manifest_rows[i]
        c2 = consolidated_manifest_rows[j]
        d = hamming_distance(c1["dhash"], c2["dhash"])
        comp_type = f"{c1['acquisition_round']} vs {c2['acquisition_round']}"
        pairwise_rows.append({
            "candidate_1": c1["candidate_id"],
            "round_1": c1["acquisition_round"],
            "category_1": c1["category"],
            "candidate_2": c2["candidate_id"],
            "round_2": c2["acquisition_round"],
            "category_2": c2["category"],
            "comparison_type": comp_type,
            "dhash_1": c1["dhash"],
            "dhash_2": c2["dhash"],
            "hamming_distance": d,
            "is_near_duplicate_le_4": "TRUE" if d <= 4 else "FALSE",
            "is_suspicious_5_10": "TRUE" if 5 <= d <= 10 else "FALSE"
        })

pairwise_headers = list(pairwise_rows[0].keys())
with open(out_dir / "consolidated_pairwise_dhash.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=pairwise_headers)
    writer.writeheader()
    writer.writerows(pairwise_rows)

print(f"Wrote consolidated pairwise dHash report with {len(pairwise_rows)} pairs.")

# Protected asset verification JSON
assets_baseline = {
    "EXP04 Checkpoint": {
        "path": "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt",
        "expected_sha256": "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
    },
    "EXP01 Checkpoint": {
        "path": "models/CivicFix_Enhanced_EXP01/weights/best.pt",
        "expected_sha256": "8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B"
    },
    "Permanent Holdout Image": {
        "path": "dataset/CivicFix_V2/test/images/real_pothole_001.jpg",
        "expected_sha256": "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
    },
    "Permanent Holdout Label": {
        "path": "dataset/CivicFix_V2/test/labels/real_pothole_001.txt",
        "expected_sha256": "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
    },
    "Citizen Upload Scan": {
        "path": "storage/uploads/scan_c359accb3b52.png",
        "expected_sha256": "C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1"
    },
    "SQLite Production DB": {
        "path": "storage/civicfix.db",
        "expected_sha256": "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
    },
    "Original Phase 2 Manifest": {
        "path": "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv",
        "expected_sha256": "D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A"
    },
    "Corrective Phase 2 Manifest": {
        "path": "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv",
        "expected_sha256": "CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94"
    },
    "FinalA Manifest": {
        "path": "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv",
        "expected_sha256": "B332EF8216A0789218141EAF2D7339557F3D55376547629287C0DD4522FC02FC"
    }
}

prot_results = {}
all_pass = True
for name, data in assets_baseline.items():
    p = root / data["path"]
    actual = compute_sha256(p)
    status = "PASS" if actual == data["expected_sha256"] else "FAIL"
    if status == "FAIL": all_pass = False
    prot_results[name] = {
        "path": data["path"],
        "expected_sha256": data["expected_sha256"],
        "actual_sha256": actual,
        "status": status
    }

prot_json_data = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "audit_phase": "EXP07 Final Consolidated Acceptance Audit Verification",
    "overall_status": "PASS" if all_pass else "FAIL",
    "assets": prot_results
}

with open(out_dir / "protected_asset_verification.json", 'w', encoding='utf-8') as f:
    json.dump(prot_json_data, f, indent=2)

print("Saved protected asset verification JSON.")

# Generate Comprehensive Visual Contact Sheet
# All 48 candidates grouped by Category A (18), B (15), C (15)
# Layout:
# 6 columns x 8 rows (or 6 columns: 3 rows for Cat A, 3 rows for Cat B, 3 rows for Cat C = 9 rows total)
# Each cell: 320 x 240 px, plus header banners for each category section
cols = 6
cell_w, cell_h = 320, 240
sec_header_h = 45
main_banner_h = 60

# Rows per section:
# Cat A: 18 / 6 = 3 rows
# Cat B: 15 / 6 = 3 rows (5 in first 2, 5 in 3rd) -> 3 rows
# Cat C: 15 / 6 = 3 rows -> 3 rows
total_rows = 3 + 3 + 3
total_w = cols * cell_w
total_h = main_banner_h + (sec_header_h * 3) + (total_rows * cell_h)

sheet = Image.new('RGB', (total_w, total_h), (20, 20, 22))
draw = ImageDraw.Draw(sheet)

# Main banner
draw.rectangle([(0, 0), (total_w, main_banner_h)], fill=(15, 25, 38))
draw.text((25, 12), "CIVICFIX AI — EXP07 FINAL CONSOLIDATED CHALLENGE CANDIDATE AUDIT", fill=(255, 255, 255))
draw.text((25, 36), "Complete 48-Candidate Inventory across Initial, Corrective, and FinalA Rounds | Strict Read-Only Audit", fill=(140, 180, 220))

curr_y = main_banner_h

category_groups = [
    ("CATEGORY A: WATER-FILLED ASPHALT POTHOLES (18 CANDIDATES)", [c for c in consolidated_manifest_rows if c["category"] == "water_filled_potholes"]),
    ("CATEGORY B: VEHICLE-WHEEL HARD NEGATIVES (15 CANDIDATES)", [c for c in consolidated_manifest_rows if c["category"] == "vehicle_wheel_negatives"]),
    ("CATEGORY C: MUNICIPAL UTILITY HARD NEGATIVES (15 CANDIDATES)", [c for c in consolidated_manifest_rows if c["category"] == "municipal_utility_negatives"])
]

for sec_title, group_cands in category_groups:
    # Section Header
    draw.rectangle([(0, curr_y), (total_w, curr_y + sec_header_h)], fill=(28, 38, 52))
    draw.text((20, curr_y + 14), sec_title, fill=(220, 240, 255))
    curr_y += sec_header_h
    
    rows_in_sec = (len(group_cands) + cols - 1) // cols
    for idx, cand in enumerate(group_cands):
        c_idx = idx % cols
        r_idx = idx // cols
        x = c_idx * cell_w
        y = curr_y + r_idx * cell_h
        
        # Open and paste thumbnail
        img_p = Path(cand["full_file_path"])
        with Image.open(img_p) as im:
            thumb = im.copy()
            thumb.thumbnail((cell_w - 16, cell_h - 60))
            tx = x + (cell_w - thumb.width) // 2
            ty = y + 8 + (cell_h - 60 - thumb.height) // 2
            sheet.paste(thumb, (tx, ty))
            
        # Decision border and label color
        dec = cand["final_consolidated_decision"]
        if dec == "ACCEPT":
            border_col = (40, 180, 80)
            tag_bg = (20, 100, 40)
            tag_text = "ACCEPT"
        elif dec == "HOLD":
            border_col = (220, 180, 40)
            tag_bg = (120, 100, 20)
            tag_text = "HOLD"
        else:
            border_col = (220, 50, 50)
            tag_bg = (120, 30, 30)
            tag_text = "REJECT"
            
        # Draw frame border
        draw.rectangle([(x + 4, y + 4), (x + cell_w - 4, y + cell_h - 4)], outline=border_col, width=2)
        
        # Decision badge
        draw.rectangle([(x + 8, y + 8), (x + 75, y + 26)], fill=tag_bg)
        draw.text((x + 12, y + 10), tag_text, fill=(255, 255, 255))
        
        # Candidate ID & info below image
        info_y = y + cell_h - 48
        draw.text((x + 8, info_y), f"{cand['candidate_id']} ({cand['acquisition_round'][:7]})", fill=(255, 255, 255))
        draw.text((x + 8, info_y + 16), f"{cand['image_dimensions']} | dH:{cand['dhash'][:8]}", fill=(180, 190, 200))
        draw.text((x + 8, info_y + 30), f"{cand['decision_reason'][:36]}...", fill=border_col)
        
    curr_y += rows_in_sec * cell_h

contact_sheet_path = out_dir / "final_challenge_contact_sheet.jpg"
sheet.save(contact_sheet_path, quality=90)
print(f"Saved consolidated contact sheet to {contact_sheet_path}")

# Generate human_review_checklist.md
checklist_lines = [
    "# CIVICFIX AI — EXP07 CHALLENGE CANDIDATE HUMAN REVIEW CHECKLIST",
    "",
    "**Audit Stage:** Phase 2 Consolidated Acceptance Audit  ",
    f"**Generation Date:** {datetime.now(timezone.utc).strftime('%Y-%m-%d')}  ",
    "**Mode:** Read-Only Verification Checklist for Project Owner / Human Reviewer  ",
    "",
    "> [!IMPORTANT]",
    "> **HUMAN REVIEW INSTRUCTIONS:**",
    "> This document provides the human reviewer with the full 48-candidate consolidated inventory.",
    "> For each candidate, confirm the audit decision or record an override with a written justification.",
    "> No image may receive Phase 3 annotation or dataset promotion until a human reviewer completes this form.",
    "",
    "---",
    ""
]

for sec_title, group_cands in category_groups:
    checklist_lines.append(f"## {sec_title}")
    checklist_lines.append("")
    for c in group_cands:
        checklist_lines.append(f"### Candidate: `{c['candidate_id']}`")
        checklist_lines.append(f"- **Round:** `{c['acquisition_round']}`")
        checklist_lines.append(f"- **Category:** `{c['category']}`")
        checklist_lines.append(f"- **Dimensions:** `{c['image_dimensions']}` | **Size:** `{c['file_size']} bytes`")
        checklist_lines.append(f"- **Creator:** `{c['creator']}` | **License:** `{c['exact_license_name_version']}`")
        checklist_lines.append(f"- **Source URL:** [{c['original_source_url']}]({c['original_source_url']})")
        checklist_lines.append(f"- **Staged File:** `{c['staged_filename']}`")
        checklist_lines.append(f"- **SHA-256:** `{c['sha256']}`")
        checklist_lines.append(f"- **dHash:** `{c['dhash']}` (Min Exclusion Distance: `{c['min_exclusion_hamming_distance']} bits`)")
        checklist_lines.append(f"- **Audit Decision:** **`{c['final_consolidated_decision']}`**")
        checklist_lines.append(f"- **Audit Finding:** {c['decision_reason']}")
        checklist_lines.append("")
        checklist_lines.append("**Human Reviewer Sign-Off:**")
        checklist_lines.append("- [ ] **CONFIRM AUDIT DECISION**")
        checklist_lines.append("- [ ] **OVERRIDE DECISION TO:** [ ] ACCEPT  [ ] HOLD  [ ] REJECT")
        checklist_lines.append("- **Reviewer Notes / Justification:** __________________________________________________")
        checklist_lines.append("- **Reviewer Signature & Date:** __________________________________________________")
        checklist_lines.append("")
        checklist_lines.append("---")
        checklist_lines.append("")

checklist_path = out_dir / "human_review_checklist.md"
checklist_path.write_text("\n".join(checklist_lines), encoding='utf-8')
print(f"Saved human review checklist to {checklist_path}")

