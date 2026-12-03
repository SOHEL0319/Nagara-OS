import urllib.request
import urllib.parse
import json
import re

queries = [
    'pothole geograph 2023',
    'pothole geograph 2024',
    'pothole puddle geograph 2022',
    'potholes road geograph 2023',
    'potholes road geograph 2024',
    'pothole water geograph 2023'
]

headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}

results = []
for q in queries:
    url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrsearch={urllib.parse.quote(q)}&gsrnamespace=6&gsrlimit=30&prop=imageinfo&iiprop=url|size|extmetadata|mime"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        for pid, p in data.get('query', {}).get('pages', {}).items():
            title = p.get('title', '').replace('File:', '')
            if not title.lower().endswith(('.jpg', '.jpeg', '.png')): continue
            ii = p.get('imageinfo', [{}])[0]
            meta = ii.get('extmetadata', {})
            desc = meta.get('ImageDescription', {}).get('value', '')
            desc = re.sub(r'<[^>]+>', '', desc).strip()
            lic = meta.get('LicenseShortName', {}).get('value', '')
            artist = meta.get('Artist', {}).get('value', '')
            artist = re.sub(r'<[^>]+>', '', artist).strip()
            url_img = ii.get('url', '')
            results.append((title, lic, artist, url_img, desc[:120]))
    except Exception as e:
        pass

# Deduplicate
seen = set()
for t, l, a, u, d in results:
    if t not in seen:
        seen.add(t)
        print(f"TITLE: {t}")
        print(f"  LIC: {l} | ARTIST: {a}")
        print(f"  URL: {u}\n")

