from pathlib import Path
import shutil

ROOT = Path(r"C:\CivicFix_AI\dataset\CivicFix_V1")
OUT = Path(r"C:\CivicFix_AI\wide_pothole_review")

OUT.mkdir(parents=True, exist_ok=True)

found = []

for split in ["train", "val", "test"]:
    label_dir = ROOT / split / "labels"
    image_dir = ROOT / split / "images"

    for label_file in label_dir.glob("*.txt"):
        for line in label_file.read_text().splitlines():
            p = line.split()

            if len(p) != 5:
                continue

            cls, xc, yc, w, h = map(float, p)

            if cls == 0 and w >= 0.70:
                image_file = image_dir / (label_file.stem + ".jpg")

                if image_file.exists():
                    dest = OUT / f"{split}_{image_file.name}"
                    shutil.copy2(image_file, dest)
                    found.append((split, image_file.name, w, h))

print("=" * 60)
print("CivicFix AI - Wide Pothole Review")
print("=" * 60)
print("Images copied:", len(found))
print("Review folder:", OUT)
print()

for split, name, w, h in sorted(found, key=lambda x: x[2], reverse=True):
    print(
        split,
        name,
        "width=", round(w, 4),
        "height=", round(h, 4)
    )

print("=" * 60)