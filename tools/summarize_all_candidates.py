import json
from pathlib import Path

review_dir = Path("reports/EXP07_design_review/EXP07_Human_Review")
with open(review_dir / "human_review_decisions.json", encoding="utf-8") as f:
    data = json.load(f)

for c in data["candidates"]:
    cid = c["candidate_id"]
    cat = c["category"]
    folder = "category_A_review" if "water" in cat else ("category_B_review" if "wheel" in cat else "category_C_review")
    dossier_path = review_dir / folder / f"{cid}_review.md"
    dossier_text = dossier_path.read_text(encoding="utf-8") if dossier_path.exists() else "NO DOSSIER"
    
    print(f"=== {cid} ({cat}) ===")
    print(f"  Round: {c['acquisition_round']} | Audit: {c['original_audit_decision']}")
    print(f"  Audit Reason: {c['audit_reason']}")
    print(f"  Source: {c['source_url'][:80]}...")

