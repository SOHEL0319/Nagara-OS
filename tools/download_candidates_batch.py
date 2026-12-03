import urllib.request
import urllib.parse
from pathlib import Path
import hashlib
import csv
from PIL import Image

urls = [
    ("Llanwern", "https://upload.wikimedia.org/wikipedia/commons/2/2d/Potholes%2C_Llanwern_-_geograph.org.uk_-_7433163.jpg", "Potholes, Llanwern - geograph.org.uk - 7433163.jpg", "Jaggery", "CC BY-SA 2.0"),
    ("Duke_Street", "https://upload.wikimedia.org/wikipedia/commons/4/4a/Duke_Street_pothole%2C_Blaenavon_-_geograph.org.uk_-_7880520.jpg", "Duke Street pothole, Blaenavon - geograph.org.uk - 7880520.jpg", "Jaggery", "CC BY-SA 2.0"),
    ("Tredegar", "https://upload.wikimedia.org/wikipedia/commons/9/91/Large_pothole_in_an_access_road%2C_Tredegar_-_geograph.org.uk_-_7701751.jpg", "Large pothole in an access road, Tredegar - geograph.org.uk - 7701751.jpg", "Jaggery", "CC BY-SA 2.0"),
    ("Dangerous_pothole", "https://upload.wikimedia.org/wikipedia/commons/c/c4/Dangerous_pothole_-_geograph.org.uk_-_7461050.jpg", "Dangerous pothole - geograph.org.uk - 7461050.jpg", "philandju", "CC BY-SA 2.0"),
    ("Tullycunny", "https://upload.wikimedia.org/wikipedia/commons/1/18/Potholes_along_Tullycunny_Road_-_geograph.org.uk_-_7466008.jpg", "Potholes along Tullycunny Road - geograph.org.uk - 7466008.jpg", "Kenneth Allen", "CC BY-SA 2.0"),
    ("Potholed_Parking", "https://upload.wikimedia.org/wikipedia/commons/5/55/Potholed_Parking_-_geograph.org.uk_-_7931536.jpg", "Potholed Parking - geograph.org.uk - 7931536.jpg", "Anne Burgess", "CC BY-SA 2.0"),
    ("Potholed_road_8337118", "https://upload.wikimedia.org/wikipedia/commons/9/9f/Potholed_road_-_geograph.org.uk_-_8337118.jpg", "Potholed road - geograph.org.uk - 8337118.jpg", "Deepwater", "CC BY-SA 2.0"),
    ("Letfern", "https://upload.wikimedia.org/wikipedia/commons/6/6f/Pothole_along_Letfern_Road_-_geograph.org.uk_-_7727044.jpg", "Pothole along Letfern Road - geograph.org.uk - 7727044.jpg", "Kenneth Allen", "CC BY-SA 2.0")
]

headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
out_dir = Path("c:/CivicFix_AI/scratch/pothole_tests/candidates")
out_dir.mkdir(parents=True, exist_ok=True)

for key, url, title, artist, lic in urls:
    dest = out_dir / f"{key}.jpg"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp, open(dest, 'wb') as f:
            f.write(resp.read())
        print(f"Downloaded {key}: {dest.stat().st_size} bytes")
    except Exception as e:
        print(f"Failed {key}: {e}")

