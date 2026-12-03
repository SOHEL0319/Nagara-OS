"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TEST SUITE: READ-ONLY C5 DATA SERVICE INTEGRITY
"""

import unittest
import sqlite3
import sys
from pathlib import Path

# Add C6 root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.services.c5_reader import (
    get_all_c5_tasks,
    get_c5_task_by_id,
    verify_c5_baseline,
    get_c5_readonly_connection
)
from configs.c6_config import BASELINE_TASK_COUNT, BASELINE_BOX_COUNT


class TestC5Reader(unittest.TestCase):
    def test_c5_readonly_enforcement(self):
        """Verify that mutations raise sqlite3.OperationalError due to ?mode=ro."""
        with get_c5_readonly_connection() as conn:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("UPDATE task SET project_id = 999 WHERE id = 1")

    def test_c5_baseline_invariants(self):
        """Verify 85 tasks, 163 boxes, 23 Queue A, 62 Queue B."""
        inv = verify_c5_baseline()
        self.assertTrue(inv["all_passed"], f"Baseline invariants failed: {inv}")
        self.assertEqual(inv["total_tasks"], BASELINE_TASK_COUNT)
        self.assertEqual(inv["total_boxes"], BASELINE_BOX_COUNT)
        self.assertEqual(inv["queue_a_tasks"], 23)
        self.assertEqual(inv["queue_b_tasks"], 62)

    def test_get_c5_task_by_id(self):
        task = get_c5_task_by_id(1)
        self.assertIsNotNone(task)
        self.assertEqual(task["task_id"], 1)
        self.assertEqual(task["candidate_id"], "EXP11_PUB_RAD_POT_0003")
        self.assertEqual(task["queue"], "Queue B")
        self.assertEqual(task["box_count"], 2)
        self.assertEqual(len(task["boxes"]), 2)
        # Verify box coordinate conversions
        b0 = task["boxes"][0]
        self.assertIn("x_percent", b0)
        self.assertIn("x_px", b0)
        self.assertAlmostEqual(b0["x_px"], (b0["x_percent"] / 100.0) * 3000, places=1)


if __name__ == "__main__":
    unittest.main()

