"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TASKS API ROUTE
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Any, Dict, List, Optional
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from backend.services.c5_reader import get_all_c5_tasks
from database.c6_qa_database import get_db_context
from backend.services.qa_ledger_service import get_reconciled_task

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.get("", response_model=List[Dict[str, Any]])
def list_tasks(
    queue: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None
):
    """
    Returns list of all 85 tasks with high-level QA status and box counts.
    Optimized: loads review records in a single bulk query to eliminate N+1 overhead.
    """
    all_c5 = get_all_c5_tasks()

    task_reviews_map = {}
    box_reviews_map = {}
    with get_db_context() as conn:
        for r in conn.execute("SELECT task_id, overall_decision FROM c6_task_reviews").fetchall():
            task_reviews_map[r["task_id"]] = r["overall_decision"]

        for r in conn.execute("SELECT task_id, box_id, qa_decision FROM c6_box_reviews").fetchall():
            box_reviews_map.setdefault(r["task_id"], []).append(r["qa_decision"])

    results = []
    for t in all_c5:
        task_id = t["task_id"]
        task_dec = task_reviews_map.get(task_id, "PENDING")
        box_decs = box_reviews_map.get(task_id, [])

        overall_status = task_dec
        if overall_status == "PENDING" and box_decs:
            if len(box_decs) == t["box_count"]:
                if any(d == "FAIL" for d in box_decs):
                    overall_status = "FAIL"
                elif any(d == "NEEDS_REVIEW" for d in box_decs):
                    overall_status = "NEEDS_REVIEW"
                elif all(d == "PASS" for d in box_decs):
                    overall_status = "PASS"
            else:
                overall_status = "IN_PROGRESS"

        item = {
            "task_id": task_id,
            "candidate_id": t["candidate_id"],
            "queue": t["queue"],
            "box_count": t["box_count"],
            "reviewed_box_count": len(box_decs),
            "status": overall_status,
            "image_url": t["image_url"],
            "preview_url": t["preview_url"]
        }

        # Apply Filters
        if queue and item["queue"] != queue:
            continue
        if status and item["status"] != status:
            continue
        if search:
            query_str = search.strip().lower()
            if query_str not in item["candidate_id"].lower() and query_str != str(task_id):
                continue

        results.append(item)

    return results


@router.get("/{task_id}", response_model=Dict[str, Any])
def get_task_detail(task_id: int):
    """Returns reconciled task detail including C5 boxes, decisions, and missed findings."""
    task = get_reconciled_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found in C5 baseline.")
    return task


@router.get("/{task_id}/nav", response_model=Dict[str, Optional[int]])
def get_task_navigation(task_id: int):
    """Returns IDs of preceding and subsequent tasks for navigation."""
    all_c5 = get_all_c5_tasks()
    task_ids = [t["task_id"] for t in all_c5]
    if task_id not in task_ids:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    idx = task_ids.index(task_id)
    prev_id = task_ids[idx - 1] if idx > 0 else None
    next_id = task_ids[idx + 1] if idx < len(task_ids) - 1 else None

    return {
        "prev_task_id": prev_id,
        "next_task_id": next_id,
        "current_index": idx + 1,
        "total_tasks": len(task_ids)
    }
