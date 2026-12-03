import json
import csv
from pathlib import Path

root = Path("c:/CivicFix_AI")

targets = ["0296715A", "B4905A8D", "947E84C3", "09E38807"]

# Check all manifests and json files
manifests = [
    root / "reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json",
    root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_decisions (1).json",
    root / "reports/EXP07_design_review/EXP07_Final_Consolidated_Acceptance_Audit/consolidated_candidate_manifest.csv",
    root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv",
    root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv",
]

for m in manifests:
    if not m.exists(): continue
    if m.suffix == ".json":
        d = json.load(open(m, encoding="utf-8"))
        for c in d.get("candidates", []):
            h = c.get("sha256", "")
            for t in targets:
                if h.startswith(t):
                    print(f"[{m.name}] {c['candidate_id']}: hash={h[:16]} creator={c.get('creator')} title={c.get('staged_filename')}")
    elif m.suffix == ".csv":
        reader = csv.DictReader(open(m, encoding="utf-8"))
        for r in reader:
            h = r.get("image_sha256") or r.get("sha256") or ""
            for t in targets:
                if h.startswith(t):
                    print(f"[{m.name}] {r.get('candidate_id')}: hash={h[:16]} creator={r.get('creator')} title={r.get('staged_filename')}")

# Also search all images on disk
for img in root.glob("dataset/**/*.jpg"):
    import hashlib
    h = hashlib.sha256(img.read_bytes()).hexdigest().upper()
    for t in targets:
        if h.startswith(t):
            print(f"[DISK IMAGE] {img.relative_to(root)} -> {h[:16]}")

