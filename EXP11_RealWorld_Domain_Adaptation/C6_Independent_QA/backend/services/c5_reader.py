r"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
READ-ONLY C5 DATA ACCESS SERVICE

Strictly read-only access to C5 Label Studio database:
C:\CivicFix_AI\label_studio_data_real\label_studio.sqlite3
"""

import sqlite3
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import sys

# Ensure configs and base directory are importable
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from configs.c6_config import (
    C5_DATABASE_READONLY_URI,
    C5_DATABASE_PATH,
    IMAGES_DIR,
    PREVIEWS_DIR,
    BASELINE_TASK_COUNT,
    BASELINE_BOX_COUNT,
    BASELINE_QUEUE_A_COUNT,
    BASELINE_QUEUE_B_COUNT,
    STANDARD_IMAGE_WIDTH,
    STANDARD_IMAGE_HEIGHT
)


def get_c5_readonly_connection() -> sqlite3.Connection:
    """
    Connects to the C5 database strictly in read-only mode using SQLite URI.
    Any attempt to execute a mutation (INSERT, UPDATE, DELETE) will raise an OperationalError.
    """
    conn = sqlite3.connect(C5_DATABASE_READONLY_URI, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_all_c5_tasks() -> List[Dict[str, Any]]:
    """
    Retrieves all 85 tasks and their submitted completions from Project 1.
    Includes C5 annotator user ID and email for attribution and self-review prevention.
    """
    query = """
        SELECT 
            t.id AS task_id,
            t.data AS task_data_json,
            t.project_id,
            c.id AS completion_id,
            c.result AS completion_result_json,
            c.created_at AS completion_created_at,
            c.lead_time,
            c.completed_by_id AS c5_completed_by_id,
            u.username AS c5_annotator_username,
            u.email AS c5_annotator_email
        FROM task t
        LEFT JOIN task_completion c ON c.task_id = t.id
        LEFT JOIN htx_user u ON u.id = c.completed_by_id
        WHERE t.project_id = 1
        ORDER BY t.id ASC
    """
    
    with get_c5_readonly_connection() as conn:
        rows = conn.execute(query).fetchall()

    tasks = []
    for r in rows:
        # Parse task data JSON
        raw_data = json.loads(r["task_data_json"]) if r["task_data_json"] else {}
        img_val = raw_data.get("image", "")
        # Candidate ID extraction: e.g. /data/local-files/?d=EXP11_PUB_RAD_POT_0003.jpg -> EXP11_PUB_RAD_POT_0003
        match = re.search(r"(EXP11_PUB_[A-Z0-9_]+)", img_val)
        candidate_id = match.group(1) if match else f"TASK_{r['task_id']:04d}"
        
        filename = f"{candidate_id}.jpg"
        
        # Determine Queue
        # Tasks 1-62 are Queue B, 63-85 are Queue A based on baseline reconciliation
        queue = "Queue A" if r["task_id"] >= 63 else "Queue B"

        # Parse Bounding Boxes
        raw_result = json.loads(r["completion_result_json"]) if r["completion_result_json"] else []
        boxes = []
        box_idx = 0
        for item in raw_result:
            val = item.get("value", {})
            if "x" in val and "y" in val and "width" in val and "height" in val:
                labels = val.get("rectanglelabels", ["pothole"])
                label = labels[0] if labels else "pothole"
                x_pct = float(val["x"])
                y_pct = float(val["y"])
                w_pct = float(val["width"])
                h_pct = float(val["height"])
                
                # Pixel calculations (Standard 3000x4000)
                x_px = round((x_pct / 100.0) * STANDARD_IMAGE_WIDTH, 2)
                y_px = round((y_pct / 100.0) * STANDARD_IMAGE_HEIGHT, 2)
                w_px = round((w_pct / 100.0) * STANDARD_IMAGE_WIDTH, 2)
                h_px = round((h_pct / 100.0) * STANDARD_IMAGE_HEIGHT, 2)

                boxes.append({
                    "box_id": item.get("id", f"box_{box_idx}"),
                    "box_index": box_idx,
                    "label": label,
                    "x_percent": round(x_pct, 6),
                    "y_percent": round(y_pct, 6),
                    "width_percent": round(w_pct, 6),
                    "height_percent": round(h_pct, 6),
                    "x_px": x_px,
                    "y_px": y_px,
                    "width_px": w_px,
                    "height_px": h_px,
                    "original_item": item
                })
                box_idx += 1

        tasks.append({
            "task_id": r["task_id"],
            "candidate_id": candidate_id,
            "filename": filename,
            "queue": queue,
            "completion_id": r["completion_id"],
            "completion_created_at": r["completion_created_at"],
            "lead_time": r["lead_time"],
            "c5_completed_by_id": r["c5_completed_by_id"],
            "c5_annotator_username": r["c5_annotator_username"],
            "c5_annotator_email": r["c5_annotator_email"],
            "box_count": len(boxes),
            "boxes": boxes,
            "image_url": f"/api/images/{filename}",
            "preview_url": f"/api/previews/{filename}",
            "image_width": STANDARD_IMAGE_WIDTH,
            "image_height": STANDARD_IMAGE_HEIGHT
        })

    return tasks


def get_c5_task_by_id(task_id: int) -> Optional[Dict[str, Any]]:
    """Retrieves a single C5 task by its task_id."""
    all_tasks = get_all_c5_tasks()
    for t in all_tasks:
        if t["task_id"] == task_id:
            return t
    return None


def verify_c5_baseline() -> Dict[str, Any]:
    """
    Validates C5 baseline integrity:
    - 85 tasks
    - 163 boxes
    - 23 Queue A, 62 Queue B
    """
    tasks = get_all_c5_tasks()
    total_tasks = len(tasks)
    total_boxes = sum(t["box_count"] for t in tasks)
    queue_a_tasks = sum(1 for t in tasks if t["queue"] == "Queue A")
    queue_b_tasks = sum(1 for t in tasks if t["queue"] == "Queue B")

    invariants = {
        "tasks_match": total_tasks == BASELINE_TASK_COUNT,
        "boxes_match": total_boxes == BASELINE_BOX_COUNT,
        "queue_a_match": queue_a_tasks == BASELINE_QUEUE_A_COUNT,
        "queue_b_match": queue_b_tasks == BASELINE_QUEUE_B_COUNT,
        "total_tasks": total_tasks,
        "total_boxes": total_boxes,
        "queue_a_tasks": queue_a_tasks,
        "queue_b_tasks": queue_b_tasks,
        "all_passed": (
            total_tasks == BASELINE_TASK_COUNT and
            total_boxes == BASELINE_BOX_COUNT and
            queue_a_tasks == BASELINE_QUEUE_A_COUNT and
            queue_b_tasks == BASELINE_QUEUE_B_COUNT
        )
    }
    return invariants


if __name__ == "__main__":
    inv = verify_c5_baseline()
    print(f"C5 Baseline Invariants Check: {inv}")
