import os
from pathlib import Path
from PIL import Image

def crop_potholes():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_FinalA" / "water_filled_potholes"
    out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_finalA"
    
    # Let's crop into FINALA_01, FINALA_05, FINALA_06
    for cid in ['FINALA_01', 'FINALA_05', 'FINALA_06']:
        matches = list(staging.glob(f"{cid}.*"))
        if not matches: continue
        p = matches[0]
        with Image.open(p) as img:
            w, h = img.size
            print(f"{cid}: {w}x{h}")
            # Center-ish crop
            if cid == 'FINALA_06':
                # Pothole in FINALA_06 is around center-bottom: x: 0.3-0.7, y: 0.5-0.9
                crop_box = (int(w * 0.4), int(h * 0.55), int(w * 0.75), int(h * 0.85))
            elif cid == 'FINALA_05':
                crop_box = (int(w * 0.3), int(h * 0.5), int(w * 0.7), int(h * 0.85))
            else:
                crop_box = (0, int(h * 0.3), int(w * 0.5), h)
                
            crop = img.crop(crop_box)
            crop.save(out_dir / f"crop_{cid}.jpg")
            print(f"Saved crop for {cid}")

if __name__ == '__main__':
    crop_potholes()

