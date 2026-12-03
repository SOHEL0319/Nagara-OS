import urllib.request
import json

urls = [
    'http://127.0.0.1:8000/',
    'http://127.0.0.1:8000/docs',
    'http://127.0.0.1:8000/openapi.json',
    'http://127.0.0.1:8000/api/health',
    'http://127.0.0.1:8000/api/model/info',
    'http://127.0.0.1:8000/static/style.css',
    'http://127.0.0.1:8000/static/app.js'
]

print("=== VERIFYING CIVICFIX AI ENDPOINTS ===")
for url in urls:
    try:
        resp = urllib.request.urlopen(url, timeout=5)
        content = resp.read()
        print(f"PASS: {url} | Status: {resp.status} | Bytes: {len(content)} | Type: {resp.headers.get('Content-Type')}")
    except Exception as e:
        print(f"FAIL: {url} | Error: {e}")
