"""
Vercel Serverless Entrypoint for Nagara OS (CivicFix AI).
Exports the ASGI FastAPI application `app` with writable `/tmp` storage fallback
and explicit static/data directory anchoring for Vercel deployment bundling.
"""

import os
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"
DATA_DIR = ROOT_DIR / "data"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Default serverless environment configuration (never overrides explicit Vercel env vars)
os.environ.setdefault("CIVICFIX_ENV", "ATMAKUR_DEMO")
os.environ.setdefault("CIVICFIX_DISABLE_GRADIO", "1")
os.environ.setdefault("CIVICFIX_SERVERLESS", "1")
os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")

STORAGE_TMP = Path(os.environ.setdefault("CIVICFIX_STORAGE_DIR", "/tmp/civicfix_storage"))
HN_TMP = Path(os.environ.setdefault("CIVICFIX_HARD_NEGATIVES_DIR", "/tmp/civicfix_hard_negatives"))

for _d in (
    STORAGE_TMP,
    STORAGE_TMP / "atmakur_demo_uploads" / "annotated",
    STORAGE_TMP / "atmakur_demo_exports",
    STORAGE_TMP / "atmakur_demo_temp",
    STORAGE_TMP / "uploads",
    STORAGE_TMP / "annotated",
    HN_TMP / "images",
    HN_TMP / "metadata",
):
    _d.mkdir(parents=True, exist_ok=True)

# Seed lightweight config/personnel/demo files into writable /tmp if bundled (never mutating source)
_REPO_STORAGE = ROOT_DIR / "storage"
if _REPO_STORAGE.exists():
    for _seed in ("atmakur_demo_personnel.json", ".credentials.json", "atmakur_demo.db", "atmakur_gis.db"):
        _src = _REPO_STORAGE / _seed
        _dst = STORAGE_TMP / _seed
        if _src.is_file() and not _dst.exists():
            try:
                shutil.copy2(_src, _dst)
            except OSError:
                pass

from civicfix_service.api import app  # noqa: E402,F401
