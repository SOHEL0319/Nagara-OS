import json
import csv
import hashlib
from pathlib import Path
from datetime import datetime, timezone

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"
decisions_json_path = review_dir / "human_review_decisions.json"
register_csv_path = review_dir / "human_review_register.csv"
checksums_path = review_dir / "review_checksums.sha256"

print("--- PHASE 3: DATA PERSISTENCE & EXPORT TEST ---")

# Step 1: Read pristine state
with open(decisions_json_path, 'r', encoding='utf-8') as f:
    pristine_json = json.load(f)

with open(register_csv_path, 'r', encoding='utf-8') as f:
    pristine_csv_lines = f.readlines()

candidates = json.loads(json.dumps(pristine_json["candidates"]))

# Verify all 32 candidates currently pending
pending_initial = [c for c in candidates if c["human_decision"] == "PENDING_REVIEW"]
assert len(pending_initial) == 32, f"Expected 32 pending candidates, found {len(pending_initial)}"
print(f"[PASS] Baseline pristine state verified: 32/32 candidates PENDING_REVIEW.")

# Step 2: Simulate recording a test decision on CAND_A_07
test_candidate_id = "CAND_A_07"
test_reviewer = "TEST_AUDITOR"
test_decision = "HUMAN_APPROVED"
test_rationale = "Test rationale for Phase 3 persistence audit verification"
test_ts = datetime.now(timezone.utc).isoformat()

target_cand = next(c for c in candidates if c["candidate_id"] == test_candidate_id)
target_cand["human_decision"] = test_decision
target_cand["reviewer_id"] = test_reviewer
target_cand["review_rationale"] = test_rationale
target_cand["review_timestamp"] = test_ts

print(f"[SIMULATION] Recorded decision on {test_candidate_id}: {test_decision} by {test_reviewer}")

# Step 3: Simulate Export JSON
export_json_obj = {
    "metadata": {
        "project": "CivicFix AI",
        "protocol": "EXP07 Protocol V1.1",
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "total_candidates": len(candidates),
        "approved_count": len([c for c in candidates if c["human_decision"] == "HUMAN_APPROVED"]),
        "rejected_count": len([c for c in candidates if c["human_decision"] == "HUMAN_REJECTED"]),
        "replacement_count": len([c for c in candidates if c["human_decision"] == "REQUIRES_REPLACEMENT"]),
        "second_review_count": len([c for c in candidates if c["human_decision"] == "NEEDS_SECOND_REVIEW"]),
        "pending_count": len([c for c in candidates if c["human_decision"] == "PENDING_REVIEW"])
    },
    "candidates": candidates
}

scratch_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/test_scratch"
scratch_dir.mkdir(parents=True, exist_ok=True)
test_json_export_path = scratch_dir / "test_export_decisions.json"
with open(test_json_export_path, 'w', encoding='utf-8') as f:
    json.dump(export_json_obj, f, indent=2)

# Verify exported JSON
with open(test_json_export_path, 'r', encoding='utf-8') as f:
    reloaded_json = json.load(f)

assert reloaded_json["metadata"]["approved_count"] == 1
assert reloaded_json["metadata"]["pending_count"] == 31
exported_cand = next(c for c in reloaded_json["candidates"] if c["candidate_id"] == test_candidate_id)
assert exported_cand["human_decision"] == test_decision
assert exported_cand["reviewer_id"] == test_reviewer
print(f"[PASS] Exported JSON format and contents verified successfully.")

# Step 4: Simulate Export CSV
headers = [
    "candidate_id", "acquisition_round", "category", "original_audit_decision",
    "human_decision", "reviewer_id", "review_timestamp", "review_rationale",
    "image_sha256", "licensing_status", "provenance_status", "requires_second_review"
]
csv_rows = [headers]
for c in candidates:
    clean_rationale = c.get("review_rationale", "") or ""
    clean_rationale = clean_rationale.replace('"', '""')
    reviewer_val = c.get("reviewer_id") or "UNASSIGNED"
    ts_val = c.get("review_timestamp") or "PENDING"
    row = [
        str(c["candidate_id"]),
        str(c["acquisition_round"]),
        str(c["category"]),
        str(c["original_audit_decision"]),
        str(c["human_decision"]),
        f'"{reviewer_val}"',
        str(ts_val),
        f'"{clean_rationale}"',
        str(c["sha256"]),
        "VERIFIED_PERMISSIVE",
        "VERIFIED_PROVENANCE",
        "TRUE" if c.get("requires_second_review") else "FALSE"
    ]
    csv_rows.append(row)

test_csv_export_path = scratch_dir / "test_export_register.csv"
with open(test_csv_export_path, 'w', encoding='utf-8', newline='') as f:
    for r in csv_rows:
        f.write(",".join(r) + "\n")

# Verify exported CSV
with open(test_csv_export_path, 'r', encoding='utf-8') as f:
    csv_lines = [line.strip() for line in f.readlines()]

assert len(csv_lines) == 33, f"Expected 33 lines (1 header + 32 rows), found {len(csv_lines)}"
test_row = next(line for line in csv_lines if test_candidate_id in line)
assert test_decision in test_row
assert test_reviewer in test_row
print(f"[PASS] Exported CSV format and contents verified successfully.")

# Step 5: Clean up test scratch files
import shutil
shutil.rmtree(scratch_dir)
print(f"[PASS] Cleaned up temporary test exports.")

# Step 6: Verify pristine state on production review files
with open(decisions_json_path, 'r', encoding='utf-8') as f:
    curr_json = json.load(f)
assert all(c["human_decision"] == "PENDING_REVIEW" for c in curr_json["candidates"])
assert all(c["reviewer_id"] == "UNASSIGNED" for c in curr_json["candidates"])

with open(register_csv_path, 'r', encoding='utf-8') as f:
    curr_csv_content = f.read()
assert "PENDING_REVIEW" in curr_csv_content
assert curr_csv_content.count("PENDING_REVIEW") == 32
assert "TEST_AUDITOR" not in curr_csv_content

print(f"[PASS] Confirmed all 32 candidates remain in pristine PENDING_REVIEW state.")

# Step 7: Verify checksums of human review files
checksum_lines = checksums_path.read_text(encoding='utf-8').strip().splitlines()
mismatches = 0
for line in checksum_lines:
    if not line.strip(): continue
    sha, rel = line.split("  ", 1)
    file_path = review_dir / rel
    computed = hashlib.sha256(file_path.read_bytes()).hexdigest().upper()
    if computed != sha:
        print(f"[FAIL] Mismatch for {rel}: expected {sha}, got {computed}")
        mismatches += 1

if mismatches == 0:
    print(f"[PASS] All {len(checksum_lines)} review files match checksums in review_checksums.sha256.")
else:
    raise AssertionError(f"{mismatches} checksum mismatches found!")

print("--- PHASE 3 COMPLETE: ALL CHECKS PASSED ---")
