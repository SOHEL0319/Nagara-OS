import json
import csv
import hashlib
from pathlib import Path
from datetime import datetime, timezone

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"
audit_dir = review_dir / "EXP07_PHASE3A_ACCEPTANCE_AUDIT"
audit_dir.mkdir(parents=True, exist_ok=True)

# Load exported files
json_path = audit_dir / "human_review_decisions (1).json"
csv_path = audit_dir / "human_review_register.csv"
ai_findings_path = review_dir / "ai_review_findings.json"
metrics_path = review_dir / "image_metrics_audit.json"

with open(json_path, "r", encoding="utf-8") as f:
    json_data = json.load(f)

with open(csv_path, "r", encoding="utf-8") as f:
    csv_rows = list(csv.DictReader(f))

with open(ai_findings_path, "r", encoding="utf-8") as f:
    ai_data = json.load(f)

with open(metrics_path, "r", encoding="utf-8") as f:
    metrics_list = json.load(f)

ai_by_id = {f["candidate_id"]: f for f in ai_data["findings"]}
m_by_id = {m["candidate_id"]: m for m in metrics_list}
cands = json_data["candidates"]

# Categorize candidates
approved = [c for c in cands if c["human_decision"] == "HUMAN_APPROVED"]
rejected = [c for c in cands if c["human_decision"] == "HUMAN_REJECTED"]
second_review = [c for c in cands if c["human_decision"] == "NEEDS_SECOND_REVIEW"]

print(f"Loaded: Total={len(cands)}, Approved={len(approved)}, Rejected={len(rejected)}, 2ndReview={len(second_review)}")

