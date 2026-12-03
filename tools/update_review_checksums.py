import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

files_to_hash = [
    "review_dashboard.html",
    "review_dashboard_pre_ihra_backup.html",
    "ai_review_findings.json",
    "ai_analysis_schema.md",
    "ihra_user_guide.md",
    "human_review_register.csv",
    "human_review_decisions.json",
    "reviewer_instructions.md",
    "review_session_log.md",
    "EXP07_human_review_summary.md",
    "category_A_review/README.md",
    "category_B_review/README.md",
    "category_C_review/README.md"
]

for p in sorted(review_dir.glob("category_*/*.md")):
    rel_p = p.relative_to(review_dir).as_posix()
    if rel_p not in files_to_hash:
        files_to_hash.append(rel_p)

chk_lines = []
for rel in sorted(files_to_hash):
    fp = review_dir / rel
    assert fp.exists(), f"Missing file: {fp}"
    sha = compute_sha256(fp)
    chk_lines.append(f"{sha}  {rel}")

chk_path = review_dir / "review_checksums.sha256"
chk_path.write_text("\n".join(chk_lines) + "\n", encoding="utf-8")
print(f"Successfully updated {chk_path} with {len(chk_lines)} verified file checksums.")

