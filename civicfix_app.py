from pathlib import Path
import sys
from ultralytics import YOLO

MODEL_PATH = Path(
    r"C:\CivicFix_AI\checkpoints\V1_final\CivicFix_V1_best.pt"
)

OUTPUT_DIR = Path(r"C:\CivicFix_AI\civicfix_results")

CONF = 0.35
IMG_SIZE = 640


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print(r'python civicfix_app.py "C:\path\to\road_image.jpg"')
        return

    image_path = Path(sys.argv[1])

    if not MODEL_PATH.exists():
        print("ERROR: CivicFix model not found.")
        return

    if not image_path.exists():
        print("ERROR: Image not found.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    model = YOLO(str(MODEL_PATH))

    print("=" * 60)
    print("CivicFix AI")
    print("=" * 60)
    print("Image:", image_path.name)
    print("Model: CivicFix V1")
    print("GPU: NVIDIA GeForce RTX 4050")
    print("Confidence:", CONF)
    print()

    result = model.predict(
        source=str(image_path),
        imgsz=IMG_SIZE,
        conf=CONF,
        device=0,
        save=True,
        project=str(OUTPUT_DIR),
        name="latest",
        exist_ok=True,
        verbose=False
    )[0]

    potholes = 0
    garbage = 0

    print("DETECTIONS")
    print("-" * 60)

    for i, box in enumerate(result.boxes, 1):
        class_id = int(box.cls[0])
        confidence = float(box.conf[0])
        class_name = model.names[class_id]

        x1, y1, x2, y2 = map(float, box.xyxy[0])

        print(
            f"{i}. {class_name} | "
            f"confidence={confidence:.3f} | "
            f"box=({x1:.0f},{y1:.0f},{x2:.0f},{y2:.0f})"
        )

        if class_name == "pothole":
            potholes += 1

        elif class_name == "garbage_overflow":
            garbage += 1

    print()
    print("SUMMARY")
    print("-" * 60)
    print("Potholes:", potholes)
    print("Garbage overflow:", garbage)

    if potholes == 0 and garbage == 0:
        print("Status: No CivicFix issues detected.")
    else:
        if potholes > 0:
            print("Status: Road damage detected.")

        if garbage > 0:
            print("Status: Garbage overflow detected.")

    print()
    print("Annotated result:")
    print(OUTPUT_DIR / "latest" / image_path.name)

    print("=" * 60)


if __name__ == "__main__":
    main()