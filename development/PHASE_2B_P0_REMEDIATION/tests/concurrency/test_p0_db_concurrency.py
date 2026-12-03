"""
CivicFix AI — Phase 2B Synthetic Validation Suite
Concurrency & Sequence Stress Tests (P0-DB-01)
Tests 50 and 100 simultaneous submissions, ID uniqueness, sequence contiguity, and repeated concurrency.
Strictly isolated: Uses temporary databases, zero access to production storage.
"""

import concurrent.futures
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest

# Ensure tests import from isolated development workspace
DEV_ROOT = Path(__file__).resolve().parent.parent.parent
import sys
if str(DEV_ROOT) not in sys.path:
    sys.path.insert(0, str(DEV_ROOT))

from source.database import DatabaseManager

class TestP0DBConcurrency(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="civicfix_test_concurrency_")
        self.db_path = Path(self.temp_dir) / "test_civicfix.db"
        
        # Mandatory safety assertion: Never touch production database
        assert "storage" not in str(self.db_path).lower() or "temp" in str(self.db_path).lower(), \
            f"CRITICAL SAFETY VIOLATION: Database path points to production: {self.db_path}"
        
        self.db = DatabaseManager(self.db_path)

    def tearDown(self):
        if hasattr(self, "temp_dir") and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _submit_worker(self, worker_id: int):
        try:
            res = self.db.create_report(
                issue_type="pothole",
                confidence=0.92,
                reliability="HIGH",
                estimated_severity="HIGH",
                image_path=f"/fake/path/worker_{worker_id}.jpg",
                latitude=18.5204 + (worker_id * 0.0001),
                longitude=73.8567 + (worker_id * 0.0001),
                location_source="DEVICE_GPS",
                location_verified=True,
                notes=f"Concurrent submission worker {worker_id}"
            )
            return {"worker_id": worker_id, "success": True, "report": res}
        except Exception as e:
            return {"worker_id": worker_id, "success": False, "error": str(e)}

    def test_tc_db_01_50_simultaneous_submissions(self):
        """TC-DB-01: Verifies 50 simultaneous submissions succeed with 50 unique IDs."""
        start_time = time.perf_counter()
        workers = 50
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._submit_worker, i) for i in range(workers)]
            results = [f.result() for f in futures]
        elapsed = time.perf_counter() - start_time

        successes = [r for r in results if r["success"]]
        failures = [r for r in results if not r["success"]]
        self.assertEqual(len(failures), 0, f"Encountered {len(failures)} worker errors: {failures[:3]}")
        self.assertEqual(len(successes), workers, f"Expected {workers} successes, got {len(successes)}")

        report_ids = [r["report"]["report_id"] for r in successes]
        unique_ids = set(report_ids)
        self.assertEqual(len(unique_ids), workers, f"Duplicate IDs detected! {len(unique_ids)} unique vs {workers} total")
        self.assertLess(elapsed, 10.0, f"50 concurrent submissions took too long: {elapsed:.2f}s")

    def test_100_simultaneous_submissions(self):
        """Expanded: Verifies 100 simultaneous submissions succeed with 100% unique IDs."""
        start_time = time.perf_counter()
        workers = 100
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._submit_worker, i) for i in range(workers)]
            results = [f.result() for f in futures]
        elapsed = time.perf_counter() - start_time

        successes = [r for r in results if r["success"]]
        self.assertEqual(len(successes), workers, f"Expected {workers} successes, got {len(successes)}")

        report_ids = [r["report"]["report_id"] for r in successes]
        unique_ids = set(report_ids)
        self.assertEqual(len(unique_ids), workers, "Duplicate IDs found under 100 concurrent submissions!")

        # Verify ID format CF-2026-XXXX
        for rid in report_ids:
            self.assertTrue(rid.startswith("CF-2026-"), f"Invalid ID prefix: {rid}")
            suffix = rid[8:]
            self.assertTrue(suffix.isdigit(), f"Non-numeric ID suffix: {suffix}")

    def test_sequence_contiguity_no_missing_identifiers(self):
        """Verifies sequence allocation produces strictly contiguous numbers with no gaps."""
        workers = 30
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._submit_worker, i) for i in range(workers)]
            results = [f.result() for f in futures]

        report_ids = [r["report"]["report_id"] for r in results if r["success"]]
        sequence_nums = sorted([int(rid[8:]) for rid in report_ids])
        
        # Verify strictly contiguous range from 1 to 30
        expected = list(range(1, workers + 1))
        self.assertEqual(sequence_nums, expected, f"Sequence gap or mismatch detected: {sequence_nums}")

    def test_repeated_concurrent_sequence_allocation(self):
        """Verifies repeated multi-wave concurrent sequence allocation across 5 waves of 20 workers."""
        total_created = 0
        all_ids = []
        waves = 5
        workers_per_wave = 20

        for wave in range(waves):
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers_per_wave) as executor:
                futures = [executor.submit(self._submit_worker, total_created + i) for i in range(workers_per_wave)]
                results = [f.result() for f in futures]
            
            wave_ids = [r["report"]["report_id"] for r in results if r["success"]]
            self.assertEqual(len(wave_ids), workers_per_wave)
            all_ids.extend(wave_ids)
            total_created += workers_per_wave

        self.assertEqual(len(all_ids), waves * workers_per_wave)
        self.assertEqual(len(set(all_ids)), waves * workers_per_wave, "Duplicate IDs across waves!")
        seq_nums = sorted([int(rid[8:]) for rid in all_ids])
        self.assertEqual(seq_nums, list(range(1, (waves * workers_per_wave) + 1)))

if __name__ == "__main__":
    unittest.main()

