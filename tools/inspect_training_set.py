"""
Inspect training set properties in dataset/CivicFix_EXP03_Clean/train
"""

import json
from pathlib import Path
import cv2
import numpy as np

root = Path("c:/CivicFix_AI").resolve()
train_img_dir = root / "dataset/CivicFix_EXP03_Clean/train/images"
train_lbl_dir = root / "dataset/CivicFix_EXP03_Clean/train/labels"

train_imgs = sorted(list(train_img_dir.glob("*.jpg")) + list(train_img_dir.glob("*.png")))
train_lbls = sorted(list(train_lbl_dir.glob("*.txt")))

print(f"Total Training Images: {len(train_imgs)}")
print(f"Total Training Label Files: {len(train_lbls)}")

# Analyze empty / background images
empty_labels = 0
total_pothole_annos = 0
total_garbage_annos = 0
pothole_aspect_ratios = []
pothole_areas = []

for p in train_lbls:
    text = p.read_text().strip()
    if not text:
        empty_labels += 1
        continue
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 5:
            cid = int(parts[0])
            xc, yc, bw, bh = map(float, parts[1:5])
            if cid == 0:
                total_pothole_annos += 1
                aspect = bw / bh if bh > 0 else 1.0
                pothole_aspect_ratios.append(aspect)
                pothole_areas.append(bw * bh)
            elif cid == 1:
                total_garbage_annos += 1

print(f"Background (Empty Label) Images: {empty_labels} ({empty_labels / len(train_imgs) * 100:.2f}%)")
print(f"Pothole Annotations in Train: {total_pothole_annos}")
print(f"Garbage Annotations in Train: {total_garbage_annos}")
print(f"Pothole Aspect Ratio (width/height): Mean={np.mean(pothole_aspect_ratios):.2f}, Median={np.median(pothole_aspect_ratios):.2f}, P90={np.percentile(pothole_aspect_ratios, 90):.2f}, Max={np.max(pothole_aspect_ratios):.2f}")
print(f"Pothole Normalized Area: Mean={np.mean(pothole_areas):.4f}, Median={np.median(pothole_areas):.4f}, P10={np.percentile(pothole_areas, 10):.4f}")

# Check how many extreme aspect ratio potholes exist in train vs real-world
# Extreme aspect ratio > 2.5 (foreshortened by perspective)
extreme_aspect_train = sum(1 for a in pothole_aspect_ratios if a > 2.5)
print(f"Potholes with Aspect Ratio > 2.5 in Train: {extreme_aspect_train} ({extreme_aspect_train / len(pothole_aspect_ratios) * 100:.2f}%)")

train_summary = {
    "total_images": len(train_imgs),
    "empty_background_images": empty_labels,
    "pothole_annos": total_pothole_annos,
    "garbage_annos": total_garbage_annos,
    "pothole_aspect_ratio_mean": float(np.mean(pothole_aspect_ratios)),
    "pothole_aspect_ratio_median": float(np.median(pothole_aspect_ratios)),
    "pothole_aspect_gt_2_5_pct": float(extreme_aspect_train / len(pothole_aspect_ratios) * 100)
}

with open(root / "reports/train_set_summary.json", "w", encoding="utf-8") as f:
    json.dump(train_summary, f, indent=2)
print("Saved reports/train_set_summary.json")

