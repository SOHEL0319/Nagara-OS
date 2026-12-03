"""
CivicFix AI - Image Quality Screening Tool
Performs automated image quality assessment:
- Decodability & file format
- Resolution check (target: >= 1280x720)
- Blur score via Laplacian variance
- Luminance / exposure check (under/over-exposed detection)
- Outputs detailed quality metrics.
"""

import sys
import csv
import argparse
from pathlib import Path
from PIL import Image
import numpy as np
import cv2

def assess_image_quality(filepath):
    p = Path(filepath)
    res = {
        "filename": p.name,
        "filepath": str(p),
        "status": "PASS",
        "width": 0,
        "height": 0,
        "format": "UNKNOWN",
        "file_size_bytes": p.stat().st_size if p.exists() else 0,
        "blur_score": 0.0,
        "mean_luminance": 0.0,
        "flags": []
    }
    
    # Check decode
    try:
        with Image.open(p) as img:
            res["width"], res["height"] = img.size
            res["format"] = img.format if img.format else p.suffix[1:].upper()
            img_rgb = img.convert("RGB")
    except Exception as e:
        res["status"] = "CORRUPT"
        res["flags"].append(f"DECODE_ERROR_{str(e)[:15]}")
        return res

    # Resolution check (target: >= 1280x720 or at least 720p equivalent)
    if res["width"] < 640 or res["height"] < 480:
        res["flags"].append("SEVERELY_LOW_RES")
        res["status"] = "FLAGGED"
    elif res["width"] < 1280 and res["height"] < 720:
        res["flags"].append("SUB_HD_RESOLUTION")

    # Compute blur score (Laplacian variance)
    np_img = np.array(img_rgb)
    gray = cv2.cvtColor(np_img, cv2.COLOR_RGB2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    res["blur_score"] = round(laplacian_var, 2)
    
    # If Laplacian variance is very low (< 50.0), flag as blurry
    if laplacian_var < 50.0:
        res["flags"].append("BLURRY")
        res["status"] = "FLAGGED"

    # Compute luminance / exposure
    mean_lum = float(np.mean(gray))
    res["mean_luminance"] = round(mean_lum, 2)
    if mean_lum < 30.0:
        res["flags"].append("UNDEREXPOSED")
        res["status"] = "FLAGGED"
    elif mean_lum > 230.0:
        res["flags"].append("OVEREXPOSED")
        res["status"] = "FLAGGED"

    if not res["flags"]:
        res["status"] = "PASS"
        res["flags"].append("CLEAN")
        
    return res

def screen_folder(folder_path, out_csv=None, dry_run=False):
    target = Path(folder_path)
    if not target.exists():
        print(f"Folder not found: {target}")
        return []

    imgs = [f for f in target.rglob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]]
    print(f"Screening {len(imgs)} images in {target}...")
    
    results = []
    for img in imgs:
        q = assess_image_quality(img)
        results.append(q)

    pass_cnt = sum(1 for r in results if r["status"] == "PASS")
    flag_cnt = sum(1 for r in results if r["status"] == "FLAGGED")
    corrupt_cnt = sum(1 for r in results if r["status"] == "CORRUPT")
    print(f"Screening complete: {pass_cnt} PASS, {flag_cnt} FLAGGED, {corrupt_cnt} CORRUPT")

    if out_csv and not dry_run:
        out_p = Path(out_csv)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = ["filename", "filepath", "status", "width", "height", "format", "file_size_bytes", "blur_score", "mean_luminance", "flags"]
        with open(out_p, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in results:
                row = dict(r)
                row["flags"] = "; ".join(row["flags"])
                writer.writerow(row)
        print(f"Saved quality report to {out_p}")
        
    return results

def main():
    parser = argparse.ArgumentParser(description="Screen image quality")
    parser.add_argument("folder", help="Folder containing images")
    parser.add_argument("--out", default=None, help="Output CSV path")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    screen_folder(args.folder, out_csv=args.out, dry_run=args.dry_run)

if __name__ == "__main__":
    main()

