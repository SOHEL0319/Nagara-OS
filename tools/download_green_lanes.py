import urllib.request
from pathlib import Path
from PIL import Image

url = "https://upload.wikimedia.org/wikipedia/commons/9/90/10_June_2017_Green_Lanes%2C_London_N4_1DY.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"
dest = Path("c:/CivicFix_AI/scratch/pothole_tests/Green_Lanes_London.jpg")
headers = {'User-Agent': 'CivicFixResearchBot/1.0 (https://github.com/CivicFix; research-audit@civicfix.org) Python-urllib/3.12'}

req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=15) as resp, open(dest, 'wb') as f:
    f.write(resp.read())
    
with Image.open(dest) as img:
    print(f"Downloaded Green Lanes London: {img.size}")

