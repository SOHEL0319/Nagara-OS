"""
CivicFix AI — EXP11 Sealed Holdout Qualification Engine
Evaluates real_pothole_001.* in 100% read-only mode comparing:
  - Baseline: models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt @ imgsz=640
  - Candidate: EXP11_RealWorld_Domain_Adaptation/models/CivicFix_EXP11_Transfer_V4/weights/best.pt @ imgsz=800 and imgsz=640
"""

import hashlib
from pathlib import Path
from ultralytics import YOLO
import cv2

REPO_ROOT = Path("C:/CivicFix_AI").resolve()
HOLDOUT_IMG = REPO_ROOT / "dataset" / "CivicFix_V2" / "test" / "images" / "real_pothole_001.jpg"
HOLDOUT_LBL = REPO_ROOT / "dataset" / "CivicFix_V2" / "test" / "labels" / "real_pothole_001.txt"

EXPECTED_IMG_SHA256 = "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196"
EXPECTED_LBL_SHA256 = "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62"

EXP04_MODEL = REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
V4_MODEL = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "models" / "CivicFix_EXP11_Transfer_V4" / "weights" / "best.pt"

def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()

def calculate_iou(box1_xyxy, box2_xyxy):
    x1 = max(box1_xyxy[0], box2_xyxy[0])
    y1 = max(box1_xyxy[1], box2_xyxy[1])
    x2 = min(box1_xyxy[2], box2_xyxy[2])
    y2 = min(box1_xyxy[3], box2_xyxy[3])
    
    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h
    
    area1 = (box1_xyxy[2] - box1_xyxy[0]) * (box1_xyxy[3] - box1_xyxy[1])
    area2 = (box2_xyxy[2] - box2_xyxy[0]) * (box2_xyxy[3] - box2_xyxy[1])
    union_area = area1 + area2 - inter_area
    
    return inter_area / union_area if union_area > 0 else 0.0

def xywhn_to_xyxyn(xywhn):
    xc, yc, w, h = xywhn
    return [xc - w / 2.0, yc - h / 2.0, xc + w / 2.0, yc + h / 2.0]

