"""
CivicFix AI - Protected Assets Verification Tool
Audits the cryptographic SHA-256 integrity of all 8 protected baselines.
Supports dry-run and exit code checking.
"""

import sys
import hashlib
import argparse
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")

PROTECTED_BASELINES = {
    "EXP04 Checkpoint": (
        "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt",
        "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
    ),
    "EXP01 Checkpoint": (
        "models/CivicFix_Enhanced_EXP01/weights/best.pt",
        "8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B"
    ),
    "Permanent Holdout Image": (
        "dataset/CivicFix_V2/test/images/real_pothole_001.jpg",
        "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
    ),
    "Permanent Holdout Label": (
        "dataset/CivicFix_V2/test/labels/real_pothole_001.txt",
        "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
    ),
    "Citizen Upload Scan": (
        "storage/uploads/scan_c359accb3b52.png",
        "C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1"
    ),
    "SQLite Production DB": (
        "storage/civicfix.db",
        "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
    ),
    "Phase 2 Acquisition Manifest": (
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv",
        "D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A"
    ),
    "Phase 2 Corrective Manifest": (
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv",
        "CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94"
    ),
}

def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def verify_all_assets(dry_run=False):
    print("=================================================================")
    print(f"=== PROTECTED ASSET VERIFICATION {'(DRY RUN)' if dry_run else ''} ===")
    print("=================================================================")
    all_pass = True
    for name, (rel_path, expected_sha) in PROTECTED_BASELINES.items():
        p = repo_root / rel_path
        if not p.exists():
            print(f"[FAIL] {name}: Missing file -> {rel_path}")
            all_pass = False
            continue
        actual_sha = compute_sha256(p)
        if actual_sha == expected_sha:
            print(f"[PASS] {name}: {actual_sha[:16]}... OK")
        else:
            print(f"[FAIL] {name}: Expected {expected_sha}, got {actual_sha}")
            all_pass = False
            
    if all_pass:
        print("\nAll protected assets verified: PASS")
    else:
        print("\nOne or more protected assets FAILED verification!")
    return all_pass

def main():
    parser = argparse.ArgumentParser(description="Audit protected project baselines")
    parser.add_argument("--dry-run", action="store_true", help="Perform verification in dry-run mode")
    args = parser.parse_args()
    
    success = verify_all_assets(dry_run=args.dry_run)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
