"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
RECOVERY PREPARATION: SYNTHETIC GOVERNANCE ENGINE & LOGIC
Purely synthetic, isolated governance engine for validating multi-cycle QA,
independent reviewer verification, immutable audit logging, and adjudication.
ZERO CONNECTION TO REAL C5 OR C6 DATABASES.
"""

import sqlite3
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class GovernanceViolationError(Exception):
    """Raised when a non-negotiable AI dataset governance rule is violated."""
    pass


class SelfReviewViolationError(GovernanceViolationError):
    """Raised when an annotator attempts to review or adjudicate their own annotations."""
    pass


class UnverifiedReviewerError(GovernanceViolationError):
    """Raised when an unverified reviewer attempts to submit accepted review decisions."""
    pass


class AdjudicationError(GovernanceViolationError):
    """Raised when an invalid adjudication attempt occurs."""
    pass


RECOVERY_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

-- Review Cycles Table
CREATE TABLE IF NOT EXISTS c6_review_cycles (
    cycle_id INTEGER PRIMARY KEY,
    cycle_name TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ARCHIVED_UNVERIFIED', 'ACTIVE_INDEPENDENT', 'COMPLETED', 'BLOCKED')),
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Enhanced Reviewers Table
CREATE TABLE IF NOT EXISTS c6_reviewers_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT CHECK(id >= 1000),
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'INDEPENDENT_REVIEWER',
    verification_status TEXT NOT NULL DEFAULT 'UNVERIFIED' 
        CHECK(verification_status IN ('UNVERIFIED', 'PENDING_ATTESTATION', 'VERIFIED_INDEPENDENT', 'DISQUALIFIED', 'SUSPENDED')),
    identity_proof_type TEXT,
    attestation_hash TEXT,
    authorized_by TEXT,
    authorized_at TIMESTAMP,
    c5_user_id INTEGER UNIQUE CHECK(c5_user_id IS NULL OR c5_user_id NOT IN (2, 3)),
    qualification_notes TEXT,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Cycle-Aware Task Reviews Table
CREATE TABLE IF NOT EXISTS c6_task_reviews_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    reviewer_id INTEGER NOT NULL,
    overall_decision TEXT NOT NULL CHECK(overall_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    review_notes TEXT,
    reviewer_signoff TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(cycle_id, task_id),
    FOREIGN KEY (cycle_id) REFERENCES c6_review_cycles(cycle_id),
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers_v2(id)
);

-- Cycle-Aware Bounding Box Reviews Table
CREATE TABLE IF NOT EXISTS c6_box_reviews_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    box_id TEXT NOT NULL,
    box_index INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL,
    qa_decision TEXT NOT NULL CHECK(qa_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    non_pass_reason TEXT,
    required_correction TEXT,
    reviewer_signoff TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(cycle_id, task_id, box_id),
    FOREIGN KEY (cycle_id) REFERENCES c6_review_cycles(cycle_id),
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers_v2(id)
);

-- Adjudications Table for Non-Pass Exceptions
CREATE TABLE IF NOT EXISTS c6_box_adjudications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    box_id TEXT NOT NULL,
    cycle_id INTEGER NOT NULL,
    original_decision TEXT NOT NULL CHECK(original_decision IN ('FAIL', 'NEEDS_REVIEW')),
    original_reason TEXT NOT NULL,
    adjudication_type TEXT NOT NULL CHECK(adjudication_type IN ('BOUNDARY_CORRECTION', 'FALSE_POSITIVE_DELETION', 'CONFIRMED_VALID_DEFECT')),
    adjudicator_id INTEGER NOT NULL,
    annotator_rep_id INTEGER,
    project_owner_signoff TEXT NOT NULL,
    reviewer_signoff TEXT NOT NULL,
    adjudication_reason TEXT NOT NULL,
    final_resolution TEXT NOT NULL CHECK(final_resolution IN ('RESOLVED_PASS', 'RESOLVED_DELETED')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(task_id, box_id),
    FOREIGN KEY (cycle_id) REFERENCES c6_review_cycles(cycle_id),
    FOREIGN KEY (adjudicator_id) REFERENCES c6_reviewers_v2(id)
);

-- Tamper-Evident Hash-Chained Audit Ledger
CREATE TABLE IF NOT EXISTS c6_audit_log_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prev_hash TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor_id INTEGER NOT NULL,
    details_json TEXT,
    entry_hash TEXT NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (actor_id) REFERENCES c6_reviewers_v2(id)
);
"""


