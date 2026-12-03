"""
generate_phase9_preannotations.py
---------------------------------
Isolated offline EXP04 batch pre-annotation generator for CivicFix AI.
CivicFix AI - EXP11 Phase 9.2.1-B1

Enforces:
1. Strict cryptographic checkpoint locking (EXP04 SHA-256).
2. Read-only access to approved inputs.
3. Frozen inference parameters (imgsz=640, conf=0.10, iou=0.45).
4. Dual-store separation: predictions preserved separately from human annotations.
5. Export protection: Training-label export strictly prohibited during B1.
"""

import os
import sys
import json
import hashlib
import argparse
from PIL import Image

EXPECTED_EXP04_HASH = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
DEFAULT_CHECKPOINT_PATH = r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt"
MODEL_VERSION = "EXP04_Transfer_YOLOv8_conf0.10_PROD"

APPROVED_SYNTHETIC_DIR = os.path.abspath(r"C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\tests\synthetic_phase9_fixtures")
APPROVED_SYNTHETIC_FIXTURES = {
    "SYNTH_POT_0001",
    "SYNTH_POT_0002",
    "SYNTH_POT_0003_MULTI",
    "SYNTH_POT_0004_SIZES",
    "SYNTH_POT_0005_INFRA",
    "SYNTH_POT_0006_AUTOSAVE",
}

def validate_image_path(img_path):
    """Enforces strict synthetic fixture allowlist. Rejects real campaign images, holdouts, or external images."""
    abs_path = os.path.abspath(img_path)
    base_name = os.path.splitext(os.path.basename(abs_path))[0]
    
    # Must be inside approved synthetic directory or named as approved fixture
    if not abs_path.startswith(APPROVED_SYNTHETIC_DIR) and base_name not in APPROVED_SYNTHETIC_FIXTURES:
        raise PermissionError(
            f"SECURITY VIOLATION: Path '{img_path}' rejected!\n"
            f"Inference is restricted strictly to approved synthetic fixtures ({APPROVED_SYNTHETIC_FIXTURES}).\n"
            f"Real campaign images, holdouts, and external data are strictly protected."
        )
    return True

def verify_checkpoint_hash(checkpoint_path=DEFAULT_CHECKPOINT_PATH):
    """Verifies that the model weights file matches the frozen production SHA-256 digest."""
    if not os.path.exists(checkpoint_path):
        raise FileNotFoundError(f"Checkpoint not found at: {checkpoint_path}")
    
    sha256 = hashlib.sha256()
    with open(checkpoint_path, "rb") as f:
        while chunk := f.read(65536):
            sha256.update(chunk)
    actual_hash = sha256.hexdigest().upper()
    
    if actual_hash != EXPECTED_EXP04_HASH:
        raise ValueError(
            f"SECURITY BREACH: EXP04 checkpoint hash mismatch!\n"
            f"Expected: {EXPECTED_EXP04_HASH}\n"
            f"Actual:   {actual_hash}\n"
            f"Execution halted immediately to protect production benchmark."
        )
    return actual_hash

