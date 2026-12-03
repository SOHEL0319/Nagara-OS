import urllib.request
from pathlib import Path
from PIL import Image

urls = [
    ("Heytesbury_Road", "https://upload.wikimedia.org/wikipedia/commons/4/43/The_road_to_Heytesbury_from_Imber_-_geograph.org.uk_-_541232.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"),
    ("Sutton_Park", "https://upload.wikimedia.org/wikipedia/commons/d/d2/Potholed_car_park%2C_Sutton_Park_-_geograph.org.uk_-_7372311.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"),
    ("Bedmond_Bell_Lane", "https://upload.wikimedia.org/wikipedia/commons/3/3e/Bedmond%2C_Bell_Lane_-_geograph.org.uk_-_677915.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original")
]

headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
out_dir = Path("c:/CivicFix_AI/scratch/pothole_tests")

for name, url in urls:
    dest = out_dir / f"{name}.jpg"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp, open(dest, 'wb') as f:
            f.write(resp.read())
        with Image.open(dest) as img:
            print(f"Downloaded {name}: {img.size}")
    except Exception as e:
        print(f"Failed {name}: {e}")

