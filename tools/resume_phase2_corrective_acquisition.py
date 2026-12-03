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
    print_safe("=== RESUMING EXP07 PHASE 2 CORRECTIVE ACQUISITION & SCREENING ===")
    
    root = Path("c:/CivicFix_AI")
    staging_root = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
    
    # Load exclusion registry
    reg_path = root / "dataset" / "CivicFix_EXP07_Challenge_V1" / "metadata" / "exclusion_registry.csv"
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

    # Load prior Phase 2 candidates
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

    # Load already accepted corrective candidates
    corr_manifest_file = staging_root / "metadata" / "corrective_candidate_manifest.csv"
    manifest_rows = []
    seen_shas = set(exclusion_hashes) | set(prev_hashes)
    seen_corr_dhashes = []
    seen_creators_per_cat = {
        'water_filled_potholes': set(),
        'vehicle_wheel_negatives': set(),
        'municipal_utility_negatives': set()
    }
    accepted_counts = {
        'water_filled_potholes': 0,
        'vehicle_wheel_negatives': 0,
        'municipal_utility_negatives': 0
    }
    
    if corr_manifest_file.exists():
        with open(corr_manifest_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                manifest_rows.append(row)
                cat = row['category']
                accepted_counts[cat] += 1
                seen_shas.add(row['sha256'])
                seen_corr_dhashes.append((row['dhash'], row['candidate_id']))
                seen_creators_per_cat[cat].add(row['creator'])

    # Load audit rows
    audit_file = staging_root / "screening_logs" / "corrective_audit_log.csv"
    audit_rows = []
    if audit_file.exists():
        with open(audit_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                audit_rows.append(row)

    print_safe(f"Resumed with accepted counts: {accepted_counts}")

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

    permissive_lics = [
        'CC0', 'CC-ZERO', 'PUBLIC DOMAIN', 'PD',
        'CC-BY-1.0', 'CC-BY-2.0', 'CC-BY-2.5', 'CC-BY-3.0', 'CC-BY-4.0',
        'CC-BY-SA-1.0', 'CC-BY-SA-2.0', 'CC-BY-SA-2.5', 'CC-BY-SA-3.0', 'CC-BY-SA-4.0',
        'CC BY 2.0', 'CC BY 3.0', 'CC BY 4.0',
        'CC BY-SA 2.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0'
    ]

    # Additional queries to complete missing counts
    queries = {
        'vehicle_wheel_negatives': [
            'automobile wheel tire street filetype:bitmap',
            'car tire asphalt pavement filetype:bitmap',
            'van wheel road street filetype:bitmap',
            'taxi wheel asphalt filetype:bitmap'
        ],
        'municipal_utility_negatives': [
            'manhole cover pavement street filetype:bitmap',
            'catch basin street road filetype:bitmap',
            'drain grate road pavement filetype:bitmap',
            'iron manhole cover street filetype:bitmap',
            'utility hole cover pavement filetype:bitmap',
            'water meter cover pavement filetype:bitmap'
        ]
    }

    for cat_name, q_list in queries.items():
        if accepted_counts[cat_name] >= targets[cat_name]:
            continue
            
        prefix = prefix_map[cat_name]
        needed = targets[cat_name]
        print_safe(f"\n========================================================")
        print_safe(f"Searching for remaining candidates: {cat_name} ({accepted_counts[cat_name]}/{needed})")
        print_safe(f"========================================================")

        for q in q_list:
            if accepted_counts[cat_name] >= needed:
                break
            print_safe(f"\n>> Executing Query: '{q}'...")
            items = search_commons(q, limit=40)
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
                title_lower = title.lower()

                # Semantic filters
                if cat_name == 'vehicle_wheel_negatives':
                    if any(bad in title_lower for bad in ['headlight', 'grille', 'taillight', 'badge', 'emblem', 'stripes', 'interior', 'dashboard', 'engine', 'mdd-']):
                        continue
                    if not any(good in title_lower or good in desc for good in ['wheel', 'tire', 'tyre', 'rim', 'spoke', 'biciclet', 'bicycle', 'bus', 'truck', 'auto']):
                        continue
                elif cat_name == 'municipal_utility_negatives':
                    if any(bad in title_lower for bad in ['earthquake', 'liquefaction', 'disaster', 'tsunami', 'rubble', 'bridge', 'highway', 'scrapped']):
                        continue
                    if not any(good in title_lower or good in desc for good in ['drain', 'grate', 'manhole', 'gully', 'sewer', 'utility', 'cover', 'culvert', 'basin', 'valve']):
                        continue

                # Provenance
                if not artist or "no machine-readable" in artist.lower():
                    continue
                if artist in seen_creators_per_cat[cat_name]:
                    continue

                # License
                is_permissive = any(plic in lic or lic in plic for plic in permissive_lics)
                if not is_permissive:
                    continue

                ext = os.path.splitext(title)[1].lower()
                if ext not in ['.jpg', '.jpeg', '.png']:
                    ext = '.jpg'

                temp_path = staging_root / "rejected" / f"temp_{int(time.time()*1000)}{ext}"
                print_safe(f"  Attempting download: {title[:40]}...")
                ok, fsize, err = download_file_with_retry(raw_url, temp_path)
                time.sleep(2.0)

                if not ok or fsize < 10000:
                    if temp_path.exists(): temp_path.unlink()
                    continue

                raw_bytes = temp_path.read_bytes()
                sha_val = hashlib.sha256(raw_bytes).hexdigest().upper()

                if sha_val in seen_shas:
                    print_safe(f"    [REJECT] Exact SHA256 collision: {sha_val[:12]}...")
                    if temp_path.exists(): temp_path.unlink()
                    continue

                dhash_val = compute_dhash(temp_path)

                # Exclusion registry check
                min_ex_hamm = min(hamming_distance(dhash_val, ex_dh) for ex_dh, _ in exclusion_dhashes)
                if min_ex_hamm <= 4:
                    print_safe(f"    [REJECT] Exclusion registry near-duplicate (dist={min_ex_hamm})")
                    if temp_path.exists(): temp_path.unlink()
                    continue

                # Prior Phase 2 check
                if prev_dhashes:
                    min_prev_hamm = min(hamming_distance(dhash_val, p_dh) for p_dh, _ in prev_dhashes)
                    if min_prev_hamm <= 4:
                        print_safe(f"    [REJECT] Prior Phase 2 near-duplicate (dist={min_prev_hamm})")
                        if temp_path.exists(): temp_path.unlink()
                        continue
                else:
                    min_prev_hamm = 64

                # Intra-batch check
                if seen_corr_dhashes:
                    min_corr_hamm = min(hamming_distance(dhash_val, c_dh) for c_dh, _ in seen_corr_dhashes)
                    if min_corr_hamm <= 4:
                        print_safe(f"    [REJECT] Corrective intra-batch near-duplicate (dist={min_corr_hamm})")
                        if temp_path.exists(): temp_path.unlink()
                        continue
                else:
                    min_corr_hamm = 64

                # Accept!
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
- **Nearest Exclusion Hamming Distance:** {min_ex_hamm}
- **Nearest Prior Phase 2 Hamming Distance:** {min_prev_hamm}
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
                    'nearest_exclusion_asset': 'EXCLUSION_CHECK_PASS',
                    'decision': 'CANDIDATE_SCREENED',
                    'rejection_reasons': 'NONE'
                })

    # Write Manifest
    manifest_headers = [
        'candidate_id', 'category', 'original_filename', 'staged_filename',
        'original_source_url', 'direct_download_url', 'creator', 'repository',
        'exact_license_name_version', 'license_url', 'attribution_requirements',
        'access_date', 'image_dimensions', 'file_size', 'sha256', 'dhash',
        'nearest_exclusion_hamming_distance', 'licensing_verification_status',
        'provenance_verification_status', 'screening_result', 'rejection_reason'
    ]
    with open(corr_manifest_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=manifest_headers)
        writer.writeheader()
        writer.writerows(manifest_rows)

    with open(audit_file, 'w', newline='', encoding='utf-8') as f:
        audit_headers = [
            'timestamp', 'candidate_id', 'category', 'original_filename',
            'sha256', 'dhash', 'nearest_exclusion_distance', 'nearest_exclusion_asset',
            'decision', 'rejection_reasons'
        ]
        writer = csv.DictWriter(f, fieldnames=audit_headers)
        writer.writeheader()
        writer.writerows(audit_rows)

    print_safe(f"\nFinal Corrective Screening Counts:")
    for c, cnt in accepted_counts.items():
        print_safe(f"  {c}: {cnt} / {targets[c]} candidates accepted")

if __name__ == '__main__':
    main()

