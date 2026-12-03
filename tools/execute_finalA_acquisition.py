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

def search_commons(query, limit=50):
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
        desc = clean_html(meta.get('ImageDescription', {}).get('value', ''))[:400]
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
    print_safe("=== STARTING EXP07 PHASE 2 FINAL CATEGORY A ACQUISITION & SCREENING ===")
    
    root = Path("c:/CivicFix_AI")
    staging_root = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"
    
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

    # 2. Load prior 30 candidates
    prev_manifest = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2" / "metadata" / "candidate_acquisition_manifest.csv"
    prev_hashes = set()
    prev_dhashes = []
    if prev_manifest.exists():
        with open(prev_manifest, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['screening_result'] == 'CANDIDATE_SCREENED':
                    prev_hashes.add(row['sha256'].strip().upper())
                    if len(row['dhash'].strip()) == 16:
                        prev_dhashes.append((row['dhash'].strip().upper(), row['candidate_id']))

    # 3. Load prior 15 corrective candidates
    corr_manifest = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections" / "metadata" / "corrective_candidate_manifest.csv"
    corr_hashes = set()
    corr_dhashes = []
    if corr_manifest.exists():
        with open(corr_manifest, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                corr_hashes.add(row['sha256'].strip().upper())
                if len(row['dhash'].strip()) == 16:
                    corr_dhashes.append((row['dhash'].strip().upper(), row['candidate_id']))

    all_prior_hashes = exclusion_hashes | prev_hashes | corr_hashes
    print_safe(f"Total protected exclusion & prior candidate hashes: {len(all_prior_hashes)}")

    # Target: 5 candidate downloads to evaluate visually and choose exactly 3 best ACCEPT candidates
    target_downloads = 6
    accepted_cands = []
    rejected_cands = []
    audit_rows = []
    
    seen_creators = set()
    seen_shas = set(all_prior_hashes)
    seen_dhashes = []

    permissive_lics = [
        'CC0', 'CC-ZERO', 'PUBLIC DOMAIN', 'PD',
        'CC-BY-1.0', 'CC-BY-2.0', 'CC-BY-2.5', 'CC-BY-3.0', 'CC-BY-4.0',
        'CC-BY-SA-1.0', 'CC-BY-SA-2.0', 'CC-BY-SA-2.5', 'CC-BY-SA-3.0', 'CC-BY-SA-4.0',
        'CC BY 2.0', 'CC BY 3.0', 'CC BY 4.0',
        'CC BY-SA 2.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0'
    ]

    queries = [
        'pothole water road geograph filetype:bitmap',
        'potholes road geograph filetype:bitmap',
        'pothole puddle carriageway filetype:bitmap',
        'pothole asphalt water geograph filetype:bitmap',
        'pothole deep water asphalt filetype:bitmap',
        'pothole road surface rainwater filetype:bitmap'
    ]

    for q in queries:
        if len(accepted_cands) >= target_downloads:
            break
        print_safe(f"\n>> Executing Query: '{q}'...")
        items = search_commons(q, limit=50)
        print_safe(f"Found {len(items)} items from API.")
        
        for item in items:
            if len(accepted_cands) >= target_downloads:
                break
                
            title = item['title'].replace('File:', '')
            lic = item['license'].upper().strip()
            artist = item['artist'].strip()
            desc = item['desc'].lower()
            title_lower = title.lower()
            raw_url = item['url']
            desc_url = item['desc_url']

            # Strict Semantic Pre-Filter for Category A:
            # Must contain pothole
            if 'pothole' not in title_lower and 'pothole' not in desc:
                continue
                
            # Exclude non-road, non-asphalt, scenic or non-cavity keywords
            bad_kw = ['arch', 'lake', 'river', 'park', 'geological', 'spill', 'diesel', 'oil',
                      'bridleway', 'footpath', 'track', 'forest', 'field', 'mud', 'farm',
                      'tunnel', 'bridge', 'graffiti', 'logo', 'diagram', 'car', 'manhole']
            if any(b in title_lower or b in desc for b in bad_kw):
                continue

            # Provenance
            if not artist or "no machine-readable" in artist.lower():
                audit_rows.append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'candidate_id': f"REJ_FINALA_{len(audit_rows)+1:02d}",
                    'category': 'water_filled_potholes',
                    'original_filename': title,
                    'sha256': 'UNCHECKED',
                    'decision': 'REJECT',
                    'rejection_reasons': 'WEAK_AUTHOR_PROVENANCE: Missing or unverified author metadata'
                })
                continue
                
            if artist in seen_creators:
                continue

            # License check
            is_permissive = any(plic in lic or lic in plic for plic in permissive_lics)
            if not is_permissive:
                audit_rows.append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'candidate_id': f"REJ_FINALA_{len(audit_rows)+1:02d}",
                    'category': 'water_filled_potholes',
                    'original_filename': title,
                    'sha256': 'UNCHECKED',
                    'decision': 'REJECT',
                    'rejection_reasons': f'UNVERIFIED_LICENSE: License "{item["license"]}" is not approved'
                })
                continue

            ext = os.path.splitext(title)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png']: ext = '.jpg'

            temp_path = staging_root / "rejected" / f"temp_{int(time.time()*1000)}{ext}"
            print_safe(f"  Attempting download: {title[:45]}...")
            ok, fsize, err = download_file_with_retry(raw_url, temp_path)
            time.sleep(2.0)

            if not ok or fsize < 10000:
                if temp_path.exists(): temp_path.unlink()
                continue

            raw_bytes = temp_path.read_bytes()
            sha_val = hashlib.sha256(raw_bytes).hexdigest().upper()

            # 1. Exact collision check
            if sha_val in seen_shas:
                print_safe(f"    [REJECT] Exact SHA256 collision: {sha_val[:12]}...")
                audit_rows.append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'candidate_id': f"REJ_FINALA_{len(audit_rows)+1:02d}",
                    'category': 'water_filled_potholes',
                    'original_filename': title,
                    'sha256': sha_val,
                    'decision': 'REJECT',
                    'rejection_reasons': 'EXACT_LEAKAGE: SHA-256 collides with exclusion registry or prior staged set'
                })
                if temp_path.exists(): temp_path.unlink()
                continue

            # 2. Perceptual dHash check
            dhash_val = compute_dhash(temp_path)

            # vs Exclusion Registry
            min_ex_hamm = min(hamming_distance(dhash_val, ex_dh) for ex_dh, _ in exclusion_dhashes)
            if min_ex_hamm <= 4:
                print_safe(f"    [REJECT] Exclusion near-duplicate (dist={min_ex_hamm})")
                audit_rows.append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'candidate_id': f"REJ_FINALA_{len(audit_rows)+1:02d}",
                    'category': 'water_filled_potholes',
                    'original_filename': title,
                    'sha256': sha_val,
                    'decision': 'REJECT',
                    'rejection_reasons': f'PERCEPTUAL_NEAR_DUPLICATE: Distance {min_ex_hamm} <= 4 to exclusion registry'
                })
                if temp_path.exists(): temp_path.unlink()
                continue

            # vs Prior Phase 2
            if prev_dhashes:
                min_prev_hamm = min(hamming_distance(dhash_val, p_dh) for p_dh, _ in prev_dhashes)
                if min_prev_hamm <= 4:
                    print_safe(f"    [REJECT] Prior Phase 2 near-duplicate (dist={min_prev_hamm})")
                    if temp_path.exists(): temp_path.unlink()
                    continue
            else:
                min_prev_hamm = 64

            # vs Corrective
            if corr_dhashes:
                min_corr_hamm = min(hamming_distance(dhash_val, c_dh) for c_dh, _ in corr_dhashes)
                if min_corr_hamm <= 4:
                    print_safe(f"    [REJECT] Corrective near-duplicate (dist={min_corr_hamm})")
                    if temp_path.exists(): temp_path.unlink()
                    continue
            else:
                min_corr_hamm = 64

            # vs FinalA internal
            if seen_dhashes:
                min_int_hamm = min(hamming_distance(dhash_val, s_dh) for s_dh, _ in seen_dhashes)
                if min_int_hamm <= 4:
                    print_safe(f"    [REJECT] FinalA internal near-duplicate (dist={min_int_hamm})")
                    if temp_path.exists(): temp_path.unlink()
                    continue
            else:
                min_int_hamm = 64

            # Staged in water_filled_potholes!
            cid_idx = len(accepted_cands) + 1
            cid = f"FINALA_{cid_idx:02d}"
            staged_fname = f"{cid}{ext}"
            dest_path = staging_root / "water_filled_potholes" / staged_fname
            temp_path.rename(dest_path)

            with Image.open(dest_path) as im:
                dims = f"{im.width}x{im.height}"

            seen_shas.add(sha_val)
            seen_dhashes.append((dhash_val, cid))
            seen_creators.add(artist)

            print_safe(f"  ==> [STAGED] {cid}: {title[:40]} | Lic: {item['license']} | Dims: {dims} | Excl Hamm: {min_ex_hamm} | Prev Hamm: {min_prev_hamm}")

            # Write license evidence
            lic_file = staging_root / "license_evidence" / f"{cid}_license.md"
            lic_content = f"""# License Evidence: {cid}

- **Candidate ID:** `{cid}`
- **Category:** `water_filled_potholes`
- **Original Filename:** `{title}`
- **Staged Filename:** `water_filled_potholes/{staged_fname}`
- **Repository:** Wikimedia Commons / Geograph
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
- **Nearest Exclusion Hamming Distance:** {min_ex_hamm}
- **Nearest Prior Phase 2 Hamming Distance:** {min_prev_hamm}
- **Nearest Corrective Hamming Distance:** {min_corr_hamm}
- **Screening Result:** `CANDIDATE_SCREENED`
"""
            lic_file.write_text(lic_content, encoding='utf-8')

            cand_record = {
                'candidate_id': cid,
                'category': 'water_filled_potholes',
                'original_filename': title,
                'staged_filename': f"water_filled_potholes/{staged_fname}",
                'original_source_url': desc_url,
                'direct_download_url': raw_url,
                'creator': artist,
                'repository': 'Wikimedia Commons / Geograph',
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
            }
            accepted_cands.append(cand_record)

            audit_rows.append({
                'timestamp': datetime.datetime.now().isoformat(),
                'candidate_id': cid,
                'category': 'water_filled_potholes',
                'original_filename': title,
                'sha256': sha_val,
                'dhash': dhash_val,
                'nearest_exclusion_distance': min_ex_hamm,
                'nearest_exclusion_asset': 'EXCLUSION_CHECK_PASS',
                'decision': 'CANDIDATE_SCREENED',
                'rejection_reasons': 'NONE'
            })

    # Save manifest
    manifest_file = staging_root / "metadata" / "finalA_candidate_manifest.csv"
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
        writer.writerows(accepted_cands)

    audit_file = staging_root / "screening_logs" / "finalA_audit_log.csv"
    with open(audit_file, 'w', newline='', encoding='utf-8') as f:
        audit_headers = [
            'timestamp', 'candidate_id', 'category', 'original_filename',
            'sha256', 'dhash', 'nearest_exclusion_distance', 'nearest_exclusion_asset',
            'decision', 'rejection_reasons'
        ]
        writer = csv.DictWriter(f, fieldnames=audit_headers)
        writer.writeheader()
        writer.writerows(audit_rows)

    print_safe(f"\nFinalA Screening Complete: Staged {len(accepted_cands)} candidates, logged {len(audit_rows)} audit events.")

if __name__ == '__main__':
    main()

