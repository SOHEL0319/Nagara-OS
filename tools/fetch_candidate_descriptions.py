import os
import urllib.request
import urllib.parse
import json
import re
from pathlib import Path
from PIL import Image

def get_wiki_info(title):
    url = f"https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo&iiprop=extmetadata|comment|parsedcomment&titles={urllib.parse.quote(title)}"
    headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        pages = data.get('query', {}).get('pages', {})
        for pid, p in pages.items():
            ii = p.get('imageinfo', [{}])[0]
            meta = ii.get('extmetadata', {})
            desc = meta.get('ImageDescription', {}).get('value', '')
            # clean html
            desc = re.sub(r'<[^>]+>', '', desc).strip()
            cats = meta.get('Categories', {}).get('value', '')
            return desc, cats
    except Exception as e:
        return f"Error: {e}", ""
    return "", ""

def main():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    ev_dir = staging / "license_evidence"

    for f in sorted(list(ev_dir.glob("*.md"))):
        cid = f.stem.replace("_license", "")
        text = f.read_text(encoding='utf-8')
        m_orig = re.search(r'\*\*Original Filename:\*\*\s*`([^`]+)`', text)
        orig_name = m_orig.group(1) if m_orig else ""
        
        wiki_title = "File:" + orig_name
        desc, cats = get_wiki_info(wiki_title)
        
        print(f"=== {cid}: {orig_name} ===")
        print(f"  Description: {desc[:200]}")
        print(f"  Categories: {cats[:150]}")

if __name__ == '__main__':
    main()