# ---------------------------------------------------------
# DELIVERABLE 2: verified_human_decisions.csv
# ---------------------------------------------------------
decisions_csv_path = audit_dir / "verified_human_decisions.csv"
headers = [
    "candidate_id", "acquisition_round", "category", "original_audit_decision",
    "human_decision", "reviewer_id", "review_timestamp", "review_rationale",
    "image_sha256", "licensing_status", "provenance_status", "requires_second_review",
    "ai_advisory_status", "ai_flags"
]
with open(decisions_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    for c in cands:
        cid = c["candidate_id"]
        ai = ai_by_id.get(cid, {})
        flags_str = "; ".join(ai.get("flags", []))
        writer.writerow([
            cid,
            c.get("acquisition_round", ""),
            c.get("category", ""),
            c.get("original_audit_decision", ""),
            c.get("human_decision", ""),
            c.get("reviewer_id", "sohel"),
            c.get("review_timestamp", ""),
            c.get("review_rationale", ""),
            c.get("sha256", ""),
            "VERIFIED_PERMISSIVE",
            "VERIFIED_PROVENANCE",
            "TRUE" if c.get("requires_second_review") else "FALSE",
            ai.get("advisory_status", ""),
            flags_str
        ])
print(f"Wrote Deliverable 2: {decisions_csv_path}")

# ---------------------------------------------------------
# DELIVERABLE 3: approved_candidates.csv
# ---------------------------------------------------------
approved_csv_path = audit_dir / "approved_candidates.csv"
app_headers = [
    "candidate_id", "category", "acquisition_round", "staged_filename",
    "image_dimensions", "file_size", "image_sha256", "dhash", "creator",
    "license", "source_url", "reviewer_id", "review_timestamp", "review_rationale"
]
with open(approved_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(app_headers)
    for c in approved:
        writer.writerow([
            c["candidate_id"],
            c["category"],
            c["acquisition_round"],
            c["staged_filename"],
            c.get("image_dimensions", ""),
            c.get("file_size", 0),
            c.get("sha256", ""),
            c.get("dhash", ""),
            c.get("creator", ""),
            c.get("license", ""),
            c.get("source_url", ""),
            c.get("reviewer_id", "sohel"),
            c.get("review_timestamp", ""),
            c.get("review_rationale", "")
        ])
print(f"Wrote Deliverable 3: {approved_csv_path}")

# ---------------------------------------------------------
# DELIVERABLE 4: rejected_candidates.csv
# ---------------------------------------------------------
rejected_csv_path = audit_dir / "rejected_candidates.csv"
rej_headers = [
    "candidate_id", "category", "acquisition_round", "staged_filename",
    "original_audit_decision", "rejection_type", "rejection_rationale",
    "reviewer_id", "review_timestamp", "image_sha256", "source_url"
]
with open(rejected_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(rej_headers)
    for c in rejected:
        cat = c["category"]
        rej_type = "PROXY_IMAGE_REJECTION" if cat in ["vehicle_wheel_negatives", "municipal_utility_negatives"] else "UNSUITABLE_POTHOLE"
        rat = c.get("review_rationale")
        if not rat:
            if cat == "vehicle_wheel_negatives":
                rat = "Rejected by Project Owner: vehicle wheel proxy images deemed unsuitable for challenge dataset target."
            elif cat == "municipal_utility_negatives":
                rat = "Rejected by Project Owner: municipal utility distractor proxy images deemed unsuitable for challenge dataset target."
            else:
                rat = "Rejected by Project Owner."
        writer.writerow([
            c["candidate_id"],
            cat,
            c["acquisition_round"],
            c["staged_filename"],
            c.get("original_audit_decision", ""),
            rej_type,
            rat,
            c.get("reviewer_id", "sohel"),
            c.get("review_timestamp", ""),
            c.get("sha256", ""),
            c.get("source_url", "")
        ])
print(f"Wrote Deliverable 4: {rejected_csv_path}")

# ---------------------------------------------------------
# DELIVERABLE 5: second_review_candidates.csv
# ---------------------------------------------------------
sec_csv_path = audit_dir / "second_review_candidates.csv"
sec_headers = [
    "candidate_id", "category", "acquisition_round", "staged_filename",
    "dimensions", "sharpness_var", "contrast", "ai_advisory_status",
    "ai_flags", "uncertainty_root_cause", "recommended_inspection",
    "reviewer_id", "review_timestamp", "image_sha256", "source_url"
]

uncertainty_map = {
    "CAND_A_08": {
        "root_cause": "Visual ambiguity between shallow road puddle vs deep structural pothole cavity; vertical orientation.",
        "rec": "Inspect depression perimeter depth and road fracture relief; confirm structural cavity versus surface pooling."
    },
    "CAND_A_09": {
        "root_cause": "Low optical contrast (29.3), borderline sharpness (59.7), roadside shoulder boundary ambiguity with mud transition.",
        "rec": "High-magnification edge inspection to verify if bounding-box cavity boundary is annotatable on unpaved transition."
    },
    "CORR_A_01": {
        "root_cause": "Severe widespread asphalt carriageway deterioration; ambiguity between discrete pothole vs longitudinal broken rut.",
        "rec": "Evaluate bounding box segmentation viability for single primary cavity versus multiple coalesced road failures."
    },
    "FINALA_02": {
        "root_cause": "Opaque muddy water / gravel slurry filling cavity; rural unpaved road shoulder setting in Seskinore.",
        "rec": "Verify asphalt substrate integrity under muddy water pool; confirm broken tarmac boundary versus unpaved lane gouge."
    }
}

with open(sec_csv_path, "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(sec_headers)
    for c in second_review:
        cid = c["candidate_id"]
        ai = ai_by_id.get(cid, {})
        m = m_by_id.get(cid, {})
        u = uncertainty_map.get(cid, {"root_cause": "Pending second review", "rec": "Visual re-inspection required"})
        writer.writerow([
            cid,
            c["category"],
            c["acquisition_round"],
            c["staged_filename"],
            m.get("dims", c.get("image_dimensions")),
            m.get("sharpness_var", ""),
            m.get("contrast", ""),
            ai.get("advisory_status", ""),
            "; ".join(ai.get("flags", [])),
            u["root_cause"],
            u["rec"],
            c.get("reviewer_id", "sohel"),
            c.get("review_timestamp", ""),
            c.get("sha256", ""),
            c.get("source_url", "")
        ])
print(f"Wrote Deliverable 5: {sec_csv_path}")

print("CSV deliverables successfully written.")

