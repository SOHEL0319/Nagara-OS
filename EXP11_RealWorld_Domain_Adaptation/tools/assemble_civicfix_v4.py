"""
CivicFix AI — EXP11 Real-World Domain Adaptation
Governed Dataset Assembly Engine: civicfix_v4
=============================================
Combines:
  1. 85 Real Indian Street / Road Anomaly pothole images (163 boxes, class 0)
     extracted from C5 Label Studio campaign (label_studio_data_real/label_studio.sqlite3)
  2. Balanced garbage_overflow images (class 1) from dataset/CivicFix_EXP03_Clean
  3. Clean road scenes + mined hard negatives (0-byte labels, 10-15% background ratio)
Enforces:
  - Zero leakage against CivicFix_V1 test split (224 images)
  - Zero leakage against sealed holdout (real_pothole_001.*)
  - Zero cross-split leakage (train vs val, 80/20 stratified split)
  - Checksum immutability on protected assets
"""

import os
import sys
import json
import shutil
import sqlite3
import hashlib
import random
from pathlib import Path
from collections import Counter, defaultdict

REPO_ROOT = Path("C:/CivicFix_AI").resolve()
EXP11_ROOT = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation"
DATASET_ROOT = EXP11_ROOT / "dataset"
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

def extract_c5_annotations():
    """Extracts 85 tasks and 163 boxes directly from C5 SQLite DB."""
    db_path = REPO_ROOT / "label_studio_data_real" / "label_studio.sqlite3"
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row

    query = """
        SELECT 
            t.id AS task_id,
            t.data AS task_data_json,
            c.result AS completion_result_json,
            c.completed_by_id
        FROM task t
        LEFT JOIN task_completion c ON c.task_id = t.id
        WHERE t.project_id = 1
        ORDER BY t.id ASC
    """
    rows = conn.execute(query).fetchall()
    conn.close()

    tasks = []
    for r in rows:
        raw_data = json.loads(r["task_data_json"]) if r["task_data_json"] else {}
        img_val = raw_data.get("image", "")
        # Extract candidate_id
        import re
        m = re.search(r"(EXP11_PUB_[A-Z0-9_]+)", img_val)
        cand_id = m.group(1) if m else f"TASK_{r['task_id']:04d}"
        
        boxes = []
        raw_result = json.loads(r["completion_result_json"]) if r["completion_result_json"] else []
        for item in raw_result:
            val = item.get("value", {})
            if "x" in val and "y" in val and "width" in val and "height" in val:
                x_pct = float(val["x"])
                y_pct = float(val["y"])
                w_pct = float(val["width"])
                h_pct = float(val["height"])
                
                xc = (x_pct + w_pct / 2.0) / 100.0
                yc = (y_pct + h_pct / 2.0) / 100.0
                w = w_pct / 100.0
                h = h_pct / 100.0
                
                # YOLO format: class 0
                boxes.append(f"0 {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}")

        img_path = EXP11_ROOT / "annotation" / "phase9" / "images" / f"{cand_id}.jpg"
        if not img_path.exists():
            raise FileNotFoundError(f"Phase 9 image missing: {img_path}")

        tasks.append({
            "task_id": r["task_id"],
            "candidate_id": cand_id,
            "image_path": img_path,
            "boxes": boxes,
            "pool": "real_pothole",
            "class_id": 0
        })

    return tasks

def collect_v1_test_hashes():
    v1_test_dir = REPO_ROOT / "dataset" / "CivicFix_V1" / "test" / "images"
    v1_hashes = set()
    for f in v1_test_dir.glob("*.*"):
        v1_hashes.add(compute_sha256(f))
    return v1_hashes

