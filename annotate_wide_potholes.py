from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(r"C:\CivicFix_AI\dataset\CivicFix_V1")
OUT = Path(r"C:\CivicFix_AI\wide_pothole_annotated")

OUT.mkdir(parents=True, exist_ok=True)

count = 0

for split in ["train", "val", "test"]:
    label_dir = ROOT / split / "labels"
    image_dir = ROOT / split / "images"

    for label_file in label_dir.glob("*.txt"):

        wide_boxes = []

        for line in label_file.read_text().splitlines():
            parts = line.split()

            if len(parts) != 5:
                continue

            cls, xc, yc, w, h = map(float, parts)

            if cls == 0 and w >= 0.70:
                wide_boxes.append((xc, yc, w, h))

        if not wide_boxes:
            continue

        image_file = image_dir / (label_file.stem + ".jpg")

        if not image_file.exists():
            continue

        img = Image.open(image_file).convert("RGB")
        draw = ImageDraw.Draw(img)

        image_w, image_h = img.size

        for xc, yc, w, h in wide_boxes:

            x1 = int((xc - w / 2) * image_w)
            y1 = int((yc - h / 2) * image_h)
            x2 = int((xc + w / 2) * image_w)
            y2 = int((yc + h / 2) * image_h)

            draw.rectangle(
                [x1, y1, x2, y2],
                outline="red",
                width=5
            )

        output_file = OUT / f"{split}_{image_file.name}"
        img.save(output_file)

        count += 1

print("=" * 60)
print("CivicFix AI - Wide Pothole Annotation Review")
print("=" * 60)
print("Annotated images:", count)
print("Saved to:", OUT)
print("=" * 60)