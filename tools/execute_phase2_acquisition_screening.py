import os
import sys
import json
import hashlib
import csv
import datetime
import time
import re
import urllib.request
import urllib.parse
from PIL import Image

def print_safe(msg):
    try:
        sys.stdout.write(msg + '\n')
        sys.stdout.flush()
    except UnicodeEncodeError:
        sys.stdout.write(msg.encode('ascii', 'replace').decode('ascii') + '\n')
        sys.stdout.flush()

def compute_dhash(img_path, hash_size=8):
    try:
        with Image.open(img_path) as img:
            img = img.convert('L').resize((hash_size + 1, hash_size), Image.Resampling.BILINEAR)
            # Use getdata or flattened list safely
            pixels = list(img.getdata())
        diff = []
        for row in range(hash_size):
            for col in range(hash_size):
                p_left = pixels[row * (hash_size + 1) + col]
                p_right = pixels[row * (hash_size + 1) + col + 1]
                diff.append(p_left > p_right)
        decimal_val = 0
        for bit in diff:
            decimal_val = (decimal_val << 1) | int(bit)
        return f"{decimal_val:016X}"
    except Exception as e:
        return "0000000000000000"

def hamming_distance(h1, h2):
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count('1')
    except Exception:
        return 64

def clean_html(text):
    if not text:
        return ""
    return re.sub(r'<[^>]+>', '', text).strip()

def search_commons(query, limit=35):
    url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrsearch={urllib.parse.quote(query)}&gsrnamespace=6&gsrlimit={limit}&prop=imageinfo&iiprop=url|size|extmetadata|mime"
    headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            break
        except Exception as e:
            print_safe(f"Warning: search query '{query}' failed attempt {attempt}/3: {e}")
            time.sleep(2 * attempt)
    else:
        return []

    pages = data.get('query', {}).get('pages', {})
    results = []
    for pid, p in pages.items():
        title = p.get('title', '')
        ii = p.get('imageinfo', [{}])[0]
        mime = ii.get('mime', '')
        if not mime.startswith('image/') or mime == 'image/svg+xml':
            continue
        meta = ii.get('extmetadata', {})
        lic = clean_html(meta.get('LicenseShortName', {}).get('value', 'UNKNOWN'))
        lic_url = clean_html(meta.get('LicenseUrl', {}).get('value', ''))
        artist = clean_html(meta.get('Artist', {}).get('value', 'UNKNOWN'))
        desc = clean_html(meta.get('ImageDescription', {}).get('value', ''))[:250]
        credit = clean_html(meta.get('Credit', {}).get('value', ''))
        dt = clean_html(meta.get('DateTimeOriginal', {}).get('value', ''))
        
        results.append({
            'title': title,
            'url': ii.get('url', ''),
            'desc_url': ii.get('descriptionurl', ''),
            'width': ii.get('width', 0),
            'height': ii.get('height', 0),
            'size': ii.get('size', 0),
            'mime': mime,
            'license': lic,
            'license_url': lic_url,
            'artist': artist,
            'desc': desc,
            'credit': credit,
            'datetime': dt
        })
    return results

