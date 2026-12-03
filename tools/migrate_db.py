"""
CivicFix AI — Production Database Migration & Integrity CLI
File: tools/migrate_db.py

Provides explicit, safe database schema migrations:
1. Decoupled from application startup.
2. Pre-migration integrity verification.
3. Automated pre-migration backups using SQLite's native Online Backup API.
4. Transactional DDL execution with automatic rollback on error.
5. Post-migration integrity verification.
6. Schema-version tracking without assuming prior version tables exist.
7. Explicit rollback from verified backups.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Dict, Any, Optional, Tuple, List

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.database import (
    get_schema_version,
    LATEST_SCHEMA_VERSION,
    MIN_COMPATIBLE_SCHEMA_VERSION,
    DB_PATH,
    STORAGE_DIR,
    DatabaseError,
)


class MigrationSecurityError(DatabaseError):
    """Raised when migration safety checks fail."""
    pass


class MigrationExecutionError(DatabaseError):
    """Raised when a migration script fails during execution."""
    pass


def _get_backup_copy(src_db: Path, backup_dir: Path) -> Tuple[Path, str]:
    """
    Creates an atomic, consistent backup copy using SQLite's Online Backup API.
    Verifies backup integrity and returns (backup_path, sha256_hash).
    """
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"{src_db.stem}_pre_migration_{timestamp}.bak"

    # Use read-only URI for source to prevent locks or writes
    src_uri = f"file:{src_db.resolve().as_posix()}?mode=ro"
    src_conn = sqlite3.connect(src_uri, uri=True)
    try:
        dst_conn = sqlite3.connect(str(backup_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()

        # Also create adjacent .bak snapshot if in storage or standard path
        adjacent_bak = src_db.parent / f"{src_db.name}.bak"
        try:
            adj_conn = sqlite3.connect(str(adjacent_bak))
            try:
                src_conn.backup(adj_conn)
            finally:
                adj_conn.close()
        except Exception:
            pass
    finally:
        src_conn.close()

    # Verify backup integrity
    verify_conn = sqlite3.connect(str(backup_path))
    try:
        check = verify_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if check.lower() != "ok":
            raise MigrationSecurityError(f"Backup integrity check failed: '{check}'")
    finally:
        verify_conn.close()

    sha256_hash = hashlib.sha256(backup_path.read_bytes()).hexdigest()
    return backup_path, sha256_hash


def get_db_status(db_path: Path) -> Dict[str, Any]:
    """Inspects the database and returns detailed schema status."""
    if not db_path.exists():
        return {
            "status": "NOT_FOUND",
            "db_path": str(db_path),
            "schema_version": 0,
            "message": "Database file does not exist on disk."
        }

    conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        version = get_schema_version(conn)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
        has_version_table = "schema_version" in tables
        has_sequences = "report_sequences" in tables
        has_reports = "reports" in tables
        report_count = conn.execute("SELECT count(*) FROM reports").fetchone()[0] if has_reports else 0

        pending_migrations = []
        if version < LATEST_SCHEMA_VERSION:
            for v in range(version + 1, LATEST_SCHEMA_VERSION + 1):
                pending_migrations.append(v)

        return {
            "status": "HEALTHY" if version >= MIN_COMPATIBLE_SCHEMA_VERSION else "MIGRATION_REQUIRED",
            "db_path": str(db_path),
            "schema_version": version,
            "target_version": LATEST_SCHEMA_VERSION,
            "has_schema_version_table": has_version_table,
            "has_report_sequences_table": has_sequences,
            "tables": tables,
            "report_count": report_count,
            "pending_migrations": pending_migrations
        }
    finally:
        conn.close()


def check_db_integrity(db_path: Path) -> Dict[str, Any]:
    """Runs PRAGMA integrity_check and foreign_key_check on db."""
    if not db_path.exists():
        return {"status": "ERROR", "message": f"File '{db_path}' not found."}

    conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
        return {
            "status": "OK" if integrity.lower() == "ok" and not fk_errors else "FAILED",
            "db_path": str(db_path),
            "integrity_check": integrity,
            "foreign_key_violations": len(fk_errors)
        }
    finally:
        conn.close()


def execute_migration(
    db_path: Path,
    target_version: int = LATEST_SCHEMA_VERSION,
    backup_dir: Optional[Path] = None,
    allow_prod_migration: bool = False,
    simulate_failure_step: Optional[int] = None
) -> Dict[str, Any]:
    """
    Executes transactional database migration.
    Creates pre-migration backup via SQLite Online Backup API.
    Fails closed and rolls back transaction on any error.
    """
    db_path = db_path.resolve()
    if not db_path.exists():
        raise MigrationSecurityError(f"Database at '{db_path}' does not exist.")

    # Guard: Production migration requires explicit authorization
    prod_path = DB_PATH.resolve()
    if (db_path == prod_path or "civicfix.db" in db_path.name.lower()) and not allow_prod_migration:
        raise MigrationSecurityError(
            f"SAFETY GUARD: Migration on production database '{db_path}' refused. "
            f"Must provide explicit authorization flag."
        )

    # 1. Pre-migration integrity check
    check_res = check_db_integrity(db_path)
    if check_res.get("status") != "OK":
        raise MigrationSecurityError(f"Pre-migration integrity check failed: {check_res}")

    # 2. Pre-migration backup using SQLite Backup API
    b_dir = backup_dir or (BASE_DIR / "backups" / "db")
    backup_path, backup_hash = _get_backup_copy(db_path, b_dir)

    # 3. Open connection for migration
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")

    current_ver = get_schema_version(conn)
    if current_ver >= target_version:
        conn.close()
        return {
            "status": "ALREADY_UP_TO_DATE",
            "db_path": str(db_path),
            "current_version": current_ver,
            "target_version": target_version,
            "backup_path": str(backup_path),
            "backup_sha256": backup_hash
        }

    applied_steps = []
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        # Begin transaction
        conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()

        # Step: Ensure schema_version table exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL,
                environment TEXT NOT NULL,
                description TEXT
            )
        """)
        cursor.execute("PRAGMA table_info(schema_version)")
        sv_cols = [r[1] for r in cursor.fetchall()]
        if "description" not in sv_cols:
            cursor.execute("ALTER TABLE schema_version ADD COLUMN description TEXT")

        # If baseline version 1 was not recorded, record it
        cursor.execute("SELECT count(*) FROM schema_version WHERE version = 1")
        if cursor.fetchone()[0] == 0:
            cursor.execute("""
                INSERT INTO schema_version (version, applied_at, environment, description)
                VALUES (1, ?, 'BASELINE', 'Initial CivicFix baseline schema')
            """, (now_iso,))
            applied_steps.append("v1_baseline_registered")

        # Step 2: Migrate to Version 2
        if target_version >= 2 and current_ver < 2:
            if simulate_failure_step == 2:
                raise MigrationExecutionError("Simulated intentional failure during step 2")

            # 1. Ensure report_sequences table exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS report_sequences (
                    seq_name TEXT PRIMARY KEY,
                    current_val INTEGER NOT NULL
                )
            """)

            # Bootstrap sequence values from existing reports
            cursor.execute("""
                INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                VALUES (
                    'report_2026',
                    COALESCE(
                        (SELECT MAX(CAST(SUBSTR(report_id, 9) AS INTEGER)) FROM reports WHERE report_id LIKE 'CF-2026-%'),
                        0
                    )
                )
            """)
            cursor.execute("""
                INSERT OR IGNORE INTO report_sequences (seq_name, current_val)
                VALUES (
                    'report_demo_2026',
                    COALESCE(
                        (SELECT MAX(CAST(SUBSTR(report_id, 14) AS INTEGER)) FROM reports WHERE report_id LIKE 'CF-DEMO-2026-%'),
                        0
                    )
                )
            """)

            # 2. Add columns to reports if missing
            cursor.execute("PRAGMA table_info(reports)")
            cols = [r[1] for r in cursor.fetchall()]
            if "accuracy_meters" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN accuracy_meters REAL")
            if "location_source" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN location_source TEXT DEFAULT 'NONE'")
            if "location_verified" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN location_verified INTEGER DEFAULT 0")
            if "location_timestamp" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN location_timestamp TEXT")
            if "is_synthetic" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN is_synthetic INTEGER NOT NULL DEFAULT 0")

            # 3. Record Version 2
            cursor.execute("""
                INSERT OR REPLACE INTO schema_version (version, applied_at, environment, description)
                VALUES (2, ?, 'SYSTEM', 'R-01/R-02 Atomic sequences and synthetic flags')
            """, (now_iso,))
            applied_steps.append("v2_atomic_sequences_and_synthetic_flags")

        # Step 3: Migrate to Version 3 (Phase 2 Demonstration metadata & field verification)
        if target_version >= 3 and current_ver < 3:
            if simulate_failure_step == 3:
                raise MigrationExecutionError("Simulated intentional failure during step 3")

            cursor.execute("PRAGMA table_info(reports)")
            cols = [r[1] for r in cursor.fetchall()]

            if "claimed_by_user_id" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN claimed_by_user_id TEXT")
            if "verified_by_user_id" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN verified_by_user_id TEXT")
            if "field_verification_notes" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN field_verification_notes TEXT")
            if "resolution_photo_path" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN resolution_photo_path TEXT")
            if "duplicate_of_report_id" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN duplicate_of_report_id TEXT")
            if "feedback_rating" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN feedback_rating INTEGER")
            if "feedback_text" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN feedback_text TEXT")
            if "is_simulated_coordinates" not in cols:
                cursor.execute("ALTER TABLE reports ADD COLUMN is_simulated_coordinates INTEGER NOT NULL DEFAULT 1")

            cursor.execute("""
                INSERT OR REPLACE INTO schema_version (version, applied_at, environment, description)
                VALUES (3, ?, 'SYSTEM', 'Phase 2: Demonstration metadata, field verification, and feedback columns')
            """, (now_iso,))
            applied_steps.append("v3_demo_metadata_and_field_verification")

        # 4. Post-migration integrity verification before commit
        check = cursor.execute("PRAGMA integrity_check;").fetchone()[0]
        if check.lower() != "ok":
            raise MigrationExecutionError(f"Post-migration integrity check failed: '{check}'")

        # Commit transaction
        conn.commit()

        # Compute new hash
        new_hash = hashlib.sha256(db_path.read_bytes()).hexdigest()

        return {
            "status": "SUCCESS",
            "db_path": str(db_path),
            "old_version": current_ver,
            "new_version": target_version,
            "applied_steps": applied_steps,
            "backup_path": str(backup_path),
            "backup_sha256": backup_hash,
            "target_sha256": new_hash,
            "integrity_check": check
        }

    except Exception as e:
        conn.rollback()
        raise MigrationExecutionError(f"Migration aborted and rolled back: {e}") from e
    finally:
        conn.close()


def rollback_from_backup(db_path: Path, backup_path: Path) -> Dict[str, Any]:
    """Restores database from an explicit backup using SQLite's Online Backup API."""
    db_path = db_path.resolve()
    backup_path = backup_path.resolve()

    if not backup_path.is_file():
        raise MigrationSecurityError(f"Backup file not found at '{backup_path}'.")

    # Verify backup integrity first
    b_conn = sqlite3.connect(f"file:{backup_path.as_posix()}?mode=ro", uri=True)
    try:
        check = b_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if check.lower() != "ok":
            raise MigrationSecurityError(f"Backup file integrity failed: '{check}'")
    finally:
        b_conn.close()

    # Restore from backup into target
    src_conn = sqlite3.connect(f"file:{backup_path.as_posix()}?mode=ro", uri=True)
    try:
        dst_conn = sqlite3.connect(str(db_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()

    # Verify target db integrity post-restore
    res = check_db_integrity(db_path)
    return {
        "status": "SUCCESS",
        "db_path": str(db_path),
        "restored_from": str(backup_path),
        "post_restore_integrity": res.get("integrity_check")
    }


def main():
    parser = argparse.ArgumentParser(description="CivicFix AI Database Migration & Integrity Tool")
    parser.add_argument("action", choices=["status", "check", "migrate", "rollback"], help="Action to execute")
    parser.add_argument("--db-path", type=str, default=None, help="Path to database file")
    parser.add_argument("--backup-dir", type=str, default=None, help="Path to backup storage directory")
    parser.add_argument("--backup-file", type=str, default=None, help="Backup file to restore from (for rollback)")
    parser.add_argument("--target-version", type=int, default=LATEST_SCHEMA_VERSION, help="Target schema version")
    parser.add_argument("--allow-prod", action="store_true", help="Explicitly authorize production database migration")
    parser.add_argument("--quiet", action="store_true", help="Suppress JSON receipt output")
    args = parser.parse_args()

    target_db = Path(args.db_path) if args.db_path else DB_PATH
    b_dir = Path(args.backup_dir) if args.backup_dir else (BASE_DIR / "backups" / "db")

    try:
        if args.action == "status":
            res = get_db_status(target_db)
        elif args.action == "check":
            res = check_db_integrity(target_db)
        elif args.action == "migrate":
            res = execute_migration(
                db_path=target_db,
                target_version=args.target_version,
                backup_dir=b_dir,
                allow_prod_migration=args.allow_prod
            )
        elif args.action == "rollback":
            if not args.backup_file:
                sys.stderr.write("ERROR: --backup-file is required for rollback.\n")
                sys.exit(1)
            res = rollback_from_backup(target_db, Path(args.backup_file))

        if not args.quiet:
            print(json.dumps(res, indent=2))
        sys.exit(0)
    except Exception as err:
        sys.stderr.write(f"MIGRATION ERROR: {err}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()

