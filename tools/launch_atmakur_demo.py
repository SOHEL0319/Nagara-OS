"""
CivicFix AI — Dedicated Atmakur Demonstration Service Launcher
Explicitly binds CIVICFIX_ENV=ATMAKUR_DEMO and starts Uvicorn on demo port.
"""
import os
import sys
from pathlib import Path
import uvicorn

# 1. Enforce explicit process-level environment variable
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"

# 2. Pre-flight verification: demonstration database must exist
repo_root = Path(__file__).resolve().parent.parent
demo_db = repo_root / "storage" / "atmakur_demo.db"
if not demo_db.is_file():
    print("=" * 70)
    print("[CIVICFIX ERROR] DEMONSTRATION DATABASE NOT FOUND!")
    print(f"  Missing file: {demo_db}")
    print("  Run explicit provisioning first:")
    print("    python tools/provision_demo_db.py")
    print("=" * 70)
    sys.exit(1)

# 3. Output redacted startup diagnostic banner
print("=" * 70)
print("[CIVICFIX INIT] STARTING ATMAKUR CONTROLLED DEMONSTRATION")
print("  Environment Mode : ATMAKUR_DEMO (STRICT ISOLATION)")
print("  Service Port     : 8008")
print(f"  Database Target  : {demo_db}")
print("  Storage Root     : storage/atmakur_demo_uploads")
print("  Notice           : Production database and assets are completely unmounted")
print("=" * 70)

# 4. Launch Uvicorn
if __name__ == "__main__":
    uvicorn.run("civicfix_service.api:app", host="127.0.0.1", port=8008, workers=1)

