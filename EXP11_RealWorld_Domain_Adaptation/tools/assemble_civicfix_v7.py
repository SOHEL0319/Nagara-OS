"""
CivicFix AI — EXP11 Run 4 Governed Dataset Assembly Engine: civicfix_v7
======================================================================
Balanced 14.5% verified negative ratio & resolution optimization:
  1. Preserves all 494 positive images from civicfix_v5:
     - 224 real pothole images (552 boxes) from C5 campaign & Road Anomaly
     - 120 clean multi-scale pothole images (156 boxes) from EXP03 Clean
     - 150 balanced garbage_overflow images (150 boxes) from EXP03 Clean
  2. Balanced background negative pool of exactly 84 images (14.53% negative ratio):
     - 31 certified clean-road / hard-negative benchmark suite negatives (civicfix_v4)
     - 13 mined hard negatives from EXP03 targeted quarantine
     - 40 clean asphalt frames from staged Road Anomaly Plain/ (excluding 11 review candidates)
Enforces:
  - Zero leakage against CivicFix_V1 test split (224 images)
  - Zero leakage against sealed holdout (real_pothole_001.*)
  - Zero cross-split leakage (train vs. val, 80/20 stratified split, seed=42)
  - Protected asset immutability
"""

import os
import sys
import json
import shutil
import hashlib
import random
from pathlib import Path

REPO_ROOT = Path("C:/CivicFix_AI").resolve()
EXP11_ROOT = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation"
DATASET_ROOT = EXP11_ROOT / "dataset_v7"
CONFIGS_DIR = EXP11_ROOT / "configs"
REPORTS_DIR = EXP11_ROOT / "reports"

PROTECTED_HASHES = {
    "EXP04_CHECKPOINT": (
        REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt",
        "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
    ),
    "CIVICFIX_DB": (
        REPO_ROOT / "storage" / "civicfix.db",
        "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
    ),
    "ATMAKUR_DEMO_DB": (
        REPO_ROOT / "storage" / "atmakur_demo.db",
        "A9FE824170950E211618E23F4D2BF4BD95B564E55330EF17F55F6D4C20CB13A1"
    ),
    "HOLDOUT_IMAGE": (
        REPO_ROOT / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg",
        "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
    ),
    "HOLDOUT_LABEL": (
        REPO_ROOT / "dataset" / "CivicFix_V2" / "test" / "labels" / "real_pothole_001.txt",
        "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"
    )
}

def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def verify_protected_assets():
    print("[SECURITY] Verifying protected asset checksums...")
    for name, (path, expected_hash) in PROTECTED_HASHES.items():
        if not path.exists():
            raise FileNotFoundError(f"Protected asset missing: {path}")
        actual_hash = compute_sha256(path)
        if actual_hash != expected_hash:
            raise ValueError(
                f"SECURITY VIOLATION: Hash mismatch on protected asset {name}!\n"
                f"  Expected: {expected_hash}\n  Actual:   {actual_hash}"
            )
        print(f"  + [OK] {name}: {actual_hash[:16]}...")
    print("[SECURITY] All protected assets verified intact.")

def collect_v1_test_hashes():
    v1_test_dir = REPO_ROOT / "dataset" / "CivicFix_V1" / "test" / "images"
    v1_hashes = set()
    for f in v1_test_dir.glob("*.*"):
        v1_hashes.add(compute_sha256(f))
    return v1_hashes

