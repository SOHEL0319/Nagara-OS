"""
CivicFix AI — Production SQLite Database & Report Registry (Parts 8 & 9)
Provides persistence for reports, status lifecycle tracking, and decoupled user feedback.
"""

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import random
import re
import sqlite3
import threading
import time
from typing import Dict, Any, List, Optional, Union, Callable, Tuple
import uuid

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
DB_PATH = Path(os.environ.get("CIVICFIX_DB_PATH", STORAGE_DIR / "civicfix.db")).resolve()

PROTECTED_DB_NAMES = frozenset({"civicfix.db", "atmakur_demo.db"})


def generate_unique_citizen_id(email: str = "", firebase_uid: str = "") -> str:
    """
    Generates a permanent, deterministic, collision-proof citizen_uid
    formatted as ATM-USR-<12-HEX-UPPER> (e.g. ATM-USR-8F3A91C04D2B)
    keyed by normalized lowercase email (or firebase_uid fallback).
    """
    clean_email = (email or "").strip().lower()
    clean_fuid = (firebase_uid or "").strip().lower()
    if clean_email and "@" in clean_email:
        canonical = f"email:{clean_email}"
    elif clean_email:
        canonical = f"user:{clean_email}"
    elif clean_fuid:
        canonical = f"uid:{clean_fuid}"
    else:
        return ""
    digest = hmac.new(
        b"NAGARA_OS_ATMAKUR_CITIZEN_UID_V1",
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:12].upper()
    return f"ATM-USR-{digest}"

_IDEMP_LOCK = threading.Lock()
_IDEMP_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

def is_protected_db(path: Union[str, Path]) -> bool:
    """Returns True if path refers to the read-only protected baseline databases in repo storage."""
    try:
        p = Path(path).resolve()
        if p.name.lower() in PROTECTED_DB_NAMES:
            canonical_storage = (BASE_DIR / "storage").resolve()
            if p.parent == canonical_storage or p == (canonical_storage / p.name):
                return True
            is_serverless = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or os.environ.get("CIVICFIX_SERVERLESS") == "1")
            if not is_serverless:
                storage_dir_resolved = STORAGE_DIR.resolve()
                if p.parent == storage_dir_resolved or p == (storage_dir_resolved / p.name) or p == DB_PATH.resolve():
                    return True
    except Exception:
        pass
    return False

def retry_on_db_lock(max_retries: int = 5, initial_delay: float = 0.05, max_delay: float = 0.5):
    """
    Decorator for retrying database operations on transient sqlite3.OperationalError: database is locked.
    Uses bounded exponential backoff with random jitter.
    """
    def decorator(func: Callable):
        def wrapper(*args, **kwargs):
            delay = initial_delay
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as e:
                    err_msg = str(e).lower()
                    if "locked" in err_msg or "busy" in err_msg:
                        if attempt == max_retries - 1:
                            raise
                        jitter = random.uniform(0.8, 1.2)
                        sleep_time = min(delay * jitter, max_delay)
                        time.sleep(sleep_time)
                        delay *= 2
                    else:
                        raise
        return wrapper
    return decorator

VALID_STATUSES = [
    "NEW",
    "SUBMITTED",
    "PENDING_REVIEW",
    "UNDER_REVIEW",
    "PENDING_SECOND_REVIEW",
    "SECOND_REVIEW_OPEN",
    "REVIEWER_VERIFIED",
    "APPROVED_FOR_VOLUNTEER",
    "FIELD_TRUE_VERIFIED",
    "FIELD_FALSE_REJECTED",
    "VERIFIED",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "REJECTED",
    "REOPENED",
    "ESCALATED_URGENT"
]

# Strict Allow-List of Canonical Database Tables & Columns (SEC-01 / Injection Prevention)
ALLOWED_TABLE_NAMES = frozenset({
    "reports",
    "status_history",
    "user_feedback",
    "report_sequences",
    "schema_version",
    "user_profiles",
    "personnel",
    "report_corroborations"
})

ALLOWED_REPORT_COLUMNS = frozenset({
    "id", "report_id", "issue_type", "confidence", "reliability", "estimated_severity",
    "created_at", "updated_at", "latitude", "longitude", "accuracy_meters",
    "location_source", "location_verified", "location_timestamp", "address",
    "image_path", "annotated_image_path", "bounding_boxes", "recommended_action",
    "status", "admin_notes", "is_synthetic", "is_simulated_coordinates",
    "claimed_by_user_id", "verified_by_user_id", "field_verification_notes",
    "resolution_photo_path", "duplicate_of_report_id", "feedback_rating", "feedback_text",
    "corroboration_count", "civic_priority_score", "sla_due_at", "sla_status",
    "after_photo_path", "closure_ai_verified",
    "citizen_uid", "citizen_name", "citizen_phone", "citizen_email",
    "reporter_email", "reporter_name", "reporter_phone",
    "reviewed_by", "reviewed_at", "rejection_reason",
    "claimed_by_email", "claimed_by_name", "claimed_at", "resolved_at"
})

def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculates great-circle distance between two GPS coordinates using the Haversine formula.
    Returns distance in meters.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return 6371000.0 * c

def assert_safe_table_name(table_name: str) -> str:
    """Validates that table_name belongs strictly to the allowlisted canonical SQLite tables."""
    if not isinstance(table_name, str) or table_name not in ALLOWED_TABLE_NAMES:
        raise ValueError(f"Disallowed or untrusted database table: '{table_name}'.")
    return table_name

def assert_safe_column_name(col_name: str) -> str:
    """Validates that col_name belongs strictly to the allowlisted report columns."""
    if not isinstance(col_name, str) or col_name not in ALLOWED_REPORT_COLUMNS:
        raise ValueError(f"Disallowed or untrusted database column: '{col_name}'.")
    return col_name

class DatabaseError(Exception):
    """Base exception for database failures."""
    pass


class SchemaMismatchError(DatabaseError):
    """Raised when database schema does not match required application structure."""
    pass


class PendingMigrationError(DatabaseError):
    """Raised when unapplied migrations exist and runtime modification is disallowed."""
    pass


class DatabaseNotProvisionedError(DatabaseError):
    """Raised when database file does not exist on disk."""
    pass


LATEST_SCHEMA_VERSION = 3
MIN_COMPATIBLE_SCHEMA_VERSION = 1


def get_schema_version(conn: sqlite3.Connection) -> int:
    """
    Determines schema version of the connected SQLite database.
    Does NOT assume schema_version table exists.
    Returns:
      0: Uninitialized database (no user tables)
      1: Legacy baseline (reports table exists, but no schema_version table)
      N: Max version recorded in schema_version table
    """
    cursor = conn.cursor()
    has_ver_table = cursor.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='schema_version'"
    ).fetchone()[0] > 0
    if has_ver_table:
        row = cursor.execute("SELECT MAX(version) FROM schema_version").fetchone()
        return row[0] if row and row[0] is not None else 0

    has_reports = cursor.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='reports'"
    ).fetchone()[0] > 0
    if has_reports:
        return 1

    return 0