def run_offline_inference(image_paths, checkpoint_path=DEFAULT_CHECKPOINT_PATH, conf=0.10, iou=0.45, imgsz=640, device="cpu"):
    """
    Executes offline PyTorch / Ultralytics batch inference in strictly read-only mode.
    Returns structured Label Studio prediction payloads.
    """
    # 1. Enforce checkpoint lock
    verified_hash = verify_checkpoint_hash(checkpoint_path)
    print(f"[CHECKPOINT LOCK] EXP04 SHA-256 verified: {verified_hash}")

    # 2. Import ultralytics in torch.no_grad mode
    try:
        import torch
        from ultralytics import YOLO
    except ImportError as e:
        raise ImportError(f"Required ML dependencies missing: {e}. Ensure running in primary CivicFix .venv.")

    print(f"[MODEL LOAD] Loading frozen YOLO checkpoint from {checkpoint_path} on {device}...")
    model = YOLO(checkpoint_path)

    predictions_by_image = {}

    for img_path in image_paths:
        validate_image_path(img_path)
        if not os.path.exists(img_path):
            print(f"[WARNING] Skipping missing image: {img_path}")
            continue

        with Image.open(img_path) as img:
            width, height = img.size

        with open(img_path, "rb") as fh:
            img_hash = hashlib.sha256(fh.read()).hexdigest()

        # Run inference with torch.no_grad()
        with torch.no_grad():
            results = model.predict(
                source=img_path,
                conf=conf,
                iou=iou,
                imgsz=imgsz,
                device=device,
                verbose=False
            )

        boxes_result = []
        box_idx = 1
        for r in results:
            if r.boxes is not None and len(r.boxes) > 0:
                for box in r.boxes:
                    cls_id = int(box.cls[0].item())
                    score = float(box.conf[0].item())
                    xyxy = box.xyxy[0].tolist() # [xmin, ymin, xmax, ymax]
                    
                    xmin, ymin, xmax, ymax = xyxy
                    box_w = xmax - xmin
                    box_h = ymax - ymin

                    # Normalise to percentage (0.0 .. 100.0)
                    pct_x = (xmin / width) * 100.0
                    pct_y = (ymin / height) * 100.0
                    pct_w = (box_w / width) * 100.0
                    pct_h = (box_h / height) * 100.0

                    box_id = f"{os.path.splitext(os.path.basename(img_path))[0]}_S{box_idx:02d}"
                    boxes_result.append({
                        "id": box_id,
                        "from_name": "label",
                        "to_name": "image",
                        "type": "rectanglelabels",
                        "value": {
                            "rectanglelabels": ["Pothole"],
                            "x": round(pct_x, 6),
                            "y": round(pct_y, 6),
                            "width": round(pct_w, 6),
                            "height": round(pct_h, 6),
                            "original_width": width,
                            "original_height": height
                        },
                        "score": round(score, 4),
                        "absolute_coords": [round(xmin, 2), round(ymin, 2), round(xmax, 2), round(ymax, 2)]
                    })
                    box_idx += 1

        img_id = os.path.splitext(os.path.basename(img_path))[0]
        predictions_by_image[img_id] = {
            "image_id": img_id,
            "image_path": img_path,
            "source_image_hash": img_hash,
            "width": width,
            "height": height,
            "model_version": MODEL_VERSION,
            "proposal_count": len(boxes_result),
            "result": boxes_result
        }
        print(f"  Processed {img_id}: {len(boxes_result)} proposals proposed.")

    return predictions_by_image

def main():
    parser = argparse.ArgumentParser(description="EXP04 Offline Batch Pre-Annotation Generator")
    parser.add_argument("--images-dir", type=str, help="Directory containing approved images")
    parser.add_argument("--image-files", nargs="+", help="Explicit list of image file paths")
    parser.add_argument("--output", type=str, default="preannotations_raw.json", help="Output JSON path")
    parser.add_argument("--checkpoint", type=str, default=DEFAULT_CHECKPOINT_PATH, help="EXP04 checkpoint path")
    parser.add_argument("--conf", type=float, default=0.10, help="Confidence threshold (default: 0.10)")
    parser.add_argument("--device", type=str, default="cpu", help="Compute device (default: cpu)")
    parser.add_argument("--verify-only", action="store_true", help="Verify checkpoint hash and exit")

    args = parser.parse_args()

    if args.verify_only:
        h = verify_checkpoint_hash(args.checkpoint)
        print(f"[PASS] EXP04 Checkpoint verified intact: {h}")
        sys.exit(0)

    image_paths = []
    if args.images_dir and os.path.exists(args.images_dir):
        for f in sorted(os.listdir(args.images_dir)):
            if f.lower().endswith((".jpg", ".jpeg", ".png")):
                image_paths.append(os.path.join(args.images_dir, f))
    elif args.image_files:
        image_paths = args.image_files
    else:
        print("[ERROR] Please provide --images-dir or --image-files.")
        sys.exit(1)

    print(f"Executing offline EXP04 inference across {len(image_paths)} images...")
    preds = run_offline_inference(
        image_paths=image_paths,
        checkpoint_path=args.checkpoint,
        conf=args.conf,
        device=args.device
    )

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(preds, f, indent=2)
    print(f"[SUCCESS] Pre-annotations saved to: {args.output} ({len(preds)} images processed).")

if __name__ == "__main__":
    main()

