"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
INDEPENDENT QUALITY ASSURANCE BACKEND APPLICATION
"""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn
import sys

# Ensure project root & C6 root are in path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from configs.c6_config import SERVER_HOST, SERVER_PORT, FRONTEND_DIR
from database.c6_qa_database import init_database
from backend.routes import (
    dashboard_router,
    tasks_router,
    reviews_router,
    reviewers_router,
    reports_router,
    images_router,
    system_router
)

app = FastAPI(
    title="CivicFix AI — Independent QA System",
    description="EXP11 Phase 9.2.1-C6 Independent Bounding-Box Quality Assurance & Verification System",
    version="1.0.0"
)

# Enable CORS for localhost / loopback
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(dashboard_router)
app.include_router(tasks_router)
app.include_router(reviews_router)
app.include_router(reviewers_router)
app.include_router(reports_router)
app.include_router(images_router)
app.include_router(system_router)

# Mount Frontend Static Assets
css_dir = FRONTEND_DIR / "css"
js_dir = FRONTEND_DIR / "js"

if css_dir.is_dir():
    app.mount("/css", StaticFiles(directory=str(css_dir)), name="css")

if js_dir.is_dir():
    app.mount("/js", StaticFiles(directory=str(js_dir)), name="js")


@app.get("/")
async def serve_index():
    """Serves the C6 Independent QA single-page application."""
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return {"message": "CivicFix AI C6 Independent QA Backend Running. Frontend index.html not yet built."}


@app.on_event("startup")
def on_startup():
    """Ensures database schema is initialized on application startup."""
    init_database()


def start_server():
    """Starts the Uvicorn server on loopback port 8095."""
    print(f"Starting CivicFix AI C6 Independent QA Server at http://{SERVER_HOST}:{SERVER_PORT}")
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT, log_level="info")


if __name__ == "__main__":
    start_server()

