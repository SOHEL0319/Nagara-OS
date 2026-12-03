import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")

targets = [
    root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2" / "EXP07_phase2_acquisition_screening_report.md",
    root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2" / "metadata" / "candidate_acquisition_manifest.csv",
    root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2" / "screening_logs" / "screening_audit_log.csv"
]

checksum_file = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2" / "EXP07_phase2_acquisition_checksums.sha256"

lines = []
for p in targets:
    if p.exists():
        h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        rel = p.relative_to(root)
        lines.append(f"{h}  {rel}")
        print(f"{h}  {rel}")

checksum_file.write_text("\n".join(lines) + "\n", encoding='utf-8')
print(f"Saved checksums to {checksum_file}")