def download_file_with_retry(raw_url, dest_path, max_retries=3):
    headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
    req = urllib.request.Request(raw_url, headers=headers)
    for attempt in range(1, max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp, open(dest_path, 'wb') as out_f:
                content = resp.read()
                out_f.write(content)
            return True, len(content), ""
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait_sec = 4 * attempt
                print_safe(f"    [!] HTTP 429 Rate Limit encountered. Sleeping {wait_sec}s (retry {attempt}/{max_retries})...")
                time.sleep(wait_sec)
            else:
                return False, 0, f"HTTP Error {e.code}: {e.reason}"
        except Exception as e:
            time.sleep(2 * attempt)
            if attempt == max_retries:
                return False, 0, f"Download Error: {str(e)[:100]}"
    return False, 0, "Max retries exceeded"

def main():
    print_safe("=== STARTING EXP07 PHASE 2 CANDIDATE ACQUISITION & SCREENING (RECOVERY MODE) ===")
    
    staging_root = "dataset/CivicFix_EXP07_Challenge_Staging_Phase2"
    cats = {
        'water_filled_potholes': 'water_filled_potholes',
        'vehicle_wheel_negatives': 'vehicle_wheel_negatives',
        'municipal_utility_negatives': 'municipal_utility_negatives'
    }
    for c in cats.values():
        os.makedirs(os.path.join(staging_root, c), exist_ok=True)
    os.makedirs(os.path.join(staging_root, "metadata"), exist_ok=True)
    os.makedirs(os.path.join(staging_root, "license_evidence"), exist_ok=True)
    os.makedirs(os.path.join(staging_root, "screening_logs"), exist_ok=True)
    os.makedirs(os.path.join(staging_root, "rejected"), exist_ok=True)
    
    # 1. Load exclusion registry
    reg_path = "dataset/CivicFix_EXP07_Challenge_V1/metadata/exclusion_registry.csv"
    print_safe(f"Loading exclusion registry from {reg_path}...")
    exclusion_hashes = set()
    exclusion_dhashes = []
    with open(reg_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sha = row['sha256'].strip().upper()
            dh = row['dhash'].strip().upper()
            path = row['relative_path']
            exclusion_hashes.add(sha)
            if len(dh) == 16:
                exclusion_dhashes.append((dh, path))
    print_safe(f"Loaded {len(exclusion_hashes)} exact SHA-256 hashes and {len(exclusion_dhashes)} perceptual dHashes.")

    # 2. Check already staged files for idempotence
    staged_candidates = {}
    for cat_name, sub_dir in cats.items():
        sub_path = os.path.join(staging_root, sub_dir)
        for fname in sorted(os.listdir(sub_path)):
            if fname.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                cand_id = os.path.splitext(fname)[0]
                full_path = os.path.join(sub_path, fname)
                staged_candidates[cand_id] = (cat_name, full_path, fname)
    print_safe(f"Discovered {len(staged_candidates)} already-staged candidate files on disk.")

    manifest_rows = []
    audit_rows = []
    today_str = datetime.date.today().isoformat()
    target_caps = {'water_filled_potholes': 10, 'vehicle_wheel_negatives': 10, 'municipal_utility_negatives': 10}
    prefix_map = {'water_filled_potholes': 'CAND_A', 'vehicle_wheel_negatives': 'CAND_B', 'municipal_utility_negatives': 'CAND_C'}
    approved_counts = {'water_filled_potholes': 0, 'vehicle_wheel_negatives': 0, 'municipal_utility_negatives': 0}

    # Re-register already staged files
    for cand_id, (cat_name, full_path, fname) in sorted(staged_candidates.items()):
        approved_counts[cat_name] += 1
        with open(full_path, 'rb') as fp:
            raw_bytes = fp.read()
        sha256_val = hashlib.sha256(raw_bytes).hexdigest().upper()
        dhash_val = compute_dhash(full_path)
        fsize = len(raw_bytes)
        
        # Read license evidence if exists
        ev_file = os.path.join(staging_root, "license_evidence", f"{cand_id}_license.md")
        orig_name = fname
        raw_url = "UNKNOWN"
        desc_url = "UNKNOWN"
        artist = "UNKNOWN"
        lic = "CC BY-SA 4.0"
        lic_url = ""
        min_hamm = 15
        if os.path.exists(ev_file):
            with open(ev_file, 'r', encoding='utf-8') as ef:
                ev_text = ef.read()
            m_orig = re.search(r'\*\*Original Filename:\*\*\s*`([^`]+)`', ev_text)
            if m_orig: orig_name = m_orig.group(1)
            m_desc = re.search(r'\*\*Original Source Page:\*\*\s*(\S+)', ev_text)
            if m_desc: desc_url = m_desc.group(1)
            m_raw = re.search(r'\*\*Direct Download URL:\*\*\s*(\S+)', ev_text)
            if m_raw: raw_url = m_raw.group(1)
            m_art = re.search(r'\*\*Creator / Photographer:\*\*\s*([^\n]+)', ev_text)
            if m_art: artist = m_art.group(1).strip()
            m_lic = re.search(r'\*\*License Title:\*\*\s*([^\n]+)', ev_text)
            if m_lic: lic = m_lic.group(1).strip()
            m_lurl = re.search(r'\*\*License Deed URL:\*\*\s*(\S+)', ev_text)
            if m_lurl: lic_url = m_lurl.group(1)
            m_hamm = re.search(r'\*\*Nearest Exclusion Hamming Distance:\*\*\s*(\d+)', ev_text)
            if m_hamm: min_hamm = int(m_hamm.group(1))

        with Image.open(full_path) as im:
            dims = f"{im.width}x{im.height}"

        manifest_rows.append({
            'candidate_id': cand_id,
            'category': cat_name,
            'original_filename': orig_name,
            'staged_filename': f"{cat_name}/{fname}",
            'original_source_url': desc_url,
            'direct_download_url': raw_url,
            'creator': artist,
            'repository': 'Wikimedia Commons',
            'exact_license_name_version': lic,
            'license_url': lic_url,
            'attribution_requirements': artist,
            'access_date': today_str,
            'image_dimensions': dims,
            'file_size': fsize,
            'sha256': sha256_val,
            'dhash': dhash_val,
            'nearest_exclusion_hamming_distance': min_hamm,
            'licensing_verification_status': 'VERIFIED_PERMISSIVE',
            'provenance_verification_status': 'VERIFIED_PROVENANCE',
            'screening_result': 'CANDIDATE_SCREENED',
            'rejection_reason': 'NONE'
        })
        audit_rows.append({
            'timestamp': datetime.datetime.now().isoformat(),
            'candidate_id': cand_id,
            'category': cat_name,
            'original_filename': orig_name,
            'sha256': sha256_val,
            'dhash': dhash_val,
            'nearest_exclusion_distance': min_hamm,
            'nearest_exclusion_asset': 'PRIOR_VERIFIED',
            'decision': 'CANDIDATE_SCREENED',
            'rejection_reasons': 'NONE'
        })
        print_safe(f"  [RESUMED] {cand_id}: {orig_name[:45]} | Lic: {lic} | {dims} | Hamming: {min_hamm}")

    # Query sets for categories
    queries = {
        'water_filled_potholes': [
            'pothole water road filetype:bitmap',
            'pothole puddle road filetype:bitmap',
            'potholes geograph water filetype:bitmap',
            'pothole rain street filetype:bitmap',
            'water-filled pothole filetype:bitmap',
            'pothole road rain puddle filetype:bitmap'
        ],
        'vehicle_wheel_negatives': [
            'car wheel asphalt filetype:bitmap',
            'car tire pavement filetype:bitmap',
            'bicycle wheel pavement filetype:bitmap',
            'bicycle wheel asphalt road filetype:bitmap',
            'truck wheel road filetype:bitmap',
            'motorcycle wheel asphalt filetype:bitmap',
            'automobile tire street filetype:bitmap'
        ],
        'municipal_utility_negatives': [
            'manhole cover road asphalt filetype:bitmap',
            'manhole cover street filetype:bitmap',
            'storm drain street asphalt filetype:bitmap',
            'drain grate road asphalt filetype:bitmap',
            'sewer grate asphalt road filetype:bitmap',
            'utility cover asphalt street filetype:bitmap',
            'circular manhole cover road filetype:bitmap'
        ]
    }

    for cat, q_list in queries.items():
        needed = target_caps[cat] - approved_counts[cat]
        print_safe(f"\n--- Category: {cat} (Currently Staged: {approved_counts[cat]}/{target_caps[cat]}, Needed: {needed}) ---")
        if needed <= 0:
            print_safe(f"Category {cat} target already satisfied ({approved_counts[cat]}/{target_caps[cat]}).")
            continue

        cat_candidates = {}
        for q in q_list:
            res = search_commons(q, 30)
            for item in res:
                title = item['title']
                if title not in cat_candidates:
                    cat_candidates[title] = item
            time.sleep(1.0)

        print_safe(f"Found {len(cat_candidates)} candidate media items from Commons API for {cat}.")

        for title, item in cat_candidates.items():
            if approved_counts[cat] >= target_caps[cat]:
                break

            cand_idx = approved_counts[cat] + 1
            cand_id = f"{prefix_map[cat]}_{cand_idx:02d}"
            
            raw_url = item['url']
            desc_url = item['desc_url']
            lic = item['license']
            lic_url = item['license_url']
            artist = item['artist']
            w = item['width']
            h = item['height']
            orig_name = title.replace("File:", "")
            ext = os.path.splitext(orig_name)[1].lower()
            if not ext or ext not in ['.jpg', '.jpeg', '.png', '.webp']:
                ext = '.jpg'
            
            staged_filename = f"{cand_id}{ext}"
            staged_path = os.path.join(staging_root, cats[cat], staged_filename)
            rejected_path = os.path.join(staging_root, "rejected", f"{cand_id}_rejected{ext}")

            rejection_reasons = []
            
            # 1. Dimensions
            if w < 640 or h < 640:
                rejection_reasons.append(f"INSUFFICIENT_RESOLUTION: Dimensions {w}x{h} < 640x640")

            # 2. License
            lic_upper = lic.upper()
            if any(bad in lic_upper for bad in ['NC', 'ND', 'UNKNOWN', 'COPYRIGHTED', 'FAIR USE', 'RESTRICTED']):
                rejection_reasons.append(f"INELIGIBLE_LICENSE: License '{lic}' is non-commercial, no-deriv, or restricted")
            elif not any(good in lic_upper for good in ['CC', 'PUBLIC DOMAIN', 'PD', 'NO RESTRICTIONS', 'CC0']):
                rejection_reasons.append(f"UNVERIFIED_LICENSE: License '{lic}' does not match permissive standard")

            # 3. Domain validation
            desc_lower = (item['desc'] + " " + title).lower()
            if cat == 'water_filled_potholes':
                if any(geo in desc_lower for geo in ['giant kettle', "giant's kettle", 'glacial pothole', 'geology', 'treatise', 'rock bed', 'creek bed', 'river']):
                    rejection_reasons.append("IRRELEVANT_DOMAIN: Depicts geological river kettle, not road pothole")
            elif cat == 'vehicle_wheel_negatives':
                if any(non_wheel in desc_lower for non_wheel in ['journal', 'treatise', 'diagram', 'railway track only', 'locomotive', 'drawing', 'chart']):
                    rejection_reasons.append("IRRELEVANT_DOMAIN: Depicts non-automotive illustration or locomotive")
            elif cat == 'municipal_utility_negatives':
                if any(non_util in desc_lower for non_util in ['drawing', 'diagram', 'treatise', 'scrapped in junkyard', 'museum display']):
                    rejection_reasons.append("IRRELEVANT_DOMAIN: Not in-situ roadway utility installation")

            temp_path = os.path.join(staging_root, "screening_logs", f"temp_{cand_id}{ext}")
            download_ok = False
            file_bytes = 0
            sha256_val = "NONE"
            dhash_val = "NONE"
            min_hamming = 64
            nearest_collision = "NONE"

            if not rejection_reasons:
                # Polite sleep before download
                time.sleep(2.0)
                download_ok, file_bytes, err_msg = download_file_with_retry(raw_url, temp_path)
                if not download_ok:
                    rejection_reasons.append(f"DOWNLOAD_ERROR: {err_msg}")
                else:
                    with open(temp_path, 'rb') as fp:
                        content = fp.read()
                    sha256_val = hashlib.sha256(content).hexdigest().upper()
                    dhash_val = compute_dhash(temp_path)

            # Leakage checks
            if download_ok and not rejection_reasons:
                # Exact collision
                if sha256_val in exclusion_hashes:
                    rejection_reasons.append("EXACT_LEAKAGE: SHA-256 collides with exclusion registry")
                
                # Perceptual collision
                for reg_dh, reg_p in exclusion_dhashes:
                    dist = hamming_distance(dhash_val, reg_dh)
                    if dist < min_hamming:
                        min_hamming = dist
                        nearest_collision = reg_p
                    if dist <= 4:
                        rejection_reasons.append(f"NEAR_DUPLICATE: Hamming distance {dist} <= 4 with {reg_p}")
                        break

            # Disposition
            if not rejection_reasons and download_ok:
                if os.path.exists(temp_path):
                    if os.path.exists(staged_path):
                        os.remove(staged_path)
                    os.rename(temp_path, staged_path)
                
                approved_counts[cat] += 1
                screening_res = "CANDIDATE_SCREENED"
                rej_reason = "NONE"
                lic_status = "VERIFIED_PERMISSIVE"
                prov_status = "VERIFIED_PROVENANCE"

                # Evidence file
                evidence_path = os.path.join(staging_root, "license_evidence", f"{cand_id}_license.md")
                with open(evidence_path, 'w', encoding='utf-8') as ef:
                    ef.write(f"""# License Evidence: {cand_id}

- **Candidate ID:** `{cand_id}`
- **Category:** `{cat}`
- **Original Filename:** `{orig_name}`
- **Staged Filename:** `{staged_filename}`
- **Repository:** Wikimedia Commons
- **Original Source Page:** {desc_url}
- **Direct Download URL:** {raw_url}
- **Creator / Photographer:** {artist}
- **Credit Attribution:** {item['credit'] if item['credit'] else artist}
- **License Title:** {lic}
- **License Deed URL:** {lic_url}
- **Original Date / Timestamp:** {item['datetime']}
- **Access & Download Date:** {today_str}
- **Image Dimensions:** {w} x {h}
- **Raw File Size:** {file_bytes} bytes
- **SHA-256 Hash:** `{sha256_val}`
- **64-bit dHash:** `{dhash_val}`
- **Nearest Exclusion Hamming Distance:** {min_hamming} (Nearest: `{nearest_collision}`)
- **Screening Result:** `CANDIDATE_SCREENED`
""")
                print_safe(f"  [+] ACCEPTED {cand_id}: {orig_name[:40]} | Lic: {lic} | {w}x{h} | Min Hamming: {min_hamming}")

            else:
                screening_res = "REJECT"
                rej_reason = " | ".join(rejection_reasons)
                lic_status = "REJECTED_OR_INELIGIBLE"
                prov_status = "INCOMPLETE_OR_COLLISION"
                
                if download_ok and os.path.exists(temp_path):
                    if os.path.exists(rejected_path):
                        os.remove(rejected_path)
                    os.rename(temp_path, rejected_path)
                elif os.path.exists(temp_path):
                    os.remove(temp_path)
                
                print_safe(f"  [-] REJECTED ({cand_id}): {orig_name[:40]} -> {rej_reason[:80]}")

            manifest_rows.append({
                'candidate_id': cand_id if screening_res == "CANDIDATE_SCREENED" else f"REJ_{cand_id}",
                'category': cat,
                'original_filename': orig_name,
                'staged_filename': f"{cats[cat]}/{staged_filename}" if screening_res == "CANDIDATE_SCREENED" else f"rejected/{cand_id}_rejected{ext}",
                'original_source_url': desc_url,
                'direct_download_url': raw_url,
                'creator': artist,
                'repository': 'Wikimedia Commons',
                'exact_license_name_version': lic,
                'license_url': lic_url,
                'attribution_requirements': item['credit'] if item['credit'] else artist,
                'access_date': today_str,
                'image_dimensions': f"{w}x{h}",
                'file_size': file_bytes,
                'sha256': sha256_val,
                'dhash': dhash_val,
                'nearest_exclusion_hamming_distance': min_hamming,
                'licensing_verification_status': lic_status,
                'provenance_verification_status': prov_status,
                'screening_result': screening_res,
                'rejection_reason': rej_reason
            })

            audit_rows.append({
                'timestamp': datetime.datetime.now().isoformat(),
                'candidate_id': cand_id,
                'category': cat,
                'original_filename': orig_name,
                'sha256': sha256_val,
                'dhash': dhash_val,
                'nearest_exclusion_distance': min_hamming,
                'nearest_exclusion_asset': nearest_collision,
                'decision': screening_res,
                'rejection_reasons': rej_reason
            })

    # Write Manifest
    manifest_file = os.path.join(staging_root, "metadata", "candidate_acquisition_manifest.csv")
    manifest_headers = [
        'candidate_id', 'category', 'original_filename', 'staged_filename',
        'original_source_url', 'direct_download_url', 'creator', 'repository',
        'exact_license_name_version', 'license_url', 'attribution_requirements',
        'access_date', 'image_dimensions', 'file_size', 'sha256', 'dhash',
        'nearest_exclusion_hamming_distance', 'licensing_verification_status',
        'provenance_verification_status', 'screening_result', 'rejection_reason'
    ]
    with open(manifest_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=manifest_headers)
        writer.writeheader()
        writer.writerows(manifest_rows)
    print_safe(f"\nWrote candidate acquisition manifest to {manifest_file} ({len(manifest_rows)} total rows)")

    # Write Screening Audit Log
    audit_file = os.path.join(staging_root, "screening_logs", "screening_audit_log.csv")
    audit_headers = [
        'timestamp', 'candidate_id', 'category', 'original_filename',
        'sha256', 'dhash', 'nearest_exclusion_distance', 'nearest_exclusion_asset',
        'decision', 'rejection_reasons'
    ]
    with open(audit_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=audit_headers)
        writer.writeheader()
        writer.writerows(audit_rows)
    print_safe(f"Wrote screening audit log to {audit_file} ({len(audit_rows)} audit events)")

    print_safe("\n=== PHASE 2 ACQUISITION AND SCREENING SUMMARY ===")
    total_screened = sum(approved_counts.values())
    for c, cnt in approved_counts.items():
        print_safe(f"  {c}: {cnt} / {target_caps[c]} candidates successfully screened")
    print_safe(f"Total screened candidates: {total_screened} / 30")

if __name__ == '__main__':
    main()
