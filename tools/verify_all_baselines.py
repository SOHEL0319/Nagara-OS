import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")

targets = {
    'EXP04 Checkpoint': ('models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt', '3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0'),
    'EXP01 Checkpoint': ('models/CivicFix_Enhanced_EXP01/weights/best.pt', '8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B'),
    'Permanent Holdout Image': ('dataset/CivicFix_V2/test/images/real_pothole_001.jpg', 'E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196'),
    'Permanent Holdout Label': ('dataset/CivicFix_V2/test/labels/real_pothole_001.txt', '149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62'),
    'Citizen Upload Scan': ('storage/uploads/scan_c359accb3b52.png', 'C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1'),
    'SQLite Production DB': ('storage/civicfix.db', 'AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057'),
    'Original Phase 2 Manifest': ('dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv', 'D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A'),
    'Corrective Manifest': ('dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv', 'CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94')
}

all_ok = True
for name, (rel_path, exp_hash) in targets.items():
    p = root / rel_path
    if not p.exists():
        print(f"MISSING: {name} at {rel_path}")
        all_ok = False
        continue
    h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
    match = (h == exp_hash)
    if not match:
        all_ok = False
        print(f"[FAIL] {name}: Expected {exp_hash}, got {h}")
    else:
        print(f"[PASS] {name} -> {h[:16]}...")

print(f"\nAll protected assets and prior workspaces verified: {'PASS' if all_ok else 'FAIL'}")

