"""
CivicFix AI — Demonstration Database Provisioning Unit Tests
File: tests/test_r01_provisioning.py
Workstream: Requirement R-01 Stage 3
"""

import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from core.environment import EnvironmentDescriptor, EnvironmentMode
from tools.provision_demo_db import (
    provision_atmakur_demonstration_database,
    ProvisioningSecurityError,
    DatabaseAlreadyExistsError,
    SYNTHETIC_FIXTURES,
)


BASE_DIR = Path(__file__).resolve().parent.parent
PROD_DB_BASELINE_HASH = "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057"
DEMO_DB_BASELINE_HASH = "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1"


class TestDemoDatabaseProvisioning(unittest.TestCase):
    """Unit test suite for tools/provision_demo_db.py."""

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
        self.orig_env = os.environ.get("CIVICFIX_ENV")

    def tearDown(self):
        if self.orig_env is not None:
            os.environ["CIVICFIX_ENV"] = self.orig_env
        else:
            os.environ.pop("CIVICFIX_ENV", None)

    def test_01_refuses_execution_without_atmakur_demo_env(self):
        """Must fail-closed if CIVICFIX_ENV is missing or set to PRODUCTION."""
        # Unset
        os.environ.pop("CIVICFIX_ENV", None)
        with self.assertRaises(ProvisioningSecurityError) as ctx:
            provision_atmakur_demonstration_database()
        self.assertIn("CIVICFIX_ENV must be set to 'ATMAKUR_DEMO'", str(ctx.exception))

        # Set to PRODUCTION
        os.environ["CIVICFIX_ENV"] = "PRODUCTION"
        with self.assertRaises(ProvisioningSecurityError) as ctx:
            provision_atmakur_demonstration_database()
        self.assertIn("CIVICFIX_ENV must be set to 'ATMAKUR_DEMO'", str(ctx.exception))

    def test_02_refuses_targeting_production_civicfix_db(self):
        """Must structurally reject any attempt to target civicfix.db."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            prod_like_db = tmp_root / "civicfix.db"

            # Create a mock descriptor whose db_path is named civicfix.db
            class MockDescriptor:
                mode = EnvironmentMode.ATMAKUR_DEMO
                db_path = prod_like_db
                uploads_dir = tmp_root / "atmakur_demo_uploads"
                annotated_dir = tmp_root / "atmakur_demo_uploads" / "annotated"
                exports_dir = tmp_root / "atmakur_demo_exports"
                temp_dir = tmp_root / "atmakur_demo_temp"

            with patch("tools.provision_demo_db.EnvironmentDescriptor.from_environment", return_value=MockDescriptor()):
                with self.assertRaises(ProvisioningSecurityError) as ctx:
                    provision_atmakur_demonstration_database()
                self.assertIn("CRITICAL SAFETY VIOLATION", str(ctx.exception))

    def test_03_refuses_overwrite_when_database_already_exists(self):
        """Must raise DatabaseAlreadyExistsError and refuse overwrite if destination already exists."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            test_db = tmp_root / "atmakur_demo.db"
            initial_content = b"EXISTING_DATA_NEVER_OVERWRITE"
            test_db.write_bytes(initial_content)

            test_desc = EnvironmentDescriptor(
                mode=EnvironmentMode.ATMAKUR_DEMO,
                db_path=test_db,
                uploads_dir=tmp_root / "atmakur_demo_uploads",
                annotated_dir=tmp_root / "atmakur_demo_uploads" / "annotated",
                exports_dir=tmp_root / "atmakur_demo_exports",
                temp_dir=tmp_root / "atmakur_demo_temp"
            )

            with patch("tools.provision_demo_db.EnvironmentDescriptor.from_environment", return_value=test_desc):
                # Standard call must fail closed
                with self.assertRaises(DatabaseAlreadyExistsError) as ctx:
                    provision_atmakur_demonstration_database()
                self.assertIn("already exists", str(ctx.exception).lower())

                # Even if force_overwrite was attempted, must still fail closed
                with self.assertRaises(DatabaseAlreadyExistsError):
                    provision_atmakur_demonstration_database(force_overwrite=True)

            # Assert existing file was not modified or deleted
            self.assertTrue(test_db.exists())
            self.assertEqual(test_db.read_bytes(), initial_content)

    def test_04_successful_provisioning_with_fixtures_and_schema(self):
        """Verifies full provisioning cycle, schema tables, synthetic records, and sequences."""
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            test_db = tmp_root / "atmakur_demo.db"

            test_desc = EnvironmentDescriptor(
                mode=EnvironmentMode.ATMAKUR_DEMO,
                db_path=test_db,
                uploads_dir=tmp_root / "atmakur_demo_uploads",
                annotated_dir=tmp_root / "atmakur_demo_uploads" / "annotated",
                exports_dir=tmp_root / "atmakur_demo_exports",
                temp_dir=tmp_root / "atmakur_demo_temp"
            )

            with patch("tools.provision_demo_db.EnvironmentDescriptor.from_environment", return_value=test_desc):
                receipt = provision_atmakur_demonstration_database(quiet=True)

            self.assertEqual(receipt["status"], "SUCCESS")
            self.assertEqual(receipt["synthetic_fixtures_seeded"], 5)
            self.assertEqual(receipt["schema_version"], 2)
            self.assertEqual(receipt["integrity_check"], "ok")
            self.assertTrue(test_db.exists())

            # Verify SQLite contents
            conn = sqlite3.connect(str(test_db))
            cur = conn.cursor()

            # Verify fixtures
            reports = cur.execute("SELECT report_id, is_synthetic, address FROM reports ORDER BY id ASC").fetchall()
            self.assertEqual(len(reports), 5)
            for r in reports:
                self.assertEqual(r[1], 1)
                self.assertIn("(SIMULATED COORDINATES)", r[2])

            # Verify sequence initialized to 5
            seq = cur.execute("SELECT current_val FROM report_sequences WHERE seq_name = 'report_demo_2026'").fetchone()
            self.assertIsNotNone(seq)
            self.assertEqual(seq[0], 5)

            # Verify schema version
            ver = cur.execute("SELECT version FROM schema_version").fetchone()
            self.assertEqual(ver[0], 2)

            # Verify status history
            hist = cur.execute("SELECT count(*) FROM status_history").fetchone()[0]
            self.assertGreater(hist, 0)

            # Verify user feedback
            fb = cur.execute("SELECT count(*) FROM user_feedback").fetchone()[0]
            self.assertEqual(fb, 1)

            conn.close()

    def test_05_production_and_demo_reference_databases_remain_untouched(self):
        """Verifies that production and demonstration reference databases have remained bit-for-bit unchanged."""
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


if __name__ == "__main__":
    unittest.main()
