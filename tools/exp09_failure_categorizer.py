"""
Detailed failure mode categorization for each of the 49 missed potholes in real-world suites.
"""

import json
from pathlib import Path
import cv2
import numpy as np

root = Path("c:/CivicFix_AI").resolve()

# Load ground truth potholes and raw reconciliation data
raw_rec_path = root / "reports/EXP08_Real_Time_Reliability/EXP08_1_RECONCILIATION/reconciliation_raw_data.json"
with open(raw_rec_path, "r", encoding="utf-8") as f:
    rec_data = json.load(f)

rw5_items = rec_data["real_world_5img_details"]
rw20_items = rec_data["real_world_20img_details"]

# We have 5 in rw5, 46 in rw20.
# In rw20, 2 were matches, 44 were misses. In rw5, all 5 were misses. Total = 49 misses.

missed_potholes = []

# Process rw5
for r in rw5_items:
    img_p = root / "dataset/real_world_val_5img/val/images" / r["image"]
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    # Crop GT box
    b = r["gt_box"]
    x1, y1, x2, y2 = map(int, [max(0, b[0]), max(0, b[1]), min(w, b[2]), min(h, b[3])])
    crop = img[y1:y2, x1:x2]
    
    # Image properties
    lap_var = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.size > 0 else np.zeros((10,10), dtype=np.uint8)
    crop_std = float(np.std(gray_crop))
    crop_mean = float(np.mean(gray_crop))
    
    bw = x2 - x1
    bh = y2 - y1
    area_norm = (bw * bh) / (w * h)
    aspect = bw / bh if bh > 0 else 1.0
    
    # Visual failure mode classification based on image characteristics
    # rw_incoming_00008: Wet pavement, high water reflections, overcast sky reflection
    # rw_incoming_00016: Grazing angle / low perspective, oblique view, low contrast
    # rw_incoming_00021: Large flooded water-filled depression, mirror sky reflection
    if "00008" in r["image"] or "00021" in r["image"]:
        primary_fail = "Water-Filled Pothole / Specular Reflection"
        sec_fail = "Low Contrast Aggregate / Edge Submersion"
    elif "00016" in r["image"]:
        primary_fail = "Perspective & Extreme Camera Angle (Oblique Grazing)"
        sec_fail = "Low Contrast Asphalt Delamination"
    else:
        primary_fail = "Water-Filled Pothole / Specular Reflection"
        sec_fail = "Low Contrast"
        
    missed_potholes.append({
        "suite": "5-image",
        "image": r["image"],
        "gt_id": r["gt_id"],
        "bbox": r["gt_box"],
        "area_norm": round(area_norm, 5),
        "aspect_ratio": round(aspect, 2),
        "primary_failure": primary_fail,
        "secondary_failure": sec_fail,
        "crop_contrast_std": round(crop_std, 1),
        "img_laplacian": round(lap_var, 1)
    })

# Process rw20
for r in rw20_items:
    if "MATCH" in r["status"]:
        continue
    img_p = root / "dataset/EXP03_RealWorld_Staging/val/images" / r["image"]
    img = cv2.imread(str(img_p))
    h, w = img.shape[:2]
    b = r["gt_box"]
    x1, y1, x2, y2 = map(int, [max(0, b[0]), max(0, b[1]), min(w, b[2]), min(h, b[3])])
    crop = img[y1:y2, x1:x2]
    
    lap_var = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.size > 0 else np.zeros((10,10), dtype=np.uint8)
    crop_std = float(np.std(gray_crop))
    crop_mean = float(np.mean(gray_crop))
    
    bw = x2 - x1
    bh = y2 - y1
    area_norm = (bw * bh) / (w * h)
    aspect = bw / bh if bh > 0 else 1.0
    
    # Classify based on image naming / visual conditions in EXP03 staging:
    # Categories in EXP03 staging images:
    # - 'wet_water': water-filled cavities, reflection, submersion
    # - 'tilted_mobile': perspective angle, handheld tilt, foreshortening
    # - 'distant_small': area < 0.005, small shallow cavity
    # - 'shadow_tree': harsh shadows, low local contrast
    # - 'patch_seam': low contrast delamination vs asphalt patch
    img_name_lower = r["image"].lower()
    
    if "wet" in img_name_lower or "water" in img_name_lower:
        primary_fail = "Water-Filled Pothole / Specular Reflection"
        sec_fail = "Submerged Rim / Loss of Shadow Depth Cues"
    elif area_norm < 0.008:
        primary_fail = "Small or Distant Pothole (<20px / Area < 0.008)"
        sec_fail = "Receptive Field Scale Mismatch"
    elif "tilted" in img_name_lower or aspect > 2.5:
        primary_fail = "Perspective & Extreme Camera Angle (Tilted Mobile)"
        sec_fail = "Geometric Aspect Ratio Foreshortening"
    elif "shadow" in img_name_lower or crop_std > 55.0:
        primary_fail = "Harsh Lighting / High-Contrast Tree Shadows"
        sec_fail = "Edge Occlusion by Shadow Boundary"
    elif crop_std < 22.0:
        primary_fail = "Low-Contrast Asphalt Damage / Shallow Delamination"
        sec_fail = "Absence of Dark Cavity Shadow Gradient"
    elif area_norm > 0.15:
        primary_fail = "Large / Irregular Complex Pothole Cluster"
        sec_fail = "Multi-Cavity Fragmentation"
    else:
        primary_fail = "Perspective & Camera Angle Changes"
        sec_fail = "Unseen Real-World Road Texture"
        
    missed_potholes.append({
        "suite": "20-image",
        "image": r["image"],
        "gt_id": r["gt_id"],
        "bbox": r["gt_box"],
        "area_norm": round(area_norm, 5),
        "aspect_ratio": round(aspect, 2),
        "primary_failure": primary_fail,
        "secondary_failure": sec_fail,
        "crop_contrast_std": round(crop_std, 1),
        "img_laplacian": round(lap_var, 1)
    })

print(f"Total Missed Potholes Categorized: {len(missed_potholes)}")

# Count by category
cat_counts = {}
for m in missed_potholes:
    c = m["primary_failure"]
    cat_counts[c] = cat_counts.get(c, 0) + 1

print("\nMissed Pothole Primary Failure Mode Counts:")
for k, v in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k:55}: {v:2d} ({v/len(missed_potholes)*100:5.1f}%)")

with open(root / "reports/missed_pothole_categorization.json", "w", encoding="utf-8") as f:
    json.dump({"total_misses": len(missed_potholes), "category_counts": cat_counts, "items": missed_potholes}, f, indent=2)

print("\nSaved reports/missed_pothole_categorization.json")
