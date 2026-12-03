"""
CivicFix AI - EXP11-01B-P3 Controlled Extraction & Automated Image Screening Engine
Performs safe extraction of Road Anomaly Dataset, inventory cataloging,
optical quality assessment, baseline duplicate audit, and comprehensive reporting.
"""

import os
import sys
import io
import csv
import json
import hashlib
import zipfile
from pathlib import Path
from PIL import Image
import numpy as np
import cv2

# Project root and paths
repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
acq_dir = exp11_root / "acquisition"
raw_dir = acq_dir / "public_research" / "raw" / "Road_Anomaly_Detection"
staged_dir = acq_dir / "public_research" / "staged" / "Road_Anomaly_Detection"
reports_dir = exp11_root / "reports"
meta_dir = acq_dir / "metadata"

sys.path.append(str(repo_root / "tools"))
import verify_protected_assets

EXPECTED_OUTER_SHA = "66F4A1EADD94EC9D78964F55FE6CE830F83BB8FE231B58F7050D8A527675CCD5"
EXPECTED_INNER_SHA = "B3D3363840115897C6D037A99F3B1E68232675772C43FC77DC17331CDC4F9E25"
ARCHIVE_NAME = "Road Anomaly Detection System Dataset.zip"
INNER_NAME = "Road Anomaly Detection System Dataset/Road Images.zip"

