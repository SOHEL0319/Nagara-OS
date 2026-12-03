import csv
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

root = Path("c:/CivicFix_AI")
audit_dir = root / "reports/EXP07_design_review/EXP07_Final_Consolidated_Acceptance_Audit"
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"
review_dir.mkdir(parents=True, exist_ok=True)

cat_a_dir = review_dir / "category_A_review"
cat_b_dir = review_dir / "category_B_review"
cat_c_dir = review_dir / "category_C_review"

for d in [cat_a_dir, cat_b_dir, cat_c_dir]:
    d.mkdir(parents=True, exist_ok=True)

# Load consolidated manifest
with open(audit_dir / "consolidated_candidate_manifest.csv", 'r', encoding='utf-8') as f:
    all_manifest = list(csv.DictReader(f))

# Filter 32 candidates (ACCEPT + HOLD)
target_candidates = [r for r in all_manifest if r["final_consolidated_decision"] in ["ACCEPT", "HOLD"]]
print(f"Target candidates for human review: {len(target_candidates)}")

# Count by category
cat_counts = {}
for c in target_candidates:
    cat = c["category"]
    cat_counts[cat] = cat_counts.get(cat, 0) + 1
print("Candidate counts by category:", cat_counts)

# Compute relative image path from review_dir
for c in target_candidates:
    abs_p = Path(c["full_file_path"])
    # Relative path from review_dir (which is reports/EXP07_design_review/EXP07_Human_Review)
    # to root is ../../../
    # Then to dataset/...
    rel_from_root = abs_p.relative_to(root)
    c["web_rel_path"] = f"../../../{rel_from_root.as_posix()}"

# Build initial human_review_register.csv
# Schema: candidate_id,acquisition_round,category,original_audit_decision,human_decision,reviewer_id,review_timestamp,review_rationale,image_sha256,licensing_status,provenance_status,requires_second_review
register_rows = []
for c in target_candidates:
    register_rows.append({
        "candidate_id": c["candidate_id"],
        "acquisition_round": c["acquisition_round"],
        "category": c["category"],
        "original_audit_decision": c["final_consolidated_decision"],
        "human_decision": "PENDING_REVIEW",
        "reviewer_id": "UNASSIGNED",
        "review_timestamp": "PENDING",
        "review_rationale": "",
        "image_sha256": c["sha256"],
        "licensing_status": "VERIFIED_PERMISSIVE",
        "provenance_status": "VERIFIED_PROVENANCE",
        "requires_second_review": "FALSE"
    })

reg_headers = [
    "candidate_id", "acquisition_round", "category", "original_audit_decision",
    "human_decision", "reviewer_id", "review_timestamp", "review_rationale",
    "image_sha256", "licensing_status", "provenance_status", "requires_second_review"
]

with open(review_dir / "human_review_register.csv", 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=reg_headers)
    writer.writeheader()
    writer.writerows(register_rows)

print(f"Wrote initial human_review_register.csv with {len(register_rows)} candidates.")

# Build human_review_decisions.json
decisions_json_data = {
    "workflow_metadata": {
        "project": "CivicFix AI",
        "protocol": "EXP07 Protocol V1.1",
        "workflow_stage": "Phase 2 Human Review",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "total_candidates": len(target_candidates),
        "status": "AWAITING_HUMAN_REVIEW",
        "decision_options": [
            "HUMAN_APPROVED",
            "HUMAN_REJECTED",
            "REQUIRES_REPLACEMENT",
            "NEEDS_SECOND_REVIEW"
        ]
    },
    "candidates": []
}

for c in target_candidates:
    decisions_json_data["candidates"].append({
        "candidate_id": c["candidate_id"],
        "acquisition_round": c["acquisition_round"],
        "category": c["category"],
        "staged_filename": c["staged_filename"],
        "web_rel_path": c["web_rel_path"],
        "image_dimensions": c["image_dimensions"],
        "file_size": int(c["file_size"]),
        "sha256": c["sha256"],
        "dhash": c["dhash"],
        "min_exclusion_distance": int(c["min_exclusion_hamming_distance"]),
        "creator": c["creator"],
        "license": c["exact_license_name_version"],
        "source_url": c["original_source_url"],
        "original_audit_decision": c["final_consolidated_decision"],
        "audit_reason": c["decision_reason"],
        "human_decision": "PENDING_REVIEW",
        "reviewer_id": "UNASSIGNED",
        "review_timestamp": None,
        "review_rationale": "",
        "requires_second_review": False,
        "history": []
    })

