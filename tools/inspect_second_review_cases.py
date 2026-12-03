import json
from pathlib import Path
from PIL import Image

review_dir = Path("reports/EXP07_design_review/EXP07_Human_Review")
audit_dir = review_dir / "EXP07_PHASE3A_ACCEPTANCE_AUDIT"

with open(audit_dir / "human_review_decisions (1).json", "r", encoding="utf-8") as f:
    h_data = json.load(f)

with open(review_dir / "ai_review_findings.json", "r", encoding="utf-8") as f:
    ai_data = json.load(f)

with open(review_dir / "image_metrics_audit.json", "r", encoding="utf-8") as f:
    metrics = json.load(f)

h_by_id = {c["candidate_id"]: c for c in h_data["candidates"]}
ai_by_id = {c["candidate_id"]: c for c in ai_data["findings"]}
m_by_id = {c["candidate_id"]: c for c in metrics}

second_review_ids = ["CAND_A_08", "CAND_A_09", "CORR_A_01", "FINALA_02"]

for cid in second_review_ids:
    h = h_by_id[cid]
    ai = ai_by_id[cid]
    m = m_by_id[cid]
    dossier_p = review_dir / "category_A_review" / f"{cid}_review.md"
    dossier_text = dossier_p.read_text(encoding="utf-8") if dossier_p.exists() else ""
    
    img_p = (review_dir / h["web_rel_path"]).resolve()
    
    print(f"==================================================")
    print(f"CANDIDATE: {cid}")
    print(f"==================================================")
    print(f"Image Path: {img_p}")
    print(f"Image Exists: {img_p.exists()}, File Size: {img_p.stat().st_size if img_p.exists() else 0}")
    print(f"SHA-256: {h['sha256']}")
    print(f"Acquisition Round: {h['acquisition_round']}")
    print(f"Creator: {h.get('creator')} | License: {h.get('license')}")
    print(f"Source URL: {h.get('source_url')}")
    print(f"Machine Audit Reason: {h.get('audit_reason')}")
    print(f"Human Decision: {h['human_decision']} by {h['reviewer_id']} at {h['review_timestamp']}")
    print(f"Human Rationale: '{h.get('review_rationale')}'")
    print(f"requires_second_review flag in export: {h.get('requires_second_review')}")
    print(f"AI Advisory Status: {ai['advisory_status']}")
    print(f"AI Flags: {ai['flags']}")
    print(f"AI Explanation: {ai['explanation']}")
    print(f"AI Observations: {ai['positive_observations']}")
    print(f"AI Next Action: {ai['recommended_next_action']}")
    print(f"Metrics: Dims={m['dims']}, Aspect={m['aspect_ratio']}, Sharpness={m['sharpness_var']} ({m['blur_status']}), Brightness={m['brightness']} ({m['exposure_status']}), Contrast={m['contrast']} ({m['contrast_status']})")
    print(f"Dossier Excerpt:\n{dossier_text[:400]}...")
    print()

