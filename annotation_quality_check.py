from pathlib import Path

ROOT = Path(r"C:\CivicFix_AI\dataset\CivicFix_V1")

total = 0
invalid = 0
out_of_range = 0
zero_size = 0
border_touching = 0

print("=" * 65)
print("CivicFix AI - Annotation Quality Check")
print("=" * 65)

for split in ["train", "val", "test"]:
    label_dir = ROOT / split / "labels"

    for path in label_dir.glob("*.txt"):
        for line_no, line in enumerate(path.read_text().splitlines(), 1):

            parts = line.split()

            if len(parts) != 5:
                invalid += 1
                print("INVALID FORMAT:", split, path.name, "line", line_no)
                continue

            try:
                cls, xc, yc, w, h = map(float, parts)
            except ValueError:
                invalid += 1
                print("INVALID NUMBER:", split, path.name, "line", line_no)
                continue

            total += 1

            if not (0 <= cls):
                invalid += 1
                print("INVALID CLASS:", split, path.name, "line", line_no)

            if not (0 <= xc <= 1 and 0 <= yc <= 1 and
                    0 < w <= 1 and 0 < h <= 1):
                out_of_range += 1
                print(
                    "OUT OF RANGE:",
                    split,
                    path.name,
                    line_no,
                    xc, yc, w, h
                )

            if w <= 0 or h <= 0:
                zero_size += 1

            x1 = xc - w / 2
            y1 = yc - h / 2
            x2 = xc + w / 2
            y2 = yc + h / 2

            if x1 <= 0 or y1 <= 0 or x2 >= 1 or y2 >= 1:
                border_touching += 1

print()
print("Total annotations:", total)
print("Invalid annotations:", invalid)
print("Out-of-range annotations:", out_of_range)
print("Zero/negative-size annotations:", zero_size)
print("Border-touching annotations:", border_touching)

print("=" * 65)