import hashlib
from pathlib import Path

audit_dir = Path("reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT")

def compute_sha256(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()

files = [
    "human_review_decisions (1).json",
    "human_review_register.csv",
    "verified_human_decisions.csv",
    "approved_candidates.csv",
    "rejected_candidates.csv",
    "second_review_candidates.csv",
    "second_review_deep_dive_analysis.md",
    "category_balance_and_replacement_plan.md",
    "EXP07_phase3a_acceptance_report.md"
]

lines = []
for f in sorted(files):
    p = audit_dir / f
    assert p.exists(), f"Missing deliverable: {p}"
    sha = compute_sha256(p)
    lines.append(f"{sha}  {f}")
    print(f"[{f}] -> {sha}")

chk_file = audit_dir / "phase3a_audit_checksums.sha256"
chk_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\nWrote SHA-256 manifest to {chk_file} ({len(lines)} files tracked).")

