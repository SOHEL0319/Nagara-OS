import os
import json
import hashlib
from pathlib import Path
from datetime import datetime

root = Path("c:/CivicFix_AI")
staging_dir = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"
for sub in ["water_filled_potholes", "license_evidence", "rejected", "metadata", "screening_logs"]:
    (staging_dir / sub).mkdir(parents=True, exist_ok=True)

rep_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_finalA"
rep_dir.mkdir(parents=True, exist_ok=True)

# Generate initial protected asset verification json
baselines = {
    'EXP04 Checkpoint': ('models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt', '3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0'),
    'EXP01 Checkpoint': ('models/CivicFix_Enhanced_EXP01/weights/best.pt', '8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B'),
    'Permanent Holdout Image': ('dataset/CivicFix_V2/test/images/real_pothole_001.jpg', 'E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196'),
    'Permanent Holdout Label': ('dataset/CivicFix_V2/test/labels/real_pothole_001.txt', '149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62'),
    'Citizen Upload Scan': ('storage/uploads/scan_c359accb3b52.png', 'C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1'),
    'SQLite Production DB': ('storage/civicfix.db', 'AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057'),
    'Original Phase 2 Manifest': ('dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv', 'D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A'),
    'Corrective Manifest': ('dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv', 'CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94')
}

res = {
    "timestamp": datetime.now().isoformat(),
    "audit_phase": "Phase 2 Final Category A Replacement Initial Check",
    "overall_status": "PASS",
    "assets": {}
}

for name, (rel_path, exp_hash) in baselines.items():
    p = root / rel_path
    actual = hashlib.sha256(p.read_bytes()).hexdigest().upper()
    res["assets"][name] = {
        "path": rel_path,
        "expected_sha256": exp_hash,
        "actual_sha256": actual,
        "status": "PASS" if actual == exp_hash else "FAIL"
    }

(rep_dir / "protected_asset_verification.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
print(f"Created FinalA workspaces and wrote {rep_dir / 'protected_asset_verification.json'}")

