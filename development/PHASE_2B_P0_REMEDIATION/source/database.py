"""
CivicFix AI — Production SQLite Database & Report Registry (Parts 8 & 9)
Provides persistence for reports, status lifecycle tracking, and decoupled user feedback.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Dict, Any, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
DB_PATH = Path(os.environ.get("CIVICFIX_DB_PATH", STORAGE_DIR / "civicfix.db")).resolve()

VALID_STATUSES = [
    "NEW",
    "UNDER_REVIEW",
    "VERIFIED",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "REJECTED",
    "REOPENED"
]

class DatabaseManager:
    _instance = None
    _lock = threading.Lock()

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @classmethod
    def get_instance(cls, db_path: Path = DB_PATH):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(db_path=db_path)
            return cls._instance

    @classmethod
    def reset_instance_for_testing(cls, db_path: Path):
        """Isolates database persistence to a designated temporary database file for testing."""
        with cls._lock:
            cls._instance = cls(db_path=db_path)
            return cls._instance

    @classmethod
    def restore_production_instance(cls):
        """Restores the singleton to the production DB_PATH."""
        with cls._lock:
            cls._instance = cls(db_path=DB_PATH)
            return cls._instance

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self):
        conn = self._get_connection()
        with conn:
            # 1. Reports Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT UNIQUE NOT NULL,
                    issue_type TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    reliability TEXT NOT NULL,
                    estimated_severity TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    latitude REAL,
                    longitude REAL,
                    accuracy_meters REAL,
                    location_source TEXT DEFAULT 'NONE',
                    location_verified INTEGER DEFAULT 0,
                    location_timestamp TEXT,
                    address TEXT,
                    image_path TEXT NOT NULL,
                    annotated_image_path TEXT,
                    bounding_boxes TEXT,
                    recommended_action TEXT,
                    status TEXT NOT NULL DEFAULT 'NEW',
                    admin_notes TEXT
                )
            """)

            # Safe schema migrations for existing database files
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(reports)")
            cols = [row[1] for row in cursor.fetchall()]
            if "accuracy_meters" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN accuracy_meters REAL")
            if "location_source" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN location_source TEXT DEFAULT 'NONE'")
            if "location_verified" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN location_verified INTEGER DEFAULT 0")
            if "location_timestamp" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN location_timestamp TEXT")

            # 2. Status Lifecycle Audit Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS status_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT NOT NULL,
                    old_status TEXT,
                    new_status TEXT NOT NULL,
                    changed_by TEXT NOT NULL DEFAULT 'system',
                    timestamp TEXT NOT NULL,
                    notes TEXT,
                    FOREIGN KEY(report_id) REFERENCES reports(report_id)
                )
            """)

            # 3. Decoupled User Feedback Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT,
                    prediction_class TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    user_feedback TEXT NOT NULL, /* YES or NO */
                    user_correction TEXT,
                    image_reference TEXT NOT NULL,
                    latitude REAL,
                    longitude REAL,
                    timestamp TEXT NOT NULL,
                    notes TEXT,
                    FOREIGN KEY(report_id) REFERENCES reports(report_id)
                )
            """)

            # 4. Atomic Report Sequence Table (P0-DB-01 Remediation)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS report_sequences (
                    seq_name TEXT PRIMARY KEY,
                    current_val INTEGER NOT NULL
                )
            """)

            # Safe, atomic sequence bootstrap from existing records
            # Handles multi-worker concurrency, malformed legacy IDs, and empty tables
            conn.execute("""
                INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                SELECT 'report_2026', COALESCE(MAX(CAST(SUBSTR(report_id, 9) AS INTEGER)), 0)
                FROM reports 
                WHERE report_id LIKE 'CF-2026-%' AND LENGTH(report_id) >= 9
            """)

            # Indexes for high performance
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_issue ON reports(issue_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_severity ON reports(estimated_severity)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_feedback_timestamp ON user_feedback(timestamp)")

    def create_report(
        self,
        issue_type: str,
        confidence: float,
        reliability: str,
        estimated_severity: str,
        image_path: str,
        annotated_image_path: Optional[str] = None,
        bounding_boxes: Optional[List[Dict[str, Any]]] = None,
        recommended_action: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        accuracy_meters: Optional[float] = None,
        location_source: str = "NONE",
        location_verified: bool = False,
        location_timestamp: Optional[str] = None,
        address: Optional[str] = None,
        notes: Optional[str] = None,
        status: str = "NEW"
    ) -> Dict[str, Any]:
        """Creates a new civic incident report with an atomic, concurrency-safe CF-2026-XXXX ID."""
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = self._get_connection()

        # Validate location source
        valid_sources = ["DEVICE_GPS", "PHOTO_EXIF", "USER_SELECTED", "NONE"]
        norm_source = location_source.upper() if location_source else "NONE"
        if norm_source not in valid_sources:
            norm_source = "NONE"

        loc_ts = location_timestamp or (now_iso if latitude is not None and longitude is not None else None)
        is_verified = 1 if location_verified else (1 if norm_source in ["DEVICE_GPS", "USER_SELECTED", "PHOTO_EXIF"] and latitude is not None else 0)

        with conn:
            cursor = conn.cursor()
            
            # P0-DB-01 Remediation: Atomic sequence increment using SQLite 3.35+ RETURNING clause
            cursor.execute("""
                UPDATE report_sequences 
                SET current_val = current_val + 1 
                WHERE seq_name = 'report_2026' 
                RETURNING current_val
            """)
            row = cursor.fetchone()
            if not row:
                # Self-healing fallback if sequence row was unexpectedly deleted
                cursor.execute("""
                    INSERT INTO report_sequences (seq_name, current_val)
                    VALUES (
                        'report_2026', 
                        (SELECT COALESCE(MAX(CAST(SUBSTR(report_id, 9) AS INTEGER)), 0) + 1 FROM reports WHERE report_id LIKE 'CF-2026-%' AND LENGTH(report_id) >= 9)
                    )
                    ON CONFLICT(seq_name) DO UPDATE SET current_val = current_val + 1
                    RETURNING current_val
                """)
                seq_val = cursor.fetchone()[0]
            else:
                seq_val = row[0]

            report_id = f"CF-2026-{seq_val:04d}"

            boxes_json = json.dumps(bounding_boxes) if bounding_boxes else "[]"

            cursor.execute("""
                INSERT INTO reports (
                    report_id, issue_type, confidence, reliability, estimated_severity,
                    created_at, updated_at, latitude, longitude, accuracy_meters,
                    location_source, location_verified, location_timestamp, address,
                    image_path, annotated_image_path, bounding_boxes, recommended_action,
                    status, admin_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                report_id, issue_type, confidence, reliability, estimated_severity,
                now_iso, now_iso, latitude, longitude, accuracy_meters,
                norm_source, is_verified, loc_ts, address,
                image_path, annotated_image_path, boxes_json, recommended_action,
                status, notes
            ))

            # Record initial status in history
            cursor.execute("""
                INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (report_id, None, status, "system", now_iso, "Initial detection intake"))

        return self.get_report(report_id)

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,))
        row = cursor.fetchone()
        if not row:
            return None
        report_data = dict(row)
        report_data["bounding_boxes"] = json.loads(report_data["bounding_boxes"]) if report_data["bounding_boxes"] else []

        # Fetch status history
        cursor.execute("SELECT * FROM status_history WHERE report_id = ? ORDER BY timestamp ASC", (report_id,))
        history_rows = cursor.fetchall()
        report_data["status_history"] = [dict(h) for h in history_rows]
        return report_data

    def update_report_status(
        self,
        report_id: str,
        new_status: str,
        changed_by: str = "admin",
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{new_status}'. Allowed: {VALID_STATUSES}")

        conn = self._get_connection()
        now_iso = datetime.now(timezone.utc).isoformat()

        with conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM reports WHERE report_id = ?", (report_id,))
            current = cursor.fetchone()
            if not current:
                return None
            old_status = current[0]

            if old_status == new_status:
                return self.get_report(report_id)

            # Workflow validation: only RESOLVED or REJECTED reports can be reopened
            if new_status == "REOPENED" and old_status not in ["RESOLVED", "REJECTED"]:
                raise ValueError(
                    f"Cannot reopen report from current status '{old_status}'. Only RESOLVED or REJECTED reports can be reopened."
                )

            cursor.execute("""
                UPDATE reports
                SET status = ?, updated_at = ?, admin_notes = COALESCE(?, admin_notes)
                WHERE report_id = ?
            """, (new_status, now_iso, notes, report_id))

            cursor.execute("""
                INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (report_id, old_status, new_status, changed_by, now_iso, notes))

        return self.get_report(report_id)

    def list_reports(
        self,
        status: Optional[str] = None,
        issue_type: Optional[str] = None,
        severity: Optional[str] = None,
        search_query: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        conn = self._get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM reports WHERE 1=1"
        params = []

        if status and status.upper() != "ALL":
            query += " AND status = ?"
            params.append(status.upper())

        if issue_type and issue_type.lower() != "all":
            query += " AND issue_type = ?"
            params.append(issue_type.lower())

        if severity and severity.lower() != "all":
            query += " AND estimated_severity = ?"
            params.append(severity.capitalize())

        if search_query:
            query += " AND (report_id LIKE ? OR address LIKE ? OR recommended_action LIKE ?)"
            wildcard = f"%{search_query}%"
            params.extend([wildcard, wildcard, wildcard])

        # Count total matches
        count_query = query.replace("SELECT *", "SELECT COUNT(*)")
        cursor.execute(count_query, params)
        total_count = cursor.fetchone()[0]

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor.execute(query, params)
        rows = cursor.fetchall()
        reports = []
        for r in rows:
            rd = dict(r)
            rd["bounding_boxes"] = json.loads(rd["bounding_boxes"]) if rd["bounding_boxes"] else []
            reports.append(rd)

        return {
            "total": total_count,
            "limit": limit,
            "offset": offset,
            "reports": reports
        }

    def record_feedback(
        self,
        prediction_class: str,
        confidence: float,
        user_feedback: str,
        image_reference: str,
        report_id: Optional[str] = None,
        user_correction: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """Records ground-truth user/inspector feedback into decoupled feedback table."""
        conn = self._get_connection()
        now_iso = datetime.now(timezone.utc).isoformat()

        fb_upper = str(user_feedback).strip().upper()
        if fb_upper in ("CONFIRMED", "YES", "CORRECT", "CONFIRM ISSUE"):
            clean_feedback = "CONFIRMED"
        elif fb_upper in ("NOT_AN_ISSUE", "NO", "INCORRECT", "REJECT", "REJECTED"):
            clean_feedback = "NOT_AN_ISSUE"
        elif fb_upper in ("NEEDS_REVIEW", "REVIEW", "UNCERTAIN"):
            clean_feedback = "NEEDS_REVIEW"
        else:
            clean_feedback = fb_upper

        with conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO user_feedback (
                    report_id, prediction_class, confidence, user_feedback, user_correction,
                    image_reference, latitude, longitude, timestamp, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                report_id, prediction_class, confidence, clean_feedback, user_correction,
                image_reference, latitude, longitude, now_iso, notes
            ))
            feedback_id = cursor.lastrowid

        return {
            "feedback_id": feedback_id,
            "feedback_choice": clean_feedback,
            "status": "RECORDED",
            "message": "User verification logged for future dataset curation pipeline (model weights unchanged)."
        }

    def get_map_markers(self) -> List[Dict[str, Any]]:
        """Returns all reports with verified geographic coordinates (no fabricated locations)."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT report_id, issue_type, confidence, reliability, estimated_severity,
                   status, latitude, longitude, accuracy_meters, location_source,
                   location_verified, location_timestamp, address, created_at
            FROM reports
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
            ORDER BY created_at DESC
        """)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

    def get_analytics(self) -> Dict[str, Any]:
        """Calculates authentic municipal analytics from persisted report data."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM reports")
        total_reports = cursor.fetchone()[0]

        if total_reports == 0:
            return {
                "has_data": False,
                "message": "Not enough data yet.",
                "total_reports": 0,
                "potholes": 0,
                "garbage_overflow": 0,
                "resolved": 0,
                "resolution_rate": 0.0,
                "by_status": {},
                "by_severity": {}
            }

        cursor.execute("SELECT COUNT(*) FROM reports WHERE issue_type = 'pothole'")
        potholes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM reports WHERE issue_type = 'garbage_overflow'")
        garbage = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM reports WHERE status = 'RESOLVED'")
        resolved = cursor.fetchone()[0]

        cursor.execute("SELECT status, COUNT(*) FROM reports GROUP BY status")
        status_dist = {row[0]: row[1] for row in cursor.fetchall()}

        cursor.execute("SELECT estimated_severity, COUNT(*) FROM reports GROUP BY estimated_severity")
        sev_dist = {row[0]: row[1] for row in cursor.fetchall()}

        cursor.execute("SELECT AVG(confidence) FROM reports WHERE confidence > 0")
        avg_conf = cursor.fetchone()[0] or 0.0

        resolution_rate = round((resolved / total_reports) * 100.0, 1)

        return {
            "has_data": True,
            "total_reports": total_reports,
            "potholes": potholes,
            "garbage_overflow": garbage,
            "resolved": resolved,
            "resolution_rate": resolution_rate,
            "average_confidence": round(avg_conf, 3),
            "by_status": status_dist,
            "by_severity": sev_dist
        }
