"""
CivicFix AI — EXP11-03 Synthetic Fixture Generator
Creates purely synthetic images, YOLO labels, edge cases, and provenance manifests.
Operates 100% offline without accessing real C5 campaign imagery or annotations.
"""

import hashlib
import json
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional
import numpy as np
from PIL import Image

from ..config import TARGET_CLASS_ID, FIXTURES_DIR
from ..models import BoundingBox, EmptyLabelClassification


class SyntheticFixtureGenerator:
    """Generates synthetic RGB images and valid/invalid YOLO annotations for harness testing."""

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = (root_dir or FIXTURES_DIR).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def generate_synthetic_image(
        self,
        output_path: Path,
        width: int = 640,
        height: int = 640,
        base_color: Tuple[int, int, int] = (80, 80, 85),
        seed: Optional[int] = None
    ) -> Path:
        """Generates a synthetic road-like RGB JPEG with procedural asphalt noise."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        rng = np.random.RandomState(seed or int(hashlib.md5(output_path.name.encode()).hexdigest()[:8], 16))
        
        # Base pavement plane with random noise
        noise = rng.randint(-15, 15, (height, width, 3), dtype=np.int16)
        img_arr = np.clip(np.array(base_color, dtype=np.int16) + noise, 0, 255).astype(np.uint8)
        
        img = Image.fromarray(img_arr, mode="RGB")
        img.save(output_path, format="JPEG", quality=90)
        return output_path

    def generate_corrupt_image(self, output_path: Path) -> Path:
        """Writes an invalid/truncated byte sequence that fails JPEG decoding."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        # JPEG SOI header followed by garbage
        corrupt_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"TRUNCATED_CORRUPT_BYTES_DATA"
        output_path.write_bytes(corrupt_bytes)
        return output_path

    def generate_valid_label(self, output_path: Path, boxes: List[BoundingBox]) -> Path:
        """Writes valid YOLO single-class annotations."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [b.to_yolo_line() for b in boxes]
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return output_path

    def generate_empty_label(self, output_path: Path) -> Path:
        """Writes a 0-byte label file."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"")
        return output_path

    def generate_invalid_label(self, output_path: Path, mode: str) -> Path:
        """Generates an invalid label file targeting specific failure edge cases."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if mode == "invalid_class_id":
            content = "1 0.500000 0.500000 0.200000 0.200000\n"
        elif mode == "out_of_bounds_coords":
            content = "0 1.500000 0.500000 0.200000 0.200000\n"
        elif mode == "negative_dimension":
            content = "0 0.500000 0.500000 -0.200000 0.200000\n"
        elif mode == "zero_area":
            content = "0 0.500000 0.500000 0.000000 0.000000\n"
        elif mode == "non_numeric":
            content = "0 0.500000 abc 0.200000 0.200000\n"
        elif mode == "wrong_tokens":
            content = "0 0.500000 0.500000 0.200000\n"  # 4 tokens
        elif mode == "exterior_bounds":
            content = "0 0.950000 0.500000 0.300000 0.200000\n"  # x_max = 1.10
        elif mode == "nan_coords":
            content = "0 nan 0.500000 0.200000 0.200000\n"
        else:
            raise ValueError(f"Unknown invalid mode: {mode}")

        output_path.write_text(content, encoding="utf-8")
        return output_path

    def generate_mock_provenance(
        self,
        image_records: List[Dict[str, Any]],
        output_path: Path
    ) -> Path:
        """Generates a mock C5/C6 provenance manifest matching synthetic images."""
        items = {}
        for r in image_records:
            is_neg = r.get("is_negative", False)
            items[r["image_id"]] = {
                "image_sha256": r["sha256"],
                "cluster_id": r.get("cluster_id", "cluster_default"),
                "is_negative": is_neg,
                "negative_certification": "CONFIRMED_ZERO_DEFECT_NEGATIVE" if is_neg else None,
                "c5_task_id": r.get("c5_task_id", 101),
                "c5_completion_id": r.get("c5_completion_id", 201),
                "c6_review_id": r.get("c6_review_id", 301),
                "c6_reviewer_id": 1001,
                "c6_decision": r.get("c6_decision", "APPROVED"),
                "notes": "Synthetic test verification"
            }

        manifest = {
            "version": "1.0.0",
            "type": "SYNTHETIC_PROVENANCE_MANIFEST",
            "items": items
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return output_path

    def build_synthetic_dataset_fixture(
        self,
        target_dir: Path,
        num_positive: int = 10,
        num_negative: int = 3,
        num_clusters: int = 3
    ) -> Dict[str, Any]:
        """Assembles a full synthetic dataset fixture with images, labels, and provenance."""
        target_dir.mkdir(parents=True, exist_ok=True)
        img_dir = target_dir / "raw_images"
        lbl_dir = target_dir / "raw_labels"
        img_dir.mkdir(exist_ok=True)
        lbl_dir.mkdir(exist_ok=True)

        records_meta = []
        certified_negatives = set()

        # 1. Positive samples
        for i in range(1, num_positive + 1):
            stem = f"synth_pothole_{i:04d}"
            img_path = img_dir / f"{stem}.jpg"
            lbl_path = lbl_dir / f"{stem}.txt"
            
            self.generate_synthetic_image(img_path, width=640, height=640, seed=i)
            
            # 1 to 2 random boxes
            boxes = [
                BoundingBox(
                    class_id=TARGET_CLASS_ID,
                    x_center=0.3 + (i * 0.03) % 0.4,
                    y_center=0.4 + (i * 0.02) % 0.3,
                    width=0.15 + (i * 0.01) % 0.15,
                    height=0.12 + (i * 0.01) % 0.12
                )
            ]
            self.generate_valid_label(lbl_path, boxes)

            # Compute sha256
            h = hashlib.sha256(img_path.read_bytes()).hexdigest().upper()
            cluster_id = f"cluster_{(i % num_clusters) + 1}"
            
            records_meta.append({
                "image_id": stem,
                "image_path": img_path,
                "label_path": lbl_path,
                "sha256": h,
                "cluster_id": cluster_id,
                "is_negative": False,
                "c6_decision": "APPROVED"
            })

        # 2. Genuine certified negative samples
        for j in range(1, num_negative + 1):
            stem = f"synth_clean_road_{j:04d}"
            img_path = img_dir / f"{stem}.jpg"
            lbl_path = lbl_dir / f"{stem}.txt"
            
            self.generate_synthetic_image(img_path, width=640, height=640, base_color=(90, 90, 95), seed=100 + j)
            self.generate_empty_label(lbl_path)
            
            h = hashlib.sha256(img_path.read_bytes()).hexdigest().upper()
            certified_negatives.add(stem)

            records_meta.append({
                "image_id": stem,
                "image_path": img_path,
                "label_path": lbl_path,
                "sha256": h,
                "cluster_id": f"cluster_neg_{j}",
                "is_negative": True,
                "c6_decision": "APPROVED"
            })

        # 3. Provenance manifest
        prov_path = target_dir / "provenance_manifest.json"
        self.generate_mock_provenance(records_meta, prov_path)

        return {
            "root": target_dir,
            "images_dir": img_dir,
            "labels_dir": lbl_dir,
            "provenance_path": prov_path,
            "records": records_meta,
            "certified_negatives": certified_negatives
        }
