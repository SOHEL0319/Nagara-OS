import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")

targets = [
    root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2" / "EXP07_phase2_final_quality_audit.md",
    root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2" / "candidate_contact_sheet.jpg"
]

for p in targets:
    if p.exists():
        h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        rel = p.relative_to(root)
        print(f"{h}  {rel}")