with open(review_dir / "human_review_decisions.json", 'w', encoding='utf-8') as f:
    json.dump(decisions_json_data, f, indent=2)

print("Wrote initial human_review_decisions.json.")

# Generate review dossiers in category directories
for c in target_candidates:
    cat = c["category"]
    cat_d = cat_a_dir if cat == "water_filled_potholes" else (cat_b_dir if cat == "vehicle_wheel_negatives" else cat_c_dir)
    
    cat_name = "Water-Filled Asphalt Pothole" if cat == "water_filled_potholes" else ("Vehicle-Wheel Hard Negative" if cat == "vehicle_wheel_negatives" else "Municipal Utility Hard Negative")
    
    dossier_content = f"""# HUMAN REVIEW DOSSIER: `{c['candidate_id']}`

- **Category:** `{cat_name}`
- **Acquisition Round:** `{c['acquisition_round']}`
- **Staged File:** `{c['staged_filename']}`
- **Source URL:** [{c['original_source_url']}]({c['original_source_url']})
- **Creator / Photographer:** `{c['creator']}`
- **License:** `{c['exact_license_name_version']}`
- **Image Dimensions:** `{c['image_dimensions']}`
- **File Size:** `{c['file_size']} bytes`
- **SHA-256:** `{c['sha256']}`
- **64-bit dHash:** `{c['dhash']}` (Min Exclusion Distance: `{c['min_exclusion_hamming_distance']} bits`)

## Machine Audit Findings
- **Machine Audit Decision:** **`{c['final_consolidated_decision']}`**
- **Audit Rationale:** {c['decision_reason']}

## Acceptance Criteria Checklist
"""
    if cat == "water_filled_potholes":
        dossier_content += """- [ ] Paved road or asphalt surface context verified.
- [ ] Genuine physical pothole cavity depression visible.
- [ ] Standing water clearly occupying the cavity depression.
- [ ] Delineated damaged/fractured boundary distinguishable from background road.
- [ ] Adequate image resolution and framing for bounding-box annotation.
"""
    elif cat == "vehicle_wheel_negatives":
        dossier_content += """- [ ] Real vehicle wheel and tire clearly visible in frame.
- [ ] Wheel distinguishable from other circular components (no grilles, badges, lights).
- [ ] Natural road, street, or pavement context.
- [ ] Adequate framing and resolution.
- [ ] Meaningful contribution to vehicle-type diversity.
"""
    else:
        dossier_content += """- [ ] Genuine municipal utility structure (manhole cover, storm grate, valve box, trench).
- [ ] In-situ position within traversable or drivable road/pavement surface.
- [ ] Undamaged municipal infrastructure (not a disaster or collapse scene).
- [ ] Well-framed and unobstructed view.
- [ ] Contributes to geometric diversity (circular, rectangular, linear).
"""
    dossier_content += f"""
## Human Decision Record
- **Human Decision:** `[ ] HUMAN_APPROVED  [ ] HUMAN_REJECTED  [ ] REQUIRES_REPLACEMENT  [ ] NEEDS_SECOND_REVIEW`
- **Reviewer Identifier:** _______________________
- **Date & Timestamp:** _______________________
- **Reviewer Rationale & Notes:**
  __________________________________________________________________________________
  __________________________________________________________________________________
"""
    (cat_d / f"{c['candidate_id']}_review.md").write_text(dossier_content, encoding='utf-8')

print("Generated all 32 candidate review dossiers.")

# Write Category Overview README files
cat_a_readme = """# Category A Review: Water-Filled Asphalt Potholes

**Target:** 10 Approved Candidates  
**Current Inventory Presented:** 10 Candidates (7 ACCEPT + 3 HOLD)  
**Status:** FULL INVENTORY PRESENTED — PENDING HUMAN SIGN-OFF  

## Review Candidates
1. `CAND_A_07` (ACCEPT) - Industrial estate paved asphalt potholes with standing water.
2. `CAND_A_08` (ACCEPT) - Exemplary road carriageway water-filled pothole cavity.
3. `CORR_A_01` (ACCEPT) - Paved asphalt road carriageway cavity with standing water.
4. `CORR_A_05` (ACCEPT) - Asphalt road pothole filled with standing rainwater.
5. `FINALA_01` (ACCEPT) - Paved asphalt car park carriageway with water-filled cavity.
6. `FINALA_02` (ACCEPT) - Deep fractured cavity with standing muddy water at Seskinore.
7. `FINALA_03` (ACCEPT) - Circular asphalt cavity with clear standing water pool at Ballynahatty.
8. `CAND_A_01` (HOLD) - Rural road puddles, soft gravel verge boundary.
9. `CAND_A_04` (HOLD) - Unpaved macadam/gravel track with water depression.
10. `CAND_A_09` (HOLD) - Roadside shoulder transition pothole/puddle.

## Review Guidelines
- Verify all 5 criteria (paved surface, cavity, standing water, sharp boundary, resolution).
- If any candidate is rejected by the reviewer, record the exact physical defect.
"""
(cat_a_dir / "README.md").write_text(cat_a_readme, encoding='utf-8')