class SyntheticRecoveryGovernanceEngine:
    """
    Autonomous governance validation engine operating on isolated synthetic databases.
    Guarantees zero coupling with production databases.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(RECOVERY_SCHEMA_SQL)
            conn.execute("INSERT OR IGNORE INTO c6_review_cycles (cycle_id, cycle_name, status, description) VALUES (1, 'CYCLE_1_HISTORICAL', 'ARCHIVED_UNVERIFIED', 'Original unverified review cycle (superseded)')")
            conn.execute("INSERT OR IGNORE INTO c6_review_cycles (cycle_id, cycle_name, status, description) VALUES (2, 'CYCLE_2_INDEPENDENT', 'ACTIVE_INDEPENDENT', 'Verified external independent review cycle')")
            conn.execute("""
                INSERT INTO sqlite_sequence (name, seq)
                SELECT 'c6_reviewers_v2', 1000
                WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'c6_reviewers_v2')
            """)
            conn.commit()

    def _get_last_audit_hash(self, conn: sqlite3.Connection) -> str:
        row = conn.execute("SELECT entry_hash FROM c6_audit_log_v2 ORDER BY id DESC LIMIT 1").fetchone()
        return row[0] if row else "GENESIS_0000000000000000000000000000000000000000000000000000000000000000"

    def log_audit(self, entity_type: str, entity_id: str, action: str, actor_id: int, details: Dict[str, Any], conn: sqlite3.Connection) -> str:
        prev_hash = self._get_last_audit_hash(conn)
        details_str = json.dumps(details, sort_keys=True)
        raw_payload = f"{prev_hash}|{entity_type}|{entity_id}|{action}|{actor_id}|{details_str}"
        entry_hash = hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()

        conn.execute("""
            INSERT INTO c6_audit_log_v2 (prev_hash, entity_type, entity_id, action, actor_id, details_json, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (prev_hash, entity_type, entity_id, action, actor_id, details_str, entry_hash))
        return entry_hash

    def register_candidate_reviewer(
        self,
        username: str,
        email: str,
        full_name: str,
        qualification_notes: str,
        disallowed_annotators: List[Dict[str, Any]]
    ) -> int:
        norm_user = username.strip().lower()
        norm_email = email.strip().lower()
        norm_name = full_name.strip().lower()

        # Strict identity check against all annotators (IDs, usernames, emails, and names)
        for ann in disallowed_annotators:
            ann_user = ann.get("username", "").strip().lower()
            ann_email = ann.get("email", "").strip().lower()
            ann_name = ann.get("full_name", "").strip().lower()

            if ann_user and ann_user in norm_user:
                raise GovernanceViolationError(f"Reviewer username '{username}' conflicts with annotator identity.")
            if ann_email and ann_email == norm_email:
                raise GovernanceViolationError(f"Reviewer email '{email}' matches annotator record.")
            if ann_name and norm_name and ann_name == norm_name:
                raise GovernanceViolationError(f"Reviewer full name '{full_name}' matches annotator persona.")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO c6_reviewers_v2 (username, email, full_name, role, verification_status, qualification_notes, is_active)
                VALUES (?, ?, ?, 'INDEPENDENT_REVIEWER', 'UNVERIFIED', ?, 0)
            """, (username, email, full_name, qualification_notes))
            reviewer_id = cursor.lastrowid
            self.log_audit("REVIEWER", str(reviewer_id), "REGISTER_CANDIDATE", reviewer_id, {
                "username": username, "email": email, "full_name": full_name, "status": "UNVERIFIED"
            }, conn)
            conn.commit()
            return reviewer_id

    def verify_and_authorize_reviewer(
        self,
        reviewer_id: int,
        identity_proof_type: str,
        signed_attestation_text: str,
        authorized_by: str
    ) -> None:
        if not signed_attestation_text or len(signed_attestation_text.strip()) < 50:
            raise GovernanceViolationError("Independence attestation text is invalid or missing.")
        if not authorized_by or authorized_by == "SELF":
            raise GovernanceViolationError("Reviewer cannot self-authorize independence.")

        attestation_hash = hashlib.sha256(signed_attestation_text.strip().encode("utf-8")).hexdigest()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            # Check reviewer exists
            row = conn.execute("SELECT id, username FROM c6_reviewers_v2 WHERE id = ?", (reviewer_id,)).fetchone()
            if not row:
                raise GovernanceViolationError(f"Reviewer ID {reviewer_id} does not exist.")

            conn.execute("""
                UPDATE c6_reviewers_v2
                SET verification_status = 'VERIFIED_INDEPENDENT',
                    identity_proof_type = ?,
                    attestation_hash = ?,
                    authorized_by = ?,
                    authorized_at = CURRENT_TIMESTAMP,
                    is_active = 1
                WHERE id = ?
            """, (identity_proof_type, attestation_hash, authorized_by, reviewer_id))

            self.log_audit("REVIEWER", str(reviewer_id), "AUTHORIZE_INDEPENDENT", reviewer_id, {
                "proof_type": identity_proof_type, "attestation_hash": attestation_hash, "authorized_by": authorized_by
            }, conn)
            conn.commit()

    def submit_box_review(
        self,
        cycle_id: int,
        task_id: int,
        candidate_id: str,
        box_id: str,
        box_index: int,
        reviewer_id: int,
        qa_decision: str,
        annotator_identity: Dict[str, Any],
        non_pass_reason: Optional[str] = None,
        required_correction: Optional[str] = None,
        reviewer_signoff: Optional[str] = None
    ) -> int:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            # Check reviewer verification status
            rev = conn.execute("SELECT id, username, email, full_name, verification_status, is_active FROM c6_reviewers_v2 WHERE id = ?", (reviewer_id,)).fetchone()
            if not rev:
                raise GovernanceViolationError(f"Reviewer {reviewer_id} not found.")

            if rev[4] != "VERIFIED_INDEPENDENT" or rev[5] != 1:
                raise UnverifiedReviewerError(f"Reviewer {reviewer_id} is in status '{rev[4]}' and cannot submit accepted QA decisions.")

            # Self-review prevention
            if annotator_identity:
                if rev[1].lower() == annotator_identity.get("username", "").lower():
                    raise SelfReviewViolationError("Self-Review Violation: Reviewer username matches task annotator.")
                if rev[2].lower() == annotator_identity.get("email", "").lower():
                    raise SelfReviewViolationError("Self-Review Violation: Reviewer email matches task annotator.")
                if rev[3].lower() == annotator_identity.get("full_name", "").lower():
                    raise SelfReviewViolationError("Self-Review Violation: Reviewer name matches task annotator.")

            if qa_decision in ("FAIL", "NEEDS_REVIEW") and not non_pass_reason:
                raise GovernanceViolationError(f"Decision '{qa_decision}' requires a non-pass reason code.")

            if not reviewer_signoff:
                raise GovernanceViolationError("Reviewer sign-off is mandatory.")

            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO c6_box_reviews_v2 (cycle_id, task_id, candidate_id, box_id, box_index, reviewer_id, qa_decision, non_pass_reason, required_correction, reviewer_signoff)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (cycle_id, task_id, candidate_id, box_id, box_index, reviewer_id, qa_decision, non_pass_reason, required_correction, reviewer_signoff))
            review_id = cursor.lastrowid

            self.log_audit("BOX_REVIEW", f"{cycle_id}_{task_id}_{box_id}", "RECORD_DECISION", reviewer_id, {
                "cycle_id": cycle_id, "decision": qa_decision, "reason": non_pass_reason, "signoff": reviewer_signoff
            }, conn)
            conn.commit()
            return review_id

    def submit_task_review(
        self,
        cycle_id: int,
        task_id: int,
        candidate_id: str,
        reviewer_id: int,
        overall_decision: str,
        review_notes: Optional[str] = "",
        reviewer_signoff: Optional[str] = None
    ) -> int:
        if not reviewer_signoff:
            raise GovernanceViolationError("Reviewer sign-off is mandatory.")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO c6_task_reviews_v2 (cycle_id, task_id, candidate_id, reviewer_id, overall_decision, review_notes, reviewer_signoff)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (cycle_id, task_id, candidate_id, reviewer_id, overall_decision, review_notes, reviewer_signoff))
            t_id = cursor.lastrowid
            self.log_audit("TASK_REVIEW", f"{cycle_id}_{task_id}", "RECORD_TASK_DECISION", reviewer_id, {
                "cycle_id": cycle_id, "overall_decision": overall_decision, "signoff": reviewer_signoff
            }, conn)
            conn.commit()
            return t_id

    def submit_adjudication(
        self,
        task_id: int,
        box_id: str,
        cycle_id: int,
        original_decision: str,
        original_reason: str,
        adjudication_type: str,
        adjudicator_id: int,
        annotator_rep_id: int,
        project_owner_signoff: str,
        reviewer_signoff: str,
        adjudication_reason: str,
        final_resolution: str
    ) -> int:
        # Prevent self-adjudication: adjudicator cannot be annotator representative
        if adjudicator_id == annotator_rep_id:
            raise AdjudicationError("Self-Adjudication Prohibited: Adjudicator cannot represent both sides of dispute.")

        if not adjudication_reason or len(adjudication_reason.strip()) < 10:
            raise AdjudicationError("Every adjudication must provide a substantive technical justification.")

        if not project_owner_signoff or not reviewer_signoff:
            raise AdjudicationError("Dual sign-off (Project Owner and Independent Reviewer) is strictly required.")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO c6_box_adjudications (
                    task_id, box_id, cycle_id, original_decision, original_reason,
                    adjudication_type, adjudicator_id, annotator_rep_id,
                    project_owner_signoff, reviewer_signoff, adjudication_reason, final_resolution
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, box_id, cycle_id, original_decision, original_reason,
                adjudication_type, adjudicator_id, annotator_rep_id,
                project_owner_signoff, reviewer_signoff, adjudication_reason, final_resolution
            ))
            adj_id = cursor.lastrowid
            self.log_audit("ADJUDICATION", f"{task_id}_{box_id}", "RECORD_ADJUDICATION", adjudicator_id, {
                "resolution": final_resolution, "reason": adjudication_reason, "type": adjudication_type
            }, conn)
            conn.commit()
            return adj_id

    def check_campaign_acceptance_status(self, total_tasks: int, total_boxes: int) -> Tuple[bool, str, Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON;")
            # Check review cycle 2 reviews
            box_count = conn.execute("SELECT count(*) FROM c6_box_reviews_v2 WHERE cycle_id = 2").fetchone()[0]
            task_count = conn.execute("SELECT count(*) FROM c6_task_reviews_v2 WHERE cycle_id = 2").fetchone()[0]

            # Check non-pass boxes
            non_pass_rows = conn.execute("""
                SELECT task_id, box_id, qa_decision FROM c6_box_reviews_v2 
                WHERE cycle_id = 2 AND qa_decision IN ('FAIL', 'NEEDS_REVIEW')
            """).fetchall()

            unresolved = []
            for r in non_pass_rows:
                t_id, b_id, dec = r[0], r[1], r[2]
                adj = conn.execute("SELECT final_resolution FROM c6_box_adjudications WHERE task_id = ? AND box_id = ?", (t_id, b_id)).fetchone()
                if not adj:
                    unresolved.append((t_id, b_id, dec))

            metrics = {
                "cycle_2_tasks_reviewed": task_count,
                "cycle_2_boxes_reviewed": box_count,
                "total_tasks_target": total_tasks,
                "total_boxes_target": total_boxes,
                "unresolved_exceptions_count": len(unresolved)
            }

            if task_count < total_tasks:
                return False, f"Missing task reviews: {task_count}/{total_tasks}", metrics
            if box_count < total_boxes:
                return False, f"Missing box reviews: {box_count}/{total_boxes}", metrics
            if unresolved:
                return False, f"Unresolved exceptions present: {len(unresolved)} boxes lack completed adjudication", metrics

            return True, "ACCEPTANCE_CRITERIA_SATISFIED", metrics
