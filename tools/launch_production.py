"""
CivicFix AI — Dedicated Production Service Launcher
Explicitly binds CIVICFIX_ENV=PRODUCTION and starts Uvicorn on production port.
"""
import os
import sys
from pathlib import Path
import uvicorn

# 1. Enforce explicit process-level environment variable
os.environ["CIVICFIX_ENV"] = "PRODUCTION"

# 2. Output redacted startup diagnostic banner
print("=" * 70)
print("[CIVICFIX INIT] STARTING CIVICFIX AI IN PRODUCTION MODE")
print("  Environment Mode : PRODUCTION")
print("  Service Port     : 8000")
print("  Database Target  : storage/civicfix.db")
print("  Storage Root     : storage/uploads")
print("=" * 70)

# 3. Launch Uvicorn
if __name__ == "__main__":
    uvicorn.run("civicfix_service.api:app", host="127.0.0.1", port=8000, workers=1)

