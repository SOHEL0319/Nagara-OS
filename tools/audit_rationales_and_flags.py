import json
from pathlib import Path

audit_dir = Path("reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT")
json_path = audit_dir / "human_review_decisions (1).json"

with open(json_path, "r", encoding="utf-8") as f:
    data = json.load(f)

cands = data["candidates"]

approved = []
rejected = []
second_review = []

for c in cands:
    dec = c["human_decision"]
    cid = c["candidate_id"]
    cat = c["category"]
    rev = c.get("reviewer_id")
    rat = c.get("review_rationale")
    ts = c.get("review_timestamp")
    sec_flag = c.get("requires_second_review")
    
    info = {
        "id": cid,
        "cat": cat,
        "round": c.get("acquisition_round"),
        "reviewer": rev,
        "timestamp": ts,
        "rationale": rat,
        "requires_second_review": sec_flag
    }
    if dec == "HUMAN_APPROVED":
        approved.append(info)
    elif dec == "HUMAN_REJECTED":
        rejected.append(info)
    elif dec == "NEEDS_SECOND_REVIEW":
        second_review.append(info)

print("=== 6 APPROVED CANDIDATES ===")
for a in approved:
    print(f"[{a['id']}] ({a['cat']}) | Reviewer: {a['reviewer']} | Time: {a['timestamp']}")
    print(f"   Rationale: '{a['rationale']}'")

print("\n=== 4 NEEDS_SECOND_REVIEW CANDIDATES ===")
for s in second_review:
    print(f"[{s['id']}] ({s['cat']}) | Reviewer: {s['reviewer']} | Time: {s['timestamp']} | Flag: {s['requires_second_review']}")
    print(f"   Rationale: '{s['rationale']}'")

print("\n=== 22 REJECTED CANDIDATES ===")
non_blank_rejects = 0
for r in rejected:
    rat_str = r['rationale'] or ''
    if rat_str.strip():
        non_blank_rejects += 1
        print(f"[{r['id']}] ({r['cat']}) | Reviewer: {r['reviewer']} | Time: {r['timestamp']}")
        print(f"   Rationale: '{rat_str}'")

print(f"\nTotal rejects with non-blank rationale: {non_blank_rejects} / {len(rejected)}")
blank_count = sum(1 for c in cands if not (c.get("review_rationale") or "").strip())
print(f"Total across all 32 with blank/placeholder rationale: {blank_count} / 32")

