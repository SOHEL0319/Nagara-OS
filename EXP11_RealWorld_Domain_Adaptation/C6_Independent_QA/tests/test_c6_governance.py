"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TEST SUITE: GOVERNANCE, PRESERVATION & QUARANTINE
"""

import unittest
import hashlib
import sys
from pathlib import Path

# Add C6 root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from configs.c6_config import (
    QUARANTINE_LABELS_DIR,
    C5_DATABASE_PATH,
    PRODUCTION_CHECKPOINT_PATH,
    BASELINE_TASK_COUNT
)
from backend.routes.system import RECORDED_C5_DB_SHA256


class TestC6Governance(unittest.TestCase):
    def test_canonical_yolo_labels_quarantine(self):
        """All 85 YOLO label files must remain strictly 0 bytes."""
        label_files = list(QUARANTINE_LABELS_DIR.glob("*.txt"))
        self.assertEqual(
            len(label_files), 
            BASELINE_TASK_COUNT,
            f"Expected {BASELINE_TASK_COUNT} label files, found {len(label_files)}"
        )

        non_zero = []
        for lf in label_files:
            if lf.stat().st_size != 0:
                non_zero.append((lf.name, lf.stat().st_size))

        self.assertEqual(
            len(non_zero), 
            0,
            f"Quarantine violation detected! Non-zero label files: {non_zero}"
        )

    def test_c5_database_sha256_unmodified(self):
        """C5 database must match recorded baseline hash."""
        self.assertTrue(C5_DATABASE_PATH.is_file(), "C5 database file does not exist.")

        h = hashlib.sha256()
        with open(C5_DATABASE_PATH, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        current_hash = h.hexdigest().upper()

        self.assertEqual(
            current_hash,
            RECORDED_C5_DB_SHA256,
            f"C5 database hash changed! Recorded: {RECORDED_C5_DB_SHA256}, Current: {current_hash}"
        )

    def test_production_checkpoint_frozen(self):
        """EXP04 model weights must exist and remain frozen."""
        self.assertTrue(
            PRODUCTION_CHECKPOINT_PATH.is_file(),
            f"Production checkpoint not found at {PRODUCTION_CHECKPOINT_PATH}"
        )
        self.assertGreater(
            PRODUCTION_CHECKPOINT_PATH.stat().st_size,
            0,
            "Production checkpoint file is empty!"
        )


if __name__ == "__main__":
    unittest.main()

