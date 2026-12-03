import json
from pathlib import Path

review_dir = Path("reports/EXP07_design_review/EXP07_Human_Review")
with open(review_dir / "human_review_decisions.json", encoding="utf-8") as f:
    data = json.load(f)

cands = data["candidates"]

def hamming_distance(h1, h2):
    v1 = int(h1, 16)
    v2 = int(h2, 16)
    return bin(v1 ^ v2).count('1')

close_pairs = []
for i in range(len(cands)):
    for j in range(i + 1, len(cands)):
        c1 = cands[i]
        c2 = cands[j]
        h1 = c1.get("dhash", "")
        h2 = c2.get("dhash", "")
        if h1 and h2:
            dist = hamming_distance(h1, h2)
            if dist <= 18:
                close_pairs.append({
                    "cand1": c1["candidate_id"],
                    "cat1": c1["category"],
                    "cand2": c2["candidate_id"],
                    "cat2": c2["category"],
                    "hamming_dist": dist,
                    "c1_audit": c1["original_audit_decision"],
                    "c2_audit": c2["original_audit_decision"]
                })

close_pairs.sort(key=lambda x: x["hamming_dist"])
print(f"Total pairs with hamming_dist <= 18: {len(close_pairs)}")
for p in close_pairs:
    print(f"  {p['cand1']} <-> {p['cand2']} (dist={p['hamming_dist']}, cats: {p['cat1'][:5]}/{p['cat2'][:5]})")