cat_b_readme = """# Category B Review: Vehicle-Wheel Hard Negatives

**Target:** 10 Approved Candidates  
**Current Inventory Presented:** 9 Candidates (8 ACCEPT + 1 HOLD)  
**Status:** INVENTORY DEFICIT OF 1 CANDIDATE — `CATEGORY_B_REPLACEMENT_REQUIRED`  

## Review Candidates
1. `CAND_B_04` (ACCEPT) - AMC AMX classic muscle car rear wheel and tire on asphalt.
2. `CAND_B_07` (ACCEPT) - BMW M3 rally car front wheel and racing slick on ground.
3. `CAND_B_10` (ACCEPT) - Corvette modern sports car rear alloy wheel on asphalt.
4. `CORR_B_01` (ACCEPT) - Spoked bicycle wheel and pneumatic tire on paved surface (Brompton).
5. `CORR_B_02` (ACCEPT) - Transit bus wheel and thick tire on asphalt road (Mercedes-Benz Citaro).
6. `CORR_B_03` (ACCEPT) - Construction road roller cylindrical steel compactor drum wheel (Caterpillar).
7. `CORR_B_04` (ACCEPT) - Multi-axle heavy commercial crane truck wheels on pavement.
8. `CORR_B_05` (ACCEPT) - Modern electric passenger vehicle alloy wheel on asphalt (Nissan Leaf).
9. `CAND_B_01` (HOLD) - Full vehicle in parking lot (wheel small in frame).

## Review Guidelines & Deficit Rule
- Current inventory has 9 candidates vs target 10.
- Do NOT automatically approve a weak candidate to reach 10.
- If all 9 are approved or some rejected, record `CATEGORY_B_REPLACEMENT_REQUIRED` for the remaining deficit.
"""
(cat_b_dir / "README.md").write_text(cat_b_readme, encoding='utf-8')

cat_c_readme = """# Category C Review: Municipal Utility Hard Negatives

**Target:** 10 Approved Candidates  
**Current Inventory Presented:** 13 Candidates (11 ACCEPT + 2 HOLD)  
**Status:** TARGET EXCEEDED — SELECTION OF STRONGEST 10 REQUIRED  

## Review Candidates (13 Available)
1. `CAND_C_04` (ACCEPT) - Düsseldorf ornate circular cast-iron manhole cover in asphalt.
2. `CAND_C_05` (ACCEPT) - Berlin circular cast-iron manhole cover in roadway.
3. `CAND_C_06` (ACCEPT) - London, Ontario circular utility cover in asphalt street.
4. `CAND_C_07` (ACCEPT) - Viborg ornate circular cast-iron manhole in pavement.
5. `CAND_C_08` (ACCEPT) - Waterford rectangular cast-iron utility/drain box cover in pavement.
6. `CAND_C_09` (ACCEPT) - Baku 01 ornate circular manhole cover on tiled pavement.
7. `CORR_C_01` (ACCEPT) - Circular cast-iron sanitary sewer manhole cover in asphalt carriageway.
8. `CORR_C_02` (ACCEPT) - Rectangular slotted iron storm-drain grating in road gutter.
9. `CORR_C_03` (ACCEPT) - Square modular telecommunications chamber cover in road verge.
10. `CORR_C_04` (ACCEPT) - Water meter / stopcock valve surface box embedded in asphalt.
11. `CORR_C_05` (ACCEPT) - Linear slotted drainage trench channel grate in pavement.
12. `CAND_C_03` (HOLD) - Manhole cover cropped at bottom-right edge.
13. `CAND_C_10` (HOLD) - Baku 02 secondary circular manhole cover.

## Review Guidelines & Selection Rule
- Select the strongest 10 candidates based on semantic correctness, visibility, and geometric balance (circular vs rectangular/square/linear).
"""
(cat_c_dir / "README.md").write_text(cat_c_readme, encoding='utf-8')

print("Generated Category README files.")

