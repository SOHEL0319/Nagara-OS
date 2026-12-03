import urllib.request
import urllib.parse
import json

url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrsearch={urllib.parse.quote('puddle in a pothole geograph filetype:bitmap')}&gsrnamespace=6&gsrlimit=30&prop=imageinfo&iiprop=url|size|extmetadata|mime"
headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    data = json.loads(resp.read().decode('utf-8'))

for pid, p in data.get('query', {}).get('pages', {}).items():
    title = p.get('title', '').replace('File:', '')
    ii = p.get('imageinfo', [{}])[0]
    meta = ii.get('extmetadata', {})
    lic = meta.get('LicenseShortName', {}).get('value', '')
    artist = meta.get('Artist', {}).get('value', '')
    url_img = ii.get('url', '')
    print(f"TITLE: {title}")
    print(f"  LIC: {lic} | ARTIST: {artist}")
    print(f"  URL: {url_img}\n")

