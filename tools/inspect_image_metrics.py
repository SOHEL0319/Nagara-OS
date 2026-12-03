import json
import time
from pathlib import Path
from PIL import Image, ImageStat
import numpy as np

t0 = time.time()
review_dir = Path("reports/EXP07_design_review/EXP07_Human_Review")
with open(review_dir / "human_review_decisions.json", encoding="utf-8") as f:
    data = json.load(f)

candidates = data["candidates"]
print(f"Total candidates: {len(candidates)}")

results = []
for c in candidates:
    img_path = (review_dir / c["web_rel_path"]).resolve()
    assert img_path.exists(), f"Missing: {img_path}"
    with Image.open(img_path) as im:
        w, h = im.size
        stat = ImageStat.Stat(im)
        mean_brightness = float(np.mean(stat.mean))
        std_contrast = float(np.mean(stat.stddev))
        aspect_ratio = round(w / h, 2)
        
        # Compute sharpness on standardized max 1280px resolution to ensure comparability and speed
        scale = min(1.0, 1280.0 / max(w, h))
        if scale < 1.0:
            thumb_size = (int(w * scale), int(h * scale))
            im_resized = im.resize(thumb_size, Image.Resampling.BILINEAR)
            gray = im_resized.convert("L")
        else:
            gray = im.convert("L")
            
        arr = np.array(gray, dtype=np.float32)
        lap = (
            -4.0 * arr[1:-1, 1:-1]
            + arr[:-2, 1:-1]
            + arr[2:, 1:-1]
            + arr[1:-1, :-2]
            + arr[1:-1, 2:]
        )
        sharpness_var = float(np.var(lap))
        
        # Check exposure flags
        exposure_status = "NORMAL"
        if mean_brightness < 45:
            exposure_status = "UNDEREXPOSED"
        elif mean_brightness > 210:
            exposure_status = "OVEREXPOSED"
            
        contrast_status = "NORMAL"
        if std_contrast < 35:
            contrast_status = "LOW_CONTRAST"
            
        blur_status = "SHARP"
        if sharpness_var < 50:
            blur_status = "BLURRY"
        elif sharpness_var < 100:
            blur_status = "SLIGHT_BLUR"
            
        record = {
            "candidate_id": c["candidate_id"],
            "category": c["category"],
            "round": c["acquisition_round"],
            "dims": f"{w}x{h}",
            "aspect_ratio": aspect_ratio,
            "sharpness_var": round(sharpness_var, 1),
            "blur_status": blur_status,
            "brightness": round(mean_brightness, 1),
            "exposure_status": exposure_status,
            "contrast": round(std_contrast, 1),
            "contrast_status": contrast_status,
            "file_size": c["file_size"],
            "sha256": c["sha256"],
            "dhash": c["dhash"],
            "original_audit_decision": c["original_audit_decision"],
            "audit_reason": c["audit_reason"]
        }
        results.append(record)
        print(f"[{c['candidate_id']}] {w}x{h} (ar={aspect_ratio}), sharp={sharpness_var:.1f} ({blur_status}), bright={mean_brightness:.1f} ({exposure_status}), cont={std_contrast:.1f} ({contrast_status})")

output_file = review_dir / "image_metrics_audit.json"
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print(f"Successfully processed and saved metrics for {len(results)} images in {time.time()-t0:.2f}s to {output_file}")
