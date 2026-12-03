"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
IMAGE STREAMING & ASSET SERVING API ROUTE
"""

import re
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from configs.c6_config import IMAGES_DIR, PREVIEWS_DIR

router = APIRouter(tags=["Images"])

SAFE_FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+\.jpg$", re.IGNORECASE)


@router.get("/api/images/{filename}")
def get_task_image(filename: str):
    """
    Safely serves the full-resolution 3000x4000 source image from the C5 campaign.
    Protected against path traversal.
    """
    if not SAFE_FILENAME_PATTERN.match(filename):
        raise HTTPException(status_code=400, detail="Invalid filename format.")

    file_path = IMAGES_DIR / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Requested image not found.")

    return FileResponse(
        path=str(file_path),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"}
    )


@router.get("/api/previews/{filename}")
def get_task_preview(filename: str):
    """
    Safely serves the lightweight preview image.
    Protected against path traversal.
    """
    if not SAFE_FILENAME_PATTERN.match(filename):
        raise HTTPException(status_code=400, detail="Invalid filename format.")

    file_path = PREVIEWS_DIR / filename
    if not file_path.is_file():
        file_path = IMAGES_DIR / filename
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="Requested preview not found.")

    return FileResponse(
        path=str(file_path),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"}
    )