def collect_garbage_overflow_samples(target_count=130, v1_test_hashes=None):
    """Collects clean class 1 garbage samples from CivicFix_EXP03_Clean."""
    clean_dir = REPO_ROOT / "dataset" / "CivicFix_EXP03_Clean"
    train_img_dir = clean_dir / "train" / "images"
    train_lbl_dir = clean_dir / "train" / "labels"

    garbage_samples = []
    # Deterministic sorting
    lbl_files = sorted(list(train_lbl_dir.glob("*.txt")))

    for lbl_path in lbl_files:
        stem = lbl_path.stem
        # find matching image
        img_candidates = list(train_img_dir.glob(f"{stem}.*"))
        if not img_candidates:
            continue
        img_path = img_candidates[0]

        # Read lines
        with open(lbl_path, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]

        if not lines:
            continue

        # Check if contains ONLY class 1
        is_pure_garbage = all(l.startswith("1 ") for l in lines)
        if not is_pure_garbage:
            continue

        # Check hash against V1 test and holdout
        img_hash = compute_sha256(img_path)
        if v1_test_hashes and img_hash in v1_test_hashes:
            continue
        if img_hash == PROTECTED_HASHES["HOLDOUT_IMAGE"][1]:
            continue

        garbage_samples.append({
            "candidate_id": stem,
            "image_path": img_path,
            "boxes": lines,
            "pool": "clean_garbage",
            "class_id": 1,
            "sha256": img_hash
        })

        if len(garbage_samples) >= target_count:
            break

    return garbage_samples

def collect_negative_samples(target_count=31, v1_test_hashes=None):
    """Collects certified clean-road scenes and mined hard negatives."""
    negatives = []
    seen_hashes = set()

    # 1. Primary Mined Hard Negative from hard_negatives/images
    hn_primary = REPO_ROOT / "hard_negatives" / "images" / "HN-1791178840-947925.webp"
    if hn_primary.exists():
        h = compute_sha256(hn_primary)
        if not (v1_test_hashes and h in v1_test_hashes) and h != PROTECTED_HASHES["HOLDOUT_IMAGE"][1]:
            negatives.append({
                "candidate_id": "HN_1791178840_947925",
                "image_path": hn_primary,
                "boxes": [], # 0-byte label
                "pool": "hard_negative_mined",
                "class_id": -1,
                "sha256": h
            })
            seen_hashes.add(h)

    # 2. Mined hard negatives from real_world_data/exp03_targeted/quarantine/hard_negative
    exp03_hn_dir = REPO_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative"
    if exp03_hn_dir.exists():
        for hn_file in sorted(list(exp03_hn_dir.glob("*.jpg"))):
            h = compute_sha256(hn_file)
            if h in seen_hashes or (v1_test_hashes and h in v1_test_hashes) or h == PROTECTED_HASHES["HOLDOUT_IMAGE"][1]:
                continue
            negatives.append({
                "candidate_id": f"HN_{hn_file.stem}",
                "image_path": hn_file,
                "boxes": [],
                "pool": "hard_negative_exp03",
                "class_id": -1,
                "sha256": h
            })
            seen_hashes.add(h)
            if len(negatives) >= 6:  # Take top 5 from this pool
                break

    # 3. Approved clean road scenes from staged Plain/
    plain_dir = EXP11_ROOT / "acquisition" / "public_research" / "staged" / "Road_Anomaly_Detection" / "Plain"
    # Exclude 11 review-required clean road candidates
    excluded_clean_names = {"93.jpeg", "95.jpg", "103.jpg", "104.jpg", "105.jpg", "106.jpg", "107.jpg", "108.jpg", "109.jpg", "110.jpg", "111.jpg"}
    
    plain_files = sorted(list(plain_dir.glob("*.*")))
    for pf in plain_files:
        if pf.name in excluded_clean_names:
            continue
        h = compute_sha256(pf)
        if h in seen_hashes or (v1_test_hashes and h in v1_test_hashes) or h == PROTECTED_HASHES["HOLDOUT_IMAGE"][1]:
            continue
        negatives.append({
            "candidate_id": f"CLEAN_ROAD_{pf.stem}",
            "image_path": pf,
            "boxes": [],
            "pool": "clean_road_staged",
            "class_id": -1,
            "sha256": h
        })
        seen_hashes.add(h)
        if len(negatives) >= target_count:
            break

    return negatives

