import json
import re
from pathlib import Path

dashboard_path = Path("reports/EXP07_design_review/EXP07_Human_Review/review_dashboard.html")
html = dashboard_path.read_text(encoding='utf-8')

# Extract embedded JSON data
match = re.search(r'const INITIAL_CANDIDATES = (\[.*?\]);', html, re.DOTALL)
assert match, "INITIAL_CANDIDATES not found in dashboard HTML!"

candidates = json.loads(match.group(1))
print(f"Total candidates in dashboard: {len(candidates)}")

dashboard_dir = dashboard_path.parent
missing_images = []
for c in candidates:
    rel_path = c['web_rel_path']
    resolved_path = (dashboard_dir / rel_path).resolve()
    if not resolved_path.exists():
        missing_images.append((c['candidate_id'], rel_path, str(resolved_path)))
    else:
        sz = resolved_path.stat().st_size
        if sz != c['file_size']:
            print(f"Size warning for {c['candidate_id']}: on disk {sz} vs recorded {c['file_size']}")

print(f"Missing images count: {len(missing_images)}")
if not missing_images:
    print("All 32 candidate images resolve on disk from review_dashboard.html!")

# Check category counts
cats = {}
for c in candidates:
    cats[c['category']] = cats.get(c['category'], 0) + 1
print("Candidates by category:", cats)

