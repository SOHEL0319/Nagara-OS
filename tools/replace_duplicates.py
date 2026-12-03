import urllib.request
import urllib.parse
import json
import os
import hashlib
import csv
from PIL import Image

def compute_dhash(img_path, hash_size=8):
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

def hamming_distance(h1, h2):
    return bin(int(h1, 16) ^ int(h2, 16)).count('1')

def clean_html(text):
    if not text:
        return ""
    import re
    return re.sub(r'<[^>]+>', '', text).strip()

def main():
    titles = [
        'File:Potholes and puddles on the industrial estate - geograph.org.uk - 8309490.jpg',
        'File:Puddle in a pothole, Ponthir, Torfaen - geograph.org.uk - 8330296.jpg'
    ]

    staging_root = 'dataset/CivicFix_EXP07_Challenge_Staging_Phase2'
    dir_a = os.path.join(staging_root, 'water_filled_potholes')

    # Get registry
    reg_path = 'dataset/CivicFix_EXP07_Challenge_V1/metadata/exclusion_registry.csv'
    exclusion_hashes = set()
    exclusion_dhashes = []
    with open(reg_path, 'r', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            exclusion_hashes.add(r['sha256'].strip().upper())
            dh = r['dhash'].strip().upper()
            if len(dh) == 16:
                exclusion_dhashes.append((dh, r['relative_path']))

    # Get existing staged hashes (excluding CAND_A_07 and CAND_A_08)
    staged_hashes = set()
    for c in ['water_filled_potholes', 'vehicle_wheel_negatives', 'municipal_utility_negatives']:
        cd = os.path.join(staging_root, c)
        for f in os.listdir(cd):
            if f in ['CAND_A_07.jpg', 'CAND_A_08.jpg']:
                continue
            with open(os.path.join(cd, f), 'rb') as fp:
                staged_hashes.add(hashlib.sha256(fp.read()).hexdigest().upper())

    print(f"Exclusion hashes: {len(exclusion_hashes)}, Existing unique staged hashes: {len(staged_hashes)}")

    slots = [('CAND_A_07', titles[0]), ('CAND_A_08', titles[1])]
    for slot_id, title in slots:
        url_api = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&titles={urllib.parse.quote(title)}&prop=imageinfo&iiprop=url|size|extmetadata"
        req = urllib.request.Request(url_api, headers={'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'})
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        page = list(data.get('query', {}).get('pages', {}).values())[0]
        ii = page['imageinfo'][0]
        raw_url = ii['url']
        desc_url = ii['descriptionurl']
        meta = ii.get('extmetadata', {})
        lic = clean_html(meta.get('LicenseShortName', {}).get('value', 'CC BY-SA 2.0'))
        lic_url = clean_html(meta.get('LicenseUrl', {}).get('value', 'https://creativecommons.org/licenses/by-sa/2.0/'))
        artist = clean_html(meta.get('Artist', {}).get('value', 'Geograph Contributor'))
        w = ii['width']
        h = ii['height']

        dest_img = os.path.join(dir_a, f"{slot_id}.jpg")
        print(f"Downloading {slot_id} from {raw_url[:60]}...")
        req_dl = urllib.request.Request(raw_url, headers={'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'})
        with urllib.request.urlopen(req_dl) as dl_resp, open(dest_img, 'wb') as out_f:
            content = dl_resp.read()
            out_f.write(content)
        
        sha256_val = hashlib.sha256(content).hexdigest().upper()
        dhash_val = compute_dhash(dest_img)
        
        assert sha256_val not in exclusion_hashes, f"EXACT LEAKAGE in {slot_id}!"
        assert sha256_val not in staged_hashes, f"DUPLICATE IN STAGING in {slot_id}!"
        staged_hashes.add(sha256_val)

        min_hamm = 64
        nearest_p = ""
        for reg_dh, reg_p in exclusion_dhashes:
            dist = hamming_distance(dhash_val, reg_dh)
            if dist < min_hamm:
                min_hamm = dist
                nearest_p = reg_p
        assert min_hamm > 4, f"NEAR DUPLICATE in {slot_id} (dist={min_hamm})"
        
        clean_title = title.replace("File:", "")
        ev_file = os.path.join(staging_root, 'license_evidence', f"{slot_id}_license.md")
        with open(ev_file, 'w', encoding='utf-8') as ef:
            ef.write(f"""# License Evidence: {slot_id}

- **Candidate ID:** `{slot_id}`
- **Category:** `water_filled_potholes`
- **Original Filename:** `{clean_title}`
- **Staged Filename:** `{slot_id}.jpg`
- **Repository:** Wikimedia Commons / Geograph
- **Original Source Page:** {desc_url}
- **Direct Download URL:** {raw_url}
- **Creator / Photographer:** {artist}
- **Credit Attribution:** {artist} via Geograph
- **License Title:** {lic}
- **License Deed URL:** {lic_url}
- **Access & Download Date:** 2026-11-01
- **Image Dimensions:** {w} x {h}
- **Raw File Size:** {len(content)} bytes
- **SHA-256 Hash:** `{sha256_val}`
- **64-bit dHash:** `{dhash_val}`
- **Nearest Exclusion Hamming Distance:** {min_hamm} (Nearest: `{nearest_p}`)
- **Screening Result:** `CANDIDATE_SCREENED`
""")
        print(f"Successfully replaced {slot_id}: {sha256_val[:16]}..., min Hamming={min_hamm}, {w}x{h}, {len(content)} bytes")

    print("\nReplacement completed successfully.")

if __name__ == '__main__':
    main()