def load_v5_positive_samples():
    """Loads all 494 positive samples from civicfix_v5 manifest preserving exact splits."""
    v5_manifest_path = EXP11_ROOT / "dataset_v5" / "manifests" / "civicfix_v5_manifest.jsonl"
    if not v5_manifest_path.exists():
        raise FileNotFoundError(f"civicfix_v5 manifest missing: {v5_manifest_path}")

    train_positives = []
    val_positives = []

    with open(v5_manifest_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["class_id"] >= 0:
                lbl_path = Path(r["dest_label"])
                boxes = []
                if lbl_path.exists():
                    with open(lbl_path, "r", encoding="utf-8") as lf:
                        boxes = [l.strip() for l in lf if l.strip()]

                item = {
                    "candidate_id": r["candidate_id"],
                    "image_path": Path(r["source_image"]),
                    "boxes": boxes,
                    "pool": r["pool"],
                    "class_id": r["class_id"],
                    "sha256": r["sha256"]
                }
                if r["split"] == "train":
                    train_positives.append(item)
                else:
                    val_positives.append(item)

    return train_positives, val_positives

def collect_v7_balanced_negatives(v1_test_hashes=None):
    """
    Collects exactly 84 certified background negatives (~14.5% negative ratio):
      1. 31 certified clean-road / hard-negative benchmark suite negatives (civicfix_v4)
      2. 13 mined hard negatives from EXP03 quarantine (excluding benchmark overlap)
      3. 40 clean asphalt frames from staged Plain/ (excluding review candidates and benchmark overlap)
    """
    negatives = []
    seen_hashes = set()
    holdout_h = PROTECTED_HASHES["HOLDOUT_IMAGE"][1]

    def add_if_valid(img_path, candidate_id, pool_name):
        if not img_path.exists():
            return False
        h = compute_sha256(img_path)
        if h in seen_hashes:
            return False
        if v1_test_hashes and h in v1_test_hashes:
            return False
        if h == holdout_h:
            return False
        negatives.append({
            "candidate_id": candidate_id,
            "image_path": img_path,
            "boxes": [], # 0-byte label
            "pool": pool_name,
            "class_id": -1,
            "sha256": h
        })
        seen_hashes.add(h)
        return True

    # 1. 31 Benchmark Negatives from civicfix_v4
    v4_manifest_path = EXP11_ROOT / "dataset" / "manifests" / "civicfix_v4_manifest.jsonl"
    if v4_manifest_path.exists():
        with open(v4_manifest_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r["class_id"] == -1:
                        src_p = Path(r["source_image"])
                        add_if_valid(src_p, f"BM_{r['candidate_id']}", "benchmark_false_alarm_suite")

    print(f"  + Added {len(negatives)} benchmark suite negatives (Target: 31).")
    assert len(negatives) == 31, f"Expected 31 benchmark negatives, got {len(negatives)}"

    # 2. 13 Mined Hard Negatives from exp03 quarantine
    exp03_hn_dir = REPO_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative"
    mined_count = 0
    if exp03_hn_dir.exists():
        for f in sorted(list(exp03_hn_dir.glob("*.jpg"))):
            if add_if_valid(f, f"HN_{f.stem}", "hard_negative_exp03"):
                mined_count += 1
                if mined_count >= 13:
                    break

    print(f"  + Added {mined_count} mined hard negatives (Target: 13).")
    assert mined_count == 13, f"Expected 13 mined hard negatives, got {mined_count}"

    # 3. 40 Clean Plain Asphalt frames from staged Plain/
    plain_dir = EXP11_ROOT / "acquisition" / "public_research" / "staged" / "Road_Anomaly_Detection" / "Plain"
    excluded_clean_names = {"93.jpeg", "95.jpg", "103.jpg", "104.jpg", "105.jpg", "106.jpg", "107.jpg", "108.jpg", "109.jpg", "110.jpg", "111.jpg"}

    plain_count = 0
    for pf in sorted(list(plain_dir.glob("*.*"))):
        if pf.name in excluded_clean_names:
            continue
        if add_if_valid(pf, f"CLEAN_ROAD_{pf.stem}", "clean_road_staged"):
            plain_count += 1
            if plain_count >= 40:
                break

    print(f"  + Added {plain_count} clean asphalt frames (Target: 40).")
    assert plain_count == 40, f"Expected 40 clean asphalt frames, got {plain_count}"
    assert len(negatives) == 84, f"Expected 84 total negatives, got {len(negatives)}"

    return negatives

def assemble_dataset_v7():
    print("=" * 80)
    print("=== CIVICFIX AI — EXP11 RUN 4 GOVERNED DATASET ASSEMBLY: civicfix_v7 ===")
    print("========================================================================")

    # Step 0: Security & Baseline Check
    verify_protected_assets()
    v1_test_hashes = collect_v1_test_hashes()
    print(f"[PRE-FLIGHT] Loaded {len(v1_test_hashes)} V1 test split hashes for leakage prevention.")

    # Step 1: Ingest Data Pools
    print("\n[INGESTION] Loading positive pools from civicfix_v5...")
    train_positives, val_positives = load_v5_positive_samples()
    all_positives = train_positives + val_positives
    print(f"  + Loaded {len(all_positives)} positive samples ({sum(len(p['boxes']) for p in all_positives)} boxes).")
    print(f"    - Train Positives: {len(train_positives)} | Val Positives: {len(val_positives)}")

    potholes = [p for p in all_positives if p["class_id"] == 0]
    garbages = [p for p in all_positives if p["class_id"] == 1]
    print(f"    - Pothole Images (Class 0): {len(potholes)} ({sum(len(p['boxes']) for p in potholes)} boxes)")
    print(f"    - Garbage Images (Class 1): {len(garbages)} ({sum(len(p['boxes']) for p in garbages)} boxes)")
    assert len(all_positives) == 494, f"Expected 494 positives, got {len(all_positives)}"

    print("\n[INGESTION] Collecting balanced background negative pool (84 images)...")
    negatives = collect_v7_balanced_negatives(v1_test_hashes=v1_test_hashes)
    print(f"  + Collected {len(negatives)} verified background negative images.")

    total_images = len(all_positives) + len(negatives)
    neg_ratio = len(negatives) / total_images
    print(f"\n[SUMMARY] Total Dataset Images: {total_images} | Background Negative Ratio: {neg_ratio:.2%}")
    assert total_images == 578, f"Expected 578 total images, got {total_images}"
    assert 0.14 <= neg_ratio <= 0.15, f"Negative ratio {neg_ratio:.2%} outside 14%-15% window!"

    # Step 2: Stratified Partitioning for Negatives (80% Train, 20% Val, seed=42)
    print("\n[SPLIT] Partitioning negatives (80/20, seed=42)...")
    rng = random.Random(42)
    neg_copy = list(negatives)
    rng.shuffle(neg_copy)
    n_train_neg = int(round(len(neg_copy) * 0.80)) # 67 train, 17 val
    neg_tr = neg_copy[:n_train_neg]
    neg_va = neg_copy[n_train_neg:]

    train_all = train_positives + neg_tr
    val_all = val_positives + neg_va

    print(f"  Train: {len(train_all)} images (Positives: {len(train_positives)}, Negatives: {len(neg_tr)})")
    print(f"  Val:   {len(val_all)} images (Positives: {len(val_positives)}, Negatives: {len(neg_va)})")
    assert len(train_all) == 462, f"Expected 462 train images, got {len(train_all)}"
    assert len(val_all) == 116, f"Expected 116 val images, got {len(val_all)}"

    # Step 3: Prepare Output Directories
    for split in ["train", "val"]:
        img_dir = DATASET_ROOT / split / "images"
        lbl_dir = DATASET_ROOT / split / "labels"
        if img_dir.exists():
            shutil.rmtree(img_dir)
        if lbl_dir.exists():
            shutil.rmtree(lbl_dir)
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

    manifest_dir = DATASET_ROOT / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)

    # Step 4: Write Images & Labels
    print("\n[EXPORT] Copying images and writing YOLO label files...")
    manifest_records = []
    seen_hashes_train = set()
    seen_hashes_val = set()

    for split_name, items in [("train", train_all), ("val", val_all)]:
        img_dir = DATASET_ROOT / split_name / "images"
        lbl_dir = DATASET_ROOT / split_name / "labels"
        seen_hashes = seen_hashes_train if split_name == "train" else seen_hashes_val

        for item in items:
            src_img = item["image_path"]
            ext = src_img.suffix.lower()
            dst_stem = f"v7_{split_name}_{item['candidate_id']}"
            dst_img = img_dir / f"{dst_stem}{ext}"
            dst_lbl = lbl_dir / f"{dst_stem}.txt"

            shutil.copy2(src_img, dst_img)
            img_hash = compute_sha256(dst_img)
            seen_hashes.add(img_hash)

            with open(dst_lbl, "w", encoding="utf-8") as f:
                for b in item["boxes"]:
                    f.write(f"{b}\n")

            manifest_records.append({
                "split": split_name,
                "candidate_id": item["candidate_id"],
                "pool": item["pool"],
                "class_id": item["class_id"],
                "box_count": len(item["boxes"]),
                "source_image": str(src_img),
                "dest_image": str(dst_img),
                "dest_label": str(dst_lbl),
                "sha256": img_hash
            })

    # Step 5: Verification & Zero-Leakage Asserts
    print("\n[AUDIT] Validating dataset integrity & leakage...")
    cross_leakage = seen_hashes_train.intersection(seen_hashes_val)
    if cross_leakage:
        raise ValueError(f"CRITICAL LEAKAGE: {len(cross_leakage)} overlapping images between train and val!")
    print("  + [PASS] Zero cross-split leakage (Train vs. Val: 0 overlapping hashes)")

    all_hashes = seen_hashes_train.union(seen_hashes_val)
    v1_leakage = all_hashes.intersection(v1_test_hashes)
    if v1_leakage:
        raise ValueError(f"CRITICAL LEAKAGE: {len(v1_leakage)} overlapping images with CivicFix_V1 test split!")
    print("  + [PASS] Zero historical test leakage (overlap with V1 test: 0)")

    holdout_h = PROTECTED_HASHES["HOLDOUT_IMAGE"][1]
    if holdout_h in all_hashes:
        raise ValueError("CRITICAL LEAKAGE: Permanent holdout real_pothole_001.jpg leaked into v7 dataset!")
    print("  + [PASS] Sealed holdout real_pothole_001.* completely isolated (0 instances)")

    # Step 6: Write Configuration File
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    yaml_path = CONFIGS_DIR / "civicfix_v7.yaml"
    yaml_content = (
        f"# CivicFix AI — civicfix_v7 Dataset Configuration\n"
        f"# EXP11 Run 4: Balanced 14.5% Negatives @ imgsz=800 High-Res Adaptation\n"
        f"path: C:/CivicFix_AI/EXP11_RealWorld_Domain_Adaptation/dataset_v7\n"
        f"train: train/images\n"
        f"val: val/images\n"
        f"test: null  # Evaluated on independent test suites\n\n"
        f"nc: 2\n"
        f"names:\n"
        f"  0: pothole\n"
        f"  1: garbage_overflow\n"
    )
    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)
    print(f"\n[CONFIG] Wrote dataset configuration to: {yaml_path}")

    # Step 7: Write Manifest & Audit Report
    manifest_path = manifest_dir / "civicfix_v7_manifest.jsonl"
    with open(manifest_path, "w", encoding="utf-8") as f:
        for r in manifest_records:
            f.write(json.dumps(r) + "\n")
    print(f"[MANIFEST] Wrote complete dataset manifest to: {manifest_path}")

    report_md_path = REPORTS_DIR / "EXP11_DATASET_V7_ASSEMBLY_REPORT.md"
    c0_train = sum(1 for r in manifest_records if r["split"] == "train" and r["class_id"] == 0)
    c0_val = sum(1 for r in manifest_records if r["split"] == "val" and r["class_id"] == 0)
    c1_train = sum(1 for r in manifest_records if r["split"] == "train" and r["class_id"] == 1)
    c1_val = sum(1 for r in manifest_records if r["split"] == "val" and r["class_id"] == 1)
    neg_train = sum(1 for r in manifest_records if r["split"] == "train" and r["class_id"] == -1)
    neg_val = sum(1 for r in manifest_records if r["split"] == "val" and r["class_id"] == -1)

    report_md = f"""# CIVICFIX AI — EXP11 DATASET ASSEMBLY AUDIT REPORT
## Dataset Release: `civicfix_v7` (Balanced 14.5% Verified Negatives @ High Resolution)

- **Total Images:** {len(manifest_records)} ({len(train_all)} Train, {len(val_all)} Val)
- **Background Negative Ratio:** {neg_ratio:.2%} ({len(negatives)} / {total_images})
- **Configuration:** `EXP11_RealWorld_Domain_Adaptation/configs/civicfix_v7.yaml`

| Metric / Pool | Train Split | Validation Split | Total Images |
| :--- | :---: | :---: | :---: |
| **Total Images** | **{len(train_all)}** | **{len(val_all)}** | **{len(manifest_records)}** |
| Pothole Images (Class 0) | {c0_train} | {c0_val} | {c0_train + c0_val} |
| Balanced Garbage Images (Class 1) | {c1_train} | {c1_val} | {c1_train + c1_val} |
| Background Negative Images | {neg_train} | {neg_val} | {neg_train + neg_val} |

---

### Ingestion Provenance & Negative Pool Breakdown
1. **Positive Images (494 total):**
   - 224 Real Indian Potholes (552 bounding boxes) from C5 Campaign & Road Anomaly
   - 120 Multi-Scale Potholes (156 bounding boxes) from EXP03 Clean
   - 150 Balanced Garbage Overflow (150 bounding boxes) from EXP03 Clean
2. **Background Negatives (84 total, 14.53% ratio):**
   - 31 Certified Benchmark Suite Negatives (Clean roads & mined hard negatives)
   - 13 Mined Hard Negatives (EXP03 targeted quarantine)
   - 40 Clean Plain Asphalt Scenes (`Plain/`, excluding 11 review-required candidates)

---

### Zero-Leakage & Governance Verification
- **Cross-Split Leakage:** 0 overlapping hashes between train and val.
- **Historical Test Split (`CivicFix_V1`):** 0 overlapping hashes against all 224 test images.
- **Sealed Holdout (`real_pothole_001.*`):** Strict cryptographic exclusion verified.
- **Protected Assets:** All 5 core baseline assets intact.
"""
    with open(report_md_path, "w", encoding="utf-8") as f:
        f.write(report_md)
    print(f"[REPORT] Wrote audit report to: {report_md_path}")

    # Final post-flight security check
    verify_protected_assets()
    print("\n[SUCCESS] civicfix_v7 dataset assembly complete!")

if __name__ == "__main__":
    assemble_dataset_v7()