def assemble_dataset():
    print("=" * 80)
    print("=== CIVICFIX AI — EXP11 GOVERNED DATASET ASSEMBLY: civicfix_v4 ===")
    print("==================================================================")
    
    # Step 0: Verify initial protected baseline
    verify_protected_assets()
    v1_test_hashes = collect_v1_test_hashes()
    print(f"[PRE-FLIGHT] Loaded {len(v1_test_hashes)} V1 test split hashes for leakage prevention.")

    # Step 1: Collect Pools
    print("\n[INGESTION] Collecting data pools...")
    pothole_tasks = extract_c5_annotations()
    print(f"  + Pool A (Real Indian Potholes): {len(pothole_tasks)} images, "
          f"{sum(len(t['boxes']) for t in pothole_tasks)} bounding boxes.")

    garbage_tasks = collect_garbage_overflow_samples(target_count=130, v1_test_hashes=v1_test_hashes)
    print(f"  + Pool B (Balanced Garbage):     {len(garbage_tasks)} images, "
          f"{sum(len(t['boxes']) for t in garbage_tasks)} bounding boxes.")

    negative_tasks = collect_negative_samples(target_count=31, v1_test_hashes=v1_test_hashes)
    print(f"  + Pool C (Background Negatives): {len(negative_tasks)} images (0 boxes).")

    total_images = len(pothole_tasks) + len(garbage_tasks) + len(negative_tasks)
    neg_ratio = len(negative_tasks) / total_images
    print(f"\n[SUMMARY] Total Candidates: {total_images} | Background Negative Ratio: {neg_ratio:.1%}")
    assert 0.10 <= neg_ratio <= 0.15, f"Background ratio {neg_ratio:.1%} outside 10%-15% window!"

    # Step 2: Stratified Partitioning (80% Train, 20% Val)
    print("\n[SPLIT] Executing 80/20 stratified partitioning (seed=42)...")
    rng = random.Random(42)

    def split_pool(pool, train_ratio=0.80):
        pool_copy = list(pool)
        rng.shuffle(pool_copy)
        n_train = int(round(len(pool_copy) * train_ratio))
        return pool_copy[:n_train], pool_copy[n_train:]

    p_train, p_val = split_pool(pothole_tasks, 0.80)
    g_train, g_val = split_pool(garbage_tasks, 0.80)
    n_train, n_val = split_pool(negative_tasks, 0.80)

    train_all = p_train + g_train + n_train
    val_all = p_val + g_val + n_val

    print(f"  Train: {len(train_all)} images (Pothole: {len(p_train)}, Garbage: {len(g_train)}, Neg: {len(n_train)})")
    print(f"  Val:   {len(val_all)} images (Pothole: {len(p_val)}, Garbage: {len(g_val)}, Neg: {len(n_val)})")

    # Step 3: Clear and Prepare Dataset Output Directories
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

    # Step 4: Write Images, Labels, and Build Manifest
    print("\n[EXPORT] Writing images and normalized YOLO label files...")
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
            dst_stem = f"v4_{split_name}_{item['candidate_id']}"
            dst_img = img_dir / f"{dst_stem}{ext}"
            dst_lbl = lbl_dir / f"{dst_stem}.txt"

            # Copy image
            shutil.copy2(src_img, dst_img)
            img_hash = compute_sha256(dst_img)
            seen_hashes.add(img_hash)

            # Write label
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
    print("\n[AUDIT] Running zero-leakage and provenance audit...")
    # 1. Train vs Val intersection
    cross_leakage = seen_hashes_train.intersection(seen_hashes_val)
    if cross_leakage:
        raise ValueError(f"CRITICAL LEAKAGE: {len(cross_leakage)} images overlap between train and val!")
    print("  + [PASS] Zero cross-split leakage (Train vs Val: 0 overlapping hashes)")

    # 2. V1 Test split intersection
    all_hashes = seen_hashes_train.union(seen_hashes_val)
    v1_leakage = all_hashes.intersection(v1_test_hashes)
    if v1_leakage:
        raise ValueError(f"CRITICAL LEAKAGE: {len(v1_leakage)} images overlap with CivicFix_V1 test split!")
    print("  + [PASS] Zero historical test leakage (overlap with V1 test: 0)")

    # 3. Permanent Holdout check
    holdout_h = PROTECTED_HASHES["HOLDOUT_IMAGE"][1]
    if holdout_h in all_hashes:
        raise ValueError("CRITICAL LEAKAGE: Permanent holdout real_pothole_001.jpg leaked into v4 dataset!")
    print("  + [PASS] Sealed holdout real_pothole_001.* completely isolated (0 instances)")

    # Step 6: Write YAML Configuration
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    yaml_path = CONFIGS_DIR / "civicfix_v4.yaml"
    yaml_content = (
        f"# CivicFix AI — civicfix_v4 Dataset Configuration\n"
        f"# Real-World Domain Adaptation Transfer Learning\n"
        f"path: C:/CivicFix_AI/EXP11_RealWorld_Domain_Adaptation/dataset\n"
        f"train: train/images\n"
        f"val: val/images\n"
        f"test: null  # Canonical historical test evaluated independently\n\n"
        f"nc: 2\n"
        f"names:\n"
        f"  0: pothole\n"
        f"  1: garbage_overflow\n"
    )
    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)
    print(f"\n[CONFIG] Wrote dataset configuration to: {yaml_path}")

    # Step 7: Write Manifest & Audit Report
    manifest_path = manifest_dir / "civicfix_v4_manifest.jsonl"
    with open(manifest_path, "w", encoding="utf-8") as f:
        for r in manifest_records:
            f.write(json.dumps(r) + "\n")
    print(f"[MANIFEST] Wrote complete dataset manifest to: {manifest_path}")

    # Compute class box tallies
    c0_train_boxes = sum(r["box_count"] for r in manifest_records if r["split"] == "train" and r["class_id"] == 0)
    c1_train_boxes = sum(r["box_count"] for r in manifest_records if r["split"] == "train" and r["class_id"] == 1)
    c0_val_boxes = sum(r["box_count"] for r in manifest_records if r["split"] == "val" and r["class_id"] == 0)
    c1_val_boxes = sum(r["box_count"] for r in manifest_records if r["split"] == "val" and r["class_id"] == 1)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_md_path = REPORTS_DIR / "EXP11_DATASET_V4_ASSEMBLY_REPORT.md"
    report_md = f"""# CIVICFIX AI — EXP11 DATASET ASSEMBLY AUDIT REPORT
## Dataset Release: `civicfix_v4` (Real-World Domain Adaptation)

- **Execution Date:** {json.dumps(manifest_records[0] if manifest_records else {})[:10]}
- **Configuration File:** `EXP11_RealWorld_Domain_Adaptation/configs/civicfix_v4.yaml`
- **Dataset Storage Directory:** `EXP11_RealWorld_Domain_Adaptation/dataset/`
- **Total Images:** {len(manifest_records)} ({len(train_all)} Train, {len(val_all)} Val)
- **Background Negative Ratio:** {neg_ratio:.1%} ({len(negative_tasks)} / {total_images})

---

### 1. Partition & Instance Breakdown

| Metric | Train Split | Validation Split | Total |
| :--- | :---: | :---: | :---: |
| **Total Images** | **{len(train_all)}** | **{len(val_all)}** | **{len(manifest_records)}** |
| Real Pothole Images (Class 0) | {len(p_train)} | {len(p_val)} | {len(pothole_tasks)} |
| Balanced Garbage Images (Class 1) | {len(g_train)} | {len(g_val)} | {len(garbage_tasks)} |
| Background Negative Images | {len(n_train)} | {len(n_val)} | {len(negative_tasks)} |
| **Class 0 Bounding Boxes (Pothole)** | **{c0_train_boxes}** | **{c0_val_boxes}** | **{c0_train_boxes + c0_val_boxes}** |
| **Class 1 Bounding Boxes (Garbage)** | **{c1_train_boxes}** | **{c1_val_boxes}** | **{c1_train_boxes + c1_val_boxes}** |

---

### 2. Zero-Leakage & Governance Verification

- **Cross-Split Leakage (Train vs Val):** 0 overlapping SHA-256 hashes (100% Isolated).
- **Historical Test Split Leakage (`CivicFix_V1`):** 0 overlapping SHA-256 hashes against all 224 test images.
- **Sealed Holdout Protection (`real_pothole_001.*`):** Strict cryptographic exclusion verified.
- **Protected Baselines:** Checksums on `civicfix.db`, `atmakur_demo.db`, `best.pt`, and `real_pothole_001.*` 100% invariant.
"""
    with open(report_md_path, "w", encoding="utf-8") as f:
        f.write(report_md)
    print(f"[REPORT] Wrote audit report to: {report_md_path}")

    # Final post-flight security check
    verify_protected_assets()
    print("\n[SUCCESS] civicfix_v4 dataset assembly and governance verification complete!")

if __name__ == "__main__":
    assemble_dataset()
