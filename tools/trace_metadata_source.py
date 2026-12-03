import os
from pathlib import Path

root = Path("c:/CivicFix_AI")
hashes = ["0296715A", "B4905A8D", "David Dixon", "Robin Stott", "Alan Stanton"]

for r, dirs, files in os.walk(root):
    if ".git" in r:
        continue
    for f in files:
        if f.endswith((".py", ".json", ".csv", ".md", ".sha256")):
            p = Path(r) / f
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                matches = [h for h in hashes if h in txt]
                if matches:
                    print(f"{p.relative_to(root)}: {matches}")
            except Exception:
                pass

