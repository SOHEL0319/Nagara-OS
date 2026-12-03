import os
import re
from pathlib import Path
from PIL import Image

def analyze_candidates():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    
    cats = ['water_filled_potholes', 'vehicle_wheel_negatives', 'municipal_utility_negatives']
    
    records = []
    for cat in cats:
        cat_dir = staging / cat
        for img_path in sorted(list(cat_dir.glob("*.*"))):
            cid = img_path.stem
            ev_file = staging / "license_evidence" / f"{cid}_license.md"
            ev_text = ev_file.read_text(encoding='utf-8') if ev_file.exists() else ""
            
            m_orig = re.search(r'\*\*Original Filename:\*\*\s*`([^`]+)`', ev_text)
            orig_name = m_orig.group(1) if m_orig else img_path.name
            
            m_src = re.search(r'\*\*Original Source Page:\*\*\s*(\S+)', ev_text)
            src_url = m_src.group(1) if m_src else ""
            
            m_creator = re.search(r'\*\*Creator / Photographer:\*\*\s*([^\n]+)', ev_text)
            creator = m_creator.group(1).strip() if m_creator else ""
            
            m_lic = re.search(r'\*\*License Title:\*\*\s*([^\n]+)', ev_text)
            lic = m_lic.group(1).strip() if m_lic else ""
            
            with Image.open(img_path) as im:
                w, h = im.size
                mode = im.mode
                aspect = round(w / h, 2)
            
            fsize = img_path.stat().st_size
            
            records.append({
                'cid': cid,
                'cat': cat,
                'path': str(img_path),
                'filename': img_path.name,
                'orig_name': orig_name,
                'src_url': src_url,
                'creator': creator,
                'license': lic,
                'w': w,
                'h': h,
                'aspect': aspect,
                'size': fsize
            })
            
    for r in records:
        print(f"[{r['cid']}] {r['cat']}")
        print(f"  File: {r['filename']} ({r['w']}x{r['h']}, aspect {r['aspect']}, {r['size']:,} bytes)")
        print(f"  Orig: {r['orig_name']}")
        print(f"  Creator: {r['creator']} | License: {r['license']}")
        print(f"  URL: {r['src_url']}")

if __name__ == '__main__':
    analyze_candidates()

