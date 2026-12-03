"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
MASTER AUTOMATED TEST RUNNER (ISOLATED TEST DATABASE)
"""

import unittest
import os
import sys
import time
from pathlib import Path

# Add C6 root to sys.path
C6_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(C6_ROOT))

from configs.c6_config import TEST_DATABASE_PATH, DEFAULT_C6_DATABASE_PATH

# Enforce isolated test database for all tests
os.environ["C6_DATABASE_PATH"] = str(TEST_DATABASE_PATH)

from database.c6_qa_database import init_database


def cleanup_test_database():
    """Removes temporary test database files."""
    if TEST_DATABASE_PATH.exists():
        for ext in ['', '-wal', '-shm']:
            p = Path(str(TEST_DATABASE_PATH) + ext)
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass


def run_all_c6_tests():
    print("=" * 70)
    print("CIVICFIX AI — EXP11 PHASE 9.2.1-C6 INDEPENDENT QA TEST SUITE")
    print(f"Isolated Test Database: {TEST_DATABASE_PATH}")
    print(f"Pristine Real Database: {DEFAULT_C6_DATABASE_PATH}")
    print("=" * 70)

    # Initialize isolated test database
    cleanup_test_database()
    init_database(TEST_DATABASE_PATH)

    test_loader = unittest.TestLoader()
    test_suite = test_loader.discover(start_dir=str(C6_ROOT / "tests"), pattern="test_c6_*.py")

    start_time = time.time()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)
    duration = time.time() - start_time

    # Cleanup test database after run
    cleanup_test_database()

    print("\n" + "=" * 70)
    print("TEST EXECUTION SUMMARY:")
    print(f"  Tests Executed: {result.testsRun}")
    print(f"  Passed:         {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"  Failures:       {len(result.failures)}")
    print(f"  Errors:         {len(result.errors)}")
    print(f"  Duration:       {duration:.2f} seconds")
    print(f"  Status:         {'SUCCESS' if result.wasSuccessful() else 'FAILED'}")
    print("=" * 70)

    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_all_c6_tests()
    sys.exit(0 if success else 1)