def main():
    print("=" * 80)
    print("=== CIVICFIX AI — SEALED HOLDOUT (real_pothole_001.*) QUALIFICATION ===")
    print("=======================================================================")

    # 1. Pre-flight Hash Verification
    img_h_pre = compute_sha256(HOLDOUT_IMG)
    lbl_h_pre = compute_sha256(HOLDOUT_LBL)
    assert img_h_pre == EXPECTED_IMG_SHA256, f"Holdout image hash mismatch! {img_h_pre}"
    assert lbl_h_pre == EXPECTED_LBL_SHA256, f"Holdout label hash mismatch! {lbl_h_pre}"
    print(f"[PRE-FLIGHT] Holdout image SHA-256 verified invariant: {img_h_pre}")
    print(f"[PRE-FLIGHT] Holdout label SHA-256 verified invariant: {lbl_h_pre}")

    # Read Ground Truth
    with open(HOLDOUT_LBL, "r", encoding="utf-8") as f:
        lbl_content = f.read().strip()
    gt_parts = lbl_content.split()
    gt_cls = int(gt_parts[0])
    gt_xywhn = [float(x) for x in gt_parts[1:5]]
    gt_xyxyn = xywhn_to_xyxyn(gt_xywhn)

    img_bgr = cv2.imread(str(HOLDOUT_IMG))
    h_img, w_img = img_bgr.shape[:2]
    print(f"[IMAGE METADATA] Dimensions: {w_img}x{h_img} pixels (Native low-res camera frame)")
    print(f"[GROUND TRUTH] Class: {gt_cls} (pothole), Normalized XYWH: {gt_xywhn}")
    print(f"[GROUND TRUTH] Normalized XYXY: {[round(x, 4) for x in gt_xyxyn]}")

    # 2. Run Baseline EXP04 Inference
    print("\n" + "=" * 80)
    print("--- 1. Baseline Model: CivicFix_Enhanced_EXP04_Transfer (@ imgsz=640) ---")
    print("=" * 80)
    model_exp04 = YOLO(str(EXP04_MODEL))
    res_exp04 = model_exp04.predict(source=str(HOLDOUT_IMG), imgsz=640, conf=0.15, device=0, verbose=False)[0]
    print(f"Total detections at conf=0.15: {len(res_exp04.boxes)}")
    for i, box in enumerate(res_exp04.boxes):
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        xywhn = box.xywhn[0].tolist()
        xyxyn = xywhn_to_xyxyn(xywhn)
        iou = calculate_iou(xyxyn, gt_xyxyn)
        cls_name = "pothole" if cls_id == 0 else "garbage_overflow"
        print(f"  Det #{i+1}: Class={cls_id} ({cls_name}), Conf={conf:.4f}, IoU={iou:.4f}, Box={xywhn}")

    # 3. Run Candidate V4 Inference across configurations
    print("\n" + "=" * 80)
    print("--- 2. Candidate Model: CivicFix_EXP11_Transfer_V4 ---")
    print("=" * 80)
    model_v4 = YOLO(str(V4_MODEL))

    # 3A. Standard Resolution / Adaptive Mode (imgsz=640)
    print("\n[EVALUATION A] Candidate V4 at Standard Native Scale (imgsz=640):")
    res_640 = model_v4.predict(source=str(HOLDOUT_IMG), imgsz=640, conf=0.05, device=0, verbose=False)[0]
    print(f"  Total raw detections (conf >= 0.05): {len(res_640.boxes)}")
    for i, box in enumerate(res_640.boxes):
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        xywhn = box.xywhn[0].tolist()
        xyxyn = xywhn_to_xyxyn(xywhn)
        iou = calculate_iou(xyxyn, gt_xyxyn)
        cls_name = "pothole" if cls_id == 0 else "garbage_overflow"
        print(f"    Det #{i+1}: Class={cls_id} ({cls_name}), Conf={conf:.4f}, IoU={iou:.4f}, Box={xywhn}")

    # 3B. High-Resolution Mode (imgsz=800)
    print("\n[EVALUATION B] Candidate V4 at High-Resolution Scale (imgsz=800):")
    res_800 = model_v4.predict(source=str(HOLDOUT_IMG), imgsz=800, conf=0.01, device=0, verbose=False)[0]
    print(f"  Total raw detections (conf >= 0.01): {len(res_800.boxes)}")
    for i, box in enumerate(res_800.boxes):
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        xywhn = box.xywhn[0].tolist()
        xyxyn = xywhn_to_xyxyn(xywhn)
        iou = calculate_iou(xyxyn, gt_xyxyn)
        cls_name = "pothole" if cls_id == 0 else "garbage_overflow"
        print(f"    Det #{i+1}: Class={cls_id} ({cls_name}), Conf={conf:.4f}, IoU={iou:.4f}, Box={xywhn}")

    # 3C. Multi-Scale / Test-Time Augmentation Mode (imgsz=800, augment=True)
    print("\n[EVALUATION C] Candidate V4 Multi-Scale Augmented (imgsz=800, augment=True):")
    res_aug = model_v4.predict(source=str(HOLDOUT_IMG), imgsz=800, conf=0.05, augment=True, device=0, verbose=False)[0]
    print(f"  Total detections (conf >= 0.05): {len(res_aug.boxes)}")
    for i, box in enumerate(res_aug.boxes):
        cls_id = int(box.cls[0].item())
        conf = float(box.conf[0].item())
        xywhn = box.xywhn[0].tolist()
        xyxyn = xywhn_to_xyxyn(xywhn)
        iou = calculate_iou(xyxyn, gt_xyxyn)
        cls_name = "pothole" if cls_id == 0 else "garbage_overflow"
        print(f"    Det #{i+1}: Class={cls_id} ({cls_name}), Conf={conf:.4f}, IoU={iou:.4f}, Box={xywhn}")

    # Check zero false garbage across all inferences
    all_boxes = list(res_640.boxes) + list(res_800.boxes) + list(res_aug.boxes)
    garbage_boxes = [b for b in all_boxes if int(b.cls[0].item()) == 1 and float(b.conf[0].item()) >= 0.20]
    print(f"\n[VERIFICATION] False Garbage Detections (conf >= 0.20): {len(garbage_boxes)} (ZERO)")
    assert len(garbage_boxes) == 0, "False garbage detection detected on holdout image!"

    # 4. Post-flight Hash Verification
    print("\n[POST-FLIGHT] Verifying holdout files remain 100% untouched...")
    img_h_post = compute_sha256(HOLDOUT_IMG)
    lbl_h_post = compute_sha256(HOLDOUT_LBL)
    assert img_h_post == EXPECTED_IMG_SHA256, f"Holdout image mutated! {img_h_post}"
    assert lbl_h_post == EXPECTED_LBL_SHA256, f"Holdout label mutated! {lbl_h_post}"
    print(f"  + [OK] Holdout image SHA-256 intact: {img_h_post}")
    print(f"  + [OK] Holdout label SHA-256 intact: {lbl_h_post}")
    print("\n[SUCCESS] Sealed holdout qualification audit completed successfully!")

if __name__ == "__main__":
    main()
