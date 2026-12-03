from PIL import Image
import numpy as np
from pathlib import Path

cand_dir = Path("c:/CivicFix_AI/scratch/pothole_tests/candidates")
crop_dir = Path("c:/CivicFix_AI/scratch/pothole_tests/crops")
crop_dir.mkdir(parents=True, exist_ok=True)

files = [
    "Dangerous_pothole.jpg",
    "Llanwern.jpg",
    "Letfern.jpg",
    "Potholed_Parking.jpg",
    "Tullycunny.jpg",
    "Potholed_road_8337118.jpg"
]

for fname in files:
    p = cand_dir / fname
    img = Image.open(p)
    w, h = img.size
    
    # Save a thumbnail 600x450
    thumb = img.copy()
    thumb.thumbnail((600, 450))
    thumb.save(crop_dir / f"thumb_{fname}")
    
    # Center crop
    crop = img.crop((int(w*0.2), int(h*0.2), int(w*0.8), int(h*0.8)))
    crop.thumbnail((600, 450))
    crop.save(crop_dir / f"center_{fname}")
    
    # Image statistics
    arr = np.array(img)
    mean_rgb = arr.mean(axis=(0,1))
    std_rgb = arr.std(axis=(0,1))
    print(f"[{fname}] Size: {w}x{h} | Mean RGB: {mean_rgb.round(1)} | Std RGB: {std_rgb.round(1)}")

print("Generated thumbs and center crops in scratch/pothole_tests/crops/")

