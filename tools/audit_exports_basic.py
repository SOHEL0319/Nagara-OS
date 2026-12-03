import json
import csv
from pathlib import Path

audit_dir = Path("reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT")
json_path = audit_dir / "human_review_decisions (1).json"
csv_path = audit_dir / "human_review_register.csv"

print("=== INSPECTING EXPORTED HUMAN JSON ===")
with open(json_path, "r", encoding="utf-8") as f:
    json_data = json.load(f)

print("JSON Metadata:", json.dumps(json_data.get("metadata"), indent=2))
candidates = json_data.get("candidates", [])
print(f"Total candidates in JSON: {len(candidates)}")

json_decisions = {}
for c in candidates:
    dec = c.get("human_decision")
    json_decisions[dec] = json_decisions.get(dec, 0) + 1
print("JSON Decision Counts:", json_decisions)

print("\n=== INSPECTING EXPORTED HUMAN CSV ===")
with open(csv_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    csv_rows = list(reader)

print(f"Total rows in CSV: {len(csv_rows)}")
csv_decisions = {}
for r in csv_rows:
    dec = r.get("human_decision")
    csv_decisions[dec] = csv_decisions.get(dec, 0) + 1
print("CSV Decision Counts:", csv_decisions)

# Cross check match between JSON and CSV
mismatches = []
for c in candidates:
    cid = c["candidate_id"]
    csv_match = next((r for r in csv_rows if r["candidate_id"] == cid), None)
    if not csv_match:
        mismatches.append(f"Missing in CSV: {cid}")
    elif c["human_decision"] != csv_match["human_decision"]:
        mismatches.append(f"Decision mismatch for {cid}: JSON={c['human_decision']}, CSV={csv_match['human_decision']}")

print(f"JSON vs CSV mismatches: {len(mismatches)}")
if mismatches:
    for m in mismatches:
        print(" ", m)
else:
    print("ALL 32 CANDIDATE DECISIONS MATCH 100% BETWEEN JSON AND CSV!")

