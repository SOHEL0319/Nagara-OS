from pathlib import Path
import statistics

LABEL_DIR = Path(r"C:\CivicFix_AI\dataset\CivicFix_V1\test\labels")

boxes = []

for path in LABEL_DIR.glob("*.txt"):
    for line in path.read_text().splitlines():
        p = line.split()

        if len(p) != 5:
            continue

        cls, xc, yc, w, h = map(float, p)

        if cls == 0:
            boxes.append((path.name, xc, yc, w, h))

widths = [b[3] for b in boxes]
heights = [b[4] for b in boxes]

print("=" * 55)
print("CivicFix - Pothole Annotation Audit")
print("=" * 55)

print("Total pothole boxes:", len(boxes))

if boxes:
    print("Average width:", round(statistics.mean(widths), 4))
    print("Average height:", round(statistics.mean(heights), 4))
    print("Maximum width:", round(max(widths), 4))
    print("Maximum height:", round(max(heights), 4))

    print("Boxes with width >= 0.50:", sum(w >= 0.50 for w in widths))
    print("Boxes with width >= 0.70:", sum(w >= 0.70 for w in widths))
    print("Boxes with height >= 0.40:", sum(h >= 0.40 for h in heights))

    print()
    print("Largest 20 pothole boxes:")

    for name, xc, yc, w, h in sorted(
        boxes, key=lambda x: x[3], reverse=True
    )[:20]:
        print(
            name,
            "width=", round(w, 4),
            "height=", round(h, 4),
            "xc=", round(xc, 4),
            "yc=", round(yc, 4)
        )

else:
    print("No pothole boxes found.")

print("=" * 55)
