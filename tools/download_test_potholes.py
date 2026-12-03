import os
import urllib.request
import hashlib
from pathlib import Path
from PIL import Image

def download_candidates():
    test_urls = [
        ("Bungalows_Monmouth", "https://upload.wikimedia.org/wikipedia/commons/0/0d/Bungalows_and_a_water-filled_pothole_near_Clawdd-du_Bridge%2C_Monmouth_-_geograph.org.uk_-_4274910.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"),
        ("Poland_Malopolska_01a", "https://upload.wikimedia.org/wikipedia/commons/0/00/Poland_-_potholes_%28Malopolska%29_01a.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"),
        ("Poland_Malopolska_01b", "https://upload.wikimedia.org/wikipedia/commons/0/0d/Poland_-_potholes_%28Malopolska%29_01b.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original")
    ]
    
    headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
    out_dir = Path("c:/CivicFix_AI/scratch/pothole_tests")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    for name, url in test_urls:
        dest = out_dir / f"{name}.jpg"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp, open(dest, 'wb') as f:
                f.write(resp.read())
            with Image.open(dest) as img:
                print(f"Downloaded {name}: {img.size}, {dest.stat().st_size} bytes")
        except Exception as e:
            print(f"Failed {name}: {e}")

if __name__ == '__main__':
    download_candidates()

