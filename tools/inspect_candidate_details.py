import os
import re
import csv
from pathlib import Path

def main():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    ev_dir = staging / "license_evidence"

    files = sorted(list(ev_dir.glob("*.md")))
    print(f"Total evidence files: {len(files)}")
    
    for f in files:
        text = f.read_text(encoding='utf-8')
        lines = text.split('\n')
        cid = f.stem.replace("_license", "")
        
        orig_name = ""
        orig_url = ""
        cat = ""
        lic = ""
        creator = ""
        dims = ""
        
        for l in lines:
            if "**Candidate ID:**" in l: cid_m = l
            if "**Category:**" in l: cat = l.split("`")[1] if "`" in l else l
            if "**Original Filename:**" in l: orig_name = l.split("`")[1] if "`" in l else l
            if "**Original Source Page:**" in l: orig_url = l.split("**Original Source Page:**")[1].strip()
            if "**License Title:**" in l: lic = l.split("**License Title:**")[1].strip()
            if "**Creator / Photographer:**" in l: creator = l.split("**Creator / Photographer:**")[1].strip()
            if "**Image Dimensions:**" in l: dims = l.split("**Image Dimensions:**")[1].strip()
            
        print(f"[{cid}] [{cat}]")
        print(f"  Title: {orig_name}")
        print(f"  Creator: {creator} | License: {lic} | Dims: {dims}")
        print(f"  URL: {orig_url}")

if __name__ == '__main__':
    main()

