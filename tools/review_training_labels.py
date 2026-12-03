#!/usr/bin/env python3
r"""
CivicFix AI — Training Label Visual Review Tool
Provides batch review, visual inspection previews, and launcher for civicfix_annotator.py
targeting priority human review candidates in CivicFix_Enhanced_V2.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# Set UTF-8 encoding
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
V2_ROOT = PROJECT_ROOT / "dataset" / "CivicFix_Enhanced_V2"
REPORTS_ROOT = PROJECT_ROOT / "reports"
PREVIEWS_DIR = REPORTS_ROOT / "review_previews"

ANNOTATOR_SCRIPT = PROJECT_ROOT / "civicfix_annotator.py"

PRIORITY_ITEMS = [
    {
        "index": 1,
        "name": "hist_train_India_002068.jpg",
        "issue": "GIANT ROAD-SPANNING BOX (w=0.9944 / 99.4% width)",
        "recommendation": "Inspect and split into localized discrete craters"
    },
    {
        "index": 2,
        "name": "hist_train_India_002991.jpg",
        "issue": "GIANT ROAD-SPANNING BOX (w=0.9569)",
        "recommendation": "Inspect and split across lanes"
    },
    {
        "index": 3,
        "name": "hist_train_India_001960.jpg",
        "issue": "GIANT ROAD-SPANNING BOX (w=0.9264)",
        "recommendation": "Inspect core damaged region"
    },
    {
        "index": 4,
        "name": "hist_train_India_008339.jpg",
        "issue": "GIANT ROAD-SPANNING BOX (w=0.9042)",
        "recommendation": "Inspect multi-crater cluster"
    },
    {
        "index": 5,
        "name": "hist_train_India_003200.jpg",
        "issue": "GIANT ROAD-SPANNING BOX (w=0.8986)",
        "recommendation": "Inspect lane cavities"
    },
    {
        "index": 6,
        "name": "hist_train_India_007907.jpg",
        "issue": "WIDE HORIZONTAL STRIP (w=0.7542, aspect=6.70)",
        "recommendation": "Inspect and split into discrete potholes"
    },
    {
        "index": 7,
        "name": "rw_train_00003_00003_e43927fd.jpg",
        "issue": "REAL-WORLD WIDE PERSPECTIVE BOX (w=0.8022, area=0.341)",
        "recommendation": "Inspect and tighten box around crater boundary"
    },
    {
        "index": 8,
        "name": "hist_train_India_002004.jpg",
        "issue": "EXTREME JOINT GAP (aspect=15.83, h=0.0333)",
        "recommendation": "Inspect whether physical cavity exists or transverse construction seam"
    },
    {
        "index": 9,
        "name": "hist_train_India_000857.jpg",
        "issue": "EXTREME JOINT GAP (aspect=9.13, w=0.6847)",
        "recommendation": "Inspect transverse joint gap"
    },
    {
        "index": 10,
        "name": "hist_train_India_001443.jpg",
        "issue": "EXTREME JOINT GAP (aspect=7.28, w=0.7181)",
        "recommendation": "Inspect construction joint"
    },
    {
        "index": 11,
        "name": "hist_train_India_000272.jpg",
        "issue": "EXTREME JOINT GAP (aspect=7.18)",
        "recommendation": "Inspect road seam line"
    },
    {
        "index": 12,
        "name": "hist_train_India_000145.jpg",
        "issue": "LINEAR CRACK (aspect=5.33, h=0.0708)",
        "recommendation": "Inspect whether pothole bowl depth exists"
    },
    {
        "index": 13,
        "name": "hist_train_India_000319.jpg",
        "issue": "VERTICAL LONGITUDINAL SEAM (inv_aspect=4.33)",
        "recommendation": "Inspect vertical lane joint"
    },
    {
        "index": 14,
        "name": "hist_train_India_000260.jpg",
        "issue": "VERTICAL CRACK (inv_aspect=3.98)",
        "recommendation": "Inspect vertical fatigue crack"
    },
    {
        "index": 15,
        "name": "hist_train_India_004920.jpg",
        "issue": "DUPLICATES CLEANED (Verified 2 boxes)",
        "recommendation": "Verify remaining 2 canonical boxes"
    }
]


def list_priority_items():
    print("=" * 80)
    print("CIVICFIX AI — TRAINING LABEL HUMAN REVIEW CANDIDATES (CivicFix_Enhanced_V2)")
    print("=" * 80)
    print(f"{'Idx':<4} {'Image Filename':<36} {'Priority Issue':<38}")
    print("-" * 80)
    for it in PRIORITY_ITEMS:
        print(f"[{it['index']:02d}] {it['name']:<36} {it['issue']:<38}")
    print("=" * 80)
    print("To render visual annotated inspection images: python tools/review_training_labels.py --render")
    print("To open in GUI annotator: python tools/review_training_labels.py --open <index>")


def render_visual_previews():
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\nRendering annotated review previews to: {PREVIEWS_DIR}...")
    
    img_dir = V2_ROOT / "train" / "images"
    lbl_dir = V2_ROOT / "train" / "labels"

    count = 0
    for it in PRIORITY_ITEMS:
        img_name = it["name"]
        img_path = img_dir / img_name
        lbl_path = lbl_dir / f"{Path(img_name).stem}.txt"

        if not img_path.exists():
            continue

        with Image.open(img_path).convert("RGB") as img:
            draw = ImageDraw.Draw(img)
            w_img, h_img = img.size

            boxes = []
            if lbl_path.exists():
                lines = lbl_path.read_text(encoding="utf-8").splitlines()
                for line in lines:
                    p = line.strip().split()
                    if len(p) == 5:
                        cls_id, xc, yc, w, h = int(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4])
                        boxes.append((cls_id, xc, yc, w, h))

            for b_idx, (cls_id, xc, yc, w, h) in enumerate(boxes, 1):
                x1 = int((xc - w/2) * w_img)
                y1 = int((yc - h/2) * h_img)
                x2 = int((xc + w/2) * w_img)
                y2 = int((yc + h/2) * h_img)
                aspect = w / h if h > 0 else 0

                color = "#FF2D55" if cls_id == 0 else "#FF9500"
                draw.rectangle([x1, y1, x2, y2], outline=color, width=4)
                
                label_text = f"#{b_idx} Pothole (w={w:.2f}, h={h:.2f}, asp={aspect:.1f})"
                draw.text((x1 + 4, max(0, y1 - 18)), label_text, fill=color)

            # Draw banner at top
            draw.rectangle([0, 0, w_img, 30], fill="#1C1C1E")
            banner = f"REVIEW #{it['index']:02d}: {it['issue']}"
            draw.text((8, 8), banner, fill="#FFFFFF")

            out_p = PREVIEWS_DIR / f"review_{it['index']:02d}_{Path(img_name).stem}.jpg"
            img.save(out_p, quality=92)
            count += 1
            print(f"  + Saved preview [{it['index']:02d}]: {out_p.name}")

    print(f"Rendered {count} inspection preview images successfully in {PREVIEWS_DIR}!")


def open_annotator_on_item(idx):
    matched = next((it for it in PRIORITY_ITEMS if it["index"] == idx), None)
    if not matched:
        print(f"Error: Invalid index {idx}. Valid indices: 1 to {len(PRIORITY_ITEMS)}")
        return

    img_name = matched["name"]
    img_path = V2_ROOT / "train" / "images" / img_name
    if not img_path.exists():
        print(f"Error: Image {img_path} not found!")
        return

    print(f"Launching CivicFix Annotator on Priority Item #{idx}: {img_name}...")
    subprocess.Popen([sys.executable, str(ANNOTATOR_SCRIPT), str(img_path)])


def main():
    parser = argparse.ArgumentParser(description="CivicFix AI - Training Label Visual Review Tool")
    parser.add_argument("--list", action="store_true", help="List all priority review candidates")
    parser.add_argument("--render", action="store_true", help="Render annotated previews with bounding boxes")
    parser.add_argument("--open", type=int, help="Open image in civicfix_annotator.py by index")
    args = parser.parse_args()

    if args.render:
        render_visual_previews()
    elif args.open is not None:
        open_annotator_on_item(args.open)
    else:
        list_priority_items()
        render_visual_previews()


if __name__ == "__main__":
    main()
