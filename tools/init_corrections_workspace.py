import hashlib
import json
from pathlib import Path
from datetime import datetime

root = Path("c:/CivicFix_AI")
out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_corrections"
out_dir.mkdir(parents=True, exist_ok=True)

staging_dir = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
for sub in ["water_filled_potholes", "vehicle_wheel_negatives", "municipal_utility_negatives", "license_evidence", "rejected", "metadata", "screening_logs"]:
    (staging_dir / sub).mkdir(parents=True, exist_ok=True)

baselines = {
    'EXP04 Checkpoint': ('models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt', '3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0'),
    'EXP01 Checkpoint': ('models/CivicFix_Enhanced_EXP01/weights/best.pt', '8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B'),
    'Permanent Holdout Image': ('dataset/CivicFix_V2/test/images/real_pothole_001.jpg', 'E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196'),
    'Permanent Holdout Label': ('dataset/CivicFix_V2/test/labels/real_pothole_001.txt', '149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62'),
    'Citizen Upload Scan': ('storage/uploads/scan_c359accb3b52.png', 'C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1'),
    'SQLite Production DB': ('storage/civicfix.db', 'AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057')
}

res = {
    "timestamp": datetime.now().isoformat(),
    "audit_phase": "Phase 2 Corrective Acquisition Initial Check",
    "overall_status": "PASS",
    "assets": {}
}

all_pass = True
for name, (rel_path, exp_hash) in baselines.items():
    p = root / rel_path
    if p.exists():
        actual = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        status = "PASS" if actual == exp_hash else "FAIL"
    else:
        actual = "MISSING"
        status = "FAIL"
    if status != "PASS":
        all_pass = False
    res["assets"][name] = {
        "path": rel_path,
        "expected_sha256": exp_hash,
        "actual_sha256": actual,
        "status": status
    }

res["overall_status"] = "PASS" if all_pass else "FAIL"

json_path = out_dir / "protected_asset_verification.json"
json_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
print(f"Written protected asset verification JSON to {json_path}")

