from pathlib import Path
from PIL import Image

p = Path("c:/CivicFix_AI/scratch/pothole_tests")
files = [p / "Bungalows_Monmouth.jpg", p / "Poland_Malopolska_01a.jpg", p / "Poland_Malopolska_01b.jpg"]

sheet = Image.new('RGB', (1200, 450), color=(20, 20, 20))
for idx, f in enumerate(files):
    with Image.open(f) as img:
        img_rgb = img.convert('RGB')
        img_rgb.thumbnail((380, 420), Image.Resampling.LANCZOS)
        tw, th = img_rgb.size
        sheet.paste(img_rgb, (idx * 400 + (380 - tw) // 2 + 10, (450 - th) // 2))

sheet.save(p / "preview.jpg", quality=85)
print("Saved preview.jpg")

