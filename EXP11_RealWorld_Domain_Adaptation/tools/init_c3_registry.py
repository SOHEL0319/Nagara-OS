"""
CivicFix AI - Initialize EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv
"""

import csv
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
meta_dir = exp11_root / "acquisition" / "metadata"
c3_registry_path = meta_dir / "EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv"

FIELDNAMES = [
    "image_id",
    "original_filename",
    "sha256",
    "reviewer_id",
    "decision_timestamp_utc",
    "owner_decision",
    "reviewer_notes",
    "p4_c2_decision",
    "duplicate_cluster_id",
    "review_status"
]

def init_registry():
    if not c3_registry_path.exists():
        with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
        print(f"Created empty C3 owner review registry at: {c3_registry_path}")
    else:
        print(f"Registry already exists at: {c3_registry_path}")

if __name__ == "__main__":
    init_registry()

