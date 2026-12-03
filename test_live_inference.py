import requests
from pathlib import Path

# Pick a permitted validation image from EXP03_Clean
val_images = list(Path(r"C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val\images").glob("*.jpg"))
assert len(val_images) > 0, "No validation images found"
sample_img = val_images[0]

# Double check that we never touch real_pothole_001.jpg
assert "real_pothole_001" not in sample_img.name, "Attempted to access protected challenge image!"

print(f"Executing Live Inference Test on HTTP Server with: {sample_img.name}")
url = "http://127.0.0.1:8000/api/scan"

with open(sample_img, "rb") as f:
    files = {"file": (sample_img.name, f, "image/jpeg")}
    data = {"threshold": 0.18}
    resp = requests.post(url, files=files, data=data, timeout=15)

print(f"Status Code: {resp.status_code}")
res_json = resp.json()
print("Response Summary:")
print(f"  Status        : {res_json.get('status')}")
print(f"  Latency       : {res_json.get('latency_ms')} ms")
print(f"  Image URL     : {res_json.get('image_url')}")
print(f"  Annotated URL : {res_json.get('annotated_image_url')}")
ana = res_json.get("analysis", {})
print(f"  Overall Status: {ana.get('overall_status')}")
print(f"  Reliability   : {ana.get('overall_reliability')}")
print(f"  Severity      : {ana.get('overall_severity')}")
print(f"  Primary Issue : {ana.get('primary_issue')}")
print(f"  Summary Text  : {ana.get('summary_text')}")
print(f"  Detections    : {len(ana.get('detections', []))}")

assert resp.status_code == 200, f"Expected 200 OK, got {resp.status_code}"
assert res_json.get("status") == "SUCCESS", f"Expected SUCCESS, got {res_json.get('status')}"
print("\nLIVE HTTP INFERENCE TEST PASSED SUCCESSFULLY!")
