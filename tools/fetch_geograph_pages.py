import urllib.request
import re

ids = ['7461050', '7433163', '7727044', '7931536', '7466008', '8337118']
headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}

for gid in ids:
    url = f'https://www.geograph.org.uk/photo/{gid}'
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode('utf-8', errors='replace')
        title_match = re.search(r'<title>(.*?)</title>', html)
        title = title_match.group(1) if title_match else ''
        meta_desc = re.search(r'<meta name="description" content="(.*?)"', html)
        desc = meta_desc.group(1) if meta_desc else ''
        print(f"=== Geograph ID: {gid} ===")
        print(f"Title: {title}")
        print(f"Desc: {desc}\n")
    except Exception as e:
        print(f"Geograph ID {gid} error: {e}")

