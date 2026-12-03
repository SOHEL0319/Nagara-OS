import os
import urllib.request
import urllib.parse
import json
import re

def search_more():
    queries = [
        'pothole water asphalt',
        'pothole rain asphalt',
        'pothole filled with water',
        'water in pothole road',
        'deep pothole water road'
    ]
    headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
    
    found = []
    for q in queries:
        url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrsearch={urllib.parse.quote(q)}&gsrnamespace=6&gsrlimit=30&prop=imageinfo&iiprop=url|size|extmetadata|mime"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            pages = data.get('query', {}).get('pages', {})
            for pid, p in pages.items():
                title = p.get('title', '').replace('File:', '')
                ii = p.get('imageinfo', [{}])[0]
                meta = ii.get('extmetadata', {})
                desc = meta.get('ImageDescription', {}).get('value', '')
                desc = re.sub(r'<[^>]+>', '', desc).strip()
                lic = meta.get('LicenseShortName', {}).get('value', '')
                artist = meta.get('Artist', {}).get('value', '')
                artist = re.sub(r'<[^>]+>', '', artist).strip()
                url_img = ii.get('url', '')
                
                # Filter out obvious non-potholes
                tl = title.lower()
                dl = desc.lower()
                if any(b in tl or b in dl for b in ['arch', 'lake', 'wetland', 'diesel', 'oil', 'geological', 'river', 'park', 'bridleway']):
                    continue
                if 'pothole' not in tl and 'pothole' not in dl:
                    continue
                found.append((title, lic, artist, url_img, desc[:120]))
        except Exception as e:
            print(f"Error for {q}: {e}")
            
    print(f"Total potential items found: {len(found)}")
    # Deduplicate by title
    seen = set()
    dedup = []
    for item in found:
        if item[0] not in seen:
            seen.add(item[0])
            dedup.append(item)
            
    print(f"Unique items: {len(dedup)}")
    for t, l, a, u, d in dedup[:25]:
        print(f"\nTitle: {t}\n  Lic: {l} | Author: {a}\n  Desc: {d}\n  URL: {u}")

if __name__ == '__main__':
    search_more()

