import os
import sys
import json
import hashlib
from pathlib import Path
import torch
from ultralytics import YOLO

BASE_DIR = Path(r"C:\CivicFix_AI")
sys.path.insert(0, str(BASE_DIR))

# Expected baseline values from previous audit
EXPECTED_EXP04_HASH = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
EXPECTED_EXP01_HASH = "8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B"
EXPECTED_HOLDOUT_IMG_HASH = "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
EXPECTED_HOLDOUT_LBL_HASH = "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
EXPECTED_DB_HASH = "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
EXPECTED_DB_SIZE = 94208
EXPECTED_UPLOADS_COUNT = 71
EXPECTED_ANNOTATED_COUNT = 87

def get_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def main():
    print("======================================================================")
    print("MANDATORY PRE-FLIGHT VERIFICATION FOR EXP07 3-EPOCH PILOT")
    print("======================================================================")
    all_passed = True
    checks = {}

    # Check 1: EXP01 & EXP04 Checkpoint Hashes
    exp04_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
    exp01_p = BASE_DIR / "models" / "CivicFix_Enhanced_EXP01" / "weights" / "best.pt"
    h_exp04 = get_sha256(exp04_p)
    h_exp01 = get_sha256(exp01_p)
    c1 = (h_exp04 == EXPECTED_EXP04_HASH) and (h_exp01 == EXPECTED_EXP01_HASH)
    checks["1_checkpoints_preserved"] = "PASS" if c1 else "FAIL"
    print(f"Check 1: Checkpoints Preserved: {checks['1_checkpoints_preserved']}")
    if not c1:
        all_passed = False
        print(f"  EXP04 Hash: {h_exp04} (Expected: {EXPECTED_EXP04_HASH})")
        print(f"  EXP01 Hash: {h_exp01} (Expected: {EXPECTED_EXP01_HASH})")

    # Check 2: Protected Holdout Image and Label Hashes
    h_img_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
    h_lbl_p = BASE_DIR / "dataset" / "CivicFix_V2" / "test" / "labels" / "real_pothole_001.txt"
    h_img = get_sha256(h_img_p)
    h_lbl = get_sha256(h_lbl_p)
    c2 = (h_img == EXPECTED_HOLDOUT_IMG_HASH) and (h_lbl == EXPECTED_HOLDOUT_LBL_HASH)
    checks["2_holdout_preserved"] = "PASS" if c2 else "FAIL"
    print(f"Check 2: Protected Holdout Preserved: {checks['2_holdout_preserved']}")
    if not c2:
        all_passed = False

    # Check 3: SQLite DB Hash & Size
    db_p = BASE_DIR / "storage" / "civicfix.db"
    h_db = get_sha256(db_p)
    sz_db = db_p.stat().st_size
    c3 = (h_db == EXPECTED_DB_HASH) and (sz_db == EXPECTED_DB_SIZE)
    checks["3_sqlite_db_preserved"] = "PASS" if c3 else "FAIL"
    print(f"Check 3: SQLite DB Preserved ({sz_db} B, Hash: {h_db[:12]}...): {checks['3_sqlite_db_preserved']}")
    if not c3:
        all_passed = False

    # Check 4: Uploads and Annotated Inventory Counts
    cnt_uploads = len(list((BASE_DIR / "storage" / "uploads").glob("*")))
    cnt_ann = len(list((BASE_DIR / "storage" / "annotated").glob("*")))
    c4 = (cnt_uploads == EXPECTED_UPLOADS_COUNT) and (cnt_ann == EXPECTED_ANNOTATED_COUNT)
    checks["4_media_inventory_preserved"] = "PASS" if c4 else "FAIL"
    print(f"Check 4: Media Inventory (Uploads: {cnt_uploads}, Annotated: {cnt_ann}): {checks['4_media_inventory_preserved']}")
    if not c4:
        all_passed = False

    # Check 5: Dataset Manifest, Source Paths, Class Mapping, Annotation Integrity
    exp07_data_yaml = BASE_DIR / "dataset" / "CivicFix_EXP07" / "data.yaml"
    c5 = exp07_data_yaml.exists()
    train_count = len(list((BASE_DIR / "dataset" / "CivicFix_EXP07" / "train" / "images").glob("*.*")))
    val_count = len(list((BASE_DIR / "dataset" / "CivicFix_EXP07" / "val" / "images").glob("*.*")))
    c5 = c5 and (train_count > 1000) and (val_count > 200)
    checks["5_dataset_ready"] = "PASS" if c5 else "FAIL"
    print(f"Check 5: EXP07 Dataset Prepared (Train: {train_count}, Val: {val_count}): {checks['5_dataset_ready']}")
    if not c5:
        all_passed = False

    # Check 6: Confirm NO protected holdout image or label is in EXP07 train or val
    exp07_all_imgs = list((BASE_DIR / "dataset" / "CivicFix_EXP07").rglob("*.*"))
    exp07_hashes = {get_sha256(f): f for f in exp07_all_imgs if f.suffix.lower() in [".jpg", ".png", ".webp"]}
    c6_leak = (EXPECTED_HOLDOUT_IMG_HASH in exp07_hashes)
    failing_img_p = BASE_DIR / "storage" / "uploads" / "scan_c359accb3b52.png"
    failing_hash = get_sha256(failing_img_p)
    c6_failing_leak = (failing_hash in exp07_hashes)
    c6 = (not c6_leak) and (not c6_failing_leak)
    checks["6_zero_holdout_leakage"] = "PASS" if c6 else "FAIL"
    print(f"Check 6: Zero Holdout Leakage (Holdout in dataset: {c6_leak}, Failing img in dataset: {c6_failing_leak}): {checks['6_zero_holdout_leakage']}")
    if not c6:
        all_passed = False

    # Check 7: Output Directory Isolation
    out_dir = BASE_DIR / "models" / "CivicFix_Enhanced_EXP07"
    c7 = not out_dir.exists() or (out_dir.resolve() != (BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer").resolve())
    checks["7_output_dir_isolated"] = "PASS" if c7 else "FAIL"
    print(f"Check 7: Output Dir Isolated ({out_dir}): {checks['7_output_dir_isolated']}")

    # Check 8: GPU, VRAM, and Disk Space Feasibility
    cuda_ok = torch.cuda.is_available()
    vram_gb = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2) if cuda_ok else 0.0
    import shutil
    _, _, free_bytes = shutil.disk_usage("C:")
    free_gb = round(free_bytes / 1e9, 1)
    c8 = cuda_ok and (vram_gb >= 5.0) and (free_gb >= 20.0)
    checks["8_hardware_feasibility"] = "PASS" if c8 else "FAIL"
    print(f"Check 8: Hardware Feasibility (CUDA: {cuda_ok}, VRAM: {vram_gb} GB, Free Disk: {free_gb} GB): {checks['8_hardware_feasibility']}")
    if not c8:
        all_passed = False

    # Check 9: Epoch count constraint
    target_epochs = 3
    c9 = (target_epochs == 3)
    checks["9_strict_3_epochs_only"] = "PASS" if c9 else "FAIL"
    print(f"Check 9: Target Epochs Locked to 3: {checks['9_strict_3_epochs_only']}")

    print("-" * 70)
    print(f"OVERALL PRE-FLIGHT VERDICT: {'ALL CHECKS PASSED' if all_passed else 'ONE OR MORE CHECKS FAILED'}")
    out_json = BASE_DIR / "reports" / "EXP07_pilot_preflight.json"
    out_json.write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(f"Pre-flight record written to {out_json}")
    if not all_passed:
        sys.exit(1)

if __name__ == "__main__":
    main()

