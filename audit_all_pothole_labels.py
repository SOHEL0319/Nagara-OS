from pathlib import Path
import statistics

ROOT = Path(r"C:\CivicFix_AI\dataset\CivicFix_V1")

boxes = []

for split in ["train", "val", "test"]:
    label_dir = ROOT / split / "labels"

    for path in label_dir.glob("*.txt"):
        for line in path.read_text().splitlines():

            parts = line.split()

            if len(parts) != 5:
                continue

            cls, xc, yc, w, h = map(float, parts)

            if cls == 0:
                boxes.append(
                    (split, path.name, xc, yc, w, h)
                )

widths = [b[4] for b in boxes]
heights = [b[5] for b in boxes]

print("=" * 65)
print("CivicFix AI - FULL Pothole Annotation Audit")
print("=" * 65)

print("Total pothole boxes:", len(boxes))

print("Average width:", round(statistics.mean(widths), 4))
print("Average height:", round(statistics.mean(heights), 4))

print("Maximum width:", round(max(widths), 4))
print("Maximum height:", round(max(heights), 4))

print()
print("Width >= 0.50:", sum(w >= 0.50 for w in widths))
print("Width >= 0.70:", sum(w >= 0.70 for w in widths))
print("Height >= 0.40:", sum(h >= 0.40 for h in heights))

print()
print("Boxes by split:")

for split in ["train", "val", "test"]:
    count = sum(b[0] == split for b in boxes)
    print(split + ":", count)

print()
print("Largest 20 pothole boxes:")

for b in sorted(boxes, key=lambda x: x[4], reverse=True)[:20]:
    split, name, xc, yc, w, h = b

    print(
        split,
        name,
        "width=", round(w, 4),
        "height=", round(h, 4),
        "xc=", round(xc, 4),
        "yc=", round(yc, 4)
    )

print("=" * 65)