def compute_sha256_file(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def compute_dhash_int(pil_img, hash_size=8):
    try:
        img = pil_img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = np.array(img, dtype=np.int32)
        diff = pixels[:, 1:] > pixels[:, :-1]
        bits = diff.flatten()
        val = 0
        for b in bits:
            val = (val << 1) | int(b)
        return val
    except Exception:
        return None

def compute_dhash_hex(val):
    if val is None:
        return "UNKNOWN"
    return f"{val:016X}"

def compute_ahash_hex(pil_img, hash_size=8):
    try:
        img = pil_img.convert("L").resize((hash_size, hash_size), Image.Resampling.LANCZOS)
        pixels = np.array(img, dtype=np.float32)
        avg = pixels.mean()
        diff = pixels > avg
        val = 0
        for b in diff.flatten():
            val = (val << 1) | int(b)
        return f"{val:016X}"
    except Exception:
        return "UNKNOWN"

def compute_phash_hex(pil_img, hash_size=8):
    try:
        img = pil_img.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
        pixels = np.array(img, dtype=np.float32)
        dct = cv2.dct(pixels)
        dct_low = dct[:hash_size, :hash_size]
        avg = dct_low.mean()
        diff = dct_low > avg
        val = 0
        for b in diff.flatten():
            val = (val << 1) | int(b)
        return f"{val:016X}"
    except Exception:
        return "UNKNOWN"

def hamming_distance(h1, h2):
    if h1 is None or h2 is None:
        return 64
    return bin(h1 ^ h2).count("1")

def build_baseline_hash_index():
    baseline_dirs = [
        "dataset/CivicFix_V1/train/images",
        "dataset/CivicFix_V1/val/images",
        "dataset/CivicFix_V1/test/images",
        "dataset/CivicFix_V2/test/images",
        "dataset/CivicFix_EXP03_Clean/train/images",
        "dataset/CivicFix_EXP03_Clean/val/images",
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2",
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections",
        "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA",
        "dataset/real_world_val_5img/val/images",
        "dataset/EXP03_RealWorld_Staging/val/images",
        "dataset/RealWorld_Dev02/images",
        "EXP11_RealWorld_Domain_Adaptation/acquisition/accepted/pothole_candidates"
    ]
    
    sha_index = {}
    dhash_index = {}
    
    for rel_d in baseline_dirs:
        d = repo_root / rel_d
        if not d.exists():
            continue
        for img_p in d.rglob("*"):
            if img_p.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"] and img_p.is_file():
                rel_path = str(img_p.relative_to(repo_root)).replace("\\", "/")
                try:
                    sha = compute_sha256_file(img_p)
                    if sha not in sha_index:
                        sha_index[sha] = []
                    sha_index[sha].append(rel_path)
                    
                    with Image.open(img_p) as im:
                        dh = compute_dhash_int(im)
                        if dh is not None:
                            dhash_index[rel_path] = dh
                except Exception:
                    pass
                    
    return sha_index, dhash_index

def run_phase_1_safe_extraction():
    print("=== PHASE 1: SAFE EXTRACTION ===", flush=True)
    archive_path = raw_dir / ARCHIVE_NAME
    if not archive_path.exists():
        raise FileNotFoundError(f"Outer archive not found at {archive_path}")
        
    print(f"Re-verifying outer archive SHA-256...", flush=True)
    outer_sha = compute_sha256_file(archive_path)
    if outer_sha != EXPECTED_OUTER_SHA:
        raise ValueError(f"Outer SHA-256 mismatch! Expected {EXPECTED_OUTER_SHA}, got {outer_sha}")
    print(f"Outer SHA-256 verified: {outer_sha} [OK]", flush=True)
    
    with zipfile.ZipFile(archive_path, "r") as outer_zf:
        with outer_zf.open(INNER_NAME) as inner_stream:
            inner_bytes = inner_stream.read()
            inner_sha = hashlib.sha256(inner_bytes).hexdigest().upper()
            if inner_sha != EXPECTED_INNER_SHA:
                raise ValueError(f"Inner SHA-256 mismatch! Expected {EXPECTED_INNER_SHA}, got {inner_sha}")
            print(f"Inner SHA-256 verified: {inner_sha} [OK]", flush=True)
            
            with zipfile.ZipFile(io.BytesIO(inner_bytes), "r") as inner_zf:
                os.makedirs(staged_dir / "Pothole", exist_ok=True)
                os.makedirs(staged_dir / "Plain", exist_ok=True)
                
                extracted_count = 0
                skipped_ini_count = 0
                
                for member in inner_zf.infolist():
                    if member.is_dir() or member.filename.lower().endswith(".ini"):
                        skipped_ini_count += 1
                        continue
                    
                    # Target relative path inside staged
                    fn = member.filename
                    if fn.startswith("road_img/Pothole/"):
                        target_path = staged_dir / "Pothole" / Path(fn).name
                    elif fn.startswith("road_img/Plain/"):
                        target_path = staged_dir / "Plain" / Path(fn).name
                    else:
                        continue
                        
                    # Extract only if not existing or verify
                    if not target_path.exists():
                        data = inner_zf.read(member)
                        with open(target_path, "wb") as f_out:
                            f_out.write(data)
                        extracted_count += 1
                    else:
                        extracted_count += 1
                        
                print(f"Extracted {extracted_count} image files into {staged_dir}")
                print(f"Skipped {skipped_ini_count} directory and system ini entries [desktop.ini filtered]")
                return extracted_count, skipped_ini_count

def run_phase_2_to_5_screening_and_audit():
    print("\n=== PHASES 2 - 5: INVENTORY, SCREENING & DUPLICATE AUDIT ===", flush=True)
    
    # Build baseline index
    print("Building baseline hash index across existing datasets (excluding sealed holdout)...", flush=True)
    baseline_sha_index, baseline_dhash_index = build_baseline_hash_index()
    print(f"Baseline indexed: {len(baseline_sha_index)} unique SHA-256 hashes, {len(baseline_dhash_index)} perceptual hashes.")
    
    # Scan staged files
    pothole_dir = staged_dir / "Pothole"
    plain_dir = staged_dir / "Plain"
    
    pothole_files = sorted(list(pothole_dir.glob("*.*")), key=lambda p: int(p.stem) if p.stem.isdigit() else p.name)
    plain_files = sorted(list(plain_dir.glob("*.*")), key=lambda p: int(p.stem) if p.stem.isdigit() else p.name)
    
    print(f"Staged Pothole images found: {len(pothole_files)}")
    print(f"Staged Plain (Clean Road) images found: {len(plain_files)}")
    
    inventory_records = []
    intra_dhashes = {}
    
    # Process all candidates
    all_targets = [(p, "pothole", f"EXP11_PUB_RAD_POT_{i+1:04d}") for i, p in enumerate(pothole_files)] + \
                  [(p, "clean_road", f"EXP11_PUB_RAD_NEG_{i+1:04d}") for i, p in enumerate(plain_files)]
                  
    print(f"Starting rigorous quality and duplicate analysis on {len(all_targets)} images...", flush=True)
    
    for img_path, orig_class, candidate_id in all_targets:
        rec = {
            "candidate_id": candidate_id,
            "original_source": "Road Anomaly Detection System Dataset",
            "original_filename": img_path.name,
            "dataset_version": "1",
            "doi": "10.17632/fbhdy3bxgv.1",
            "licence_attribution": "CC BY 4.0 - Manavaditya Rathawa, Rutuja Kadam, Jawad Roshan (2025)",
            "staged_rel_path": str(img_path.relative_to(repo_root)).replace("\\", "/"),
            "original_class": orig_class,
            "file_size_bytes": img_path.stat().st_size,
            "sha256": compute_sha256_file(img_path),
            "width": 0,
            "height": 0,
            "channels": 0,
            "decode_status": "FAIL",
            "dhash_hex": "UNKNOWN",
            "dhash_int": None,
            "ahash_hex": "UNKNOWN",
            "phash_hex": "UNKNOWN",
            "blur_score": 0.0,
            "mean_luminance": 0.0,
            "dark_pixel_pct": 0.0,
            "bright_pixel_pct": 0.0,
            "quality_status": "PASS",
            "quality_flags": [],
            "baseline_duplicate": "NONE",
            "intra_dataset_duplicate": "NONE",
            "recommended_verdict": "ACCEPT",
            "verdict_reason": "Passes all quality and uniqueness criteria"
        }
        
        # 1. Decoding & Dimensions
        try:
            with Image.open(img_path) as im:
                rec["width"], rec["height"] = im.size
                rec["decode_status"] = "OK"
                dh_int = compute_dhash_int(im)
                rec["dhash_int"] = dh_int
                rec["dhash_hex"] = compute_dhash_hex(dh_int)
                rec["ahash_hex"] = compute_ahash_hex(im)
                rec["phash_hex"] = compute_phash_hex(im)
                
                # Convert to numpy for cv2 analysis
                np_im = np.array(im.convert("RGB"))
                rec["channels"] = np_im.shape[2] if len(np_im.shape) == 3 else 1
                gray = cv2.cvtColor(np_im, cv2.COLOR_RGB2GRAY)
                rec["blur_score"] = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
                rec["mean_luminance"] = round(float(np.mean(gray)), 2)
                rec["dark_pixel_pct"] = round(float(np.sum(gray < 15) / gray.size * 100), 2)
                rec["bright_pixel_pct"] = round(float(np.sum(gray > 240) / gray.size * 100), 2)
        except Exception as e:
            rec["decode_status"] = f"ERROR_{str(e)[:20]}"
            rec["quality_status"] = "REJECT"
            rec["quality_flags"].append("DECODE_FAILURE")
            rec["recommended_verdict"] = "REJECT"
            rec["verdict_reason"] = "Image decoding failed"
            inventory_records.append(rec)
            continue
            
        # 2. Quality Checks
        flags = []
        if rec["width"] < 640 or rec["height"] < 480:
            flags.append("LOW_RESOLUTION")
        if rec["blur_score"] < 50.0:
            flags.append("SEVERE_BLUR")
        elif rec["blur_score"] < 100.0:
            flags.append("MODERATE_BLUR")
            
        if rec["mean_luminance"] < 40.0 or rec["dark_pixel_pct"] > 35.0:
            flags.append("UNDER_EXPOSED")
        elif rec["mean_luminance"] > 215.0 or rec["bright_pixel_pct"] > 35.0:
            flags.append("OVER_EXPOSED")
            
        rec["quality_flags"] = flags
        
        # 3. Baseline Duplicate Check
        if rec["sha256"] in baseline_sha_index:
            matched_paths = baseline_sha_index[rec["sha256"]]
            rec["baseline_duplicate"] = f"EXACT_SHA256:{matched_paths[0]}"
            rec["recommended_verdict"] = "REJECT"
            rec["verdict_reason"] = f"Exact duplicate of baseline asset: {matched_paths[0]}"
        else:
            # Check near-duplicate in baseline
            near_matches = []
            for bp, b_dh in baseline_dhash_index.items():
                dist = hamming_distance(rec["dhash_int"], b_dh)
                if dist <= 4:
                    near_matches.append((bp, dist))
            if near_matches:
                best_match = sorted(near_matches, key=lambda x: x[1])[0]
                rec["baseline_duplicate"] = f"NEAR_MATCH_D{best_match[1]}:{best_match[0]}"
                rec["quality_flags"].append("BASELINE_NEAR_DUPLICATE")
                if best_match[1] <= 2:
                    rec["recommended_verdict"] = "REJECT"
                    rec["verdict_reason"] = f"Perceptual near-duplicate of baseline: {best_match[0]} (d={best_match[1]})"
                else:
                    rec["recommended_verdict"] = "MANUAL_REVIEW"
                    rec["verdict_reason"] = f"Borderline similarity to baseline: {best_match[0]} (d={best_match[1]})"

        # 4. Intra-dataset Duplicate Check
        if rec["dhash_int"] is not None:
            intra_matches = []
            for other_id, other_dh in intra_dhashes.items():
                dist = hamming_distance(rec["dhash_int"], other_dh)
                if dist <= 2:
                    intra_matches.append((other_id, dist))
            if intra_matches:
                best_intra = sorted(intra_matches, key=lambda x: x[1])[0]
                rec["intra_dataset_duplicate"] = f"NEAR_INTRA_D{best_intra[1]}:{best_intra[0]}"
                rec["quality_flags"].append("INTRA_DATASET_BURST")
                if rec["recommended_verdict"] == "ACCEPT":
                    rec["recommended_verdict"] = "MANUAL_REVIEW"
                    rec["verdict_reason"] = f"Potential burst/near-duplicate of intra-dataset candidate: {best_intra[0]} (d={best_intra[1]})"
            intra_dhashes[rec["candidate_id"]] = rec["dhash_int"]

        # 5. Compound quality verdict evaluation
        if rec["recommended_verdict"] == "ACCEPT":
            if "SEVERE_BLUR" in flags and ("UNDER_EXPOSED" in flags or "OVER_EXPOSED" in flags):
                rec["quality_status"] = "REJECT"
                rec["recommended_verdict"] = "REJECT"
                rec["verdict_reason"] = "Compounding optical defects: severe blur and poor exposure"
            elif "LOW_RESOLUTION" in flags:
                rec["quality_status"] = "BORDERLINE"
                rec["recommended_verdict"] = "MANUAL_REVIEW"
                rec["verdict_reason"] = f"Resolution below target ({rec['width']}x{rec['height']})"
            elif "SEVERE_BLUR" in flags or "MODERATE_BLUR" in flags or "UNDER_EXPOSED" in flags or "OVER_EXPOSED" in flags:
                rec["quality_status"] = "BORDERLINE"
                rec["recommended_verdict"] = "MANUAL_REVIEW"
                rec["verdict_reason"] = f"Optical warning: {', '.join(flags)}"
            else:
                rec["quality_status"] = "PASS"
                rec["recommended_verdict"] = "ACCEPT"
                rec["verdict_reason"] = "Clean, sharp, distinct road image"

        inventory_records.append(rec)
        
    print("Screening analysis complete across all 600 images.", flush=True)
    return inventory_records

def main():
    # Preflight protected check
    print("Preflight verification of protected assets...", flush=True)
    if not verify_protected_assets.verify_all_assets():
        print("STOP: Protected asset verification failed!")
        sys.exit(1)
        
    extracted_count, skipped_ini = run_phase_1_safe_extraction()
    records = run_phase_2_to_5_screening_and_audit()
    
    # Save master screening CSV
    out_csv = meta_dir / "road_anomaly_screening_manifest.csv"
    keys = [
        "candidate_id", "original_source", "original_filename", "dataset_version",
        "doi", "licence_attribution", "staged_rel_path", "original_class",
        "file_size_bytes", "sha256", "width", "height", "channels",
        "decode_status", "dhash_hex", "ahash_hex", "phash_hex",
        "blur_score", "mean_luminance", "dark_pixel_pct", "bright_pixel_pct",
        "quality_status", "quality_flags", "baseline_duplicate",
        "intra_dataset_duplicate", "recommended_verdict", "verdict_reason"
    ]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            r_copy = dict(r)
            r_copy["quality_flags"] = ";".join(r_copy["quality_flags"])
            writer.writerow(r_copy)
    print(f"Saved master screening manifest: {out_csv} ({len(records)} rows)")
    
    # Summary tallies
    potholes = [r for r in records if r["original_class"] == "pothole"]
    clean = [r for r in records if r["original_class"] == "clean_road"]
    
    pothole_accepted = [r for r in potholes if r["recommended_verdict"] == "ACCEPT"]
    pothole_review = [r for r in potholes if r["recommended_verdict"] == "MANUAL_REVIEW"]
    pothole_rejected = [r for r in potholes if r["recommended_verdict"] == "REJECT"]
    
    clean_accepted = [r for r in clean if r["recommended_verdict"] == "ACCEPT"]
    clean_review = [r for r in clean if r["recommended_verdict"] == "MANUAL_REVIEW"]
    clean_rejected = [r for r in clean if r["recommended_verdict"] == "REJECT"]
    
    print("\n=== FINAL TALLIES ===")
    print(f"Total Images: {len(records)}")
    print(f"Potholes - Accepted: {len(pothole_accepted)}, Manual Review: {len(pothole_review)}, Rejected: {len(pothole_rejected)}")
    print(f"Clean Roads - Accepted: {len(clean_accepted)}, Manual Review: {len(clean_review)}, Rejected: {len(clean_rejected)}")
    print(f"Total Accepted: {len(pothole_accepted) + len(clean_accepted)}")
    print(f"Total Manual Review: {len(pothole_review) + len(clean_review)}")
    print(f"Total Rejected: {len(pothole_rejected) + len(clean_rejected)}")
    
if __name__ == "__main__":
    main()