class DatabaseManager:
    _instance = None
    _lock = threading.Lock()

    def __init__(
        self,
        db_path: Optional[Union[str, Path]] = None,
        env: Optional[Any] = None,
        allow_schema_modification: Optional[bool] = None
    ):
        if env is not None:
            self.db_path = Path(env.db_path)
            self.env = env
        elif db_path is not None:
            self.db_path = Path(db_path)
            self.env = None
        else:
            env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
            if env_mode == "ATMAKUR_DEMO":
                self.db_path = STORAGE_DIR / "atmakur_demo.db"
            else:
                self.db_path = DB_PATH
            self.env = None

        # Determine whether schema modification is permitted
        if is_protected_db(self.db_path):
            self._allow_schema_modification = False
        elif allow_schema_modification is not None:
            self._allow_schema_modification = allow_schema_modification
        else:
            is_prod = (
                (self.env and getattr(self.env, "mode", None) == EnvironmentMode.PRODUCTION if "EnvironmentMode" in globals() else False)
                or os.environ.get("CIVICFIX_ENV", "").strip().upper() == "PRODUCTION"
                or self.db_path.resolve() == DB_PATH.resolve()
                or "civicfix.db" in self.db_path.name.lower()
            )
            # Fail closed: Schema modification is strictly disallowed in production or when targeting civicfix.db
            is_serverless = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or os.environ.get("CIVICFIX_SERVERLESS") == "1")
            if is_prod:
                self._allow_schema_modification = False
            elif os.environ.get("CIVICFIX_TESTING") == "1" or is_serverless:
                # In testing or ephemeral serverless mode on non-production paths, permit schema initialization
                self._allow_schema_modification = True
            else:
                self._allow_schema_modification = False

        if self._allow_schema_modification:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._init_schema()
        else:
            self._validate_schema()

    def _validate_schema(self):
        """
        Validates database schema without executing DDL statements.
        Guarantees zero mutation of disk state.
        Fails closed if the database does not exist, has missing tables,
        or requires pending migrations.
        """
        if not self.db_path.exists():
            raise DatabaseNotProvisionedError(
                f"Database file does not exist at '{self.db_path}'. "
                f"Provisioning or explicit migration is required."
            )

        ro_uri = f"file:{self.db_path.resolve()}?mode=ro"
        conn = sqlite3.connect(ro_uri, uri=True, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            tables = set(r[0] for r in cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall())

            # Required core tables
            required_tables = {"reports", "status_history", "user_feedback"}
            missing = required_tables - tables
            if missing:
                raise SchemaMismatchError(
                    f"Database at '{self.db_path}' is missing required tables: {sorted(missing)}. "
                    f"Run explicit migrations first."
                )

            # Check schema version
            ver = get_schema_version(conn)
            if ver < MIN_COMPATIBLE_SCHEMA_VERSION:
                raise PendingMigrationError(
                    f"Database schema version {ver} is below minimum compatible version {MIN_COMPATIBLE_SCHEMA_VERSION}. "
                    f"Pending migrations must be executed via 'python tools/migrate_db.py'."
                )
        finally:
            conn.close()

    @classmethod
    def get_instance(
        cls,
        db_path: Optional[Union[str, Path]] = None,
        env: Optional[Any] = None,
        allow_schema_modification: Optional[bool] = None
    ):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(db_path=db_path, env=env, allow_schema_modification=allow_schema_modification)
            return cls._instance

    @classmethod
    def reset_instance_for_testing(cls, db_path: Path, allow_schema_modification: bool = True):
        """Isolates database persistence to a designated temporary database file for testing."""
        with cls._lock:
            if is_protected_db(db_path):
                allow_schema_modification = False
            cls._instance = cls(db_path=db_path, allow_schema_modification=allow_schema_modification)
            return cls._instance

    @classmethod
    def restore_production_instance(cls):
        """Restores the singleton to the active environment DB_PATH with strict zero-modification."""
        with cls._lock:
            env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
            target_path = (STORAGE_DIR / "atmakur_demo.db") if env_mode == "ATMAKUR_DEMO" else DB_PATH
            cls._instance = cls(db_path=target_path, allow_schema_modification=False)
            return cls._instance

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA cache_size = -32000;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        if getattr(self, "_allow_schema_modification", False) and not is_protected_db(self.db_path):
            try:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
            except Exception:
                pass
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _connection(self):
        """Context manager guaranteeing deterministic connection closing on Windows."""
        conn = self._get_connection()
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self):
        with self._connection() as conn:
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
                    admin_notes TEXT,
                    claimed_by_user_id TEXT,
                    verified_by_user_id TEXT,
                    field_verification_notes TEXT,
                    resolution_photo_path TEXT,
                    duplicate_of_report_id TEXT,
                    feedback_rating INTEGER,
                    feedback_text TEXT,
                    is_simulated_coordinates INTEGER DEFAULT 1,
                    corroboration_count INTEGER DEFAULT 1,
                    civic_priority_score REAL DEFAULT 50.0,
                    sla_due_at TEXT,
                    sla_status TEXT DEFAULT 'ON_TRACK',
                    after_photo_path TEXT,
                    closure_ai_verified INTEGER DEFAULT 0,
                    citizen_uid TEXT,
                    citizen_name TEXT,
                    citizen_phone TEXT,
                    citizen_email TEXT,
                    reporter_email TEXT,
                    reporter_name TEXT,
                    reporter_phone TEXT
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
            if "is_synthetic" not in cols and "civicfix.db" not in str(self.db_path).lower():
                conn.execute("ALTER TABLE reports ADD COLUMN is_synthetic INTEGER NOT NULL DEFAULT 0")
            if "claimed_by_user_id" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN claimed_by_user_id TEXT")
            if "verified_by_user_id" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN verified_by_user_id TEXT")
            if "field_verification_notes" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN field_verification_notes TEXT")
            if "resolution_photo_path" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN resolution_photo_path TEXT")
            if "duplicate_of_report_id" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN duplicate_of_report_id TEXT")
            if "feedback_rating" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN feedback_rating INTEGER")
            if "feedback_text" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN feedback_text TEXT")
            if "is_simulated_coordinates" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN is_simulated_coordinates INTEGER NOT NULL DEFAULT 1")
            if "corroboration_count" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN corroboration_count INTEGER DEFAULT 1")
            if "civic_priority_score" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN civic_priority_score REAL DEFAULT 50.0")
            if "sla_due_at" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN sla_due_at TEXT")
            if "sla_status" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN sla_status TEXT DEFAULT 'ON_TRACK'")
            if "after_photo_path" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN after_photo_path TEXT")
            if "closure_ai_verified" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN closure_ai_verified INTEGER DEFAULT 0")
            if not is_protected_db(self.db_path):
                if "citizen_uid" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN citizen_uid TEXT")
                if "citizen_name" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN citizen_name TEXT")
                if "citizen_phone" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN citizen_phone TEXT")
                if "citizen_email" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN citizen_email TEXT")
                if "reporter_email" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN reporter_email TEXT")
                if "reporter_name" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN reporter_name TEXT")
                if "reporter_phone" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN reporter_phone TEXT")
                if "reviewed_by" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN reviewed_by TEXT")
                if "reviewed_at" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN reviewed_at TEXT")
                if "rejection_reason" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN rejection_reason TEXT")
                if "claimed_by_email" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN claimed_by_email TEXT")
                if "claimed_by_name" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN claimed_by_name TEXT")
                if "claimed_at" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN claimed_at TEXT")
                if "resolved_at" not in cols:
                    conn.execute("ALTER TABLE reports ADD COLUMN resolved_at TEXT")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_citizen_uid ON reports(citizen_uid)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_claimed_email ON reports(claimed_by_email)")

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

            # 3.5 Report Corroborations Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS report_corroborations (
                    id TEXT PRIMARY KEY,
                    parent_report_id TEXT NOT NULL,
                    reporter_id TEXT NOT NULL,
                    photo_path TEXT,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(parent_report_id) REFERENCES reports(report_id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_report_corroborations_parent ON report_corroborations(parent_report_id)")

            # Indexes for high performance
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_issue ON reports(issue_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_severity ON reports(estimated_severity)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_priority ON reports(civic_priority_score)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_sla ON reports(sla_status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_feedback_timestamp ON user_feedback(timestamp)")

            # 4. Atomic Report Sequence Registry (R-02 / P0-DB-01 Remediation)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS report_sequences (
                    seq_name TEXT PRIMARY KEY,
                    current_val INTEGER NOT NULL
                )
            """)

            # Bootstrap sequence tables from existing reports if empty
            conn.execute("""
                INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                VALUES (
                    'report_2026',
                    COALESCE(
                        (SELECT MAX(CAST(SUBSTR(report_id, 9) AS INTEGER)) FROM reports WHERE report_id LIKE 'CF-2026-%'),
                        0
                    )
                )
            """)
            conn.execute("""
                INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                VALUES (
                    'report_demo_2026',
                    COALESCE(
                        (SELECT MAX(CAST(SUBSTR(report_id, 14) AS INTEGER)) FROM reports WHERE report_id LIKE 'CF-DEMO-2026-%'),
                        0
                    )
                )
            """)

            # 5. Schema Version Tracking Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    description TEXT
                )
            """)
            cursor.execute("PRAGMA table_info(schema_version)")
            sv_cols = [row[1] for row in cursor.fetchall()]
            if "description" not in sv_cols:
                conn.execute("ALTER TABLE schema_version ADD COLUMN description TEXT")

            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                INSERT OR IGNORE INTO schema_version (version, applied_at, environment, description)
                VALUES (3, ?, 'SYSTEM', 'CivicFix Schema Version 3')
            """, (now_iso,))

            # 6. Universal User Profiles Table
            self._ensure_user_profiles_table(conn)

    def _ensure_user_profiles_table(self, conn: sqlite3.Connection):
        """Ensures the universal user profiles table and indexes are provisioned."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_email TEXT PRIMARY KEY,
                citizen_uid TEXT,
                full_name TEXT NOT NULL,
                phone TEXT DEFAULT '',
                date_of_birth TEXT DEFAULT '',
                avatar_url TEXT DEFAULT '',
                role TEXT DEFAULT 'CITIZEN',
                phone_verified INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(user_profiles)")
        cols = [r[1] for r in cursor.fetchall()]
        if "citizen_uid" not in cols:
            conn.execute("ALTER TABLE user_profiles ADD COLUMN citizen_uid TEXT")
        if "phone_verified" not in cols:
            conn.execute("ALTER TABLE user_profiles ADD COLUMN phone_verified INTEGER DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_profiles_role ON user_profiles(role);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_profiles_citizen_uid ON user_profiles(citizen_uid);")
        self._ensure_personnel_table(conn)

    def _ensure_personnel_table(self, conn: sqlite3.Connection):
        """Ensures the municipal workforce / personnel table and email index are provisioned."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personnel (
                id TEXT PRIMARY KEY,
                employee_id TEXT DEFAULT '',
                full_name TEXT NOT NULL,
                role TEXT NOT NULL,
                canonical_role TEXT DEFAULT '',
                department TEXT DEFAULT '',
                assigned_ward TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                email TEXT DEFAULT '',
                status TEXT DEFAULT 'ACTIVE',
                avatar_url TEXT DEFAULT '',
                solved_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        p_cols = [r[1] for r in conn.execute("PRAGMA table_info(personnel)").fetchall()]
        if "solved_count" not in p_cols:
            conn.execute("ALTER TABLE personnel ADD COLUMN solved_count INTEGER DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_personnel_email ON personnel(email);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_personnel_status ON personnel(status);")

    def _get_profile_db_path(self) -> Path:
        """
        Determines the target database for user profiles.
        If targeting protected reference databases (civicfix.db or atmakur_demo.db),
        profile storage is isolated to atmakur_profiles.db to ensure 100% bit-for-bit
        SHA-256 immutability of the reference baselines.
        """
        resolved_str = str(self.db_path.resolve()).lower()
        if "civicfix.db" in resolved_str or "atmakur_demo.db" in resolved_str:
            profile_db = STORAGE_DIR / "atmakur_profiles.db"
            return profile_db
        return self.db_path

    _profile_schema_lock = threading.Lock()
    _initialized_profile_dbs = set()

    @contextmanager
    def _profile_connection(self):
        """Context manager for profile database operations supporting explicit transaction control."""
        target_path = self._get_profile_db_path()
        target_key = str(target_path.resolve())
        target_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target_path), timeout=30.0, check_same_thread=False, isolation_level=None)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA cache_size = -32000;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        if not is_protected_db(target_path):
            try:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
            except Exception:
                pass
        conn.row_factory = sqlite3.Row
        with DatabaseManager._profile_schema_lock:
            if target_key not in DatabaseManager._initialized_profile_dbs or not target_path.exists():
                self._ensure_user_profiles_table(conn)
                DatabaseManager._initialized_profile_dbs.add(target_key)
        try:
            yield conn
        finally:
            conn.close()

    def get_user_profile(self, email: str, default_name: str = "", default_role: str = "CITIZEN") -> Dict[str, Any]:
        """
        Retrieves user profile from SQLite user_profiles table.
        If not yet stored in SQLite, falls back to PersonnelStore (if registered staff/volunteer)
        or returns default values without failing.
        """
        clean_email = (email or "").strip().lower()
        derived_uid = generate_unique_citizen_id(clean_email) if clean_email else ""
        now_iso = datetime.now(timezone.utc).isoformat()
        if not clean_email:
            return {
                "citizen_uid": "",
                "email": "",
                "full_name": default_name,
                "phone": "",
                "date_of_birth": "",
                "avatar_url": "",
                "role": default_role,
                "phone_verified": False,
                "created_at": now_iso,
                "updated_at": now_iso
            }

        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT user_email, citizen_uid, full_name, phone, date_of_birth, avatar_url, role, phone_verified, created_at, updated_at
                FROM user_profiles
                WHERE user_email = ? OR (citizen_uid IS NOT NULL AND citizen_uid = ?)
            """, (clean_email, derived_uid))
            row = cursor.fetchone()
            if row:
                row_dict = dict(row)
                row_uid = (row_dict.get("citizen_uid") or "").strip() or derived_uid
                if not row_dict.get("citizen_uid") and row_uid:
                    try:
                        conn.execute(
                            "UPDATE user_profiles SET citizen_uid = ? WHERE user_email = ?",
                            (row_uid, row_dict["user_email"]),
                        )
                    except Exception:
                        pass
                p_name = (row_dict["full_name"] or "").strip()
                p_phone = (row_dict.get("phone") or "").strip()
                p_dob = (row_dict.get("date_of_birth") or "").strip()
                p_avatar = (row_dict.get("avatar_url") or "").strip()
                p_digits = re.sub(r"\D", "", p_phone)
                valid_phone_len = (len(p_digits) == 10) or (p_digits.startswith("91") and len(p_digits) == 12)
                is_comp = bool(len(p_name) >= 2 and valid_phone_len and p_dob and p_avatar)
                return {
                    "citizen_uid": row_uid,
                    "email": row_dict["user_email"],
                    "full_name": p_name,
                    "phone": p_phone,
                    "date_of_birth": p_dob,
                    "dob": p_dob,
                    "avatar_url": p_avatar,
                    "role": row_dict.get("role") or default_role,
                    "phone_verified": bool(row_dict.get("phone_verified")),
                    "is_complete": is_comp,
                    "is_profile_complete": is_comp,
                    "created_at": row_dict["created_at"],
                    "updated_at": row_dict["updated_at"]
                }

        # Check live Cloud Firestore mirror if SQLite ephemeral storage missed on serverless cold start
        try:
            from core.firestore_db import FirestoreRepository
            fs_repo = FirestoreRepository.get_instance()
            if fs_repo.is_live:
                fs_prof = fs_repo.get_user_profile(clean_email, citizen_uid=derived_uid)
                if fs_prof:
                    p_name = (fs_prof.get("full_name") or "").strip()
                    p_phone = (fs_prof.get("phone") or "").strip()
                    p_dob = (fs_prof.get("date_of_birth") or fs_prof.get("dob") or "").strip()
                    p_avatar = (fs_prof.get("avatar_url") or "").strip()
                    fs_uid = (fs_prof.get("citizen_uid") or "").strip() or derived_uid
                    p_digits = re.sub(r"\D", "", p_phone)
                    valid_phone_len = (len(p_digits) == 10) or (p_digits.startswith("91") and len(p_digits) == 12)
                    is_comp = bool(len(p_name) >= 2 and valid_phone_len and p_dob and p_avatar)
                    if is_comp:
                        self.upsert_user_profile(
                            email=clean_email,
                            full_name=p_name,
                            phone=p_phone,
                            date_of_birth=p_dob,
                            avatar_url=p_avatar,
                            role=fs_prof.get("role") or default_role,
                            phone_verified=bool(fs_prof.get("phone_verified")),
                            citizen_uid=fs_uid,
                        )
                    return {
                        "citizen_uid": fs_uid,
                        "email": clean_email,
                        "full_name": p_name or default_name,
                        "phone": p_phone,
                        "date_of_birth": p_dob,
                        "dob": p_dob,
                        "avatar_url": p_avatar,
                        "role": fs_prof.get("role") or default_role,
                        "phone_verified": bool(fs_prof.get("phone_verified")),
                        "is_complete": is_comp,
                        "is_profile_complete": is_comp,
                        "created_at": fs_prof.get("created_at") or now_iso,
                        "updated_at": fs_prof.get("updated_at") or now_iso
                    }
        except Exception:
            pass

        # Check PersonnelStore & SQLite personnel table for registered name/phone/role
        name = default_name
        phone = ""
        role = default_role
        try:
            matched_staff = self.get_personnel_by_email(clean_email)
            if not matched_staff:
                from core.personnel import get_personnel_store
                store = get_personnel_store()
                for p in store.list_personnel():
                    if (p.get("email") or "").strip().lower() == clean_email:
                        matched_staff = p
                        break
            if matched_staff and (matched_staff.get("status") or "ACTIVE").strip().upper() == "ACTIVE":
                name = matched_staff.get("full_name") or name
                phone = matched_staff.get("phone") or phone
                staff_role = matched_staff.get("role") or ""
                if "reviewer" in staff_role.lower() or "triage" in staff_role.lower():
                    role = "REVIEWER"
                elif "volunteer" in staff_role.lower() or "engineer" in staff_role.lower() or "supervisor" in staff_role.lower() or "sanitation" in staff_role.lower():
                    role = "VOLUNTEER"
                elif "admin" in staff_role.lower():
                    role = "ADMIN"
        except Exception:
            pass

        return {
            "citizen_uid": derived_uid,
            "email": clean_email,
            "full_name": name,
            "phone": phone,
            "date_of_birth": "",
            "dob": "",
            "avatar_url": "",
            "role": role,
            "phone_verified": False,
            "is_complete": False,
            "is_profile_complete": False,
            "created_at": now_iso,
            "updated_at": now_iso
        }

    @retry_on_db_lock()
    def upsert_user_profile(
        self,
        email: str,
        full_name: str,
        phone: str = "",
        date_of_birth: str = "",
        avatar_url: Optional[str] = None,
        role: Optional[str] = None,
        phone_verified: Optional[bool] = None,
        dob: Optional[str] = None,
        citizen_uid: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Atomically upserts user profile into SQLite user_profiles keyed by user_email & citizen_uid
        using BEGIN IMMEDIATE / COMMIT, and mirrors to Firestore under user_profiles/{citizen_uid}.
        """
        clean_email = (email or "").strip().lower()
        if not clean_email:
            raise ValueError("User email is required for profile storage.")

        clean_name = (full_name or "").strip()
        clean_phone = (phone or "").strip()
        clean_dob = (dob if dob is not None else (date_of_birth or "")).strip()
        resolved_citizen_uid = (citizen_uid or "").strip() or generate_unique_citizen_id(clean_email)
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    "SELECT citizen_uid, phone, avatar_url, role, phone_verified, created_at FROM user_profiles WHERE user_email = ?",
                    (clean_email,)
                )
                existing = cursor.fetchone()
                if existing and existing["citizen_uid"]:
                    resolved_citizen_uid = existing["citizen_uid"]

                final_avatar = avatar_url if avatar_url is not None else (existing["avatar_url"] if existing else "")
                final_role = role if role is not None else (existing["role"] if existing else "CITIZEN")
                created_at = existing["created_at"] if existing else now_iso

                if phone_verified is not None:
                    final_phone_verified = 1 if phone_verified else 0
                elif existing:
                    old_phone = existing["phone"] or ""
                    if clean_phone and old_phone and clean_phone != old_phone:
                        final_phone_verified = 0
                    else:
                        final_phone_verified = existing["phone_verified"] or 0
                else:
                    final_phone_verified = 0

                cursor.execute("""
                    INSERT INTO user_profiles (user_email, citizen_uid, full_name, phone, date_of_birth, avatar_url, role, phone_verified, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_email) DO UPDATE SET
                        citizen_uid = excluded.citizen_uid,
                        full_name = excluded.full_name,
                        phone = excluded.phone,
                        date_of_birth = excluded.date_of_birth,
                        avatar_url = excluded.avatar_url,
                        role = excluded.role,
                        phone_verified = excluded.phone_verified,
                        updated_at = excluded.updated_at
                """, (clean_email, resolved_citizen_uid, clean_name, clean_phone, clean_dob, final_avatar, final_role, final_phone_verified, created_at, now_iso))
                conn.execute("COMMIT")
                cursor.execute(
                    """
                    SELECT user_email, citizen_uid, full_name, phone, date_of_birth, avatar_url, role, phone_verified, created_at, updated_at
                    FROM user_profiles
                    WHERE user_email = ?
                    """,
                    (clean_email,)
                )
                committed_row = cursor.fetchone()
                if committed_row is None:
                    raise RuntimeError(f"Profile write verification failed after COMMIT for {clean_email}")
                persisted_row = dict(committed_row)
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise

        # Mirror to Cloud Firestore (or mock repository in isolated tests) keyed by citizen_uid
        try:
            from core.firestore_db import FirestoreRepository
            fs_repo = FirestoreRepository.get_instance()
            p_digits = re.sub(r"\D", "", clean_phone)
            valid_phone_len = (len(p_digits) == 10) or (p_digits.startswith("91") and len(p_digits) == 12)
            fs_repo.upsert_user_profile({
                "citizen_uid": persisted_row.get("citizen_uid") or resolved_citizen_uid,
                "email": clean_email,
                "full_name": clean_name,
                "phone": clean_phone,
                "date_of_birth": clean_dob,
                "dob": clean_dob,
                "avatar_url": final_avatar,
                "role": final_role,
                "phone_verified": bool(final_phone_verified),
                "is_complete": bool(len(clean_name) >= 2 and valid_phone_len and clean_dob and final_avatar),
                "created_at": created_at,
                "updated_at": now_iso,
            })
        except Exception:
            pass

        # Sync full_name and phone into PersonnelStore if matching staff/volunteer record exists
        try:
            from core.personnel import get_personnel_store
            store = get_personnel_store()
            p_data = store._load()
            p_records = p_data.get("personnel", [])
            p_updated = False
            for p in p_records:
                if (p.get("email") or "").strip().lower() == clean_email:
                    if clean_name:
                        p["full_name"] = clean_name
                    if clean_phone:
                        p["phone"] = clean_phone
                    p["updated_at"] = now_iso
                    p_updated = True
            if p_updated:
                store._save(p_data)
        except Exception:
            pass

        saved_name = (persisted_row.get("full_name") or clean_name).strip()
        saved_phone = (persisted_row.get("phone") or clean_phone).strip()
        saved_dob = (persisted_row.get("date_of_birth") or clean_dob).strip()
        saved_avatar = (persisted_row.get("avatar_url") or final_avatar or "").strip()
        p_digits = re.sub(r"\D", "", saved_phone)
        is_comp = bool(len(saved_name) >= 2 and len(p_digits) >= 10 and saved_dob and saved_avatar)
        return {
            "citizen_uid": persisted_row.get("citizen_uid") or resolved_citizen_uid,
            "email": persisted_row.get("user_email") or clean_email,
            "full_name": saved_name,
            "phone": saved_phone,
            "date_of_birth": saved_dob,
            "dob": saved_dob,
            "avatar_url": saved_avatar,
            "role": persisted_row.get("role") or final_role,
            "phone_verified": bool(persisted_row.get("phone_verified")),
            "is_complete": is_comp,
            "is_profile_complete": is_comp,
            "created_at": persisted_row.get("created_at") or created_at,
            "updated_at": persisted_row.get("updated_at") or now_iso
        }

    @staticmethod
    def _canonical_staff_role(raw_role: str) -> str:
        r_low = (raw_role or "").strip().lower()
        if "reviewer" in r_low or "triage" in r_low:
            return "REVIEWER"
        if "volunteer" in r_low or "engineer" in r_low or "supervisor" in r_low or "sanitation" in r_low:
            return "VOLUNTEER"
        if "admin" in r_low:
            return "ADMIN"
        return (raw_role or "").strip().upper()

    @retry_on_db_lock()
    def upsert_personnel_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Persists a workforce / reviewer / volunteer record into SQLite personnel table and Firestore."""
        person_id = (record.get("id") or record.get("employee_id") or "").strip()
        if not person_id:
            raise ValueError("Personnel ID is required.")
        clean_email = (record.get("email") or "").strip().lower()
        clean_role = (record.get("role") or "Field Volunteer").strip()
        canon_role = (record.get("canonical_role") or self._canonical_staff_role(clean_role)).strip().upper()
        now_iso = datetime.now(timezone.utc).isoformat()
        created_at = record.get("created_at") or now_iso
        updated_at = record.get("updated_at") or now_iso
        clean_status = (record.get("status") or "ACTIVE").strip().upper()
        solved_val = max(0, int(record.get("solved_count") or 0))

        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute("""
                    INSERT INTO personnel (
                        id, employee_id, full_name, role, canonical_role, department,
                        assigned_ward, phone, email, status, avatar_url, solved_count, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        employee_id = excluded.employee_id,
                        full_name = excluded.full_name,
                        role = excluded.role,
                        canonical_role = excluded.canonical_role,
                        department = excluded.department,
                        assigned_ward = excluded.assigned_ward,
                        phone = excluded.phone,
                        email = excluded.email,
                        status = excluded.status,
                        avatar_url = excluded.avatar_url,
                        solved_count = CASE
                            WHEN excluded.solved_count > COALESCE(personnel.solved_count, 0) THEN excluded.solved_count
                            ELSE COALESCE(personnel.solved_count, 0)
                        END,
                        updated_at = excluded.updated_at
                """, (
                    person_id,
                    (record.get("employee_id") or person_id).strip(),
                    (record.get("full_name") or "").strip(),
                    clean_role,
                    canon_role,
                    (record.get("department") or "").strip(),
                    (record.get("assigned_ward") or "").strip(),
                    (record.get("phone") or "").strip(),
                    clean_email,
                    clean_status,
                    (record.get("avatar_url") or "").strip(),
                    solved_val,
                    created_at,
                    updated_at,
                ))
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise

        stored = {
            **record,
            "id": person_id,
            "employee_id": (record.get("employee_id") or person_id).strip(),
            "email": clean_email,
            "canonical_role": canon_role,
            "status": clean_status,
            "solved_count": solved_val,
            "created_at": created_at,
            "updated_at": updated_at,
        }
        try:
            from core.firestore_db import FirestoreRepository
            FirestoreRepository.get_instance().upsert_personnel(stored)
        except Exception:
            pass
        return stored

    def get_personnel_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Looks up a municipal workforce record by normalized lowercase email in SQLite and Firestore."""
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return None
        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM personnel WHERE LOWER(email) = ? LIMIT 1",
                (clean_email,),
            )
            row = cursor.fetchone()
            if row:
                return dict(row)
        try:
            from core.firestore_db import FirestoreRepository
            fs_repo = FirestoreRepository.get_instance()
            fs_rec = fs_repo.get_personnel_by_email(clean_email)
            if fs_rec:
                try:
                    self.upsert_personnel_record(fs_rec)
                except Exception:
                    pass
                return fs_rec
        except Exception:
            pass
        return None

    def list_personnel_records(
        self,
        role: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Lists personnel from SQLite personnel table, merged with live Firestore personnel records."""
        records_by_key: Dict[str, Dict[str, Any]] = {}
        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM personnel ORDER BY created_at ASC")
            for r in cursor.fetchall():
                d = dict(r)
                records_by_key[d["id"]] = d
        try:
            from core.firestore_db import FirestoreRepository
            fs_repo = FirestoreRepository.get_instance()
            if fs_repo.is_live:
                for fs_rec in fs_repo.list_personnel():
                    pid = (fs_rec.get("id") or fs_rec.get("employee_id") or "").strip()
                    if pid and pid not in records_by_key:
                        records_by_key[pid] = fs_rec
        except Exception:
            pass

        results = list(records_by_key.values())
        if role and role.upper() != "ALL":
            r_low = role.lower()
            results = [r for r in results if (r.get("role") or "").lower() == r_low or (r.get("canonical_role") or "").lower() == r_low]
        if status and status.upper() != "ALL":
            s_up = status.upper()
            results = [r for r in results if (r.get("status") or "").upper() == s_up]
        if search:
            q = search.lower().strip()
            results = [
                r for r in results
                if q in (r.get("full_name") or "").lower()
                or q in (r.get("employee_id") or "").lower()
                or q in (r.get("assigned_ward") or "").lower()
                or q in (r.get("department") or "").lower()
                or q in (r.get("email") or "").lower()
            ]
        return results

    @retry_on_db_lock()
    def delete_personnel_record(self, person_id: str) -> bool:
        """Removes a personnel record from SQLite personnel table and Firestore."""
        clean_id = (person_id or "").strip()
        if not clean_id:
            return False
        deleted = False
        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    "DELETE FROM personnel WHERE id = ? OR employee_id = ?",
                    (clean_id, clean_id),
                )
                deleted = cursor.rowcount > 0
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        try:
            from core.firestore_db import FirestoreRepository
            if FirestoreRepository.get_instance().delete_personnel(clean_id):
                deleted = True
        except Exception:
            pass
        return deleted

    @retry_on_db_lock()
    def sync_user_profile_role(self, email: str, role: str, display_name: str = "") -> None:
        """Synchronizes resolved role onto user_profiles without clobbering existing profile fields."""
        clean_email = (email or "").strip().lower()
        clean_role = (role or "CITIZEN").strip().upper()
        if not clean_email or "@" not in clean_email:
            return
        derived_uid = generate_unique_citizen_id(clean_email)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    "SELECT user_email, citizen_uid, full_name, phone, date_of_birth, avatar_url, role, phone_verified, created_at FROM user_profiles WHERE user_email = ?",
                    (clean_email,),
                )
                existing = cursor.fetchone()
                if existing:
                    if (existing["role"] or "").strip().upper() != clean_role:
                        cursor.execute(
                            "UPDATE user_profiles SET role = ?, updated_at = ? WHERE user_email = ?",
                            (clean_role, now_iso, clean_email),
                        )
                else:
                    cursor.execute("""
                        INSERT INTO user_profiles (
                            user_email, citizen_uid, full_name, phone, date_of_birth, avatar_url,
                            role, phone_verified, created_at, updated_at
                        ) VALUES (?, ?, ?, '', '', '', ?, 0, ?, ?)
                    """, (clean_email, derived_uid, display_name or clean_email.split("@")[0].capitalize(), clean_role, now_iso, now_iso))
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        try:
            from core.firestore_db import FirestoreRepository
            fs_repo = FirestoreRepository.get_instance()
            fs_repo.upsert_user_profile({
                "citizen_uid": derived_uid,
                "email": clean_email,
                "role": clean_role,
                "updated_at": now_iso,
            })
        except Exception:
            pass

    @retry_on_db_lock(max_retries=8, initial_delay=0.03, max_delay=0.4)
    def create_report(
        self,
        issue_type: str = "pothole",
        confidence: float = 0.85,
        reliability: str = "HIGH",
        estimated_severity: str = "MEDIUM",
        image_path: Optional[str] = None,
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
        status: str = "NEW",
        created_by: Optional[str] = "system",
        idempotency_key: Optional[str] = None,
        ai_summary: Optional[str] = None,
        cluster_duplicates: bool = True,
        citizen_name: Optional[str] = None,
        citizen_phone: Optional[str] = None,
        citizen_email: Optional[str] = None,
        citizen_uid: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Creates a new civic incident report with an auto-incrementing CF-2026-XXXX ID.
        Guarantees zero-fail atomic persistence under concurrent writes and duplicate-click idempotency.
        """
        # 1. Fast in-memory idempotency cache return
        if idempotency_key:
            with _IDEMP_LOCK:
                cached = _IDEMP_CACHE.get(idempotency_key)
                if cached:
                    ts, rep_data = cached
                    if time.time() - ts < 60.0:
                        return dict(rep_data)

        # 2. Strict non-null validated defaults for all columns
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        clean_issue_type = str(issue_type or "pothole")
        clean_confidence = float(confidence if confidence is not None else 0.85)
        clean_reliability = str(reliability or "HIGH")
        clean_severity = str(estimated_severity or "MEDIUM")
        clean_image_path = str(image_path or "/uploads/report_demo.jpg")
        clean_ann_path = str(annotated_image_path) if annotated_image_path else None
        clean_rec_action = str(recommended_action) if recommended_action else "Municipal triage evaluation"
        clean_lat = float(latitude) if latitude is not None else None
        clean_lng = float(longitude) if longitude is not None else None
        clean_accuracy = float(accuracy_meters) if accuracy_meters is not None else (10.0 if clean_lat is not None else None)
        valid_sources = ["DEVICE_GPS", "PHOTO_EXIF", "USER_SELECTED", "GPS_LIVE", "CITIZEN_SUBMISSION", "NONE"]
        clean_loc_src = str(location_source or "NONE").upper()
        if clean_loc_src not in valid_sources:
            clean_loc_src = "NONE"
        clean_verified = 1 if location_verified else (1 if clean_loc_src in ["DEVICE_GPS", "USER_SELECTED", "PHOTO_EXIF", "GPS_LIVE"] and clean_lat is not None else 0)
        clean_address = str(address or (f"Live GPS ({clean_lat:.6f}, {clean_lng:.6f}) • Atmakur Mandal" if clean_lat is not None else "Atmakur Mandal"))
        clean_status = str(status or "NEW").upper()
        clean_created_by = str(created_by or "system")
        clean_notes = str(notes or "")
        loc_ts = location_timestamp or (now_iso if clean_lat is not None and clean_lng is not None else None)

        is_demo = "atmakur_demo" in str(self.db_path).lower()
        seq_name = "report_demo_2026" if is_demo else "report_2026"
        prefix = "CF-DEMO-2026-" if is_demo else "CF-2026-"

        # Resolve reporter identity + deterministic citizen_uid outside BEGIN IMMEDIATE
        resolved_email = (citizen_email or (clean_created_by if "@" in clean_created_by else "")).strip().lower()
        resolved_citizen_uid = (citizen_uid or "").strip() or (generate_unique_citizen_id(resolved_email) if resolved_email else "")
        resolved_name = (citizen_name or "").strip()
        resolved_phone = (citizen_phone or "").strip()
        if resolved_email and (not resolved_name or not resolved_phone or not resolved_citizen_uid):
            try:
                c_prof = self.get_user_profile(resolved_email)
                if not resolved_citizen_uid:
                    resolved_citizen_uid = (c_prof.get("citizen_uid") or "").strip()
                if not resolved_name:
                    resolved_name = (c_prof.get("full_name") or "").strip()
                if not resolved_phone:
                    resolved_phone = (c_prof.get("phone") or "").strip()
            except Exception:
                pass

        with self._connection() as conn:
            conn.isolation_level = None  # Explicit atomic immediate transaction control
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                # 3. Double-Tap Deduplication Guard:
                # If the same user submits the exact same coordinates (within ~5 meters)
                # and issue type within 15 seconds, return the existing report cleanly.
                if clean_lat is not None and clean_lng is not None and clean_created_by != "system":
                    cutoff_iso = (now_dt - timedelta(seconds=15)).isoformat()
                    cursor.execute("""
                        SELECT r.report_id, r.latitude, r.longitude, r.issue_type, h.changed_by
                        FROM reports r
                        LEFT JOIN status_history h ON r.report_id = h.report_id AND h.old_status IS NULL
                        WHERE r.created_at >= ?
                        ORDER BY r.id DESC LIMIT 50
                    """, (cutoff_iso,))
                    for rrow in cursor.fetchall():
                        r_rep_id = rrow[0]
                        r_lat = rrow[1]
                        r_lng = rrow[2]
                        r_issue = rrow[3]
                        r_user = rrow[4] or "system"

                        if r_user == clean_created_by and r_issue == clean_issue_type:
                            if r_lat is not None and r_lng is not None:
                                # ~5 meters is approx 0.00005 degrees
                                if abs(clean_lat - r_lat) < 0.00005 and abs(clean_lng - r_lng) < 0.00005:
                                    cursor.execute("COMMIT")
                                    existing_rep = self.get_report(r_rep_id)
                                    if idempotency_key and existing_rep:
                                        with _IDEMP_LOCK:
                                            _IDEMP_CACHE[idempotency_key] = (time.time(), existing_rep)
                                    return existing_rep

                # 3.5 Geospatial Duplicate Clustering (25 meters)
                # If another citizen (or same citizen > 15s later) submits a report within 25 meters
                # for the same issue category, cluster into the active parent report and boost priority.
                cursor.execute("PRAGMA table_info(reports)")
                r_cols_pre = [r[1] for r in cursor.fetchall()]
                if cluster_duplicates and clean_lat is not None and clean_lng is not None and clean_created_by != "system":
                    select_corrob = "r.corroboration_count" if "corroboration_count" in r_cols_pre else "1 AS corroboration_count"
                    select_prio = "r.civic_priority_score" if "civic_priority_score" in r_cols_pre else "50.0 AS civic_priority_score"
                    cursor.execute(f"""
                        SELECT r.report_id, r.latitude, r.longitude, r.issue_type, r.status,
                               {select_corrob}, {select_prio}, r.estimated_severity,
                               h.changed_by, r.created_at
                        FROM reports r
                        LEFT JOIN status_history h ON r.report_id = h.report_id AND h.old_status IS NULL
                        WHERE r.status NOT IN ('RESOLVED', 'CLOSED', 'REJECTED')
                          AND r.latitude IS NOT NULL
                          AND r.longitude IS NOT NULL
                          AND LOWER(r.issue_type) = LOWER(?)
                        ORDER BY r.id ASC
                    """, (clean_issue_type,))
                    best_cand = None
                    min_dist = float("inf")
                    for cand_row in cursor.fetchall():
                        c_id = cand_row[0]
                        c_lat = cand_row[1]
                        c_lng = cand_row[2]
                        c_status = cand_row[4]
                        c_corrob = cand_row[5] if cand_row[5] is not None else 1
                        c_prio = cand_row[6] if cand_row[6] is not None else 50.0
                        c_sev = cand_row[7] or "MEDIUM"
                        c_user = cand_row[8] or "system"
                        c_created_at = cand_row[9]

                        if c_user == "system":
                            continue

                        if c_user == clean_created_by:
                            try:
                                c_dt = datetime.fromisoformat(c_created_at.replace("Z", "+00:00"))
                                if c_dt.tzinfo is None:
                                    c_dt = c_dt.replace(tzinfo=timezone.utc)
                                if (now_dt - c_dt).total_seconds() <= 15.0:
                                    continue
                            except Exception:
                                continue

                        d_m = haversine_distance_meters(clean_lat, clean_lng, c_lat, c_lng)
                        if d_m <= 25.0 and d_m < min_dist:
                            min_dist = d_m
                            best_cand = (c_id, c_status, c_corrob, c_prio, c_sev, d_m)

                    if best_cand is not None:
                        p_id, p_status, p_corrob, p_prio, p_sev, p_dist = best_cand
                        new_count = p_corrob + 1
                        p_sev_up = str(p_sev).upper()
                        p_base = 60.0 if p_sev_up in ("CRITICAL", "HIGH") else (40.0 if p_sev_up in ("LOW", "MINOR") else 50.0)
                        new_priority = min(100.0, p_base + (new_count * 12.0))

                        cursor.execute("PRAGMA table_info(reports)")
                        r_cols = [r[1] for r in cursor.fetchall()]
                        if "corroboration_count" in r_cols:
                            cursor.execute("""
                                UPDATE reports
                                SET corroboration_count = ?, civic_priority_score = ?, updated_at = ?
                                WHERE report_id = ?
                            """, (new_count, new_priority, now_iso, p_id))

                        corrob_id = f"CORROB-{uuid.uuid4().hex[:8].upper()}"
                        cursor.execute("""
                            CREATE TABLE IF NOT EXISTS report_corroborations (
                                id TEXT PRIMARY KEY,
                                parent_report_id TEXT NOT NULL,
                                reporter_id TEXT NOT NULL,
                                photo_path TEXT,
                                description TEXT,
                                created_at TEXT NOT NULL
                            )
                        """)
                        cursor.execute("""
                            INSERT OR IGNORE INTO report_corroborations (id, parent_report_id, reporter_id, photo_path, description, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (corrob_id, p_id, clean_created_by, clean_image_path, clean_notes, now_iso))

                        corrob_note = f"Corroborated by user {clean_created_by} (+1 report within {p_dist:.1f}m cluster, priority {new_priority:.1f})"
                        cursor.execute("""
                            INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (p_id, p_status, p_status, clean_created_by, now_iso, corrob_note))

                        cursor.execute("COMMIT")
                        parent_rep = self.get_report(p_id)
                        if parent_rep:
                            parent_rep["clustered_into_parent"] = True
                            parent_rep["cluster_distance_meters"] = round(p_dist, 1)
                            parent_rep["parent_report_id"] = p_id
                        if idempotency_key and parent_rep:
                            with _IDEMP_LOCK:
                                _IDEMP_CACHE[idempotency_key] = (time.time(), parent_rep)
                        return parent_rep

                # 4. Atomic sequential ID allocation
                cursor.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='report_sequences'")
                has_seq_table = cursor.fetchone()[0] > 0

                if has_seq_table:
                    cursor.execute("""
                        UPDATE report_sequences
                        SET current_val = current_val + 1
                        WHERE seq_name = ?
                        RETURNING current_val
                    """, (seq_name,))
                    seq_row = cursor.fetchone()
                    if not seq_row:
                        cut_idx = len(prefix) + 1
                        cursor.execute(f"""
                            INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                            VALUES (?, COALESCE((SELECT MAX(CAST(SUBSTR(report_id, {cut_idx}) AS INTEGER)) FROM reports WHERE report_id LIKE ?), 0))
                        """, (seq_name, f"{prefix}%"))
                        cursor.execute("""
                            UPDATE report_sequences
                            SET current_val = current_val + 1
                            WHERE seq_name = ?
                            RETURNING current_val
                        """, (seq_name,))
                        seq_row = cursor.fetchone()

                    seq_num = seq_row[0]
                else:
                    cut_idx = len(prefix) + 1
                    cursor.execute(
                        f"SELECT MAX(CAST(SUBSTR(report_id, {cut_idx}) AS INTEGER)) FROM reports WHERE report_id LIKE ?",
                        (f"{prefix}%",)
                    )
                    row = cursor.fetchone()
                    seq_num = (row[0] or 0) + 1

                report_id = f"{prefix}{seq_num:04d}"
                boxes_json = json.dumps(bounding_boxes) if bounding_boxes else "[]"

                cursor.execute("PRAGMA table_info(reports)")
                report_cols = [r[1] for r in cursor.fetchall()]
                has_synthetic = "is_synthetic" in report_cols
                has_sim_coords = "is_simulated_coordinates" in report_cols

                # SLA & Priority computation
                clean_sev_upper = clean_severity.upper()
                if clean_sev_upper in ("CRITICAL", "HIGH"):
                    sla_delta = timedelta(hours=24)
                    base_priority = 60.0
                elif clean_sev_upper in ("LOW", "MINOR"):
                    sla_delta = timedelta(hours=72)
                    base_priority = 40.0
                else:
                    sla_delta = timedelta(hours=48)
                    base_priority = 50.0
                sla_due_at_val = (now_dt + sla_delta).isoformat()

                insert_cols = [
                    "report_id", "issue_type", "confidence", "reliability", "estimated_severity",
                    "created_at", "updated_at", "latitude", "longitude", "accuracy_meters",
                    "location_source", "location_verified", "location_timestamp", "address",
                    "image_path", "annotated_image_path", "bounding_boxes", "recommended_action",
                    "status", "admin_notes"
                ]
                insert_vals = [
                    report_id, clean_issue_type, clean_confidence, clean_reliability, clean_severity,
                    now_iso, now_iso, clean_lat, clean_lng, clean_accuracy,
                    clean_loc_src, clean_verified, loc_ts, clean_address,
                    clean_image_path, clean_ann_path, boxes_json, clean_rec_action,
                    clean_status, clean_notes
                ]
                if has_synthetic:
                    insert_cols.append("is_synthetic")
                    insert_vals.append(1 if is_demo else 0)
                if has_sim_coords:
                    insert_cols.append("is_simulated_coordinates")
                    insert_vals.append(0 if clean_loc_src == "GPS_LIVE" else (1 if is_demo else 0))
                if "corroboration_count" in report_cols:
                    insert_cols.append("corroboration_count")
                    insert_vals.append(1)
                if "civic_priority_score" in report_cols:
                    insert_cols.append("civic_priority_score")
                    insert_vals.append(base_priority)
                if "sla_due_at" in report_cols:
                    insert_cols.append("sla_due_at")
                    insert_vals.append(sla_due_at_val)
                if "sla_status" in report_cols:
                    insert_cols.append("sla_status")
                    insert_vals.append("ON_TRACK")
                if "after_photo_path" in report_cols:
                    insert_cols.append("after_photo_path")
                    insert_vals.append(None)
                if "closure_ai_verified" in report_cols:
                    insert_cols.append("closure_ai_verified")
                    insert_vals.append(0)

                if "citizen_uid" in report_cols:
                    insert_cols.append("citizen_uid")
                    insert_vals.append(resolved_citizen_uid or None)
                if "citizen_name" in report_cols:
                    insert_cols.append("citizen_name")
                    insert_vals.append(resolved_name or None)
                if "citizen_phone" in report_cols:
                    insert_cols.append("citizen_phone")
                    insert_vals.append(resolved_phone or None)
                if "citizen_email" in report_cols:
                    insert_cols.append("citizen_email")
                    insert_vals.append(resolved_email or None)
                if "reporter_email" in report_cols:
                    insert_cols.append("reporter_email")
                    insert_vals.append(resolved_email or None)
                if "reporter_name" in report_cols:
                    insert_cols.append("reporter_name")
                    insert_vals.append(resolved_name or None)
                if "reporter_phone" in report_cols:
                    insert_cols.append("reporter_phone")
                    insert_vals.append(resolved_phone or None)

                for col in insert_cols:
                    assert_safe_column_name(col)

                placeholders = ", ".join(["?"] * len(insert_cols))
                col_names = ", ".join(insert_cols)
                cursor.execute(f"INSERT INTO reports ({col_names}) VALUES ({placeholders})", insert_vals)

                # Record initial status in history
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (report_id, None, clean_status, clean_created_by, now_iso, "Initial detection intake"))

                cursor.execute("COMMIT")
            except Exception:
                try:
                    cursor.execute("ROLLBACK")
                except Exception:
                    pass
                raise

        rep_out = self.get_report(report_id)
        if idempotency_key and rep_out:
            with _IDEMP_LOCK:
                _IDEMP_CACHE[idempotency_key] = (time.time(), rep_out)
        return rep_out

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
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
            if history_rows:
                first_changer = history_rows[0]["changed_by"]
                if first_changer and first_changer != "system":
                    report_data["submitted_by"] = first_changer

            sub_by = report_data.get("citizen_email") or report_data.get("submitted_by")
            if sub_by and "@" in str(sub_by) and not report_data.get("citizen_email"):
                report_data["citizen_email"] = sub_by
            if sub_by:
                try:
                    c_prof = self.get_user_profile(sub_by)
                    if not report_data.get("citizen_uid"):
                        report_data["citizen_uid"] = c_prof.get("citizen_uid") or (generate_unique_citizen_id(sub_by) if "@" in str(sub_by) else "")
                    if not report_data.get("citizen_name"):
                        report_data["citizen_name"] = c_prof.get("full_name") or sub_by
                    if not report_data.get("citizen_phone"):
                        report_data["citizen_phone"] = c_prof.get("phone") or ""
                    if not report_data.get("citizen_email") and c_prof.get("email"):
                        report_data["citizen_email"] = c_prof.get("email")
                    report_data["citizen_phone_verified"] = bool(c_prof.get("phone_verified"))
                    report_data["citizen_avatar_url"] = c_prof.get("avatar_url") or ""
                except Exception:
                    pass
            if not report_data.get("reporter_email") and report_data.get("citizen_email"):
                report_data["reporter_email"] = report_data["citizen_email"]
            if not report_data.get("reporter_name") and report_data.get("citizen_name"):
                report_data["reporter_name"] = report_data["citizen_name"]
            if not report_data.get("reporter_phone") and report_data.get("citizen_phone"):
                report_data["reporter_phone"] = report_data["citizen_phone"]
            if report_data.get("latitude") is not None and report_data.get("longitude") is not None:
                report_data["google_maps_url"] = (
                    f"https://www.google.com/maps/dir/?api=1&destination="
                    f"{float(report_data['latitude']):.6f},{float(report_data['longitude']):.6f}"
                )

            if not report_data.get("ai_summary"):
                cat_name = (report_data.get("issue_type") or "Civic Defect").replace("_", " ").title()
                conf = float(report_data.get("confidence") or 0.0)
                sev = report_data.get("estimated_severity") or "Standard"
                rec = report_data.get("recommended_action") or "Municipal triage evaluation"
                report_data["ai_summary"] = f"{cat_name} detected with {conf*100:.1f}% confidence. Estimated severity: {sev}. Recommended action: {rec}."

            if "corroboration_count" not in report_data or report_data["corroboration_count"] is None:
                report_data["corroboration_count"] = 1
            if "civic_priority_score" not in report_data or report_data["civic_priority_score"] is None:
                sev_u = (report_data.get("estimated_severity") or "MEDIUM").upper()
                base_p = 60.0 if sev_u in ("CRITICAL", "HIGH") else (40.0 if sev_u in ("LOW", "MINOR") else 50.0)
                report_data["civic_priority_score"] = base_p
            if "closure_ai_verified" not in report_data or report_data["closure_ai_verified"] is None:
                report_data["closure_ai_verified"] = 0
            else:
                report_data["closure_ai_verified"] = int(report_data["closure_ai_verified"])
            if "after_photo_path" not in report_data:
                report_data["after_photo_path"] = None

            # Dynamically calculate live sla_status
            sla_due_at = report_data.get("sla_due_at")
            status_upper = (report_data.get("status") or "").upper()
            if sla_due_at and status_upper not in ("RESOLVED", "CLOSED", "REJECTED"):
                try:
                    sla_dt = datetime.fromisoformat(sla_due_at.replace("Z", "+00:00"))
                    if sla_dt.tzinfo is None:
                        sla_dt = sla_dt.replace(tzinfo=timezone.utc)
                    curr_dt = datetime.now(timezone.utc)
                    diff_h = (sla_dt - curr_dt).total_seconds() / 3600.0
                    if diff_h < 0:
                        report_data["sla_status"] = "BREACHED"
                    elif diff_h <= 6.0:
                        report_data["sla_status"] = "AT_RISK"
                    else:
                        report_data["sla_status"] = "ON_TRACK"
                except Exception:
                    pass
            elif not report_data.get("sla_status"):
                report_data["sla_status"] = "ON_TRACK"

            # Fetch corroborations
            try:
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='report_corroborations'")
                if cursor.fetchone():
                    cursor.execute("""
                        SELECT id, parent_report_id, reporter_id, photo_path, description, created_at
                        FROM report_corroborations
                        WHERE parent_report_id = ?
                        ORDER BY created_at ASC
                    """, (report_id,))
                    c_rows = cursor.fetchall()
                    report_data["corroborations"] = [dict(c) for c in c_rows]
                else:
                    report_data["corroborations"] = []
            except Exception:
                report_data["corroborations"] = []

            return report_data

    @retry_on_db_lock()
    def resolve_report_with_closure_proof(
        self,
        report_id: str,
        after_photo_path: str,
        closure_ai_verified: bool = True,
        closed_by: str = "system",
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Marks report as RESOLVED with computer vision verified after-repair closure proof.
        Updates status, after_photo_path, closure_ai_verified, updated_at, and writes to status_history.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                old_status = row[1]

                cursor.execute("PRAGMA table_info(reports)")
                report_cols = [r[1] for r in cursor.fetchall()]

                update_clauses = ["status = 'RESOLVED'", "updated_at = ?"]
                params = [now_iso]
                if "after_photo_path" in report_cols:
                    update_clauses.append("after_photo_path = ?")
                    params.append(after_photo_path)
                if "closure_ai_verified" in report_cols:
                    update_clauses.append("closure_ai_verified = ?")
                    params.append(1 if closure_ai_verified else 0)
                if "resolution_photo_path" in report_cols:
                    update_clauses.append("resolution_photo_path = ?")
                    params.append(after_photo_path)

                params.append(report_id)
                query = f"UPDATE reports SET {', '.join(update_clauses)} WHERE report_id = ?"
                cursor.execute(query, params)

                audit_note = notes or f"Resolved with AI-verified closure proof by {closed_by}"
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, 'RESOLVED', ?, ?, ?)
                """, (report_id, old_status, closed_by, now_iso, audit_note))

        return self.get_report(report_id)

    @retry_on_db_lock(max_retries=8, initial_delay=0.03, max_delay=0.4)
    def claim_report_for_volunteer(
        self,
        report_id: str,
        volunteer_email: str,
        volunteer_name: str = "",
        notes: Optional[str] = None,
    ) -> tuple[str, Optional[Dict[str, Any]]]:
        """
        Atomically claims an APPROVED_FOR_VOLUNTEER / REVIEWER_VERIFIED report for a volunteer.
        Returns ("NOT_FOUND", None), ("CONFLICT", current_report), or ("CLAIMED", updated_report).
        """
        clean_email = (volunteer_email or "").strip().lower()
        clean_name = (volunteer_name or clean_email.split("@")[0] or "Field Volunteer").strip()
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            conn.isolation_level = None
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute("SELECT status, claimed_by_user_id FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    cursor.execute("ROLLBACK")
                    return ("NOT_FOUND", None)

                old_status = row[0]
                cursor.execute("PRAGMA table_info(reports)")
                r_cols = {r[1] for r in cursor.fetchall()}

                set_clauses = [
                    "status = 'IN_PROGRESS'",
                    "claimed_by_user_id = ?",
                    "updated_at = ?",
                ]
                set_params: List[Any] = [clean_email, now_iso]
                if "claimed_by_email" in r_cols:
                    set_clauses.append("claimed_by_email = ?")
                    set_params.append(clean_email)
                if "claimed_by_name" in r_cols:
                    set_clauses.append("claimed_by_name = ?")
                    set_params.append(clean_name)
                if "claimed_at" in r_cols:
                    set_clauses.append("claimed_at = ?")
                    set_params.append(now_iso)

                where_parts = [
                    "report_id = ?",
                    "UPPER(status) IN ('APPROVED_FOR_VOLUNTEER', 'REVIEWER_VERIFIED', 'SECOND_REVIEW_OPEN', 'VERIFIED')",
                    "(claimed_by_user_id IS NULL OR claimed_by_user_id = '')",
                ]
                if "claimed_by_email" in r_cols:
                    where_parts.append("(claimed_by_email IS NULL OR claimed_by_email = '')")

                update_sql = f"UPDATE reports SET {', '.join(set_clauses)} WHERE {' AND '.join(where_parts)}"
                cursor.execute(update_sql, (*set_params, report_id))
                if cursor.rowcount != 1:
                    cursor.execute("ROLLBACK")
                    return ("CONFLICT", self.get_report(report_id))

                audit_note = notes or f"Accepted responsibility by Volunteer {clean_name} ({clean_email})"
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, 'IN_PROGRESS', ?, ?, ?)
                """, (report_id, old_status, clean_email, now_iso, audit_note))
                cursor.execute("COMMIT")
            except Exception:
                try:
                    cursor.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        return ("CLAIMED", self.get_report(report_id))

    @retry_on_db_lock(max_retries=8, initial_delay=0.03, max_delay=0.4)
    def complete_report_with_photo(
        self,
        report_id: str,
        after_photo_path: str,
        completed_by_email: str,
        notes: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Marks an IN_PROGRESS report as RESOLVED with mandatory after-work proof photo."""
        clean_email = (completed_by_email or "").strip().lower()
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            conn.isolation_level = None
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute("SELECT status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    cursor.execute("ROLLBACK")
                    return None
                old_status = row[0]

                cursor.execute("PRAGMA table_info(reports)")
                r_cols = {r[1] for r in cursor.fetchall()}

                clauses = ["status = 'RESOLVED'", "updated_at = ?", "after_photo_path = ?", "resolution_photo_path = ?"]
                params: List[Any] = [now_iso, after_photo_path, after_photo_path]
                if "resolved_at" in r_cols:
                    clauses.append("resolved_at = ?")
                    params.append(now_iso)
                if "verified_by_user_id" in r_cols:
                    clauses.append("verified_by_user_id = ?")
                    params.append(clean_email)
                if notes and "field_verification_notes" in r_cols:
                    clauses.append("field_verification_notes = ?")
                    params.append(notes)

                cursor.execute(f"UPDATE reports SET {', '.join(clauses)} WHERE report_id = ?", (*params, report_id))
                audit_note = notes or f"Field repair completed with after-photo proof by {clean_email}"
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, 'RESOLVED', ?, ?, ?)
                """, (report_id, old_status, clean_email, now_iso, audit_note))
                cursor.execute("COMMIT")
            except Exception:
                try:
                    cursor.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        return self.get_report(report_id)

    @retry_on_db_lock()
    def increment_personnel_solved_count(self, email: str, delta: int = 1) -> int:
        """Atomically increments solved_count on the personnel record matching email."""
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return 0
        now_iso = datetime.now(timezone.utc).isoformat()
        new_count = 0
        with self._profile_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")
            try:
                cursor.execute(
                    "UPDATE personnel SET solved_count = COALESCE(solved_count, 0) + ?, updated_at = ? WHERE LOWER(email) = ?",
                    (int(delta), now_iso, clean_email),
                )
                cursor.execute("SELECT solved_count FROM personnel WHERE LOWER(email) = ? LIMIT 1", (clean_email,))
                row = cursor.fetchone()
                if row and row[0] is not None:
                    new_count = int(row[0])
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        return new_count

    def get_hotspots_analytics(self) -> Dict[str, Any]:
        """
        Computes SLA compliance metrics, ward/GP defect density,
        recurring GPS hotspot clusters, and priority-ranked open queue across Atmakur.
        """
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        with self._connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM reports ORDER BY created_at DESC")
            rows = cursor.fetchall()

        all_reports = [dict(r) for r in rows]
        open_reports = [r for r in all_reports if (r.get("status") or "").upper() not in ("RESOLVED", "CLOSED", "REJECTED")]

        # SLA analysis
        breached = 0
        at_risk = 0
        on_track = 0

        for r in open_reports:
            sla_due = r.get("sla_due_at")
            if sla_due:
                try:
                    s_dt = datetime.fromisoformat(sla_due.replace("Z", "+00:00"))
                    if s_dt.tzinfo is None:
                        s_dt = s_dt.replace(tzinfo=timezone.utc)
                    diff_h = (s_dt - now_dt).total_seconds() / 3600.0
                    if diff_h < 0:
                        r["sla_status"] = "BREACHED"
                        breached += 1
                    elif diff_h <= 6.0:
                        r["sla_status"] = "AT_RISK"
                        at_risk += 1
                    else:
                        r["sla_status"] = "ON_TRACK"
                        on_track += 1
                except Exception:
                    on_track += 1
            else:
                on_track += 1

        total_open = len(open_reports)
        compliance_pct = round(((total_open - breached) / total_open * 100.0), 1) if total_open > 0 else 100.0

        # Ward & GP aggregations
        ward_counts: Dict[str, int] = {}
        gp_counts: Dict[str, int] = {}

        for r in open_reports:
            addr = (r.get("address") or "") + " " + (r.get("admin_notes") or "")
            addr_lower = addr.lower()

            ward_match = re.search(r"ward\s*(\d{1,2})", addr_lower)
            if ward_match:
                w_num = int(ward_match.group(1))
                w_key = f"Ward {w_num:02d}"
                ward_counts[w_key] = ward_counts.get(w_key, 0) + 1

            for gp_name in ["Karivena", "Pamulapadu", "Kothapalli", "Velgode", "Bairluty", "Nallakalva", "Thanda", "Siddepalle", "Muthaluru", "Krishnapuram"]:
                if gp_name.lower() in addr_lower:
                    gp_counts[gp_name] = gp_counts.get(gp_name, 0) + 1

        top_wards = [{"ward": k, "open_reports": v} for k, v in sorted(ward_counts.items(), key=lambda x: x[1], reverse=True)[:10]]
        top_gps = [{"gram_panchayat": k, "open_reports": v} for k, v in sorted(gp_counts.items(), key=lambda x: x[1], reverse=True)[:10]]

        # GPS Hotspot Clustering (within 50m)
        clusters = []
        loc_reps = [r for r in open_reports if r.get("latitude") is not None and r.get("longitude") is not None]
        visited = set()
        for i, r1 in enumerate(loc_reps):
            if i in visited:
                continue
            visited.add(i)
            cluster_members = [r1]
            for j, r2 in enumerate(loc_reps):
                if j in visited:
                    continue
                d = haversine_distance_meters(r1["latitude"], r1["longitude"], r2["latitude"], r2["longitude"])
                if d <= 50.0:
                    visited.add(j)
                    cluster_members.append(r2)

            clusters.append({
                "cluster_center": {
                    "latitude": round(sum(m["latitude"] for m in cluster_members) / len(cluster_members), 6),
                    "longitude": round(sum(m["longitude"] for m in cluster_members) / len(cluster_members), 6)
                },
                "report_count": len(cluster_members),
                "categories": list(set(m.get("issue_type") for m in cluster_members if m.get("issue_type"))),
                "report_ids": [m["report_id"] for m in cluster_members]
            })

        clusters.sort(key=lambda c: c["report_count"], reverse=True)

        # Priority-ranked queue
        for r in open_reports:
            if "civic_priority_score" not in r or r["civic_priority_score"] is None:
                sev = (r.get("estimated_severity") or "MEDIUM").upper()
                base_p = 60.0 if sev in ("CRITICAL", "HIGH") else (40.0 if sev in ("LOW", "MINOR") else 50.0)
                cc = r.get("corroboration_count") or 1
                r["civic_priority_score"] = min(100.0, base_p + (cc * 12.0))
            if "corroboration_count" not in r or r["corroboration_count"] is None:
                r["corroboration_count"] = 1

        priority_queue = sorted(
            open_reports,
            key=lambda x: (x.get("civic_priority_score", 50.0), x.get("corroboration_count", 1), x.get("created_at", "")),
            reverse=True
        )[:20]

        return {
            "status": "SUCCESS",
            "generated_at": now_iso,
            "sla_summary": {
                "total_open": total_open,
                "breached": breached,
                "at_risk": at_risk,
                "on_track": on_track,
                "compliance_rate_pct": compliance_pct
            },
            "hotspots": {
                "top_wards": top_wards,
                "top_gram_panchayats": top_gps,
                "gps_clusters": clusters[:15]
            },
            "priority_queue": [
                {
                    "report_id": r.get("report_id"),
                    "issue_type": r.get("issue_type"),
                    "estimated_severity": r.get("estimated_severity"),
                    "civic_priority_score": r.get("civic_priority_score"),
                    "corroboration_count": r.get("corroboration_count"),
                    "sla_status": r.get("sla_status", "ON_TRACK"),
                    "sla_due_at": r.get("sla_due_at"),
                    "status": r.get("status"),
                    "created_at": r.get("created_at"),
                    "address": r.get("address")
                }
                for r in priority_queue
            ]
        }

    @retry_on_db_lock()
    def submit_report_feedback(
        self,
        report_id: str,
        rating: int,
        feedback_text: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Records resident CSAT satisfaction rating (1-5 stars) and comment on a report."""
        if not isinstance(rating, int) or rating < 1 or rating > 5:
            raise ValueError("CSAT rating must be an integer between 1 and 5.")

        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM reports WHERE report_id = ?", (report_id,))
                if not cursor.fetchone():
                    return None
                cursor.execute("""
                    UPDATE reports 
                    SET feedback_rating = ?, feedback_text = ?, updated_at = ?
                    WHERE report_id = ?
                """, (rating, feedback_text, now_iso, report_id))
        return self.get_report(report_id)

    @retry_on_db_lock()
    def update_report_status(
        self,
        report_id: str,
        new_status: str,
        changed_by: str = "admin",
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{new_status}'. Allowed: {VALID_STATUSES}")

        now_iso = datetime.now(timezone.utc).isoformat()

        with self._connection() as conn:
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

    @retry_on_db_lock()
    def claim_report(
        self,
        report_id: str,
        claimed_by: str,
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Assigns report to a volunteer for field inspection and updates status to ASSIGNED."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                old_status = row[0]
                new_status = "ASSIGNED" if old_status in ["NEW", "UNDER_REVIEW", "REVIEWER_VERIFIED"] else old_status
                cursor.execute("""
                    UPDATE reports
                    SET claimed_by_user_id = ?, status = ?, updated_at = ?
                    WHERE report_id = ?
                """, (claimed_by, new_status, now_iso, report_id))
                note_text = notes or f"Task claimed for field inspection by volunteer {claimed_by}."
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (report_id, old_status, new_status, claimed_by, now_iso, note_text))
        return self.get_report(report_id)

    @retry_on_db_lock()
    def field_verify_report(
        self,
        report_id: str,
        verified_by: str,
        notes: str,
        photo_url: Optional[str] = None,
        verification_status: str = "VERIFIED"
    ) -> Optional[Dict[str, Any]]:
        """Records field observation findings, photo reference, and advances status to VERIFIED."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                old_status = row[0]
                if verification_status in VALID_STATUSES:
                    new_status = verification_status
                else:
                    new_status = "VERIFIED" if verification_status.upper() == "VERIFIED" else old_status
                cursor.execute("""
                    UPDATE reports
                    SET verified_by_user_id = ?,
                        field_verification_notes = ?,
                        resolution_photo_path = COALESCE(?, resolution_photo_path),
                        status = ?,
                        updated_at = ?
                    WHERE report_id = ?
                """, (verified_by, notes, photo_url, new_status, now_iso, report_id))
                note_text = f"Field verification by {verified_by} [{verification_status}]: {notes}"
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (report_id, old_status, new_status, verified_by, now_iso, note_text))
        return self.get_report(report_id)

    @retry_on_db_lock()
    def link_duplicate(
        self,
        report_id: str,
        duplicate_of_id: str,
        changed_by: str = "reviewer",
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Records advisory duplicate relationship pointing to an earlier candidate report."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                old_status = row[0]
                cursor.execute("""
                    UPDATE reports
                    SET duplicate_of_report_id = ?, updated_at = ?
                    WHERE report_id = ?
                """, (duplicate_of_id, now_iso, report_id))
                note_text = notes or f"Marked as advisory duplicate of report {duplicate_of_id}."
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (report_id, old_status, old_status, changed_by, now_iso, note_text))
        return self.get_report(report_id)

    @retry_on_db_lock()
    def reclassify_report(
        self,
        report_id: str,
        issue_type: Optional[str] = None,
        severity: Optional[str] = None,
        changed_by: str = "reviewer",
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Allows municipal reviewer to reclassify category or estimated severity with required audit log."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT issue_type, estimated_severity, status FROM reports WHERE report_id = ?", (report_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                old_type, old_sev, cur_status = row[0], row[1], row[2]
                new_type = issue_type.lower() if issue_type else old_type
                new_sev = severity.capitalize() if severity else old_sev
                cursor.execute("""
                    UPDATE reports
                    SET issue_type = ?, estimated_severity = ?, updated_at = ?
                    WHERE report_id = ?
                """, (new_type, new_sev, now_iso, report_id))
                audit_note = notes or f"Reclassified from {old_type}/{old_sev} to {new_type}/{new_sev}."
                cursor.execute("""
                    INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (report_id, cur_status, cur_status, changed_by, now_iso, audit_note))
        return self.get_report(report_id)

    @retry_on_db_lock()
    def delete_report(self, report_id: str) -> bool:
        """Permanently purges a report and its related child rows from SQLite."""
        with self._connection() as conn:
            with conn:
                cursor = conn.cursor()
                cursor.execute("SELECT report_id FROM reports WHERE report_id = ?", (report_id,))
                if not cursor.fetchone():
                    return False
                cursor.execute("DELETE FROM status_history WHERE report_id = ?", (report_id,))
                try:
                    cursor.execute("DELETE FROM citizen_feedback WHERE report_id = ?", (report_id,))
                except Exception:
                    pass
                try:
                    cursor.execute("DELETE FROM closure_proofs WHERE report_id = ?", (report_id,))
                except Exception:
                    pass
                cursor.execute("DELETE FROM reports WHERE report_id = ?", (report_id,))
                return True

    def list_reports(
        self,
        status: Optional[str] = None,
        issue_type: Optional[str] = None,
        severity: Optional[str] = None,
        search_query: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        with self._connection() as conn:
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
                sub_by = rd.get("citizen_email") or rd.get("submitted_by")
                if not sub_by:
                    try:
                        cursor.execute("SELECT changed_by FROM status_history WHERE report_id = ? AND old_status IS NULL", (rd["report_id"],))
                        sh_row = cursor.fetchone()
                        if sh_row and sh_row[0] and sh_row[0] != "system":
                            sub_by = sh_row[0]
                            rd["submitted_by"] = sub_by
                    except Exception:
                        pass
                if sub_by and "@" in str(sub_by) and not rd.get("citizen_email"):
                    rd["citizen_email"] = sub_by
                if sub_by:
                    try:
                        c_prof = self.get_user_profile(sub_by)
                        if not rd.get("citizen_uid"):
                            rd["citizen_uid"] = c_prof.get("citizen_uid") or (generate_unique_citizen_id(sub_by) if "@" in str(sub_by) else "")
                        if not rd.get("citizen_name"):
                            rd["citizen_name"] = c_prof.get("full_name") or sub_by
                        if not rd.get("citizen_phone"):
                            rd["citizen_phone"] = c_prof.get("phone") or ""
                        if not rd.get("citizen_email") and c_prof.get("email"):
                            rd["citizen_email"] = c_prof.get("email")
                        rd["citizen_phone_verified"] = bool(c_prof.get("phone_verified"))
                        rd["citizen_avatar_url"] = c_prof.get("avatar_url") or ""
                    except Exception:
                        pass
                if not rd.get("reporter_email") and rd.get("citizen_email"):
                    rd["reporter_email"] = rd["citizen_email"]
                if not rd.get("reporter_name") and rd.get("citizen_name"):
                    rd["reporter_name"] = rd["citizen_name"]
                if not rd.get("reporter_phone") and rd.get("citizen_phone"):
                    rd["reporter_phone"] = rd["citizen_phone"]
                if rd.get("latitude") is not None and rd.get("longitude") is not None:
                    rd["google_maps_url"] = (
                        f"https://www.google.com/maps/dir/?api=1&destination="
                        f"{float(rd['latitude']):.6f},{float(rd['longitude']):.6f}"
                    )
                if not rd.get("ai_summary"):
                    cat_name = (rd.get("issue_type") or "Civic Defect").replace("_", " ").title()
                    conf = float(rd.get("confidence") or 0.0)
                    sev = rd.get("estimated_severity") or "Standard"
                    rec = rd.get("recommended_action") or "Municipal triage evaluation"
                    rd["ai_summary"] = f"{cat_name} detected with {conf*100:.1f}% confidence. Estimated severity: {sev}. Recommended action: {rec}."

                if "corroboration_count" not in rd or rd["corroboration_count"] is None:
                    rd["corroboration_count"] = 1
                if "civic_priority_score" not in rd or rd["civic_priority_score"] is None:
                    s_u = (rd.get("estimated_severity") or "MEDIUM").upper()
                    base_p = 60.0 if s_u in ("CRITICAL", "HIGH") else (40.0 if s_u in ("LOW", "MINOR") else 50.0)
                    rd["civic_priority_score"] = base_p
                if "closure_ai_verified" not in rd or rd["closure_ai_verified"] is None:
                    rd["closure_ai_verified"] = 0
                else:
                    rd["closure_ai_verified"] = int(rd["closure_ai_verified"])
                if "after_photo_path" not in rd:
                    rd["after_photo_path"] = None
                sla_due = rd.get("sla_due_at")
                st_u = (rd.get("status") or "").upper()
                if sla_due and st_u not in ("RESOLVED", "CLOSED", "REJECTED"):
                    try:
                        s_dt = datetime.fromisoformat(sla_due.replace("Z", "+00:00"))
                        if s_dt.tzinfo is None:
                            s_dt = s_dt.replace(tzinfo=timezone.utc)
                        diff_h = (s_dt - datetime.now(timezone.utc)).total_seconds() / 3600.0
                        if diff_h < 0:
                            rd["sla_status"] = "BREACHED"
                        elif diff_h <= 6.0:
                            rd["sla_status"] = "AT_RISK"
                        else:
                            rd["sla_status"] = "ON_TRACK"
                    except Exception:
                        pass
                elif not rd.get("sla_status"):
                    rd["sla_status"] = "ON_TRACK"
                reports.append(rd)

            return {
                "total": total_count,
                "limit": limit,
                "offset": offset,
                "reports": reports
            }

    def get_reports_for_user(
        self,
        user: Optional[Any],
        status: Optional[str] = None,
        issue_type: Optional[str] = None,
        severity: Optional[str] = None,
        search_query: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Row-Level Security (RLS) query engine (SEC-14).
        - CITIZEN / RESIDENT: restricted strictly to reports submitted by that citizen.
        - VOLUNTEER: restricted to reports claimed by them, or accepted second-review tasks across Atmakur Mandal.
        - REVIEWER / ADMINISTRATOR / MUNICIPAL_HEAD: unrestricted municipal overview.
        """
        with self._connection() as conn:
            cursor = conn.cursor()

            query = "SELECT * FROM reports WHERE 1=1"
            params = []

            # Determine user role and identifier
            user_role = "PUBLIC" if user is None else "CITIZEN"
            user_ident = ""
            user_email = ""
            assigned_ward = ""

            if user is not None:
                if hasattr(user, "canonical_role"):
                    user_role = getattr(user.canonical_role, "value", str(user.canonical_role)).upper()
                elif hasattr(user, "role"):
                    r = user.role
                    user_role = getattr(r, "value", str(r)).upper()
                elif isinstance(user, dict):
                    user_role = str(user.get("role", "CITIZEN")).upper()

                user_ident = getattr(user, "username", "") or (user.get("username", "") if isinstance(user, dict) else "")
                user_email = getattr(user, "email", "") or (user.get("email", "") if isinstance(user, dict) else "")
                assigned_ward = getattr(user, "assigned_ward", "") or (user.get("assigned_ward", "") if isinstance(user, dict) else "")

            # Apply Row-Level Security filters (Strict citizen_uid isolation)
            cursor.execute("PRAGMA table_info(reports)")
            r_cols_rls = {r[1] for r in cursor.fetchall()}
            has_citizen_uid_col = "citizen_uid" in r_cols_rls
            has_citizen_email_col = "citizen_email" in r_cols_rls
            has_reporter_email_col = "reporter_email" in r_cols_rls

            if user is None:
                # Public unauthenticated caller: accessible reports sanitized for public consumption
                pass
            elif "CITIZEN" in user_role or "RESIDENT" in user_role:
                clean_u_email = (user_email or (user_ident if "@" in str(user_ident) else "") or "").strip().lower()
                clean_u_ident = (user_ident or "").strip().lower()
                user_citizen_uid = (
                    (getattr(user, "citizen_uid", None) or (user.get("citizen_uid") if isinstance(user, dict) else None) or "").strip()
                    or (generate_unique_citizen_id(clean_u_email or clean_u_ident) if (clean_u_email or clean_u_ident) else "")
                )

                legacy_clauses = [
                    "report_id IN (SELECT report_id FROM status_history WHERE old_status IS NULL AND LOWER(changed_by) IN (?, ?))"
                ]
                legacy_params: List[Any] = [
                    clean_u_ident or "__none__",
                    clean_u_email or clean_u_ident or "__none__",
                ]
                if clean_u_email:
                    if has_citizen_email_col:
                        legacy_clauses.append("LOWER(COALESCE(citizen_email, '')) = ?")
                        legacy_params.append(clean_u_email)
                    if has_reporter_email_col:
                        legacy_clauses.append("LOWER(COALESCE(reporter_email, '')) = ?")
                        legacy_params.append(clean_u_email)
                legacy_sql = "(" + " OR ".join(legacy_clauses) + ")"

                if has_citizen_uid_col and user_citizen_uid:
                    query += f" AND (citizen_uid = ? OR ((citizen_uid IS NULL OR citizen_uid = '') AND {legacy_sql}))"
                    params.append(user_citizen_uid)
                    params.extend(legacy_params)
                else:
                    query += f" AND {legacy_sql}"
                    params.extend(legacy_params)
            elif "VOLUNTEER" in user_role:
                # Ward-Free Mandal-Wide Open Volunteer Pool + Personal Claims/Solves
                clean_v_ident = (user_ident or "").strip().lower()
                clean_v_email = (user_email or (clean_v_ident if "@" in clean_v_ident else "")).strip().lower()
                has_claimed_email_col = "claimed_by_email" in r_cols_rls
                claim_match = "LOWER(COALESCE(claimed_by_user_id, '')) IN (?, ?)"
                claim_params: List[Any] = [clean_v_ident or "__none__", clean_v_email or "__none__"]
                if has_claimed_email_col and clean_v_email:
                    claim_match = f"({claim_match} OR LOWER(COALESCE(claimed_by_email, '')) = ?)"
                    claim_params.append(clean_v_email)

                if assigned_ward:
                    query += f""" AND (
                        {claim_match}
                        OR UPPER(status) IN ('APPROVED_FOR_VOLUNTEER', 'REVIEWER_VERIFIED', 'SECOND_REVIEW_OPEN', 'VERIFIED', 'RESOLVED')
                        OR (address LIKE ? AND UPPER(status) IN ('NEW', 'UNDER_REVIEW', 'ASSIGNED'))
                    )"""
                    params.extend(claim_params)
                    params.append(f"%{assigned_ward}%")
                else:
                    query += f""" AND (
                        {claim_match}
                        OR UPPER(status) IN ('APPROVED_FOR_VOLUNTEER', 'REVIEWER_VERIFIED', 'SECOND_REVIEW_OPEN', 'VERIFIED', 'RESOLVED', 'NEW', 'UNDER_REVIEW', 'ASSIGNED')
                    )"""
                    params.extend(claim_params)
            # REVIEWER, ADMINISTRATOR, MUNICIPAL_HEAD have full visibility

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
                sub_by = rd.get("citizen_email") or rd.get("submitted_by")
                if not sub_by:
                    try:
                        cursor.execute("SELECT changed_by FROM status_history WHERE report_id = ? AND old_status IS NULL", (rd["report_id"],))
                        sh_row = cursor.fetchone()
                        if sh_row and sh_row[0] and sh_row[0] != "system":
                            sub_by = sh_row[0]
                            rd["submitted_by"] = sub_by
                    except Exception:
                        pass
                if sub_by and "@" in str(sub_by) and not rd.get("citizen_email"):
                    rd["citizen_email"] = sub_by
                if sub_by:
                    try:
                        c_prof = self.get_user_profile(sub_by)
                        if not rd.get("citizen_uid"):
                            rd["citizen_uid"] = c_prof.get("citizen_uid") or (generate_unique_citizen_id(sub_by) if "@" in str(sub_by) else "")
                        if not rd.get("citizen_name"):
                            rd["citizen_name"] = c_prof.get("full_name") or sub_by
                        if not rd.get("citizen_phone"):
                            rd["citizen_phone"] = c_prof.get("phone") or ""
                        if not rd.get("citizen_email") and c_prof.get("email"):
                            rd["citizen_email"] = c_prof.get("email")
                        rd["citizen_phone_verified"] = bool(c_prof.get("phone_verified"))
                        rd["citizen_avatar_url"] = c_prof.get("avatar_url") or ""
                    except Exception:
                        pass
                if not rd.get("reporter_email") and rd.get("citizen_email"):
                    rd["reporter_email"] = rd["citizen_email"]
                if not rd.get("reporter_name") and rd.get("citizen_name"):
                    rd["reporter_name"] = rd["citizen_name"]
                if not rd.get("reporter_phone") and rd.get("citizen_phone"):
                    rd["reporter_phone"] = rd["citizen_phone"]
                if rd.get("latitude") is not None and rd.get("longitude") is not None:
                    rd["google_maps_url"] = (
                        f"https://www.google.com/maps/dir/?api=1&destination="
                        f"{float(rd['latitude']):.6f},{float(rd['longitude']):.6f}"
                    )
                if not rd.get("ai_summary"):
                    cat_name = (rd.get("issue_type") or "Civic Defect").replace("_", " ").title()
                    conf = float(rd.get("confidence") or 0.0)
                    sev = rd.get("estimated_severity") or "Standard"
                    rec = rd.get("recommended_action") or "Municipal triage evaluation"
                    rd["ai_summary"] = f"{cat_name} detected with {conf*100:.1f}% confidence. Estimated severity: {sev}. Recommended action: {rec}."

                if "corroboration_count" not in rd or rd["corroboration_count"] is None:
                    rd["corroboration_count"] = 1
                if "civic_priority_score" not in rd or rd["civic_priority_score"] is None:
                    s_u = (rd.get("estimated_severity") or "MEDIUM").upper()
                    base_p = 60.0 if s_u in ("CRITICAL", "HIGH") else (40.0 if s_u in ("LOW", "MINOR") else 50.0)
                    rd["civic_priority_score"] = base_p
                if "closure_ai_verified" not in rd or rd["closure_ai_verified"] is None:
                    rd["closure_ai_verified"] = 0
                else:
                    rd["closure_ai_verified"] = int(rd["closure_ai_verified"])
                if "after_photo_path" not in rd:
                    rd["after_photo_path"] = None
                sla_due = rd.get("sla_due_at")
                st_u = (rd.get("status") or "").upper()
                if sla_due and st_u not in ("RESOLVED", "CLOSED", "REJECTED"):
                    try:
                        s_dt = datetime.fromisoformat(sla_due.replace("Z", "+00:00"))
                        if s_dt.tzinfo is None:
                            s_dt = s_dt.replace(tzinfo=timezone.utc)
                        diff_h = (s_dt - datetime.now(timezone.utc)).total_seconds() / 3600.0
                        if diff_h < 0:
                            rd["sla_status"] = "BREACHED"
                        elif diff_h <= 6.0:
                            rd["sla_status"] = "AT_RISK"
                        else:
                            rd["sla_status"] = "ON_TRACK"
                    except Exception:
                        pass
                elif not rd.get("sla_status"):
                    rd["sla_status"] = "ON_TRACK"
                reports.append(rd)

            return {
                "total": total_count,
                "limit": limit,
                "offset": offset,
                "reports": reports
            }

    @retry_on_db_lock()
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

        with self._connection() as conn:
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
        with self._connection() as conn:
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
        with self._connection() as conn:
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
                    "by_severity": {},
                    "sub_areas": {"town_wards": 0, "mandal_villages": 0},
                    "average_resolution_hours": None,
                    "csat": {"average_rating": None, "total_ratings": 0},
                    "jurisdiction": "AP_KRN_ATM"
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

            # CSAT feedback aggregation
            cursor.execute("SELECT AVG(feedback_rating), COUNT(feedback_rating) FROM reports WHERE feedback_rating IS NOT NULL")
            csat_row = cursor.fetchone()
            csat_avg = round(csat_row[0], 1) if (csat_row and csat_row[0] is not None) else None
            csat_count = csat_row[1] if csat_row else 0

            # Sub-area breakdown (Atmakur Town Wards vs. Mandal Villages)
            cursor.execute("SELECT address, latitude, longitude FROM reports")
            all_locs = cursor.fetchall()
            town_count = 0
            village_count = 0
            for addr, lat, lon in all_locs:
                addr_str = (addr or "").lower()
                if "village" in addr_str or "rural" in addr_str or "bypass" in addr_str or "highway" in addr_str:
                    village_count += 1
                else:
                    town_count += 1

            # Average resolution time in hours for resolved defects
            cursor.execute("""
                SELECT created_at, updated_at 
                FROM reports 
                WHERE status = 'RESOLVED' AND created_at IS NOT NULL AND updated_at IS NOT NULL
            """)
            res_times = []
            for c_at, u_at in cursor.fetchall():
                try:
                    t1 = datetime.fromisoformat(c_at.replace("Z", "+00:00"))
                    t2 = datetime.fromisoformat(u_at.replace("Z", "+00:00"))
                    diff = (t2 - t1).total_seconds() / 3600.0
                    if diff >= 0:
                        res_times.append(diff)
                except Exception:
                    pass
            avg_res_hours = round(sum(res_times) / len(res_times), 1) if res_times else None

            return {
                "has_data": True,
                "total_reports": total_reports,
                "potholes": potholes,
                "garbage_overflow": garbage,
                "resolved": resolved,
                "resolution_rate": resolution_rate,
                "average_confidence": round(avg_conf, 3),
                "by_status": status_dist,
                "by_severity": sev_dist,
                "sub_areas": {
                    "town_wards": town_count,
                    "mandal_villages": village_count
                },
                "average_resolution_hours": avg_res_hours,
                "csat": {
                    "average_rating": csat_avg,
                    "total_ratings": csat_count
                },
                "jurisdiction": "AP_KRN_ATM"
            }


def upgrade_gis_schema(conn: Optional[sqlite3.Connection] = None, db_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Reversibly upgrades GIS spatial hierarchy schema across 17 canonical tables."""
    from core.gis_db import upgrade_gis_schema as _upgrade_gis
    return _upgrade_gis(conn=conn, db_path=db_path)


def rollback_gis_schema(conn: Optional[sqlite3.Connection] = None, db_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Reversibly rolls back GIS spatial hierarchy schema."""
    from core.gis_db import rollback_gis_schema as _rollback_gis
    return _rollback_gis(conn=conn, db_path=db_path)


def get_user_profile(
    email: str,
    default_name: str = "",
    default_role: str = "CITIZEN",
    db: Optional[DatabaseManager] = None
) -> Dict[str, Any]:
    """Module-level helper to retrieve user profile from active DatabaseManager."""
    manager = db or DatabaseManager.get_instance()
    return manager.get_user_profile(email=email, default_name=default_name, default_role=default_role)


def upsert_user_profile(
    email: str,
    full_name: str,
    phone: str = "",
    date_of_birth: str = "",
    avatar_url: Optional[str] = None,
    role: Optional[str] = None,
    phone_verified: Optional[bool] = None,
    db: Optional[DatabaseManager] = None,
    dob: Optional[str] = None
) -> Dict[str, Any]:
    """Module-level helper to atomically upsert user profile in active DatabaseManager."""
    manager = db or DatabaseManager.get_instance()
    return manager.upsert_user_profile(
        email=email,
        full_name=full_name,
        phone=phone,
        date_of_birth=date_of_birth,
        avatar_url=avatar_url,
        role=role,
        phone_verified=phone_verified,
        dob=dob
    )


def get_reports_for_user(
    user: Optional[Any],
    status: Optional[str] = None,
    issue_type: Optional[str] = None,
    severity: Optional[str] = None,
    search_query: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Optional[DatabaseManager] = None
) -> Dict[str, Any]:
    """Module-level helper to execute row-level security report queries."""
    manager = db or DatabaseManager.get_instance()
    return manager.get_reports_for_user(
        user=user,
        status=status,
        issue_type=issue_type,
        severity=severity,
        search_query=search_query,
        limit=limit,
        offset=offset
    )


