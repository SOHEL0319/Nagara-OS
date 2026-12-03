"""
CivicFix AI — WP-01 Database Migration & Safety Unit Tests
File: tests/test_wp01_database_migration.py
Covers:
1. Schema validation vs modification decoupling
2. Fail-closed startup on missing database or missing tables
3. Legacy v1 backward compatibility with zero DDL execution
4. Migration CLI status, check, backup, and transactional commit
5. Interrupted migration transaction rollback
6. Restoration from backup using SQLite Online Backup API
7. Reference database immutability
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from core.database import (
    DatabaseManager,
    DatabaseNotProvisionedError,
    SchemaMismatchError,
    get_schema_version,
    LATEST_SCHEMA_VERSION,
    DB_PATH,
)
from tools.migrate_db import (
    get_db_status,
    check_db_integrity,
    execute_migration,
    rollback_from_backup,
    MigrationSecurityError,
    MigrationExecutionError,
)

BASE_DIR = Path(__file__).resolve().parent.parent
PROD_DB_BASELINE_HASH = "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057"
DEMO_DB_BASELINE_HASH = "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1"

# V1 Legacy Schema (identical to production civicfix.db baseline)
V1_SCHEMA_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE reports (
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
    address TEXT,
    image_path TEXT NOT NULL,
    annotated_image_path TEXT,
    bounding_boxes TEXT,
    recommended_action TEXT,
    status TEXT NOT NULL DEFAULT 'NEW',
    admin_notes TEXT,
    accuracy_meters REAL,
    location_source TEXT DEFAULT 'NONE',
    location_verified INTEGER DEFAULT 0,
    location_timestamp TEXT
);

CREATE TABLE status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    changed_by TEXT NOT NULL DEFAULT 'system',
    timestamp TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(report_id) REFERENCES reports(report_id)
);

CREATE TABLE user_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT,
    prediction_class TEXT NOT NULL,
    confidence REAL NOT NULL,
    user_feedback TEXT NOT NULL,
    user_correction TEXT,
    image_reference TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    timestamp TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(report_id) REFERENCES reports(report_id)
);
"""


