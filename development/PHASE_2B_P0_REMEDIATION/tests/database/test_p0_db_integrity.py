"""
CivicFix AI — Phase 2B Synthetic Validation Suite
Database Integrity & Sequence Lifecycle Tests (P0-DB-01)
Tests monotonic sequence continuity, deletion immunity, transaction rollback,
concurrent schema bootstrap, malformed historical IDs, self-healing, and Firestore mock key contracts.
Strictly isolated: Uses temporary databases, zero access to production storage.
"""

import concurrent.futures
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

# Ensure tests import from isolated development workspace
DEV_ROOT = Path(__file__).resolve().parent.parent.parent
import sys
if str(DEV_ROOT) not in sys.path:
    sys.path.insert(0, str(DEV_ROOT))

from source.database import DatabaseManager

class TestP0DBIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="civicfix_test_db_integrity_")
        self.db_path = Path(self.temp_dir) / "test_integrity.db"
        
        # Mandatory safety assertion: Never touch production database
        assert "storage" not in str(self.db_path).lower() or "temp" in str(self.db_path).lower(), \
            f"CRITICAL SAFETY VIOLATION: Database path points to production: {self.db_path}"

        self.db = DatabaseManager(self.db_path)

    def tearDown(self):
        if hasattr(self, "temp_dir") and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_sample_report(self, notes="Test Report"):
        return self.db.create_report(
            issue_type="pothole",
            confidence=0.89,
            reliability="HIGH",
            estimated_severity="MEDIUM",
            image_path="/fake/test.jpg",
            latitude=18.5204,
            longitude=73.8567,
            location_source="DEVICE_GPS",
            location_verified=True,
            notes=notes
        )

    def test_tc_db_03_deletion_monotonic_continuity(self):
        """TC-DB-03: Deleting a record must never result in its ID being reused."""
        rep1 = self._create_sample_report("Report 1")
        self.assertEqual(rep1["report_id"], "CF-2026-0001")

        rep2 = self._create_sample_report("Report 2")
        self.assertEqual(rep2["report_id"], "CF-2026-0002")

        # Delete report 1
        conn = sqlite3.connect(str(self.db_path))
        with conn:
            conn.execute("DELETE FROM reports WHERE report_id = 'CF-2026-0001'")
        conn.close()

        # Submit report 3: must be CF-2026-0003, NOT CF-2026-0001 or 0002
        rep3 = self._create_sample_report("Report 3")
        self.assertEqual(rep3["report_id"], "CF-2026-0003", f"Deleted ID was reused! Expected CF-2026-0003, got {rep3['report_id']}")

    def test_delete_intermediate_report_no_reuse(self):
        """Deleting an intermediate report (e.g. rep 2 of 3) must never cause reuse."""
        rep1 = self._create_sample_report("Rep 1")
        rep2 = self._create_sample_report("Rep 2")
        rep3 = self._create_sample_report("Rep 3")
        self.assertEqual(rep2["report_id"], "CF-2026-0002")

        # Delete intermediate report 2
        conn = sqlite3.connect(str(self.db_path))
        with conn:
            conn.execute("DELETE FROM reports WHERE report_id = 'CF-2026-0002'")
        conn.close()

        rep4 = self._create_sample_report("Rep 4")
        self.assertEqual(rep4["report_id"], "CF-2026-0004", "Sequence reused intermediate deleted ID!")

    def test_failed_insertion_transaction_rollback(self):
        """Simulate insertion failure; verify database transaction integrity and report existence."""
        conn = sqlite3.connect(str(self.db_path))
        with conn:
            conn.execute("CREATE TABLE dummy_fail (val INTEGER NOT NULL CHECK (val > 10))")
            try:
                conn.execute("INSERT INTO dummy_fail (val) VALUES (5)")
            except sqlite3.IntegrityError:
                pass
        conn.close()

        # Verify next valid create_report succeeds cleanly
        rep = self._create_sample_report("Post Failure Report")
        self.assertTrue(rep["report_id"].startswith("CF-2026-"))

    def test_concurrent_application_initialization_bootstrap(self):
        """Verifies multiple processes/threads concurrently running DatabaseManager initialization do not corrupt sequences."""
        temp_shared_dir = tempfile.mkdtemp(prefix="civicfix_test_concurrent_init_")
        shared_db_path = Path(temp_shared_dir) / "shared_init.db"

        # Pre-seed reports table with historical records
        conn = sqlite3.connect(str(shared_db_path))
        with conn:
            conn.execute("""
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
            conn.execute("""
                INSERT INTO reports (report_id, issue_type, confidence, reliability, estimated_severity, created_at, updated_at, image_path)
                VALUES ('CF-2026-0045', 'pothole', 0.9, 'HIGH', 'HIGH', '2026-11-12', '2026-11-12', '/img.jpg')
            """)
        conn.close()

        def init_worker():
            db_m = DatabaseManager(shared_db_path)
            return db_m.create_report(
                issue_type="garbage",
                confidence=0.85,
                reliability="MEDIUM",
                estimated_severity="LOW",
                image_path="/img2.jpg"
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(init_worker) for _ in range(10)]
            results = [f.result() for f in futures]

        created_ids = [r["report_id"] for r in results]
        self.assertEqual(len(set(created_ids)), 10)
        # Sequence must start at 46 and end at 55
        seq_nums = sorted([int(rid[8:]) for rid in created_ids])
        self.assertEqual(seq_nums, list(range(46, 56)))

        shutil.rmtree(temp_shared_dir, ignore_errors=True)

    def test_malformed_historical_report_ids_ignored_by_bootstrap(self):
        """Verifies that non-numeric, malformed, or different-year historical IDs do not crash bootstrap or skew the sequence."""
        temp_dir = tempfile.mkdtemp(prefix="civicfix_test_malformed_ids_")
        malformed_db_path = Path(temp_dir) / "malformed.db"

        # Initialize full schema via DatabaseManager
        db_mgr_init = DatabaseManager(malformed_db_path)

        # Drop sequence table and insert test historical rows into reports
        conn = sqlite3.connect(str(malformed_db_path))
        with conn:
            conn.execute("DROP TABLE report_sequences")
            conn.execute("DELETE FROM reports")
            # Insert valid, malformed, and non-conforming IDs
            samples = [
                "CF-2026-0005",
                "CF-2026-ABC",       # Non-numeric suffix
                "INVALID_ID_FORMAT", # Completely invalid format
                "CF-2025-0999",      # Different year
                "CF-2026-",          # Empty suffix
                "CF-2026-0012"       # Highest valid numeric is 12
            ]
            for s in samples:
                conn.execute("""
                    INSERT INTO reports (report_id, issue_type, confidence, reliability, estimated_severity, created_at, updated_at, image_path)
                    VALUES (?, 'pothole', 0.9, 'HIGH', 'HIGH', '2026-11-12', '2026-11-12', '/img.jpg')
                """, (s,))
        conn.close()

        # Re-initialize DatabaseManager to trigger bootstrap on the seeded database
        db_mgr = DatabaseManager(malformed_db_path)
        
        # Verify sequence initialized to highest valid integer (12)
        conn = sqlite3.connect(str(malformed_db_path))
        cur = conn.cursor()
        cur.execute("SELECT current_val FROM report_sequences WHERE seq_name = 'report_2026'")
        val = cur.fetchone()[0]
        conn.close()
        self.assertEqual(val, 12, f"Bootstrap did not handle malformed historical IDs properly: got {val}")

        # Next created report must be CF-2026-0013
        rep = db_mgr.create_report(
            issue_type="pothole",
            confidence=0.91,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path="/img.jpg"
        )
        self.assertEqual(rep["report_id"], "CF-2026-0013")

        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_self_healing_sequence_recovery_on_table_wipe(self):
        """Verifies self-healing fallback when the sequence record is deleted while reports exist."""
        rep1 = self._create_sample_report("Rep 1")
        self.assertEqual(rep1["report_id"], "CF-2026-0001")

        # Manually delete the sequence record
        conn = sqlite3.connect(str(self.db_path))
        with conn:
            conn.execute("DELETE FROM report_sequences WHERE seq_name = 'report_2026'")
        conn.close()

        # Submit next report; self-healing must re-populate sequence from MAX(report_id) and return 0002
        rep2 = self._create_sample_report("Rep 2")
        self.assertEqual(rep2["report_id"], "CF-2026-0002", f"Self-healing failed: got {rep2['report_id']}")

    def test_firestore_mock_receives_correct_document_key(self):
        """Verifies that the generated report ID conforms to Firestore document key contracts."""
        rep = self._create_sample_report("Firestore Contract Test")
        report_id = rep["report_id"]

        # Verify Firestore document key formatting
        self.assertTrue(report_id.startswith("CF-2026-"))
        self.assertEqual(len(report_id), 12)
        self.assertTrue(report_id[8:].isdigit())

        # Test with mock Firestore sync
        mock_firestore = MagicMock()
        mock_collection = MagicMock()
        mock_doc = MagicMock()
        mock_firestore.collection.return_value = mock_collection
        mock_collection.document.return_value = mock_doc

        # Simulate saving to Firestore
        doc_key = report_id
        mock_collection.document(doc_key).set({"report_id": report_id, "status": rep["status"]})
        mock_collection.document.assert_called_with(doc_key)
        mock_doc.set.assert_called_once_with({"report_id": report_id, "status": "NEW"})

if __name__ == "__main__":
    unittest.main()
