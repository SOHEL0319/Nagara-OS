import os
from pathlib import Path
from PIL import Image, ImageStat

def inspect_visuals():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    
    # Specific images of interest
    target_ids = [
        'CAND_A_01', 'CAND_A_02', 'CAND_A_03', 'CAND_A_04', 'CAND_A_05', 'CAND_A_06', 'CAND_A_07', 'CAND_A_08', 'CAND_A_09', 'CAND_A_10',
        'CAND_B_01', 'CAND_B_02', 'CAND_B_03', 'CAND_B_04', 'CAND_B_05', 'CAND_B_06', 'CAND_B_07', 'CAND_B_08', 'CAND_B_09', 'CAND_B_10',
        'CAND_C_01', 'CAND_C_02', 'CAND_C_03', 'CAND_C_04', 'CAND_C_05', 'CAND_C_06', 'CAND_C_07', 'CAND_C_08', 'CAND_C_09', 'CAND_C_10'
    ]
    
    for cid in target_ids:
        cat = 'water_filled_potholes' if 'CAND_A' in cid else ('vehicle_wheel_negatives' if 'CAND_B' in cid else 'municipal_utility_negatives')
        cat_dir = staging / cat
        matches = list(cat_dir.glob(f"{cid}.*"))
        if not matches:
            continue
        p = matches[0]
        with Image.open(p) as img:
            stat = ImageStat.Stat(img)
            mean_rgb = [round(x, 1) for x in stat.mean[:3]]
            std_rgb = [round(x, 1) for x in stat.stddev[:3]]
            w, h = img.size
            
            # Check aspect ratio
            aspect = w / h
            print(f"{cid}: {p.name} ({w}x{h}, aspect={aspect:.2f}) Mean RGB={mean_rgb}, Std={std_rgb}")

if __name__ == '__main__':
    inspect_visuals()

