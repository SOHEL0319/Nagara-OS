"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
QA LEDGER & DECISION TRACKING SERVICE
"""

import sqlite3
import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import sys

# Ensure imports from parent
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from database.c6_qa_database import get_db_context, log_audit
from backend.services.c5_reader import get_all_c5_tasks, get_c5_task_by_id
from backend.services.reviewer_service import get_active_reviewer, ReviewerEligibilityError
from configs.c6_config import (
    VALID_BOX_DECISIONS,
    VALID_TASK_DECISIONS,
    BASELINE_TASK_COUNT,
    BASELINE_BOX_COUNT,
    DISALLOWED_REVIEWER_USER_IDS,
    DISALLOWED_REVIEWER_EMAILS
)


class NoActiveReviewerError(PermissionError):
    """Raised when an action requires an active reviewer, but none is assigned."""
    pass


class SelfReviewViolationError(PermissionError):
    """Raised when a reviewer attempts to evaluate or approve their own C5 annotations."""
    pass


class InvalidReviewDataError(ValueError):
    """Raised when review decision data violates validation constraints."""
    pass


def get_task_review_status(task_id: int, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Retrieves review record for a specific task."""
    query = """
        SELECT r.task_id, r.candidate_id, r.reviewer_id, r.overall_decision, 
               r.review_notes, r.reviewer_signoff, r.updated_at,
               u.full_name AS reviewer_name, u.email AS reviewer_email
        FROM c6_task_reviews r
        LEFT JOIN c6_reviewers u ON u.id = r.reviewer_id
        WHERE r.task_id = ?
    """
    with get_db_context(db_path) as conn:
        row = conn.execute(query, (task_id,)).fetchone()
        if row:
            return dict(row)
    return {
        "task_id": task_id,
        "overall_decision": "PENDING",
        "review_notes": "",
        "reviewer_signoff": None,
        "reviewer_name": None,
        "updated_at": None
    }


