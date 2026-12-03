import urllib.request
import os
from pathlib import Path

raw_dir = Path("C:/CivicFix_AI/EXP11_RealWorld_Domain_Adaptation/acquisition/public_research/raw/IRDID")
raw_dir.mkdir(parents=True, exist_ok=True)

base_raw_url = "https://raw.githubusercontent.com/ahs695/Indian-Road-Damage-Infrastructure-Dataset/main"

# 1. Download documentation and metadata
docs = [
    "README.md",
    "LICENSE",
    "metadata/dataset_metadata.csv",
    "annotations/labels.csv",
    "splits/train.txt",
    "splits/val.txt",
    "splits/test.txt",
    "docs/class_definitions.md"
]

for doc_path in docs:
    out_file = raw_dir / doc_path
    out_file.parent.mkdir(parents=True, exist_ok=True)
    url = f"{base_raw_url}/{doc_path}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
            with open(out_file, "wb") as f:
                f.write(data)
        print(f"Downloaded: {doc_path} ({len(data)} bytes)")
    except Exception as e:
        print(f"Failed {doc_path}: {e}")

# 2. Download sample images from potholes and open_manholes for screening audit
# We will download the first 25 potholes and 25 open_manholes to stage for rigorous screening
classes = {
    "potholes": 25,
    "open_manholes": 25
}

for cls_name, count in classes.items():
    cls_dir = raw_dir / "images" / cls_name
    cls_dir.mkdir(parents=True, exist_ok=True)
    print(f"\nDownloading {count} images from {cls_name}...")
    for idx in range(1, count + 1):
        fname = f"img{idx:04d}.jpg" if cls_name == "potholes" else f"img{idx+200:04d}.jpg" # in IRDID manholes are img0201-img0400
        # Let's check naming
        url = f"{base_raw_url}/images/{cls_name}/{fname}"
        out_f = cls_dir / fname
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
                with open(out_f, "wb") as f:
                    f.write(data)
            if idx % 5 == 0:
                print(f"  Downloaded {idx}/{count} {fname} ({len(data)} bytes)")
        except Exception as e:
            # Maybe naming differs?
            # Let's try direct index
            print(f"  Failed {fname}: {e}")

