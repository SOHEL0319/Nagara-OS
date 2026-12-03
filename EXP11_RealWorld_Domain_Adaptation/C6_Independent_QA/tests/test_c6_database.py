"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TEST SUITE: C6 DATABASE INTEGRITY & SCHEMAS (ISOLATED TEST DATABASE)
"""

import unittest
import sqlite3
import os
import sys
from pathlib import Path

# Add C6 root to sys.path
C6_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(C6_ROOT))

from configs.c6_config import TEST_DATABASE_PATH
# Enforce isolated test database
os.environ["C6_DATABASE_PATH"] = str(TEST_DATABASE_PATH)

from database.c6_qa_database import get_db_context, init_database, log_audit


class TestC6Database(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Remove any previous test database
        if TEST_DATABASE_PATH.exists():
            for ext in ['', '-wal', '-shm']:
                p = Path(str(TEST_DATABASE_PATH) + ext)
                if p.exists():
                    try:
                        p.unlink()
                    except Exception:
                        pass
        init_database(TEST_DATABASE_PATH)

    def test_database_tables_exist(self):
        with get_db_context(TEST_DATABASE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {r[0] for r in cur.fetchall()}

        expected_tables = {
            "c6_reviewers",
            "c6_task_reviews",
            "c6_box_reviews",
            "c6_missed_findings",
            "c6_audit_log"
        }
        for t in expected_tables:
            self.assertIn(t, tables, f"Expected table {t} was not found in test c6_qa database")

    def test_reviewer_id_namespace_disambiguation(self):
        """
        Verify that C6 reviewer IDs cannot be confused with C5 Label Studio user IDs.
        C6 Reviewer IDs must be >= 1000 by CHECK constraint and sequence.
        """
        # IDs 1, 2, 3 must be strictly rejected by the CHECK(id >= 1000) constraint
        with self.assertRaises(sqlite3.IntegrityError):
            with get_db_context(TEST_DATABASE_PATH) as conn:
                conn.execute(
                    "INSERT INTO c6_reviewers (id, username, email, full_name) VALUES (1, 'u1', 'u1@test.com', 'U1')"
                )
        with self.assertRaises(sqlite3.IntegrityError):
            with get_db_context(TEST_DATABASE_PATH) as conn:
                conn.execute(
                    "INSERT INTO c6_reviewers (id, username, email, full_name) VALUES (2, 'u2', 'u2@test.com', 'U2')"
                )
        with self.assertRaises(sqlite3.IntegrityError):
            with get_db_context(TEST_DATABASE_PATH) as conn:
                conn.execute(
                    "INSERT INTO c6_reviewers (id, username, email, full_name) VALUES (3, 'u3', 'u3@test.com', 'U3')"
                )

        # A valid reviewer without explicit ID gets an autoincrement ID >= 1001
        with get_db_context(TEST_DATABASE_PATH) as conn:
            cur = conn.execute(
                "INSERT INTO c6_reviewers (username, email, full_name) VALUES ('test_independent_qa', 'qa_indep@test.com', 'Dr. QA')"
            )
            reviewer_id = cur.lastrowid
            self.assertGreaterEqual(reviewer_id, 1001, "C6 Reviewer ID must be >= 1001 to prevent C5 collision")

    def test_c5_annotator_emails_rejected_by_db(self):
        """C5 annotator emails must be rejected directly by database CHECK constraint."""
        with self.assertRaises(sqlite3.IntegrityError):
            with get_db_context(TEST_DATABASE_PATH) as conn:
                conn.execute(
                    "INSERT INTO c6_reviewers (username, email, full_name) VALUES ('sohelns', 'sohelns1786@gmail.com', 'Sohel NS')"
                )
        with self.assertRaises(sqlite3.IntegrityError):
            with get_db_context(TEST_DATABASE_PATH) as conn:
                conn.execute(
                    "INSERT INTO c6_reviewers (username, email, full_name) VALUES ('sohel', 'sohel1786@gmail.com', 'Sohel')"
                )

    def test_audit_log_insert(self):
        audit_id = log_audit(
            entity_type="TEST_SUITE",
            entity_id="UNIT_TEST_01",
            action="VERIFY",
            details={"status": "OK"},
            db_path=TEST_DATABASE_PATH
        )
        self.assertIsInstance(audit_id, int)
        self.assertGreater(audit_id, 0)

        with get_db_context(TEST_DATABASE_PATH) as conn:
            row = conn.execute("SELECT * FROM c6_audit_log WHERE id = ?", (audit_id,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["entity_type"], "TEST_SUITE")
            self.assertEqual(row["action"], "VERIFY")


if __name__ == "__main__":
    unittest.main()