def get_box_reviews_for_task(task_id: int, db_path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Returns a map of box_id -> review dict for a given task."""
    query = """
        SELECT b.id, b.task_id, b.candidate_id, b.box_id, b.box_index, b.reviewer_id,
               b.qa_decision, b.non_pass_reason, b.required_correction, b.final_resolution,
               b.reviewer_signoff, b.updated_at,
               u.full_name AS reviewer_name, u.email AS reviewer_email
        FROM c6_box_reviews b
        LEFT JOIN c6_reviewers u ON u.id = b.reviewer_id
        WHERE b.task_id = ?
    """
    with get_db_context(db_path) as conn:
        rows = conn.execute(query, (task_id,)).fetchall()
        return {r["box_id"]: dict(r) for r in rows}


def get_missed_findings_for_task(task_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Retrieves any reviewer-flagged missed potholes for the task."""
    query = """
        SELECT m.id, m.task_id, m.candidate_id, m.reviewer_id,
               m.x_percent, m.y_percent, m.width_percent, m.height_percent,
               m.label, m.reason, m.uncertainty_note, m.evidence_ref, m.created_at,
               u.full_name AS reviewer_name
        FROM c6_missed_findings m
        LEFT JOIN c6_reviewers u ON u.id = m.reviewer_id
        WHERE m.task_id = ?
        ORDER BY m.id ASC
    """
    with get_db_context(db_path) as conn:
        rows = conn.execute(query, (task_id,)).fetchall()
        return [dict(r) for r in rows]


def get_reconciled_task(task_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """
    Returns full task details combining C5 data, current box decisions, 
    task decision, and any missed findings.
    """
    c5_task = get_c5_task_by_id(task_id)
    if not c5_task:
        return None

    task_review = get_task_review_status(task_id, db_path)
    box_reviews_map = get_box_reviews_for_task(task_id, db_path)
    missed_findings = get_missed_findings_for_task(task_id, db_path)

    reconciled_boxes = []
    for b in c5_task["boxes"]:
        b_id = b["box_id"]
        rev = box_reviews_map.get(b_id)
        box_data = dict(b)
        if rev:
            box_data["qa_decision"] = rev["qa_decision"]
            box_data["non_pass_reason"] = rev["non_pass_reason"]
            box_data["required_correction"] = rev["required_correction"]
            box_data["final_resolution"] = rev["final_resolution"]
            box_data["reviewer_signoff"] = rev["reviewer_signoff"]
            box_data["review_updated_at"] = rev["updated_at"]
            box_data["reviewer_name"] = rev["reviewer_name"]
        else:
            box_data["qa_decision"] = "PENDING"
            box_data["non_pass_reason"] = None
            box_data["required_correction"] = None
            box_data["final_resolution"] = None
            box_data["reviewer_signoff"] = None
            box_data["review_updated_at"] = None
            box_data["reviewer_name"] = None
        reconciled_boxes.append(box_data)

    box_decisions = [b["qa_decision"] for b in reconciled_boxes]
    task_status = task_review["overall_decision"]
    if task_status == "PENDING" and box_decisions:
        if all(d != "PENDING" for d in box_decisions):
            if any(d == "FAIL" for d in box_decisions):
                derived_status = "FAIL"
            elif any(d == "NEEDS_REVIEW" for d in box_decisions):
                derived_status = "NEEDS_REVIEW"
            elif all(d == "PASS" for d in box_decisions):
                derived_status = "PASS"
            else:
                derived_status = "PENDING"
        else:
            derived_status = "IN_PROGRESS" if any(d != "PENDING" for d in box_decisions) else "PENDING"
    else:
        derived_status = task_status

    return {
        **c5_task,
        "boxes": reconciled_boxes,
        "task_review": task_review,
        "derived_status": derived_status,
        "missed_findings": missed_findings
    }


def _verify_reviewer_and_task_independence(task_id: int, reviewer: Dict[str, Any]) -> None:
    """
    Enforces that reviewer cannot be a C5 first-pass annotator and cannot approve their own annotations.
    """
    # 1. Generic independence from User IDs 2 and 3
    if reviewer.get("c5_user_id") in DISALLOWED_REVIEWER_USER_IDS:
        raise ReviewerEligibilityError(
            f"Reviewer mapped to C5 User ID {reviewer['c5_user_id']} is a C5 first-pass annotator."
        )

    norm_email = reviewer["email"].strip().lower()
    if norm_email in [e.lower() for e in DISALLOWED_REVIEWER_EMAILS]:
        raise ReviewerEligibilityError(
            f"Reviewer email '{reviewer['email']}' matches a C5 first-pass annotator record."
        )

    # 2. Specific Task Self-Review Check
    c5_task = get_c5_task_by_id(task_id)
    if c5_task:
        annotator_id = c5_task.get("c5_completed_by_id")
        annotator_email = (c5_task.get("c5_annotator_email") or "").strip().lower()

        if reviewer.get("c5_user_id") is not None and reviewer["c5_user_id"] == annotator_id:
            raise SelfReviewViolationError(
                f"Self-Review Violation: Reviewer C5 ID {reviewer['c5_user_id']} cannot review their own C5 annotations on Task {task_id}."
            )
        if norm_email and norm_email == annotator_email:
            raise SelfReviewViolationError(
                f"Self-Review Violation: Reviewer email '{reviewer['email']}' matches C5 annotator on Task {task_id}."
            )


def record_box_review(
    task_id: int,
    candidate_id: str,
    box_id: str,
    box_index: int,
    qa_decision: str,
    non_pass_reason: Optional[str] = None,
    required_correction: Optional[str] = None,
    final_resolution: Optional[str] = None,
    reviewer_signoff: Optional[str] = None,
    db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """
    Records a reviewer's decision on a single bounding box.
    Guarded: requires an active independent reviewer and enforces self-review prohibition.
    """
    reviewer = get_active_reviewer(db_path)
    if not reviewer:
        raise NoActiveReviewerError(
            "REVIEWER NOT ASSIGNED: Reviews cannot be submitted without an appointed Independent Reviewer."
        )

    _verify_reviewer_and_task_independence(task_id, reviewer)

    if qa_decision not in VALID_BOX_DECISIONS:
        raise InvalidReviewDataError(f"Invalid decision '{qa_decision}'. Must be one of {VALID_BOX_DECISIONS}.")

    if qa_decision in ["FAIL", "NEEDS_REVIEW"] and not non_pass_reason:
        raise InvalidReviewDataError(f"A non_pass_reason is mandatory when decision is '{qa_decision}'.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    signoff = reviewer_signoff or reviewer["username"]

    with get_db_context(db_path) as conn:
        query = """
            INSERT INTO c6_box_reviews (
                task_id, candidate_id, box_id, box_index, reviewer_id,
                qa_decision, non_pass_reason, required_correction, final_resolution,
                reviewer_signoff, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, box_id) DO UPDATE SET
                reviewer_id = excluded.reviewer_id,
                qa_decision = excluded.qa_decision,
                non_pass_reason = excluded.non_pass_reason,
                required_correction = excluded.required_correction,
                final_resolution = excluded.final_resolution,
                reviewer_signoff = excluded.reviewer_signoff,
                updated_at = excluded.updated_at
        """
        conn.execute(
            query,
            (
                task_id, candidate_id, box_id, box_index, reviewer["id"],
                qa_decision, non_pass_reason, required_correction, final_resolution,
                signoff, now_iso
            )
        )

        log_audit(
            entity_type="BOX_REVIEW",
            entity_id=f"{task_id}_{box_id}",
            action="RECORD_DECISION",
            actor_id=reviewer["id"],
            details={
                "task_id": task_id,
                "box_id": box_id,
                "decision": qa_decision,
                "reason": non_pass_reason,
                "reviewer_id": reviewer["id"]
            },
            conn=conn,
            db_path=db_path
        )

        row = conn.execute(
            "SELECT * FROM c6_box_reviews WHERE task_id = ? AND box_id = ?",
            (task_id, box_id)
        ).fetchone()
        return dict(row)


def record_task_review(
    task_id: int,
    candidate_id: str,
    overall_decision: str,
    review_notes: str = "",
    reviewer_signoff: Optional[str] = None,
    db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """
    Records overall task decision and notes.
    Guarded: requires an active independent reviewer and enforces self-review prohibition.
    """
    reviewer = get_active_reviewer(db_path)
    if not reviewer:
        raise NoActiveReviewerError(
            "REVIEWER NOT ASSIGNED: Task decisions cannot be submitted without an appointed Independent Reviewer."
        )

    _verify_reviewer_and_task_independence(task_id, reviewer)

    if overall_decision not in VALID_TASK_DECISIONS:
        raise InvalidReviewDataError(f"Invalid overall decision '{overall_decision}'. Must be one of {VALID_TASK_DECISIONS}.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    signoff = reviewer_signoff or reviewer["username"]

    with get_db_context(db_path) as conn:
        query = """
            INSERT INTO c6_task_reviews (
                task_id, candidate_id, reviewer_id, overall_decision,
                review_notes, reviewer_signoff, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET
                reviewer_id = excluded.reviewer_id,
                overall_decision = excluded.overall_decision,
                review_notes = excluded.review_notes,
                reviewer_signoff = excluded.reviewer_signoff,
                updated_at = excluded.updated_at
        """
        conn.execute(
            query,
            (task_id, candidate_id, reviewer["id"], overall_decision, review_notes, signoff, now_iso)
        )

        log_audit(
            entity_type="TASK_REVIEW",
            entity_id=str(task_id),
            action="RECORD_TASK_DECISION",
            actor_id=reviewer["id"],
            details={
                "task_id": task_id,
                "overall_decision": overall_decision,
                "notes": review_notes,
                "reviewer_id": reviewer["id"]
            },
            conn=conn,
            db_path=db_path
        )

        row = conn.execute("SELECT * FROM c6_task_reviews WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)


def add_missed_finding(
    task_id: int,
    candidate_id: str,
    x_percent: float,
    y_percent: float,
    width_percent: float,
    height_percent: float,
    reason: str,
    uncertainty_note: Optional[str] = None,
    evidence_ref: Optional[str] = None,
    label: str = "pothole",
    db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """Records an unannotated / missed defect observed by reviewer."""
    reviewer = get_active_reviewer(db_path)
    if not reviewer:
        raise NoActiveReviewerError(
            "REVIEWER NOT ASSIGNED: Missed findings cannot be logged without an appointed Independent Reviewer."
        )

    _verify_reviewer_and_task_independence(task_id, reviewer)

    with get_db_context(db_path) as conn:
        query = """
            INSERT INTO c6_missed_findings (
                task_id, candidate_id, reviewer_id,
                x_percent, y_percent, width_percent, height_percent,
                label, reason, uncertainty_note, evidence_ref
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        cur = conn.execute(
            query,
            (
                task_id, candidate_id, reviewer["id"],
                round(x_percent, 6), round(y_percent, 6),
                round(width_percent, 6), round(height_percent, 6),
                label, reason, uncertainty_note, evidence_ref
            )
        )
        new_id = cur.lastrowid

        log_audit(
            entity_type="MISSED_FINDING",
            entity_id=str(new_id),
            action="ADD_MISSED_DEFECT",
            actor_id=reviewer["id"],
            details={"task_id": task_id, "x": x_percent, "y": y_percent, "w": width_percent, "h": height_percent},
            conn=conn,
            db_path=db_path
        )

        row = conn.execute("SELECT * FROM c6_missed_findings WHERE id = ?", (new_id,)).fetchone()
        return dict(row)


def delete_missed_finding(finding_id: int, db_path: Optional[Path] = None) -> bool:
    """Removes a previously logged missed finding."""
    reviewer = get_active_reviewer(db_path)
    if not reviewer:
        raise NoActiveReviewerError("REVIEWER NOT ASSIGNED.")

    with get_db_context(db_path) as conn:
        cur = conn.execute("DELETE FROM c6_missed_findings WHERE id = ?", (finding_id,))
        if cur.rowcount > 0:
            log_audit(
                entity_type="MISSED_FINDING",
                entity_id=str(finding_id),
                action="DELETE_MISSED_DEFECT",
                actor_id=reviewer["id"],
                conn=conn,
                db_path=db_path
            )
            return True
        return False


def get_dashboard_metrics(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Computes real-time QA campaign metrics.
    When reviewer has not been appointed, all review counters are strictly zero.
    """
    active_reviewer = get_active_reviewer(db_path)
    
    with get_db_context(db_path) as conn:
        box_stats = conn.execute("""
            SELECT 
                COUNT(*) as total_reviewed_boxes,
                SUM(CASE WHEN qa_decision = 'PASS' THEN 1 ELSE 0 END) as pass_boxes,
                SUM(CASE WHEN qa_decision = 'FAIL' THEN 1 ELSE 0 END) as fail_boxes,
                SUM(CASE WHEN qa_decision = 'NEEDS_REVIEW' THEN 1 ELSE 0 END) as needs_review_boxes
            FROM c6_box_reviews
        """).fetchone()

        task_stats = conn.execute("""
            SELECT 
                COUNT(*) as total_reviewed_tasks,
                SUM(CASE WHEN overall_decision = 'PASS' THEN 1 ELSE 0 END) as pass_tasks,
                SUM(CASE WHEN overall_decision = 'FAIL' THEN 1 ELSE 0 END) as fail_tasks,
                SUM(CASE WHEN overall_decision = 'NEEDS_REVIEW' THEN 1 ELSE 0 END) as needs_review_tasks
            FROM c6_task_reviews
        """).fetchone()

        missed_count = conn.execute("SELECT COUNT(*) FROM c6_missed_findings").fetchone()[0]

    reviewed_boxes = box_stats["total_reviewed_boxes"] if box_stats else 0
    pass_boxes = box_stats["pass_boxes"] or 0
    fail_boxes = box_stats["fail_boxes"] or 0
    needs_review_boxes = box_stats["needs_review_boxes"] or 0
    pending_boxes = BASELINE_BOX_COUNT - reviewed_boxes

    reviewed_tasks = task_stats["total_reviewed_tasks"] if task_stats else 0
    pass_tasks = task_stats["pass_tasks"] or 0
    fail_tasks = task_stats["fail_tasks"] or 0
    needs_review_tasks = task_stats["needs_review_tasks"] or 0
    pending_tasks = BASELINE_TASK_COUNT - reviewed_tasks

    box_progress_pct = round((reviewed_boxes / BASELINE_BOX_COUNT) * 100.0, 2)
    task_progress_pct = round((reviewed_tasks / BASELINE_TASK_COUNT) * 100.0, 2)

    return {
        "reviewer_status": active_reviewer["full_name"] if active_reviewer else "REVIEWER NOT ASSIGNED",
        "active_reviewer": active_reviewer,
        "is_reviewer_assigned": active_reviewer is not None,
        "baseline_tasks": BASELINE_TASK_COUNT,
        "baseline_boxes": BASELINE_BOX_COUNT,
        "reviewed_boxes": reviewed_boxes,
        "pending_boxes": pending_boxes,
        "pass_boxes": pass_boxes,
        "fail_boxes": fail_boxes,
        "needs_review_boxes": needs_review_boxes,
        "reviewed_tasks": reviewed_tasks,
        "pending_tasks": pending_tasks,
        "pass_tasks": pass_tasks,
        "fail_tasks": fail_tasks,
        "needs_review_tasks": needs_review_tasks,
        "missed_findings_count": missed_count,
        "box_progress_pct": box_progress_pct,
        "task_progress_pct": task_progress_pct,
        "governance_status": "LOCKED_ZERO_TOLERANCE"
    }


if __name__ == "__main__":
    metrics = get_dashboard_metrics()
    print("Dashboard Metrics Check:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")
