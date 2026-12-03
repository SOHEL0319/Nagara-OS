"""
test_audit_synchronization.py
------------------------------
Unit and integration test battery for Objective 1:
Differential Box-Level Audit Synchronization Engine.
CivicFix AI - EXP11 Phase 9.2.1-B1

Tests all 14 required synthetic audit cases:
1. Box creation
2. Coordinate modification
3. Class modification
4. Box deletion
5. Explicit human verification
6. Multiple boxes in one image
7. Similar overlapping boxes
8. Ambiguous IoU matching
9. Duplicate synchronization (idempotency)
10. Interrupted write recovery
11. Hash-chain integrity
12. Tampering detection
13. Repeated task synchronization
14. Original prediction immutability
"""

import os
import sys
import json
import unittest
import tempfile
import shutil

tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
sys.path.insert(0, tools_dir)
from sync_box_audit_ledger import BoxAuditEngine, compute_iou

class TestAuditSynchronization(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="civicfix_audit_test_")
        self.ledger_json = os.path.join(self.test_dir, "test_ledger.json")
        self.ledger_csv = os.path.join(self.test_dir, "test_ledger.csv")
        self.engine = BoxAuditEngine(self.ledger_json, self.ledger_csv)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_case_01_box_creation(self):
        """Case 1: Novel manual box creation without AI proposal."""
        human_boxes = [{
            "id": "SYNTH_0002_H01",
            "box_id": "SYNTH_0002_H01",
            "absolute_coords": [150.0, 200.0, 280.0, 320.0],
            "box_origin": "HUMAN_MANUAL"
        }]
        events = self.engine.generate_events_for_task(
            task_id=9002,
            image_id="SYNTH_POT_0002",
            source_image_hash="a" * 64,
            baseline_boxes=[],
            current_boxes=human_boxes,
            reviewer_id="rev_01"
        )
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["event_type"], "BOX_CREATED")
        self.assertEqual(ev["action_taken"], "MANUALLY_CREATED")
        self.assertIsNone(ev["initial_bbox_xyxy"])
        self.assertEqual(ev["final_bbox_xyxy"], [150.0, 200.0, 280.0, 320.0])
        self.assertIsNone(ev["iou_ai_vs_final"])

    def test_case_02_coordinate_modification(self):
        """Case 2: Geometric adjustment of AI proposed box."""
        base_boxes = [{
            "id": "SYNTH_0001_S01",
            "box_id": "SYNTH_0001_S01",
            "absolute_coords": [186.0, 280.0, 348.0, 456.0],
            "score": 0.185,
            "box_origin": "AI_SUGGESTION"
        }]
        human_boxes = [{
            "id": "SYNTH_0001_S01",
            "box_id": "SYNTH_0001_S01",
            "absolute_coords": [200.0, 300.0, 350.0, 450.0]
        }]
        events = self.engine.generate_events_for_task(
            task_id=9001,
            image_id="SYNTH_POT_0001",
            source_image_hash="b" * 64,
            baseline_boxes=base_boxes,
            current_boxes=human_boxes,
            reviewer_id="rev_01"
        )
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["event_type"], "BOX_MODIFIED")
        self.assertEqual(ev["action_taken"], "CORRECTED_GEOMETRY")
        self.assertEqual(ev["initial_bbox_xyxy"], [186.0, 280.0, 348.0, 456.0])
        self.assertEqual(ev["final_bbox_xyxy"], [200.0, 300.0, 350.0, 450.0])
        self.assertGreater(ev["iou_ai_vs_final"], 0.70)

    def test_case_03_class_modification(self):
        """Case 3: Attribute or class modification."""
        base_boxes = [{
            "id": "BOX_CLS_01",
            "box_id": "BOX_CLS_01",
            "absolute_coords": [100.0, 100.0, 200.0, 200.0],
            "score": 0.35,
            "box_origin": "AI_SUGGESTION"
        }]
        human_boxes = [{
            "id": "BOX_CLS_01",
            "box_id": "BOX_CLS_01",
            "absolute_coords": [100.0, 100.0, 200.0, 200.0] # unchanged coords
        }]
        # Without explicit verification, non-verified match generates event
        events = self.engine.generate_events_for_task(
            task_id=9003,
            image_id="SYNTH_POT_0003_MULTI",
            source_image_hash="c" * 64,
            baseline_boxes=base_boxes,
            current_boxes=human_boxes,
            reviewer_id="rev_01",
            action_notes_by_box={"BOX_CLS_01": "Reclassified defect category."}
        )
        self.assertEqual(len(events), 1)
        self.assertIn("Reclassified", events[0]["action_notes"])

    def test_case_04_box_deletion(self):
        """Case 4: Rejection and deletion of false-alarm proposal."""
        base_boxes = [{
            "id": "SYNTH_0005_S01",
            "box_id": "SYNTH_0005_S01",
            "absolute_coords": [400.0, 500.0, 500.0, 600.0],
            "score": 0.12,
            "box_origin": "AI_SUGGESTION"
        }]
        events = self.engine.generate_events_for_task(
            task_id=9005,
            image_id="SYNTH_POT_0005_INFRA",
            source_image_hash="d" * 64,
            baseline_boxes=base_boxes,
            current_boxes=[],
            reviewer_id="rev_02",
            action_notes_by_box={"SYNTH_0005_S01": "EXCLUDED_PER_DECISION_D-02 (storm drain)."}
        )
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["event_type"], "BOX_DELETED")
        self.assertEqual(ev["action_taken"], "DELETED_FALSE_POSITIVE")
        self.assertIsNone(ev["final_bbox_xyxy"])
        self.assertIn("DECISION_D-02", ev["action_notes"])

    def test_case_05_explicit_human_verification(self):
        """Case 5: Explicit human verification creates BOX_VERIFIED."""
        base_boxes = [{
            "id": "SYNTH_0006_S01",
            "box_id": "SYNTH_0006_S01",
            "absolute_coords": [250.0, 300.0, 400.0, 450.0],
            "score": 0.85,
            "box_origin": "AI_SUGGESTION"
        }]
        human_boxes = [{
            "id": "SYNTH_0006_S01",
            "box_id": "SYNTH_0006_S01",
            "absolute_coords": [250.0, 300.0, 400.0, 450.0]
        }]
        # Explicit signal provided
        events = self.engine.generate_events_for_task(
            task_id=9006,
            image_id="SYNTH_POT_0006_AUTOSAVE",
            source_image_hash="e" * 64,
            baseline_boxes=base_boxes,
            current_boxes=human_boxes,
            reviewer_id="rev_03",
            explicit_verification_signals={"SYNTH_0006_S01": True}
        )
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["event_type"], "BOX_VERIFIED")
        self.assertEqual(ev["action_taken"], "ACCEPTED_AS_IS")
        self.assertEqual(ev["iou_ai_vs_final"], 1.0)
        self.assertEqual(ev["qc_status"], "APPROVED")

    def test_case_06_multiple_boxes_in_one_image(self):
        """Case 6: Handling multiple distinct boxes on a single task."""
        base_boxes = [
            {"id": "B01", "box_id": "B01", "absolute_coords": [10.0, 10.0, 50.0, 50.0], "score": 0.2},
            {"id": "B02", "box_id": "B02", "absolute_coords": [100.0, 100.0, 200.0, 200.0], "score": 0.3}
        ]
        human_boxes = [
            {"id": "B01", "box_id": "B01", "absolute_coords": [12.0, 12.0, 52.0, 52.0]},
            {"id": "B02", "box_id": "B02", "absolute_coords": [100.0, 100.0, 200.0, 200.0]},
            {"id": "H03", "box_id": "H03", "absolute_coords": [300.0, 300.0, 400.0, 400.0]}
        ]
        events = self.engine.generate_events_for_task(
            task_id=9003,
            image_id="SYNTH_POT_0003_MULTI",
            source_image_hash="f" * 64,
            baseline_boxes=base_boxes,
            current_boxes=human_boxes,
            reviewer_id="rev_01",
            explicit_verification_signals={"B02": True}
        )
        self.assertEqual(len(events), 3)
        actions = {e["box_id"]: e["action_taken"] for e in events}
        self.assertEqual(actions["B01"], "CORRECTED_GEOMETRY")
        self.assertEqual(actions["B02"], "ACCEPTED_AS_IS")
        self.assertEqual(actions["H03"], "MANUALLY_CREATED")

    def test_case_07_and_08_overlapping_and_ambiguous_matching(self):
        """Case 7 & 8: Ambiguous IoU matching detection without stable ID."""
        # Two baseline boxes close to each other without stable IDs
        base_boxes = [
            {"id": None, "absolute_coords": [100.0, 100.0, 200.0, 200.0], "score": 0.2},
            {"id": None, "absolute_coords": [105.0, 105.0, 205.0, 205.0], "score": 0.22}
        ]
        # One human box overlapping both almost equally
        human_boxes = [
            {"id": "H_AMBIG", "absolute_coords": [102.0, 102.0, 202.0, 202.0]}
        ]
        matches, un_base, un_human = self.engine.match_boxes(base_boxes, human_boxes)
        self.assertEqual(len(matches), 1)
        base, human, iou, is_ambiguous = matches[0]
        self.assertTrue(is_ambiguous, "Expected ambiguous flag when overlapping boxes have nearly identical IoU.")

    def test_case_09_duplicate_synchronization_idempotency(self):
        """Case 9: Re-running synchronization on unchanged state produces 0 duplicates."""
        base_boxes = [{"id": "B01", "box_id": "B01", "absolute_coords": [10.0, 10.0, 50.0, 50.0], "score": 0.2}]
        human_boxes = [{"id": "B01", "box_id": "B01", "absolute_coords": [12.0, 12.0, 52.0, 52.0]}]
        
        # Run 1
        evs1 = self.engine.generate_events_for_task(
            task_id=9010, image_id="IMG1", source_image_hash="1"*64,
            baseline_boxes=base_boxes, current_boxes=human_boxes,
            reviewer_id="rev1", review_timestamp_utc="2026-11-09T10:00:00Z"
        )
        self.assertEqual(len(evs1), 1)
        self.engine.commit_ledger()

        # Run 2 with identical commit timestamp
        evs2 = self.engine.generate_events_for_task(
            task_id=9010, image_id="IMG1", source_image_hash="1"*64,
            baseline_boxes=base_boxes, current_boxes=human_boxes,
            reviewer_id="rev1", review_timestamp_utc="2026-11-09T10:00:00Z"
        )
        self.assertEqual(len(evs2), 0, "Idempotent run should generate 0 new events.")
        self.assertEqual(len(self.engine.records), 1)

    def test_case_10_interrupted_write_recovery(self):
        """Case 10: Interrupted write recovery using atomic os.replace semantics."""
        # Create valid initial ledger
        self.engine.generate_events_for_task(
            task_id=9020, image_id="IMG2", source_image_hash="2"*64,
            baseline_boxes=[], current_boxes=[{"id": "B1", "box_id": "B1", "absolute_coords": [1,2,3,4]}],
            reviewer_id="rev"
        )
        self.engine.commit_ledger()
        self.assertTrue(os.path.exists(self.ledger_json))

        # Simulate interrupted partial write by creating a corrupt .tmp file
        tmp_file = f"{self.ledger_json}.tmp"
        with open(tmp_file, "w") as f:
            f.write("{corrupt partial json...")

        # Re-instantiate engine: target file must remain intact
        new_engine = BoxAuditEngine(self.ledger_json, self.ledger_csv)
        self.assertEqual(len(new_engine.records), 1)
        valid, msg = BoxAuditEngine.verify_hash_chain(self.ledger_json)
        self.assertTrue(valid)

    def test_case_11_hash_chain_integrity(self):
        """Case 11: Cryptographic hash chain validation across 10 records."""
        for i in range(10):
            self.engine.generate_events_for_task(
                task_id=1000 + i, image_id=f"IMG_{i}", source_image_hash=f"{i:02d}"*32,
                baseline_boxes=[], current_boxes=[{"id": f"B_{i}", "box_id": f"B_{i}", "absolute_coords": [i, i, i+10, i+10]}],
                reviewer_id="rev_chain"
            )
        self.engine.commit_ledger()
        self.assertEqual(len(self.engine.records), 10)

        valid, msg = BoxAuditEngine.verify_hash_chain(self.ledger_json)
        self.assertTrue(valid, msg)

    def test_case_12_tampering_detection(self):
        """Case 12: Detects tampering if coordinates or hashes are altered in ledger file."""
        self.engine.generate_events_for_task(
            task_id=2001, image_id="IMG_T1", source_image_hash="3"*64,
            baseline_boxes=[], current_boxes=[{"id": "B1", "box_id": "B1", "absolute_coords": [10, 20, 30, 40]}],
            reviewer_id="rev"
        )
        self.engine.generate_events_for_task(
            task_id=2002, image_id="IMG_T2", source_image_hash="4"*64,
            baseline_boxes=[], current_boxes=[{"id": "B2", "box_id": "B2", "absolute_coords": [50, 60, 70, 80]}],
            reviewer_id="rev"
        )
        self.engine.commit_ledger()

        # Tamper with first record's final_bbox_xyxy
        with open(self.ledger_json, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["records"][0]["final_bbox_xyxy"] = [99.0, 99.0, 99.0, 99.0]
        with open(self.ledger_json, "w", encoding="utf-8") as f:
            json.dump(data, f)

        valid, msg = BoxAuditEngine.verify_hash_chain(self.ledger_json)
        self.assertFalse(valid)
        self.assertIn("Tampered record at index 0", msg)

    def test_case_13_repeated_task_synchronization_consecutive_edits(self):
        """Case 13: Legitimate consecutive edits on same box at different timestamps are preserved."""
        box = {"id": "B_MULTI", "box_id": "B_MULTI", "absolute_coords": [10, 10, 20, 20]}
        
        # Edit 1 at T1
        self.engine.generate_events_for_task(
            task_id=3001, image_id="IMG3", source_image_hash="5"*64,
            baseline_boxes=[], current_boxes=[box],
            reviewer_id="rev1", review_timestamp_utc="2026-11-09T10:00:00Z"
        )
        
        # Edit 2 at T2 (user adjusted box 5 minutes later)
        box_v2 = {"id": "B_MULTI", "box_id": "B_MULTI", "absolute_coords": [12, 12, 22, 22]}
        self.engine.generate_events_for_task(
            task_id=3001, image_id="IMG3", source_image_hash="5"*64,
            baseline_boxes=[box], current_boxes=[box_v2],
            reviewer_id="rev1", review_timestamp_utc="2026-11-09T10:05:00Z"
        )
        
        self.assertEqual(len(self.engine.records), 2)
        self.assertEqual(self.engine.records[0]["action_taken"], "MANUALLY_CREATED")
        self.assertEqual(self.engine.records[1]["action_taken"], "CORRECTED_GEOMETRY")

    def test_case_14_original_prediction_immutability(self):
        """Case 14: Original baseline prediction data remains completely unmodified."""
        original_prediction = {
            "id": "PRED_01",
            "box_id": "PRED_01",
            "absolute_coords": [100.0, 200.0, 300.0, 400.0],
            "score": 0.45,
            "box_origin": "AI_SUGGESTION"
        }
        original_copy = json.loads(json.dumps(original_prediction))

        human_edited = [{
            "id": "PRED_01",
            "box_id": "PRED_01",
            "absolute_coords": [105.0, 205.0, 305.0, 405.0]
        }]

        self.engine.generate_events_for_task(
            task_id=4001, image_id="IMG4", source_image_hash="6"*64,
            baseline_boxes=[original_prediction], current_boxes=human_edited,
            reviewer_id="rev"
        )
        # Verify original_prediction object was not mutated in place
        self.assertEqual(original_prediction, original_copy)

if __name__ == "__main__":
    unittest.main()

