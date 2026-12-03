import urllib.request
import urllib.parse
import json
import re

queries = [
    'pothole puddle road carriageway',
    'pothole filled with rainwater',
    'pothole asphalt puddle',
    'water filled pothole street',
    'pothole water asphalt lane'
]
headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}

found = []
for q in queries:
    url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrsearch={urllib.parse.quote(q)}&gsrnamespace=6&gsrlimit=35&prop=imageinfo&iiprop=url|size|extmetadata|mime"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        for pid, p in data.get('query', {}).get('pages', {}).items():
            title = p.get('title', '').replace('File:', '')
            ii = p.get('imageinfo', [{}])[0]
            meta = ii.get('extmetadata', {})
            desc = meta.get('ImageDescription', {}).get('value', '')
            desc = re.sub(r'<[^>]+>', '', desc).strip()
            lic = meta.get('LicenseShortName', {}).get('value', '')
            artist = meta.get('Artist', {}).get('value', '')
            artist = re.sub(r'<[^>]+>', '', artist).strip()
            url_img = ii.get('url', '')
            tl = title.lower()
            dl = desc.lower()
            if any(b in tl or b in dl for b in ['arch', 'lake', 'wetland', 'diesel', 'oil', 'geological', 'river', 'park', 'bridleway', 'footpath', 'farm', 'track']):
                continue
            if 'pothole' not in tl and 'pothole' not in dl:
                continue
            found.append((title, lic, artist, url_img, desc[:120]))
    except Exception as e:
        pass

seen = set()
for t, l, a, u, d in found:
    if t not in seen:
        seen.add(t)
        # filter out pdf, webm, tif
        if not t.lower().endswith(('.jpg', '.jpeg', '.png')): continue
        print(f"TITLE: {t}")
        print(f"  LIC: {l} | ARTIST: {a}")
        print(f"  URL: {u}")

