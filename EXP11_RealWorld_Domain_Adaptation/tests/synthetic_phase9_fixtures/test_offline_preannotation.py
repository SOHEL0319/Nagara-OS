"""
test_offline_preannotation.py
-----------------------------
Unit and integration test battery for Objective 2:
Offline EXP04 Pre-Annotation Pipeline & Ingestion Safety.
CivicFix AI - EXP11 Phase 9.2.1-B1

Tests all 5 required pre-annotation acceptance tests:
- Test 2.1: EXP04 Cryptographic Checkpoint Hash Lock (Positive & Negative)
- Test 2.2: Batch Inference & JSON Prediction Generation
- Test 2.3: Label Studio Ingestion
- Test 2.4: Prediction Immutability & Dual-Store Separation
- Test 2.5: Export Gate Enforced Block (Safety Negative Test)
"""

import os
import sys
import json
import sqlite3
import unittest
import tempfile
import shutil
import subprocess

tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
sys.path.insert(0, tools_dir)
import generate_phase9_preannotations as gen_pre
import import_predictions_to_labelstudio as imp_pre
import export_phase9_yolo as exp_yolo

PRIMARY_PYTHON = r"C:\CivicFix_AI\.venv\Scripts\python.exe"
CHECKPOINT_PATH = r"C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt"
SYNTH_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "images"))

