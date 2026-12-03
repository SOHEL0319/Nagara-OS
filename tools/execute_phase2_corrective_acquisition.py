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
from pathlib import Path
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

def search_commons(query, limit=40):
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
        artist = clean_html(meta.get('Artist', {}).get('value', ''))
        desc = clean_html(meta.get('ImageDescription', {}).get('value', ''))[:350]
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
    print_safe("=== STARTING EXP07 PHASE 2 CORRECTIVE ACQUISITION & SCREENING ===")
    
    root = Path("c:/CivicFix_AI")
    staging_root = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
    
    cats = {
        'water_filled_potholes': 'water_filled_potholes',
        'vehicle_wheel_negatives': 'vehicle_wheel_negatives',
        'municipal_utility_negatives': 'municipal_utility_negatives'
    }
    
    for c in cats.values():
        (staging_root / c).mkdir(parents=True, exist_ok=True)
    (staging_root / "metadata").mkdir(parents=True, exist_ok=True)
    (staging_root / "license_evidence").mkdir(parents=True, exist_ok=True)
    (staging_root / "screening_logs").mkdir(parents=True, exist_ok=True)
    (staging_root / "rejected").mkdir(parents=True, exist_ok=True)
    
    # 1. Load exclusion registry
    reg_path = root / "dataset" / "CivicFix_EXP07_Challenge_V1" / "metadata" / "exclusion_registry.csv"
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
    print_safe(f"Loaded {len(exclusion_hashes)} exclusion SHA-256 hashes and {len(exclusion_dhashes)} perceptual dHashes.")

    # 2. Load previous 30 candidates to prevent any overlap or near-duplicates
    prev_manifest = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2" / "metadata" / "candidate_acquisition_manifest.csv"
    prev_hashes = set()
    prev_dhashes = []
    if prev_manifest.exists():
        with open(prev_manifest, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['screening_result'] == 'CANDIDATE_SCREENED':
                    sha = row['sha256'].strip().upper()
                    dh = row['dhash'].strip().upper()
                    cid = row['candidate_id']
                    prev_hashes.add(sha)
                    if len(dh) == 16:
                        prev_dhashes.append((dh, cid))
    print_safe(f"Loaded {len(prev_hashes)} hashes from Phase 2 original staged candidates.")

    # Targets: exactly 5 per category
    targets = {
        'water_filled_potholes': 5,
        'vehicle_wheel_negatives': 5,
        'municipal_utility_negatives': 5
    }
    
    prefix_map = {
        'water_filled_potholes': 'CORR_A',
        'vehicle_wheel_negatives': 'CORR_B',
        'municipal_utility_negatives': 'CORR_C'
    }

    # Targeted query definitions
    queries = {
        'water_filled_potholes': [
            'pothole puddle road asphalt filetype:bitmap',
            'pothole water street road filetype:bitmap',
            'water-filled pothole asphalt filetype:bitmap',
            'pothole puddle rain asphalt filetype:bitmap'
        ],
        'vehicle_wheel_negatives': [
            'bicycle wheel asphalt street filetype:bitmap',
            'bus wheel road asphalt filetype:bitmap',
            'delivery van wheel pavement filetype:bitmap',
            'truck wheel road asphalt filetype:bitmap',
            'scooter wheel street pavement filetype:bitmap',
            'car wheel curb asphalt filetype:bitmap'
        ],
        'municipal_utility_negatives': [
            'storm drain road asphalt curb filetype:bitmap',
            'gully grate street asphalt filetype:bitmap',
            'drainage grate asphalt pavement filetype:bitmap',
            'manhole cover asphalt road street filetype:bitmap',
            'sewer grate road pavement filetype:bitmap'
        ]
    }

    permissive_lics = [
        'CC0', 'CC-ZERO', 'PUBLIC DOMAIN', 'PD',
        'CC-BY-1.0', 'CC-BY-2.0', 'CC-BY-2.5', 'CC-BY-3.0', 'CC-BY-4.0',
        'CC-BY-SA-1.0', 'CC-BY-SA-2.0', 'CC-BY-SA-2.5', 'CC-BY-SA-3.0', 'CC-BY-SA-4.0',
        'CC BY 2.0', 'CC BY 3.0', 'CC BY 4.0',
        'CC BY-SA 2.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0'
    ]

    manifest_rows = []
    audit_rows = []
    accepted_counts = {c: 0 for c in cats}
    seen_shas = set(exclusion_hashes) | set(prev_hashes)
    seen_corr_dhashes = []
    seen_creators_per_cat = {c: set() for c in cats}

    for cat_name, q_list in queries.items():
        prefix = prefix_map[cat_name]
        needed = targets[cat_name]
        print_safe(f"\n========================================================")
        print_safe(f"Searching candidates for: {cat_name} (Target: {needed})")
        print_safe(f"========================================================")
        
        for q in q_list:
            if accepted_counts[cat_name] >= needed:
                break
            print_safe(f"\n>> Executing Query: '{q}'...")
            items = search_commons(q, limit=35)
            print_safe(f"Found {len(items)} items from API.")
            
            for item in items:
                if accepted_counts[cat_name] >= needed:
                    break
                    
                title = item['title'].replace('File:', '')
                lic = item['license'].upper().strip()
                artist = item['artist'].strip()
                desc = item['desc'].lower()
                raw_url = item['url']
                desc_url = item['desc_url']
                
                # Semantic pre-filter based on title and description
                title_lower = title.lower()
                
                # Check for fatal semantic keywords
                if cat_name == 'water_filled_potholes':
                    if any(bad in title_lower or bad in desc for bad in ['spill', 'diesel', 'oil', 'construction', 'flood', 'bridge', 'graffiti', 'logo']):
                        continue
                elif cat_name == 'vehicle_wheel_negatives':
                    # Must NOT be headlight, badge, taillight, grille
                    if any(bad in title_lower for bad in ['headlight', 'grille', 'taillight', 'badge', 'emblem', 'stripes', 'interior', 'dashboard', 'engine', 'mdd-']):
                        continue
                    # Must contain wheel, tire, tyre, rim, or spoke
                    if not any(good in title_lower or good in desc for good in ['wheel', 'tire', 'tyre', 'rim', 'spoke', 'biciclet', 'bicycle', 'bus', 'truck']):
                        continue
                elif cat_name == 'municipal_utility_negatives':
                    if any(bad in title_lower for bad in ['earthquake', 'liquefaction', 'disaster', 'tsunami', 'rubble', 'bridge', 'highway']):
                        continue
                    if not any(good in title_lower or good in desc for good in ['drain', 'grate', 'manhole', 'gully', 'sewer', 'utility', 'cover', 'culvert']):
                        continue
                
                # Author provenance check
                if not artist or "no machine-readable" in artist.lower():
                    # Reject weak author provenance
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': 'UNCHECKED',
                        'dhash': 'UNCHECKED',
                        'decision': 'REJECT',
                        'rejection_reasons': 'WEAK_AUTHOR_PROVENANCE: Missing or unverified author metadata'
                    })
                    continue
                    
                # Creator diversity check (no repeated creators in same category)
                if artist in seen_creators_per_cat[cat_name]:
                    continue
                    
                # License check
                is_permissive = False
                for plic in permissive_lics:
                    if plic in lic or lic in plic:
                        is_permissive = True
                        break
                if not is_permissive:
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': 'UNCHECKED',
                        'dhash': 'UNCHECKED',
                        'decision': 'REJECT',
                        'rejection_reasons': f'UNVERIFIED_LICENSE: License "{item["license"]}" is not in approved permissive set'
                    })
                    continue

                # Temporary staging download for hash and dhash inspection
                ext = os.path.splitext(title)[1].lower()
                if ext not in ['.jpg', '.jpeg', '.png']:
                    ext = '.jpg'
                    
                temp_filename = f"temp_{int(time.time()*1000)}{ext}"
                temp_path = staging_root / "rejected" / temp_filename
                
                print_safe(f"  Attempting download: {title[:40]}...")
                ok, fsize, err = download_file_with_retry(raw_url, temp_path)
                time.sleep(2.0) # polite inter-request delay
                
                if not ok or fsize < 10000:
                    if temp_path.exists(): temp_path.unlink()
                    continue
                    
                raw_bytes = temp_path.read_bytes()
                sha_val = hashlib.sha256(raw_bytes).hexdigest().upper()
                
                # 1. Exact SHA check
                if sha_val in seen_shas:
                    print_safe(f"    [REJECT] Exact SHA256 collision detected with exclusion or prior dataset: {sha_val[:12]}...")
                    rej_name = f"rej_sha_{sha_val[:10]}{ext}"
                    temp_path.rename(staging_root / "rejected" / rej_name)
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': sha_val,
                        'dhash': 'N/A',
                        'decision': 'REJECT',
                        'rejection_reasons': 'EXACT_LEAKAGE: SHA-256 collides with exclusion registry or prior staged set'
                    })
                    continue
                    
                # 2. dHash calculation
                dhash_val = compute_dhash(temp_path)
                
                # Check Hamming distance against exclusion registry
                min_ex_hamm = 64
                nearest_ex_asset = ""
                for ex_dh, ex_path in exclusion_dhashes:
                    d = hamming_distance(dhash_val, ex_dh)
                    if d < min_ex_hamm:
                        min_ex_hamm = d
                        nearest_ex_asset = ex_path
                        
                if min_ex_hamm <= 4:
                    print_safe(f"    [REJECT] Near-duplicate collision against exclusion registry (dist={min_ex_hamm} to {nearest_ex_asset})")
                    rej_name = f"rej_near_ex_{sha_val[:10]}{ext}"
                    temp_path.rename(staging_root / "rejected" / rej_name)
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': sha_val,
                        'dhash': dhash_val,
                        'decision': 'REJECT',
                        'rejection_reasons': f'PERCEPTUAL_NEAR_DUPLICATE: Hamming distance {min_ex_hamm} <= 4 to {nearest_ex_asset}'
                    })
                    continue

                # Check Hamming distance against prior Phase 2 candidates
                min_prev_hamm = 64
                nearest_prev_cid = ""
                for p_dh, p_cid in prev_dhashes:
                    d = hamming_distance(dhash_val, p_dh)
                    if d < min_prev_hamm:
                        min_prev_hamm = d
                        nearest_prev_cid = p_cid
                        
                if min_prev_hamm <= 4:
                    print_safe(f"    [REJECT] Near-duplicate collision against Phase 2 original candidates (dist={min_prev_hamm} to {nearest_prev_cid})")
                    rej_name = f"rej_near_prev_{sha_val[:10]}{ext}"
                    temp_path.rename(staging_root / "rejected" / rej_name)
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': sha_val,
                        'dhash': dhash_val,
                        'decision': 'REJECT',
                        'rejection_reasons': f'INTRA_DATASET_DUPLICATE: Hamming distance {min_prev_hamm} <= 4 to {nearest_prev_cid}'
                    })
                    continue

                # Check Hamming distance against already accepted corrective candidates
                min_corr_hamm = 64
                nearest_corr_cid = ""
                for c_dh, c_cid in seen_corr_dhashes:
                    d = hamming_distance(dhash_val, c_dh)
                    if d < min_corr_hamm:
                        min_corr_hamm = d
                        nearest_corr_cid = c_cid
                        
                if min_corr_hamm <= 4:
                    print_safe(f"    [REJECT] Near-duplicate collision against accepted corrective candidates (dist={min_corr_hamm} to {nearest_corr_cid})")
                    rej_name = f"rej_near_corr_{sha_val[:10]}{ext}"
                    temp_path.rename(staging_root / "rejected" / rej_name)
                    audit_rows.append({
                        'timestamp': datetime.datetime.now().isoformat(),
                        'candidate_id': f"REJ_{prefix}_{len(audit_rows)+1:02d}",
                        'category': cat_name,
                        'original_filename': title,
                        'sha256': sha_val,
                        'dhash': dhash_val,
                        'decision': 'REJECT',
                        'rejection_reasons': f'INTRA_BATCH_DUPLICATE: Hamming distance {min_corr_hamm} <= 4 to {nearest_corr_cid}'
                    })
                    continue

                # Passed all automated screening gates! Stage the candidate!
                accepted_counts[cat_name] += 1
                curr_idx = accepted_counts[cat_name]
                cand_id = f"{prefix}_{curr_idx:02d}"
                staged_filename = f"{cand_id}{ext}"
                dest_path = staging_root / cat_name / staged_filename
                temp_path.rename(dest_path)
                
                with Image.open(dest_path) as im:
                    dims = f"{im.width}x{im.height}"
                    
                seen_shas.add(sha_val)
                seen_corr_dhashes.append((dhash_val, cand_id))
                seen_creators_per_cat[cat_name].add(artist)
                
                print_safe(f"  ==> [ACCEPTED] {cand_id}: {title[:45]} | Lic: {item['license']} | Dims: {dims} | Exclusion Hamm: {min_ex_hamm}")
                
                # Write individual license evidence file
                lic_path = staging_root / "license_evidence" / f"{cand_id}_license.md"
                lic_content = f"""# License Evidence: {cand_id}

- **Candidate ID:** `{cand_id}`
- **Category:** `{cat_name}`
- **Original Filename:** `{title}`
- **Staged Filename:** `{staged_filename}`
- **Repository:** Wikimedia Commons
- **Original Source Page:** {desc_url}
- **Direct Download URL:** {raw_url}
- **Creator / Photographer:** {artist}
- **Credit Attribution:** {item['credit'] if item['credit'] else artist}
- **License Title:** {item['license']}
- **License Deed URL:** {item['license_url']}
- **Access & Download Date:** {datetime.date.today().isoformat()}
- **Image Dimensions:** {dims}
- **Raw File Size:** {fsize} bytes
- **SHA-256 Hash:** `{sha_val}`
- **64-bit dHash:** `{dhash_val}`
- **Nearest Exclusion Hamming Distance:** {min_ex_hamm} (Nearest: `{nearest_ex_asset}`)
- **Nearest Prior Phase 2 Hamming Distance:** {min_prev_hamm} (Nearest: `{nearest_prev_cid}`)
- **Screening Result:** `CANDIDATE_SCREENED`
"""
                lic_path.write_text(lic_content, encoding='utf-8')
                
                manifest_rows.append({
                    'candidate_id': cand_id,
                    'category': cat_name,
                    'original_filename': title,
                    'staged_filename': f"{cat_name}/{staged_filename}",
                    'original_source_url': desc_url,
                    'direct_download_url': raw_url,
                    'creator': artist,
                    'repository': 'Wikimedia Commons',
                    'exact_license_name_version': item['license'],
                    'license_url': item['license_url'],
                    'attribution_requirements': item['credit'] if item['credit'] else artist,
                    'access_date': datetime.date.today().isoformat(),
                    'image_dimensions': dims,
                    'file_size': fsize,
                    'sha256': sha_val,
                    'dhash': dhash_val,
                    'nearest_exclusion_hamming_distance': min_ex_hamm,
                    'licensing_verification_status': 'VERIFIED_PERMISSIVE',
                    'provenance_verification_status': 'VERIFIED_PROVENANCE',
                    'screening_result': 'CANDIDATE_SCREENED',
                    'rejection_reason': 'NONE'
                })
                
                audit_rows.append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'candidate_id': cand_id,
                    'category': cat_name,
                    'original_filename': title,
                    'sha256': sha_val,
                    'dhash': dhash_val,
                    'nearest_exclusion_distance': min_ex_hamm,
                    'nearest_exclusion_asset': nearest_ex_asset,
                    'decision': 'CANDIDATE_SCREENED',
                    'rejection_reasons': 'NONE'
                })

    # Write Manifest
    manifest_file = staging_root / "metadata" / "corrective_candidate_manifest.csv"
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
        
    audit_file = staging_root / "screening_logs" / "corrective_audit_log.csv"
    audit_headers = [
        'timestamp', 'candidate_id', 'category', 'original_filename',
        'sha256', 'dhash', 'nearest_exclusion_distance', 'nearest_exclusion_asset',
        'decision', 'rejection_reasons'
    ]
    with open(audit_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=audit_headers)
        writer.writeheader()
        writer.writerows(audit_rows)

    print_safe(f"\nCompleted Corrective Screening:")
    for c, cnt in accepted_counts.items():
        print_safe(f"  {c}: {cnt} / {targets[c]} candidates accepted")
    print_safe(f"Wrote {len(manifest_rows)} manifest rows and {len(audit_rows)} audit events.")

if __name__ == '__main__':
    main()