class TestWP01DatabaseMigration(unittest.TestCase):
    """Test suite for WP-01 database migration safety architecture."""

    @classmethod
    def setUpClass(cls):
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        assert prod_db.exists()
        assert hashlib.sha256(prod_db.read_bytes()).hexdigest() == PROD_DB_BASELINE_HASH

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        assert demo_db.exists()
        assert hashlib.sha256(demo_db.read_bytes()).hexdigest() == DEMO_DB_BASELINE_HASH

    @classmethod
    def tearDownClass(cls):
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        assert hashlib.sha256(prod_db.read_bytes()).hexdigest() == PROD_DB_BASELINE_HASH

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        assert hashlib.sha256(demo_db.read_bytes()).hexdigest() == DEMO_DB_BASELINE_HASH

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="civicfix_test_wp01_")
        self.temp_path = Path(self.temp_dir.name)
        self.backup_dir = self.temp_path / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_v1_database(self, path: Path) -> Path:
        """Seeds a temporary database with the V1 legacy production schema and 3 sample reports."""
        conn = sqlite3.connect(str(path))
        with conn:
            conn.executescript(V1_SCHEMA_DDL)
            conn.execute("""
                INSERT INTO reports (report_id, issue_type, confidence, reliability, estimated_severity, created_at, updated_at, image_path)
                VALUES ('CF-2026-0001', 'pothole', 0.92, 'HIGH', 'HIGH', '2026-11-13T10:00:00Z', '2026-11-13T10:00:00Z', 'test1.jpg')
            """)
            conn.execute("""
                INSERT INTO reports (report_id, issue_type, confidence, reliability, estimated_severity, created_at, updated_at, image_path)
                VALUES ('CF-2026-0002', 'pothole', 0.88, 'HIGH', 'MEDIUM', '2026-11-13T10:15:00Z', '2026-11-13T10:15:00Z', 'test2.jpg')
            """)
        conn.close()
        return path

    def test_01_schema_validation_fails_closed_on_missing_db(self):
        """DatabaseManager with allow_schema_modification=False fails closed if db is missing."""
        missing_db = self.temp_path / "missing.db"
        with self.assertRaises(DatabaseNotProvisionedError) as ctx:
            DatabaseManager(db_path=missing_db, allow_schema_modification=False)
        self.assertIn("does not exist", str(ctx.exception))

    def test_02_schema_validation_fails_closed_on_missing_tables(self):
        """DatabaseManager fails closed if required tables are absent."""
        empty_db = self.temp_path / "empty.db"
        conn = sqlite3.connect(str(empty_db))
        conn.execute("CREATE TABLE dummy (id INT);")
        conn.close()

        with self.assertRaises(SchemaMismatchError) as ctx:
            DatabaseManager(db_path=empty_db, allow_schema_modification=False)
        self.assertIn("missing required tables", str(ctx.exception))

    def test_03_ordinary_startup_zero_ddl_on_v1_legacy_db(self):
        """Ordinary DatabaseManager instantiation on V1 schema executes ZERO DDL mutations."""
        v1_db = self.temp_path / "legacy_v1.db"
        self._create_v1_database(v1_db)
        initial_hash = hashlib.sha256(v1_db.read_bytes()).hexdigest()

        # Connect with allow_schema_modification=False (ordinary startup)
        mgr = DatabaseManager(db_path=v1_db, allow_schema_modification=False)
        self.assertEqual(mgr.db_path, v1_db)

        # Hash must be bit-for-bit unchanged (zero DDL executed)
        post_startup_hash = hashlib.sha256(v1_db.read_bytes()).hexdigest()
        self.assertEqual(initial_hash, post_startup_hash)

        # V1 legacy reports must be readable
        reps = mgr.list_reports(limit=10)
        self.assertEqual(len(reps["reports"]), 2)

    def test_04_migration_cli_status_and_check(self):
        """tools/migrate_db status and check correctly diagnose v1 and v2 states."""
        v1_db = self.temp_path / "status_test.db"
        self._create_v1_database(v1_db)

        # Check status
        st = get_db_status(v1_db)
        self.assertEqual(st["schema_version"], 1)
        self.assertFalse(st["has_schema_version_table"])
        self.assertIn(2, st["pending_migrations"])

        # Check integrity
        chk = check_db_integrity(v1_db)
        self.assertEqual(chk["status"], "OK")

    def test_05_migration_creates_backup_via_sqlite_backup_api(self):
        """Migrate command creates pre-migration backup via SQLite Backup API and updates schema to v2."""
        v1_db = self.temp_path / "to_migrate.db"
        self._create_v1_database(v1_db)

        res = execute_migration(
            db_path=v1_db,
            target_version=2,
            backup_dir=self.backup_dir,
            allow_prod_migration=True  # In temp dir, allowed
        )

        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(res["old_version"], 1)
        self.assertEqual(res["new_version"], 2)

        # Verify backup exists on disk and is healthy
        backup_path = Path(res["backup_path"])
        self.assertTrue(backup_path.exists())
        self.assertEqual(check_db_integrity(backup_path)["status"], "OK")

        # Verify migrated target DB has v2 schema_version and report_sequences
        target_st = get_db_status(v1_db)
        self.assertEqual(target_st["schema_version"], 2)
        self.assertTrue(target_st["has_schema_version_table"])
        self.assertTrue(target_st["has_report_sequences_table"])

        # Verify sequence was bootstrapped to 2 (since reports had CF-2026-0001 and 0002)
        conn = sqlite3.connect(str(v1_db))
        seq = conn.execute("SELECT current_val FROM report_sequences WHERE seq_name = 'report_2026'").fetchone()[0]
        conn.close()
        self.assertEqual(seq, 2)

    def test_06_interrupted_migration_transaction_rollback(self):
        """An error during migration triggers transactional rollback, leaving database at v1."""
        fail_db = self.temp_path / "fail_sim.db"
        self._create_v1_database(fail_db)
        initial_hash = hashlib.sha256(fail_db.read_bytes()).hexdigest()

        with self.assertRaises(MigrationExecutionError):
            execute_migration(
                db_path=fail_db,
                target_version=2,
                backup_dir=self.backup_dir,
                allow_prod_migration=True,
                simulate_failure_step=2  # Force failure mid-transaction
            )

        # Status must still be version 1
        st = get_db_status(fail_db)
        self.assertEqual(st["schema_version"], 1)
        self.assertFalse(st["has_report_sequences_table"])
        self.assertEqual(check_db_integrity(fail_db)["status"], "OK")

    def test_07_restoration_from_backup(self):
        """Restores a corrupted or modified database from a pre-migration backup."""
        db_path = self.temp_path / "restore_test.db"
        self._create_v1_database(db_path)

        # Migrate and get backup
        res = execute_migration(db_path=db_path, target_version=2, backup_dir=self.backup_dir, allow_prod_migration=True)
        backup_path = Path(res["backup_path"])

        # Simulate unwanted change on db_path
        conn = sqlite3.connect(str(db_path))
        conn.execute("DROP TABLE reports;")
        conn.close()
        self.assertFalse(get_db_status(db_path)["tables"].__contains__("reports"))

        # Rollback from backup
        rb_res = rollback_from_backup(db_path=db_path, backup_path=backup_path)
        self.assertEqual(rb_res["status"], "SUCCESS")

        # Database is restored to v1 with reports intact
        st_after = get_db_status(db_path)
        self.assertEqual(st_after["schema_version"], 1)
        self.assertIn("reports", st_after["tables"])
        self.assertEqual(st_after["report_count"], 2)

    def test_08_production_database_immutability_assertion(self):
        """Verifies that storage/civicfix.db and storage/atmakur_demo.db are bit-for-bit unchanged."""
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        self.assertEqual(
            hashlib.sha256(prod_db.read_bytes()).hexdigest(),
            PROD_DB_BASELINE_HASH
        )
        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        self.assertEqual(
            hashlib.sha256(demo_db.read_bytes()).hexdigest(),
            DEMO_DB_BASELINE_HASH
        )

    def test_09_migration_to_version_3_adds_demo_columns(self):
        """WP-01: Migrating to Version 3 safely adds all 8 demonstration and field verification columns."""
        v1_db = self.temp_path / "v3_migrate_test.db"
        self._create_v1_database(v1_db)

        # Migrate to v3
        res = execute_migration(
            db_path=v1_db,
            target_version=3,
            backup_dir=self.backup_dir,
            allow_prod_migration=True
        )

        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(res["old_version"], 1)
        self.assertEqual(res["new_version"], 3)
        self.assertIn("v3_demo_metadata_and_field_verification", res["applied_steps"])

        # Check all 8 new columns exist
        conn = sqlite3.connect(str(v1_db))
        cols = [r[1] for r in conn.execute("PRAGMA table_info(reports)").fetchall()]
        expected_cols = [
            "claimed_by_user_id",
            "verified_by_user_id",
            "field_verification_notes",
            "resolution_photo_path",
            "duplicate_of_report_id",
            "feedback_rating",
            "feedback_text",
            "is_simulated_coordinates"
        ]
        for c in expected_cols:
            self.assertIn(c, cols, f"Column '{c}' must exist after v3 migration")

        # Existing reports intact
        count = conn.execute("SELECT count(*) FROM reports").fetchone()[0]
        self.assertEqual(count, 2)
        conn.close()

        # Backup verified
        backup_path = Path(res["backup_path"])
        self.assertTrue(backup_path.exists())
        self.assertEqual(check_db_integrity(backup_path)["status"], "OK")


if __name__ == "__main__":
    unittest.main()

