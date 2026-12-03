"""
CivicFix AI — Hard Negative Mining Pipeline (Task 5)
Provides automated and manual mechanisms to collect, categorize, and preserve
false-positive detections as background training candidates without modifying
frozen benchmark distributions.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import time
from typing import Dict, Any, List, Optional, Union
import uuid

BASE_DIR = Path(__file__).resolve().parent.parent
HARD_NEGATIVES_DIR = Path(os.environ.get("CIVICFIX_HARD_NEGATIVES_DIR", BASE_DIR / "hard_negatives")).resolve()
HN_IMAGES_DIR = HARD_NEGATIVES_DIR / "images"
HN_METADATA_DIR = HARD_NEGATIVES_DIR / "metadata"
HN_MANIFEST_PATH = HARD_NEGATIVES_DIR / "manifest.jsonl"

try:
    for d in [HARD_NEGATIVES_DIR, HN_IMAGES_DIR, HN_METADATA_DIR]:
        d.mkdir(parents=True, exist_ok=True)
except OSError:
    HARD_NEGATIVES_DIR = Path("/tmp/civicfix_hard_negatives").resolve()
    HN_IMAGES_DIR = HARD_NEGATIVES_DIR / "images"
    HN_METADATA_DIR = HARD_NEGATIVES_DIR / "metadata"
    HN_MANIFEST_PATH = HARD_NEGATIVES_DIR / "manifest.jsonl"
    for d in [HARD_NEGATIVES_DIR, HN_IMAGES_DIR, HN_METADATA_DIR]:
        d.mkdir(parents=True, exist_ok=True)

VALID_REASON_CATEGORIES = [
    "auto_rickshaw",
    "car",
    "motorcycle",
    "bus",
    "truck",
    "person",
    "shadow",
    "reflection",
    "wet_reflection",
    "road_marking",
    "manhole",
    "gravel",
    "crack",
    "repaired_asphalt",
    "puddle",
    "road_debris",
    "other"
]

class HardNegativeMiner:
    """Manages ingestion and persistence of human-rejected false positives."""

    @classmethod
    def set_storage_dir(cls, custom_dir: Union[str, Path]):
        """Overrides hard negatives storage directory for test isolation."""
        global HARD_NEGATIVES_DIR, HN_IMAGES_DIR, HN_METADATA_DIR, HN_MANIFEST_PATH
        HARD_NEGATIVES_DIR = Path(custom_dir).resolve()
        HN_IMAGES_DIR = HARD_NEGATIVES_DIR / "images"
        HN_METADATA_DIR = HARD_NEGATIVES_DIR / "metadata"
        HN_MANIFEST_PATH = HARD_NEGATIVES_DIR / "manifest.jsonl"
        for d in [HARD_NEGATIVES_DIR, HN_IMAGES_DIR, HN_METADATA_DIR]:
            d.mkdir(parents=True, exist_ok=True)
        if not HN_MANIFEST_PATH.exists():
            HN_MANIFEST_PATH.touch()

    @classmethod
    def reset_storage_dir(cls):
        """Restores hard negatives directory to default or environment-configured path."""
        global HARD_NEGATIVES_DIR, HN_IMAGES_DIR, HN_METADATA_DIR, HN_MANIFEST_PATH
        default_dir = Path(os.environ.get("CIVICFIX_HARD_NEGATIVES_DIR", BASE_DIR / "hard_negatives")).resolve()
        cls.set_storage_dir(default_dir)

    @classmethod
    def save_hard_negative(
        cls,
        image_path: str,
        predicted_class: str,
        confidence: float,
        bbox_xyxy: List[float],
        human_decision: str = "NOT_AN_ISSUE",
        reason_category: Optional[str] = None,
        notes: Optional[str] = None,
        user_identity: str = "inspector"
    ) -> Dict[str, Any]:
        """Saves false-positive sample to hard_negatives repository."""
        src_path = Path(image_path)
        if not src_path.is_absolute():
            # If relative URL, map to storage
            cleaned = str(image_path).lstrip("/").replace("\\", "/")
            if cleaned.startswith("storage/"):
                cleaned = cleaned[len("storage/"):]
            storage_root = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
            src_path = storage_root / cleaned

        if not src_path.exists():
            # Search in storage uploads
            storage_root = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
            fallback = (storage_root / "uploads") / src_path.name
            if fallback.exists():
                src_path = fallback

        record_id = f"HN-{int(time.time())}-{uuid.uuid4().hex[:6]}"
        ext = src_path.suffix if src_path.suffix else ".jpg"
        stored_filename = f"{record_id}{ext}"
        stored_path = HN_IMAGES_DIR / stored_filename

        if src_path.exists():
            shutil.copy2(src_path, stored_path)
        else:
            stored_path = src_path

        category = reason_category if reason_category in VALID_REASON_CATEGORIES else "other"
        now_iso = datetime.now(timezone.utc).isoformat()

        record = {
            "id": record_id,
            "image": f"images/{stored_filename}",
            "stored_filename": stored_filename,
            "timestamp": now_iso,
            "source": src_path.name,
            "original_image": src_path.name,
            "stored_image_path": f"images/{stored_filename}",
            "stored_image_url": f"/api/hard-negatives/asset/images/{stored_filename}",
            "predicted_class": predicted_class,
            "confidence": round(float(confidence), 4),
            "bounding_box": [round(float(v), 2) for v in bbox_xyxy] if bbox_xyxy else [],
            "bbox_xyxy": [round(float(v), 2) for v in bbox_xyxy] if bbox_xyxy else [],
            "human_decision": human_decision,
            "reason": category,
            "reason_category": category,
            "notes": notes or f"False positive rejected as: {category}",
            "user_identity": user_identity
        }

        # Save individual metadata JSON
        meta_file = HN_METADATA_DIR / f"{record_id}.json"
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)

        # Append to manifest
        with open(HN_MANIFEST_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        print(f"[HardNegativeMiner] Logged {record_id} ({category}) from {src_path.name}")
        return record

    @classmethod
    def get_all_records(cls) -> List[Dict[str, Any]]:
        """Returns all mined hard negatives from manifest with sanitized paths."""
        if not HN_MANIFEST_PATH.exists():
            return []
        records = []
        with open(HN_MANIFEST_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rec = json.loads(line)
                        # Sanitize any legacy absolute Windows filesystem paths and obsolete URLs
                        fn = None
                        if "stored_filename" in rec and rec["stored_filename"]:
                            fn = rec["stored_filename"]
                        elif "stored_image_path" in rec and rec["stored_image_path"]:
                            fn = Path(rec["stored_image_path"]).name
                        elif "stored_image_url" in rec and rec["stored_image_url"]:
                            fn = Path(rec["stored_image_url"]).name

                        if fn:
                            rec["stored_image_url"] = f"/api/hard-negatives/asset/images/{fn}"
                            rec["stored_image_path"] = f"images/{fn}"

                        if "image" in rec and rec["image"]:
                            rec["image"] = f"images/{Path(rec['image']).name}"

                        records.append(rec)
                    except Exception:
                        pass
        return records
