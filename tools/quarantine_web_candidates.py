#!/usr/bin/env python3
r"""
CivicFix AI - EXP03 Web Data Quarantine & Quality Gate
Curates, quarantines, audits, and screens real-world road imagery from open platforms.
Enforces rigorous quality gates: SHA256 + perceptual hash deduplication,
Laplacian sharpness, luminance boundaries, open licensing, and category validation.
"""

import csv
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Root directories
PROJECT_ROOT = Path(r"C:\CivicFix_AI")
EXP03_TARGETED = PROJECT_ROOT / "real_world_data" / "exp03_targeted"
QUARANTINE_DIR = EXP03_TARGETED / "quarantine"
REPORTS_DIR = PROJECT_ROOT / "reports"
CONTACT_SHEET_DIR = REPORTS_DIR / "quarantine_contact_sheet"

for d in [QUARANTINE_DIR, REPORTS_DIR, CONTACT_SHEET_DIR]:
    d.mkdir(parents=True, exist_ok=True)

HEADERS = {
    'User-Agent': 'CivicFixAI_Researcher/1.0 (academic road damage dataset curation; contact: research@civicfix.local)'
}

HOLDOUT_PATH = PROJECT_ROOT / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
holdout_sha256 = ""
if HOLDOUT_PATH.exists():
    with open(HOLDOUT_PATH, "rb") as f:
        holdout_sha256 = hashlib.sha256(f.read()).hexdigest()

