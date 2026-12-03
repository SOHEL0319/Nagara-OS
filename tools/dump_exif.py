import os
from pathlib import Path
from PIL import Image, ExifTags

def dump_exif():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    
    for cat in ['water_filled_potholes', 'vehicle_wheel_negatives', 'municipal_utility_negatives']:
        for p in sorted(list((staging / cat).glob("*.*"))):
            cid = p.stem
            try:
                with Image.open(p) as img:
                    exif_data = img._getexif()
                    desc = ""
                    if exif_data:
                        for tag_id, value in exif_data.items():
                            tag = ExifTags.TAGS.get(tag_id, tag_id)
                            if tag in ['ImageDescription', 'UserComment', 'XPTitle', 'XPComment']:
                                desc += f" {tag}: {value}"
                    print(f"[{cid}] {p.name} -> EXIF Desc: {desc[:150]}")
            except Exception as e:
                print(f"[{cid}] {p.name} -> No EXIF or error: {e}")

if __name__ == '__main__':
    dump_exif()

