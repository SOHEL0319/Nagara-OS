"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
QA REPORT & LEDGER EXPORT SERVICE
"""

import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import sys

# Ensure parent imports
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from configs.c6_config import EXPORTS_DIR
from backend.services.c5_reader import get_all_c5_tasks
from database.c6_qa_database import get_db_context
from backend.services.qa_ledger_service import get_dashboard_metrics

CSV_HEADERS = [
    "task_id",
    "candidate_id",
    "completion_id",
    "queue",
    "box_id",
    "box_index",
    "label",
    "x_percent",
    "y_percent",
    "width_percent",
    "height_percent",
    "reviewer_identity",
    "review_timestamp",
    "qa_decision",
    "non_pass_reason",
    "required_correction",
    "final_resolution",
    "reviewer_signoff"
]


def generate_review_ledger_rows() -> List[Dict[str, Any]]:
    """
    Constructs all 163 box rows combining C5 baseline and current C6 QA records.
    Optimized: loads all reviews in a single query.
    """
    all_tasks = get_all_c5_tasks()

    # Bulk query box reviews
    box_reviews_map = {}
    with get_db_context() as conn:
        query = """
            SELECT b.*, u.full_name AS reviewer_name, u.email AS reviewer_email
            FROM c6_box_reviews b
            LEFT JOIN c6_reviewers u ON u.id = b.reviewer_id
        """
        for r in conn.execute(query).fetchall():
            box_reviews_map[r["box_id"]] = dict(r)

    rows = []
    for task in all_tasks:
        task_id = task["task_id"]

        for box in task["boxes"]:
            b_id = box["box_id"]
            rev = box_reviews_map.get(b_id, {})

            row = {
                "task_id": task_id,
                "candidate_id": task["candidate_id"],
                "completion_id": task["completion_id"],
                "queue": task["queue"],
                "box_id": b_id,
                "box_index": box["box_index"],
                "label": box["label"],
                "x_percent": f"{box['x_percent']:.6f}",
                "y_percent": f"{box['y_percent']:.6f}",
                "width_percent": f"{box['width_percent']:.6f}",
                "height_percent": f"{box['height_percent']:.6f}",
                "reviewer_identity": rev.get("reviewer_email") or rev.get("reviewer_name") or "",
                "review_timestamp": rev.get("updated_at") or "",
                "qa_decision": rev.get("qa_decision") or "",
                "non_pass_reason": rev.get("non_pass_reason") or "",
                "required_correction": rev.get("required_correction") or "",
                "final_resolution": rev.get("final_resolution") or "",
                "reviewer_signoff": rev.get("reviewer_signoff") or ""
            }
            rows.append(row)

    return rows


def export_ledger_to_csv_string() -> str:
    """Renders the QA review ledger to a CSV string."""
    rows = generate_review_ledger_rows()
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=CSV_HEADERS, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    return output.getvalue()


def export_ledger_to_csv_file(destination_path: Optional[Path] = None) -> Path:
    """Exports the QA review ledger to a disk file."""
    if destination_path is None:
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        destination_path = EXPORTS_DIR / "C6_INDEPENDENT_QA_REVIEW_LEDGER.csv"

    content = export_ledger_to_csv_string()
    with open(destination_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)

    return destination_path


def export_ledger_to_json_string() -> str:
    """Renders full QA data including metrics, tasks, boxes, and missed findings to JSON."""
    metrics = get_dashboard_metrics()
    all_tasks = get_all_c5_tasks()

    box_reviews_map = {}
    task_reviews_map = {}
    missed_map = {}

    with get_db_context() as conn:
        for r in conn.execute("SELECT b.*, u.full_name AS reviewer_name, u.email AS reviewer_email FROM c6_box_reviews b LEFT JOIN c6_reviewers u ON u.id = b.reviewer_id").fetchall():
            box_reviews_map[r["box_id"]] = dict(r)

        for r in conn.execute("SELECT t.*, u.full_name AS reviewer_name, u.email AS reviewer_email FROM c6_task_reviews t LEFT JOIN c6_reviewers u ON u.id = t.reviewer_id").fetchall():
            task_reviews_map[r["task_id"]] = dict(r)

        for r in conn.execute("SELECT m.*, u.full_name AS reviewer_name FROM c6_missed_findings m LEFT JOIN c6_reviewers u ON u.id = m.reviewer_id").fetchall():
            missed_map.setdefault(r["task_id"], []).append(dict(r))

    tasks_out = []
    for t in all_tasks:
        task_id = t["task_id"]
        task_rev = task_reviews_map.get(task_id, {
            "task_id": task_id,
            "overall_decision": "PENDING",
            "review_notes": "",
            "reviewer_signoff": None,
            "reviewer_name": None,
            "updated_at": None
        })
        missed = missed_map.get(task_id, [])

        boxes_out = []
        for b in t["boxes"]:
            rev = box_reviews_map.get(b["box_id"])
            boxes_out.append({
                **b,
                "qa_review": rev if rev else None
            })

        tasks_out.append({
            "task_id": task_id,
            "candidate_id": t["candidate_id"],
            "queue": t["queue"],
            "completion_id": t["completion_id"],
            "lead_time": t["lead_time"],
            "task_review": task_rev,
            "boxes": boxes_out,
            "missed_findings": missed
        })

    payload = {
        "metadata": {
            "campaign": "EXP11 Phase 9.2.1-C6 Independent QA",
            "protocol_reference": "EXP11-PROTO-C6-BBOX-001",
            "taxonomy": "Single-class pothole",
            "generated_at": metrics.get("updated_at")
        },
        "metrics": metrics,
        "tasks": tasks_out
    }

    return json.dumps(payload, indent=2, default=str)


if __name__ == "__main__":
    csv_str = export_ledger_to_csv_string()
    lines = csv_str.strip().split("\n")
    print(f"Exported CSV: {len(lines)} lines (1 header + {len(lines)-1} boxes)")