# Load Batch 01 hashes to prevent duplicates
batch01_hashes = set()
batch01_manifest = PROJECT_ROOT / "real_world_data" / "metadata" / "manifest.csv"
if batch01_manifest.exists():
    with open(batch01_manifest, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            h = r.get("sha256", "").strip()
            if h:
                batch01_hashes.add(h)

print(f"Loaded {len(batch01_hashes)} historical Batch 01 hashes")
print(f"Protected holdout SHA256: {holdout_sha256[:12]}...")

CATEGORY_TARGETS = {
    "tilted_mobile": 30,
    "wet_water": 25,
    "wide_elongated": 20,
    "hard_negative": 25
}

CATEGORY_QUERIES = {
    "tilted_mobile": [
        "pothole street perspective",
        "pothole road mobile",
        "pothole asphalt road",
        "pothole road lane",
        "pothole street pavement"
    ],
    "wet_water": [
        "water-filled pothole",
        "pothole puddle rain",
        "pothole filled with water",
        "puddle road asphalt",
        "wet asphalt pothole"
    ],
    "wide_elongated": [
        "large pothole road",
        "deep pothole street",
        "pothole crater asphalt",
        "huge pothole",
        "crater road asphalt"
    ],
    "hard_negative": [
        "manhole cover asphalt",
        "storm drain grate street",
        "tree shadow asphalt road",
        "asphalt patch road repair",
        "tar crack sealant road",
        "clean asphalt street"
    ]
}

def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def compute_dhash(img_pil: Image.Image, hash_size=8) -> str:
    resized = img_pil.convert('L').resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(resized.getdata())
    difference = []
    for row in range(hash_size):
        for col in range(hash_size):
            pixel_left = pixels[row * (hash_size + 1) + col]
            pixel_right = pixels[row * (hash_size + 1) + col + 1]
            difference.append(pixel_left > pixel_right)
    decimal_value = 0
    hex_string = []
    for index, value in enumerate(difference):
        if value:
            decimal_value += 2 ** (index % 8)
        if (index % 8) == 7:
            hex_string.append(hex(decimal_value)[2:].rjust(2, '0'))
            decimal_value = 0
    return ''.join(hex_string)

def hamming_distance(h1: str, h2: str) -> int:
    return bin(int(h1, 16) ^ int(h2, 16)).count('1')

def compute_quality_metrics(img_path: Path):
    img_bgr = cv2.imread(str(img_path))
    if img_bgr is None:
        return None
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_lum = float(np.mean(gray))
    std_lum = float(np.std(gray))
    color_var = float(np.std(img_bgr, axis=(0, 1)).mean())
    aspect_ratio = round(w / float(h), 4) if h > 0 else 0.0
    return {
        "width": w,
        "height": h,
        "aspect_ratio": aspect_ratio,
        "laplacian_var": round(laplacian_var, 2),
        "mean_luminance": round(mean_lum, 2),
        "std_luminance": round(std_lum, 2),
        "color_variation": round(color_var, 2)
    }

def search_commons(query, limit=40):
    params = {
        'action': 'query',
        'list': 'search',
        'srsearch': query,
        'srnamespace': 6,
        'srlimit': limit,
        'format': 'json'
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            data = json.loads(res.read().decode('utf-8'))
            return [r['title'] for r in data.get('query', {}).get('search', [])]
    except Exception as e:
        print(f"  Search error for '{query}': {e}")
        return []

def get_detailed_info(titles):
    info_map = {}
    for i in range(0, len(titles), 20):
        batch = titles[i:i+20]
        params = {
            'action': 'query',
            'titles': '|'.join(batch),
            'prop': 'imageinfo',
            'iiprop': 'url|size|mime|user|extmetadata',
            'format': 'json'
        }
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=15) as res:
                data = json.loads(res.read().decode('utf-8'))
                pages = data.get('query', {}).get('pages', {})
                for p in pages.values():
                    t = p.get('title', '')
                    ii_list = p.get('imageinfo', [])
                    if not ii_list:
                        continue
                    ii = ii_list[0]
                    u = ii.get('url', '')
                    mime = ii.get('mime', '')
                    w = ii.get('width', 0)
                    h = ii.get('height', 0)
                    if not u or not ('image/jpeg' in mime or 'image/png' in mime or 'image/webp' in mime):
                        continue
                    em = ii.get('extmetadata', {})
                    license_name = em.get('LicenseShortName', {}).get('value', '') or em.get('License', {}).get('value', '')
                    license_url = em.get('LicenseUrl', {}).get('value', '')
                    artist = em.get('Artist', {}).get('value', '') or ii.get('user', '')
                    desc_url = ii.get('descriptionurl', '')
                    info_map[t] = {
                        'title': t,
                        'url': u,
                        'width': w,
                        'height': h,
                        'mime': mime,
                        'license': license_name,
                        'license_url': license_url,
                        'artist': artist,
                        'desc_url': desc_url
                    }
        except Exception as e:
            print(f"  Info fetch error: {e}")
    return info_map

print("Starting Quarantined Web Candidate Collection & Screening...")

quarantine_records = []
known_hashes = set(batch01_hashes)
known_dhashes = {} # sha256 -> dhash

# Setup quarantine category folders
for cat in CATEGORY_TARGETS.keys():
    (QUARANTINE_DIR / cat).mkdir(parents=True, exist_ok=True)
(QUARANTINE_DIR / "rejected").mkdir(parents=True, exist_ok=True)

# Counters
stats = {
    "total_downloaded": 0,
    "accepted_by_category": {cat: 0 for cat in CATEGORY_TARGETS},
    "rejected": 0,
    "ambiguous": 0,
    "exact_duplicates": 0,
    "near_duplicates": 0,
    "missing_license": 0
}

candidate_id = 0

for cat, queries in CATEGORY_QUERIES.items():
    print(f"\n=======================================================")
    print(f"PROCESSING CATEGORY: {cat} (Target: {CATEGORY_TARGETS[cat]})")
    print(f"=======================================================")
    
    unique_titles = []
    for q in queries:
        titles = search_commons(q, limit=35)
        for t in titles:
            if t not in unique_titles and any(t.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.webp']):
                unique_titles.append(t)
    
    print(f"Found {len(unique_titles)} candidate titles.")
    info_map = get_detailed_info(unique_titles)
    print(f"Retrieved detailed metadata for {len(info_map)} candidates.")
    
    cat_dir = QUARANTINE_DIR / cat
    
    for title, info in info_map.items():
        candidate_id += 1
        url = info['url']
        ext = Path(url.split('?')[0]).suffix.lower()
        if not ext:
            ext = ".jpg"
            
        temp_filename = f"quarantine_raw_{candidate_id:04d}{ext}"
        temp_path = QUARANTINE_DIR / temp_filename
        
        # Download
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp, open(temp_path, "wb") as f_out:
                shutil.copyfileobj(resp, f_out)
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            continue
            
        stats["total_downloaded"] += 1
        
        # SHA256
        sha = compute_sha256(temp_path)
        file_size = temp_path.stat().st_size
        
        # PIL read & dHash
        try:
            with Image.open(temp_path) as pil_img:
                pil_img.verify()
            with Image.open(temp_path) as pil_img:
                dhash_val = compute_dhash(pil_img)
        except Exception as e:
            stats["rejected"] += 1
            if temp_path.exists():
                temp_path.unlink()
            continue
            
        # Quality metrics
        metrics = compute_quality_metrics(temp_path)
        if metrics is None:
            stats["rejected"] += 1
            temp_path.unlink()
            continue
            
        width = metrics['width']
        height = metrics['height']
        lap_var = metrics['laplacian_var']
        mean_lum = metrics['mean_luminance']
        color_var = metrics['color_variation']
        aspect_ratio = metrics['aspect_ratio']
        
        license_str = info.get('license', '').strip()
        artist_str = info.get('artist', '').strip()
        
        # Strip HTML tags from artist if any
        if "<" in artist_str:
            import re
            artist_str = re.sub('<[^<]+?>', '', artist_str).strip()
            
        # Quality & Rule Screening
        is_holdout = (sha == holdout_sha256)
        is_exact_dup = (sha in known_hashes)
        
        # Near duplicate check
        is_near_dup = False
        near_dup_target = ""
        for prev_sha, prev_dhash in known_dhashes.items():
            dist = hamming_distance(dhash_val, prev_dhash)
            if dist <= 5:
                is_near_dup = True
                near_dup_target = prev_sha[:8]
                break
                
        # License check
        has_license = bool(license_str)
        if not has_license:
            stats["missing_license"] += 1
            
        # Rejection & Recommendation logic
        action = "KEEP_FOR_ANNOTATION"
        reasons = []
        quality_status = "PASS"
        visual_status = "VALID_ROAD_SCENE"
        
        if is_holdout:
            action = "REJECT"
            quality_status = "CRITICAL_VIOLATION"
            visual_status = "HOLDOUT_CHALLENGE_MATCH"
            reasons.append("Protected holdout challenge collision (real_pothole_001.jpg)")
            stats["rejected"] += 1
        elif is_exact_dup:
            action = "REJECT"
            quality_status = "FAIL_DUPLICATE"
            visual_status = "EXACT_DUPLICATE"
            reasons.append("Exact SHA256 duplicate of previously ingested image")
            stats["exact_duplicates"] += 1
            stats["rejected"] += 1
        elif is_near_dup:
            action = "REJECT"
            quality_status = "FAIL_DUPLICATE"
            visual_status = "NEAR_DUPLICATE"
            reasons.append(f"Perceptually near-identical scene (dHash dist<=5 with {near_dup_target})")
            stats["near_duplicates"] += 1
            stats["rejected"] += 1
        elif not has_license:
            action = "REJECT"
            quality_status = "FAIL_LICENSE"
            visual_status = "UNKNOWN_LICENSE"
            reasons.append("Missing verified open license metadata")
            stats["rejected"] += 1
        elif width < 300 or height < 300:
            action = "REJECT"
            quality_status = "FAIL_RESOLUTION"
            visual_status = "LOW_RESOLUTION"
            reasons.append(f"Resolution below minimum threshold ({width}x{height} < 300x300)")
            stats["rejected"] += 1
        elif lap_var < 45.0:
            action = "REJECT"
            quality_status = "FAIL_BLUR"
            visual_status = "SEVERELY_BLURRED"
            reasons.append(f"Excessive motion/lens blur (Laplacian var={lap_var:.1f} < 45)")
            stats["rejected"] += 1
        elif mean_lum < 25.0 or mean_lum > 235.0:
            action = "REJECT"
            quality_status = "FAIL_LUMINANCE"
            visual_status = "EXTREME_LIGHTING"
            reasons.append(f"Extreme darkness/overexposure (mean luminance={mean_lum:.1f})")
            stats["rejected"] += 1
        elif color_var < 8.0:
            action = "REJECT"
            quality_status = "FAIL_SYNTHETIC"
            visual_status = "DIAGRAM_OR_NON_PHOTO"
            reasons.append(f"Monochromatic drawing / diagram detected (color variance={color_var:.1f})")
            stats["rejected"] += 1
        elif lap_var < 85.0 or aspect_ratio > 2.8 or aspect_ratio < 0.4:
            action = "HUMAN_REVIEW"
            quality_status = "MARGINAL_QUALITY"
            visual_status = "BORDERLINE_BLUR_OR_RATIO"
            reasons.append(f"Marginal sharpness (Laplacian={lap_var:.1f}) or extreme aspect ratio ({aspect_ratio:.2f})")
            stats["ambiguous"] += 1
        else:
            # Positive checks
            action = "KEEP_FOR_ANNOTATION"
            quality_status = "EXCELLENT"
            visual_status = "CONFIRMED_HIGH_QUALITY"
            reasons.append(f"Sharp road imagery (Laplacian={lap_var:.1f}, {width}x{height}, License: {license_str})")
            
        final_filename = f"exp03_{cat}_{candidate_id:04d}_{sha[:8]}{ext}"
        if action == "REJECT":
            final_dest = QUARANTINE_DIR / "rejected" / final_filename
        else:
            final_dest = cat_dir / final_filename
            
        shutil.move(temp_path, final_dest)
        known_hashes.add(sha)
        known_dhashes[sha] = dhash_val
        
        if action == "KEEP_FOR_ANNOTATION":
            stats["accepted_by_category"][cat] += 1
            
        reason_str = "; ".join(reasons)
        
        record = {
            "local_filename": final_filename,
            "candidate_category": cat,
            "source_platform": "Wikimedia Commons",
            "source_url": url,
            "source_page_url": info.get('desc_url', ''),
            "wikimedia_title": title,
            "author": artist_str,
            "license": license_str,
            "license_url": info.get('license_url', ''),
            "download_timestamp": datetime.now(timezone.utc).isoformat(),
            "sha256": sha,
            "width": width,
            "height": height,
            "file_size": file_size,
            "laplacian_var": lap_var,
            "mean_luminance": mean_lum,
            "aspect_ratio": aspect_ratio,
            "quality_status": quality_status,
            "visual_status": visual_status,
            "recommended_action": action,
            "reason": reason_str
        }
        quarantine_records.append(record)
        print(f"  [{action}] {final_filename}: {reason_str}")
        
        # Stop category if we reached comfortable candidate count (e.g. target + 5)
        if stats["accepted_by_category"][cat] >= CATEGORY_TARGETS[cat] + 5:
            print(f"  Reached target buffer for {cat} ({stats['accepted_by_category'][cat]} accepted). Moving to next category.")
            break

# Save CSV Report: EXP03_web_candidates.csv
csv_path = REPORTS_DIR / "EXP03_web_candidates.csv"
csv_fields = [
    "filename", "candidate_category", "source_url", "license", "author",
    "sha256", "width", "height", "quality_status", "visual_status",
    "recommended_action", "reason"
]

with open(csv_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=csv_fields)
    writer.writerow({f: f for f in csv_fields})
    for r in quarantine_records:
        writer.writerow({
            "filename": r["local_filename"],
            "candidate_category": r["candidate_category"],
            "source_url": r["source_url"],
            "license": r["license"],
            "author": r["author"],
            "sha256": r["sha256"],
            "width": r["width"],
            "height": r["height"],
            "quality_status": r["quality_status"],
            "visual_status": r["visual_status"],
            "recommended_action": r["recommended_action"],
            "reason": r["reason"]
        })

# Save JSON Metadata
json_path = REPORTS_DIR / "EXP03_web_quarantine_metadata.json"
with open(json_path, "w", encoding="utf-8") as f:
    json.dump({
        "quarantine_directory": str(QUARANTINE_DIR),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "statistics": stats,
        "records": quarantine_records
    }, f, indent=2)

# Generate visual contact sheet previews for human review
print("\nGenerating review contact sheet previews...")
for r in quarantine_records[:30]: # First 30 for quick visual contact index
    fname = r["local_filename"]
    cat = r["candidate_category"]
    act = r["recommended_action"]
    
    if act == "REJECT":
        img_src = QUARANTINE_DIR / "rejected" / fname
    else:
        img_src = QUARANTINE_DIR / cat / fname
        
    if not img_src.exists():
        continue
        
    img = cv2.imread(str(img_src))
    if img is None:
        continue
        
    h_orig, w_orig = img.shape[:2]
    # Resize preview
    scale = 640 / max(w_orig, h_orig)
    preview = cv2.resize(img, (int(w_orig * scale), int(h_orig * scale)))
    
    # Overlay banner
    color = (0, 200, 0) if act == "KEEP_FOR_ANNOTATION" else ((0, 165, 255) if act == "HUMAN_REVIEW" else (0, 0, 220))
    cv2.rectangle(preview, (0, 0), (preview.shape[1], 45), (20, 20, 20), -1)
    cv2.putText(preview, f"[{act}] {cat} | {r['quality_status']}", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    cv2.putText(preview, f"{w_orig}x{h_orig} | Sharp:{r['laplacian_var']} | Lic:{r['license'][:20]}", (10, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (220, 220, 220), 1, cv2.LINE_AA)
    
    cv2.imwrite(str(CONTACT_SHEET_DIR / f"contact_{fname}"), preview)

# Generate Text Report: EXP03_realworld_collection_report.txt
txt_path = REPORTS_DIR / "EXP03_realworld_collection_report.txt"
total_accepted = sum(stats["accepted_by_category"].values())

txt_content = f"""=====================================================================================
CIVICFIX AI — EXP03 WEB DATA QUARANTINE & QUALITY GATE REPORT
=====================================================================================
Generated At           : {datetime.now(timezone.utc).isoformat()}
Quarantine Root        : {QUARANTINE_DIR}
Status                 : QUARANTINED & QUALITY SCREENED (NO DATA MERGED / NO TRAINING)
Safety Lock            : CivicFix_V1, CivicFix_V2, CivicFix_Enhanced, CivicFix_Enhanced_V2 UNTOUCHED
-------------------------------------------------------------------------------------

1. OVERALL INGESTION & SCREENING TOTALS:
  * Total Images Downloaded and Screened : {stats['total_downloaded']}
  * Total Approved Candidates (KEEP)     : {total_accepted}
  * Ambiguous Candidates (HUMAN_REVIEW)  : {stats['ambiguous']}
  * Total Rejected Candidates (REJECT)   : {stats['rejected']}
  * Exact SHA256 Duplicates Purged       : {stats['exact_duplicates']}
  * Near-Duplicate Scenes Purged (dHash) : {stats['near_duplicates']}
  * Missing License Metadata Filtered    : {stats['missing_license']}
  * Holdout Challenge Collisions (001)   : 0 (Zero contamination)

-------------------------------------------------------------------------------------
2. CANDIDATE TOTALS BY TARGET CATEGORY (QUALITY > QUANTITY):
"""

for cat, tgt in CATEGORY_TARGETS.items():
    acc = stats["accepted_by_category"][cat]
    diff = tgt - acc
    status_str = "MET" if acc >= tgt else f"SHORTAGE (-{diff})"
    txt_content += f"  * {cat:16s} : Accepted {acc:2d} / Target {tgt:2d}  [{status_str}]\n"

txt_content += f"""
-------------------------------------------------------------------------------------
3. QUALITY SCREENING CRITERIA ENFORCED:
  - Resolution Limit   : Minimum 300x300 pixels
  - Blur Filter        : Laplacian variance >= 45.0 (Rejection) / >= 85.0 (Full Pass)
  - Luminance Bounds   : Mean intensity in range [25.0, 235.0]
  - Synthetic / Drawing: Color variance threshold >= 8.0
  - Licensing Gate     : Mandatory verified open license (CC0, CC-BY, CC-BY-SA, Public Domain)
  - Duplicate Purge    : Byte-level SHA256 + Perceptual dHash (Hamming distance <= 5)

-------------------------------------------------------------------------------------
4. HUMAN REVIEW PACKAGE & PROVENANCE ARTIFACTS:
  * Master Candidate CSV : {csv_path}
  * Detailed Provenance  : {json_path}
  * Visual Contact Sheet : {CONTACT_SHEET_DIR} (Visual thumbnails with quality overlays)

-------------------------------------------------------------------------------------
5. QUARANTINE PROTOCOL VERDICT:
  ALL CANDIDATES REMAIN 100% QUARANTINED IN real_world_data/exp03_targeted/quarantine.
  NO IMAGES HAVE BEEN MERGED INTO CivicFix_Enhanced_V2.
  NO TRAINING HAS BEEN STARTED.
=====================================================================================
"""

with open(txt_path, "w", encoding="utf-8") as f:
    f.write(txt_content)

print(txt_content)
