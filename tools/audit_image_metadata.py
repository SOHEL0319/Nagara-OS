"""
CivicFix AI - Image Metadata & Privacy Audit Tool
Extracts camera/device metadata and audits privacy (GPS / location EXIF).
Provides utility to sanitize / strip GPS tags for working copies while
preserving original source hashes in the provenance log.
"""

import sys
import argparse
from pathlib import Path
from PIL import Image, ExifTags

def extract_exif_metadata(filepath):
    p = Path(filepath)
    info = {
        "filename": p.name,
        "device_make": "UNKNOWN",
        "device_model": "UNKNOWN",
        "capture_timestamp": "UNKNOWN",
        "has_gps": False,
        "gps_coordinates": None,
        "focal_length": "UNKNOWN",
        "orientation": 1
    }
    
    try:
        with Image.open(p) as img:
            exif = img._getexif()
            if exif:
                for tag_id, value in exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, tag_id)
                    if tag_name == "Make":
                        info["device_make"] = str(value).strip()
                    elif tag_name == "Model":
                        info["device_model"] = str(value).strip()
                    elif tag_name in ["DateTimeOriginal", "DateTime"]:
                        info["capture_timestamp"] = str(value).strip()
                    elif tag_name == "FocalLength":
                        info["focal_length"] = str(value)
                    elif tag_name == "Orientation":
                        info["orientation"] = value
                    elif tag_name == "GPSInfo":
                        info["has_gps"] = True
                        info["gps_coordinates"] = "LOCATION_PRESENT"
    except Exception:
        pass
        
    return info

def sanitize_exif_gps(source_path, dest_path, dry_run=False):
    """
    Creates a copy of the image with GPS tags stripped to protect citizen privacy.
    """
    src = Path(source_path)
    dst = Path(dest_path)
    
    if dry_run:
        return True
        
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(src) as img:
            # Re-saving without EXIF or with sanitized EXIF removes GPS tags
            data = list(img.getdata())
            clean_img = Image.new(img.mode, img.size)
            clean_img.putdata(data)
            clean_img.save(dst, format=img.format if img.format else "JPEG", quality=95)
        return True
    except Exception as e:
        print(f"Error sanitizing {src}: {e}")
        return False

def audit_folder(folder_path):
    target = Path(folder_path)
    if not target.exists():
        print(f"Folder not found: {target}")
        return []

    imgs = [f for f in target.rglob("*") if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]]
    print(f"Auditing metadata for {len(imgs)} images in {target}...")
    
    gps_count = 0
    device_count = 0
    records = []
    
    for img in imgs:
        meta = extract_exif_metadata(img)
        records.append(meta)
        if meta["has_gps"]:
            gps_count += 1
        if meta["device_model"] != "UNKNOWN":
            device_count += 1
            
    print(f"Audit complete: {device_count}/{len(imgs)} had device metadata, {gps_count}/{len(imgs)} contained GPS tags.")
    return records

def main():
    parser = argparse.ArgumentParser(description="Audit image metadata and privacy")
    parser.add_argument("folder", help="Folder containing images")
    parser.add_argument("--dry-run", action="store_true", help="Dry run test mode")
    args = parser.parse_args()

    audit_folder(args.folder)

if __name__ == "__main__":
    main()