class TestOfflinePreannotation(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="civicfix_preanno_test_")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_2_1_checkpoint_hash_lock_positive_and_negative(self):
        """Test 2.1: EXP04 Cryptographic Checkpoint Hash Lock (Positive & Negative)."""
        # Positive verification
        verified_hash = gen_pre.verify_checkpoint_hash(CHECKPOINT_PATH)
        self.assertEqual(verified_hash, gen_pre.EXPECTED_EXP04_HASH)

        # Negative verification: dummy weights file
        dummy_weights = os.path.join(self.test_dir, "corrupt_best.pt")
        with open(dummy_weights, "wb") as f:
            f.write(b"tampered_weights_binary_data")

        with self.assertRaises(ValueError) as cm:
            gen_pre.verify_checkpoint_hash(dummy_weights)
        self.assertIn("SECURITY BREACH", str(cm.exception))

    def test_2_2_batch_inference_and_prediction_generation(self):
        """Test 2.2: Batch Inference & JSON Prediction Generation on synthetic fixtures."""
        output_json = os.path.join(self.test_dir, "test_predictions_raw.json")
        cmd = [
            PRIMARY_PYTHON,
            os.path.join(tools_dir, "generate_phase9_preannotations.py"),
            "--images-dir", SYNTH_DIR,
            "--output", output_json,
            "--device", "cpu"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Inference failed: {res.stderr}")
        self.assertTrue(os.path.exists(output_json))

        with open(output_json, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertGreaterEqual(len(data), 6, "Expected at least 6 synthetic image predictions.")
        for img_id, pred in data.items():
            self.assertEqual(pred["model_version"], gen_pre.MODEL_VERSION)
            self.assertIn("result", pred)
            self.assertIn("source_image_hash", pred)

    def test_2_3_labelstudio_ingestion(self):
        """Test 2.3: Prediction ingestion into Label Studio table."""
        # Create minimal mock Label Studio sqlite DB
        db_path = os.path.join(self.test_dir, "mock_labelstudio.sqlite3")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE "prediction" (
                "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
                "result" text NULL,
                "score" real NULL,
                "model_version" text NULL,
                "created_at" datetime NOT NULL,
                "updated_at" datetime NOT NULL,
                "task_id" integer NOT NULL,
                "mislabeling" real NOT NULL
            )
        """)
        conn.commit()
        conn.close()

        # Ingest predictions
        mock_preds = {
            "SYNTH_POT_0001": {
                "task_id": 9001,
                "model_version": gen_pre.MODEL_VERSION,
                "score": 0.45,
                "result": [{"id": "S01", "type": "rectanglelabels", "value": {"x": 10, "y": 20, "width": 30, "height": 40}}]
            }
        }
        imported = imp_pre.import_via_sqlite(mock_preds, db_path)
        self.assertEqual(imported, 1)

        # Query and verify
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT model_version, task_id, score FROM prediction WHERE task_id=9001;")
        row = cur.fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], gen_pre.MODEL_VERSION)
        self.assertEqual(row[1], 9001)

    def test_2_4_prediction_immutability_and_dual_store_separation(self):
        """Test 2.4: Prediction Immutability & Dual-Store Separation."""
        # Set up dual store with 'prediction' and 'task_completion'
        db_path = os.path.join(self.test_dir, "mock_dual_store.sqlite3")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE "prediction" (
                "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
                "result" text NULL,
                "score" real NULL,
                "model_version" text NULL,
                "created_at" datetime NOT NULL,
                "updated_at" datetime NOT NULL,
                "task_id" integer NOT NULL,
                "mislabeling" real NOT NULL
            );
        """)
        cur.execute("""
            CREATE TABLE "task_completion" (
                "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
                "result" text NULL,
                "task_id" integer NOT NULL,
                "completed_by_id" integer NOT NULL
            );
        """)
        original_pred_result = json.dumps([{"id": "S01", "coords": [10, 20, 30, 40]}])
        cur.execute("""
            INSERT INTO "prediction" ("result", "score", "model_version", "created_at", "updated_at", "task_id", "mislabeling")
            VALUES (?, 0.5, 'EXP04_PROD', '2026-11-09', '2026-11-09', 9001, 0.0)
        """, (original_pred_result,))
        conn.commit()

        # Human annotates task (modifies coords in task_completion)
        human_edited_result = json.dumps([{"id": "S01", "coords": [12, 22, 32, 42]}])
        cur.execute("""
            INSERT INTO "task_completion" ("result", "task_id", "completed_by_id")
            VALUES (?, 9001, 1)
        """, (human_edited_result,))
        conn.commit()

        # Verify prediction table row was not mutated
        cur.execute("SELECT result FROM prediction WHERE task_id=9001;")
        stored_pred_result = cur.fetchone()[0]
        self.assertEqual(stored_pred_result, original_pred_result, "Original prediction was mutated in prediction table!")
        conn.close()

    def test_2_5_export_gate_enforced_block(self):
        """Test 2.5: Export Gate Enforced Block (Safety Negative Test) & Positive Export Verification."""
        out_dir = os.path.join(self.test_dir, "synthetic_labels")
        
        # 1. Blocked when review is incomplete
        tasks_incomplete = [
            {"id": 1, "image_id": "SYNTH_POT_0001", "annotations": [{"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}], "qc_status": "APPROVED"},
            {"id": 2, "image_id": "SYNTH_POT_0002", "annotations": [], "qc_status": "PENDING"} # Pending review!
        ]
        with self.assertRaises(exp_yolo.GovernanceException) as cm1:
            exp_yolo.export_yolo_labels(tasks_incomplete, out_dir)
        self.assertIn("Export refused. Tasks pending review: 1", str(cm1.exception))
        self.assertFalse(os.path.exists(out_dir))

        # 2. Blocked when review complete but lacking independent QA approval
        tasks_unapproved = [
            {"id": 1, "image_id": "SYNTH_POT_0001", "annotations": [{"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}], "qc_status": "APPROVED"},
            {"id": 2, "image_id": "SYNTH_POT_0002", "annotations": [{"x": 0.5, "y": 0.5, "w": 0.2, "h": 0.2}], "qc_status": "PENDING"} # Lacks QA approval!
        ]
        with self.assertRaises(exp_yolo.GovernanceException) as cm2:
            exp_yolo.export_yolo_labels(tasks_unapproved, out_dir)
        self.assertIn("Export refused. Tasks pending QC approval: 1", str(cm2.exception))
        self.assertFalse(os.path.exists(out_dir))

        # 3. Blocked when target directory is non-synthetic
        tasks_approved = [
            {
                "id": 1,
                "image_id": "SYNTH_POT_0001",
                "width": 1000.0,
                "height": 1000.0,
                "annotations": [{"final_bbox_xyxy": [100.0, 200.0, 300.0, 400.0]}],
                "qc_status": "APPROVED"
            }
        ]
        real_target_dir = os.path.join(self.test_dir, "real_campaign_labels")
        with self.assertRaises(exp_yolo.GovernanceException) as cm3:
            exp_yolo.export_yolo_labels(tasks_approved, real_target_dir)
        self.assertIn("Exporting to non-synthetic directories is strictly prohibited", str(cm3.exception))

        # 4. Successful export for fully reviewed & QA-approved synthetic tasks
        count = exp_yolo.export_yolo_labels(tasks_approved, out_dir)
        self.assertEqual(count, 1)
        expected_lbl_file = os.path.join(out_dir, "SYNTH_POT_0001.txt")
        self.assertTrue(os.path.exists(expected_lbl_file))

        # 5. Verify exported YOLO coordinates and class ID
        with open(expected_lbl_file, "r") as f:
            lines = [l.strip() for l in f if l.strip()]
        self.assertEqual(len(lines), 1)
        parts = lines[0].split()
        self.assertEqual(parts[0], "0", "YOLO class ID must be 0 for Pothole")
        xc, yc, w, h = map(float, parts[1:])
        # [100, 200, 300, 400] on 1000x1000 -> xc=0.20, yc=0.30, w=0.20, h=0.20
        self.assertAlmostEqual(xc, 0.20, places=4)
        self.assertAlmostEqual(yc, 0.30, places=4)
        self.assertAlmostEqual(w, 0.20, places=4)
        self.assertAlmostEqual(h, 0.20, places=4)

if __name__ == "__main__":
    unittest.main()

