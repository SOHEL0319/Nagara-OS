import urllib.request
import urllib.parse
from pathlib import Path
import hashlib
import csv
from PIL import Image

# Candidates to inspect
candidates = [
    ("Drumskinny", "https://upload.wikimedia.org/wikipedia/commons/9/95/Large_pothole_along_Drumskinny_Road_-_geograph.org.uk_-_7376964.jpg", "Large pothole along Drumskinny Road - geograph.org.uk - 7376964.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Corran", "https://upload.wikimedia.org/wikipedia/commons/c/c5/Deep_pothole_along_Corran_Road_-_geograph.org.uk_-_7735022.jpg", "Deep pothole along Corran Road - geograph.org.uk - 7735022.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Rosemary", "https://upload.wikimedia.org/wikipedia/commons/0/00/Nasty_pothole_along_Rosemary_Road_-_geograph.org.uk_-_7415198.jpg", "Nasty pothole along Rosemary Road - geograph.org.uk - 7415198.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Blackfort_Ave", "https://upload.wikimedia.org/wikipedia/commons/0/0e/Large_pothole_along_Blackfort_Avenue_-_geograph.org.uk_-_7789601.jpg", "Large pothole along Blackfort Avenue - geograph.org.uk - 7789601.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Glenderg", "https://upload.wikimedia.org/wikipedia/commons/e/ec/Pothole_along_Glenderg_Road_-_geograph.org.uk_-_7735073.jpg", "Pothole along Glenderg Road - geograph.org.uk - 7735073.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Rarone", "https://upload.wikimedia.org/wikipedia/commons/8/8f/Pothole_along_Rarone_Road_-_geograph.org.uk_-_7697897.jpg", "Pothole along Rarone Road - geograph.org.uk - 7697897.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Derrybard", "https://upload.wikimedia.org/wikipedia/commons/1/17/Pothole_along_Derrybard_Road_-_geograph.org.uk_-_7420694.jpg", "Pothole along Derrybard Road - geograph.org.uk - 7420694.jpg", "Kenneth  Allen", "CC BY-SA 2.0"),
    ("Ballynahatty", "https://upload.wikimedia.org/wikipedia/commons/6/66/Pothole_along_Ballynahatty_Road_-_geograph.org.uk_-_7731090.jpg", "Pothole along Ballynahatty Road - geograph.org.uk - 7731090.jpg", "Kenneth  Allen", "CC BY-SA 2.0")
]

headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}
out_dir = Path("c:/CivicFix_AI/scratch/pothole_tests/batch2")
out_dir.mkdir(parents=True, exist_ok=True)

for key, url, title, artist, lic in candidates:
    dest = out_dir / f"{key}.jpg"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp, open(dest, 'wb') as f:
            f.write(resp.read())
        print(f"Downloaded {key}: {dest.stat().st_size} bytes")
    except Exception as e:
        print(f"Failed {key}: {e}")

