"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
INDEPENDENT REVIEWER MANAGEMENT & ELIGIBILITY SERVICE
"""

import sqlite3
from typing import Any, Dict, List, Optional
from pathlib import Path
import sys

# Ensure database, configs, and base directory are importable
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from database.c6_qa_database import get_db_context, log_audit
from configs.c6_config import (
    DISALLOWED_REVIEWER_USER_IDS,
    DISALLOWED_REVIEWER_USERNAMES,
    DISALLOWED_REVIEWER_EMAILS
)


class ReviewerEligibilityError(ValueError):
    """Raised when an ineligible candidate attempts to register or be assigned as reviewer."""
    pass


def get_active_reviewer(db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """
    Retrieves the currently assigned active independent reviewer.
    Returns None if no reviewer is currently appointed.
    """
    query = """
        SELECT id, username, email, full_name, role, c5_user_id, qualification_notes, is_active, created_at
        FROM c6_reviewers
        WHERE is_active = 1
        LIMIT 1
    """
    with get_db_context(db_path) as conn:
        row = conn.execute(query).fetchone()
        if row:
            return dict(row)
    return None


def list_all_reviewers(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Returns a list of all registered reviewers."""
    query = """
        SELECT id, username, email, full_name, role, c5_user_id, qualification_notes, is_active, created_at
        FROM c6_reviewers
        ORDER BY id ASC
    """
    with get_db_context(db_path) as conn:
        rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]


def validate_reviewer_eligibility(
    username: str,
    email: str,
    full_name: str,
    c5_user_id: Optional[int] = None
) -> None:
    """
    Enforces independence requirements:
    - c5_user_id must NOT be in disallowed IDs (2, 3 - C5 human annotators).
    - Username and email must NOT conflict with C5 annotator identities.
    """
    if c5_user_id is not None and c5_user_id in DISALLOWED_REVIEWER_USER_IDS:
        raise ReviewerEligibilityError(
            f"User ID {c5_user_id} is a C5 first-pass annotator and cannot serve as Independent Reviewer."
        )

    norm_user = username.strip().lower()
    norm_email = email.strip().lower()

    for disallowed in DISALLOWED_REVIEWER_USERNAMES:
        if disallowed in norm_user:
            raise ReviewerEligibilityError(
                f"Username '{username}' conflicts with C5 annotator records."
            )

    for disallowed_email in DISALLOWED_REVIEWER_EMAILS:
        if disallowed_email == norm_email:
            raise ReviewerEligibilityError(
                f"Email '{email}' matches C5 first-pass annotator record."
            )


def register_reviewer(
    username: str,
    email: str,
    full_name: str,
    qualification_notes: str = "",
    c5_user_id: Optional[int] = None,
    activate: bool = False,
    db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """
    Registers a new independent reviewer after validating independence qualifications.
    """
    validate_reviewer_eligibility(username, email, full_name, c5_user_id)

    with get_db_context(db_path) as conn:
        if activate:
            conn.execute("UPDATE c6_reviewers SET is_active = 0")

        cur = conn.execute(
            """
            INSERT INTO c6_reviewers (username, email, full_name, qualification_notes, c5_user_id, is_active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (username.strip(), email.strip(), full_name.strip(), qualification_notes.strip(), c5_user_id, 1 if activate else 0)
        )
        new_id = cur.lastrowid

        log_audit(
            entity_type="REVIEWER",
            entity_id=str(new_id),
            action="REGISTER",
            actor_id=new_id,
            details={"username": username, "email": email, "c5_user_id": c5_user_id, "is_active": activate},
            conn=conn,
            db_path=db_path
        )

        row = conn.execute("SELECT * FROM c6_reviewers WHERE id = ?", (new_id,)).fetchone()
        return dict(row)


def activate_reviewer(reviewer_id: int, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Activates an existing reviewer as the designated independent reviewer.
    """
    with get_db_context(db_path) as conn:
        reviewer = conn.execute("SELECT * FROM c6_reviewers WHERE id = ?", (reviewer_id,)).fetchone()
        if not reviewer:
            raise ValueError(f"Reviewer with ID {reviewer_id} does not exist.")

        if reviewer["c5_user_id"] in DISALLOWED_REVIEWER_USER_IDS:
            raise ReviewerEligibilityError(
                f"Reviewer mapped to C5 User ID {reviewer['c5_user_id']} cannot be activated."
            )

        conn.execute("UPDATE c6_reviewers SET is_active = 0")
        conn.execute("UPDATE c6_reviewers SET is_active = 1 WHERE id = ?", (reviewer_id,))

        log_audit(
            entity_type="REVIEWER",
            entity_id=str(reviewer_id),
            action="ACTIVATE",
            actor_id=reviewer_id,
            details={"activated_reviewer_id": reviewer_id},
            conn=conn,
            db_path=db_path
        )

        updated = conn.execute("SELECT * FROM c6_reviewers WHERE id = ?", (reviewer_id,))
        return dict(updated.fetchone())


def deactivate_all_reviewers(db_path: Optional[Path] = None) -> None:
    """Sets all reviewers to inactive (reverting to 'REVIEWER NOT ASSIGNED')."""
    with get_db_context(db_path) as conn:
        conn.execute("UPDATE c6_reviewers SET is_active = 0")
        log_audit(
            entity_type="REVIEWER",
            entity_id="ALL",
            action="DEACTIVATE_ALL",
            details={"status": "ALL_DEACTIVATED"},
            conn=conn,
            db_path=db_path
        )


if __name__ == "__main__":
    active = get_active_reviewer()
    print(f"Current active reviewer: {active}")
