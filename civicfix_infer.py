from pathlib import Path
import sys
from ultralytics import YOLO

MODEL = Path(r"C:\CivicFix_AI\checkpoints\V1_final\CivicFix_V1_best.pt")
OUTPUT = Path(r"C:\CivicFix_AI\inference_results")

if len(sys.argv) < 2:
    print("Usage:")
    print(r'python civicfix_infer.py "C:\path\to\image.jpg"')
    raise SystemExit(1)

IMAGE = Path(sys.argv[1])

if not MODEL.exists():
    raise FileNotFoundError(f"Model not found: {MODEL}")

if not IMAGE.exists():
    raise FileNotFoundError(f"Image not found: {IMAGE}")

OUTPUT.mkdir(parents=True, exist_ok=True)

model = YOLO(str(MODEL))

print("=" * 60)
print("CivicFix AI - Image Detection")
print("=" * 60)
print("Image:", IMAGE)
print("Model:", MODEL)
print("GPU: NVIDIA RTX 4050")
print()

results = model.predict(
    source=str(IMAGE),
    imgsz=640,
    conf=0.35,
    device=0,
    save=True,
    project=str(OUTPUT),
    name="latest",
    exist_ok=True,
    verbose=False
)

result = results[0]

print("Detections:", len(result.boxes))

for i, box in enumerate(result.boxes, 1):
    cls_id = int(box.cls[0])
    conf = float(box.conf[0])
    x1, y1, x2, y2 = box.xyxy[0].tolist()

    print(
        f"{i}. {model.names[cls_id]} "
        f"confidence={conf:.3f} "
        f"box=({x1:.1f},{y1:.1f},{x2:.1f},{y2:.1f})"
    )

print()
print("Saved result:")
print(OUTPUT / "latest")
print("=" * 60)