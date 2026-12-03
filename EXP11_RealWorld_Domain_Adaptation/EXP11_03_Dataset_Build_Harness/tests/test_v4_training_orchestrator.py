"""
CivicFix AI — EXP11-03 V4 Training Orchestrator Test Suite
Isolated synthetic tests verifying all 11 mandatory pre-training gates, dry-run execution,
checkpoint protection, state resumption, and sandbox isolation.
"""

import sys
import os
import json
import shutil
import hashlib
import unittest
from pathlib import Path
from typing import Dict, Any

from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.config import (
    REPO_ROOT,
    HARNESS_ROOT,
    REPORTS_DIR
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core import (
    V4TrainingOrchestrator,
    PreTrainingGatesValidator,
    TrainingRunState,
    GateStatus
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.safety_guard import (
    SafetyGuard,
    SafetyViolationError
)

EXP04_PRODUCTION_CHECKPOINT = REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
EXPECTED_EXP04_SHA256 = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()


class TestV4TrainingOrchestrator(unittest.TestCase):
    """Synthetic test suite for V4 Training Orchestration & Gate Validation."""

    @classmethod
    def setUpClass(cls):
        # Verify EXP04 checkpoint baseline before any tests execute
        assert EXP04_PRODUCTION_CHECKPOINT.is_file(), "Production checkpoint missing"
        actual_hash = compute_sha256(EXP04_PRODUCTION_CHECKPOINT)
        assert actual_hash == EXPECTED_EXP04_SHA256, f"Baseline hash mutated before tests: {actual_hash}"

    def setUp(self):
        self.test_dir = HARNESS_ROOT / "temp_orchestrator_tests"
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)
        self.test_dir.mkdir(parents=True, exist_ok=True)

        self.safety_guard = SafetyGuard(HARNESS_ROOT)
        self.orchestrator = V4TrainingOrchestrator(
            repo_root=REPO_ROOT,
            harness_root=HARNESS_ROOT,
            safety_guard=self.safety_guard
        )

        # Baseline valid config
        self.valid_config = {
            "metadata": {
                "experiment_name": "CivicFix_Enhanced_EXP11_V4_Transfer",
                "framework": "Ultralytics_YOLOv8",
                "model_architecture": "YOLO26n"
            },
            "model": {
                "starting_weights": str(EXP04_PRODUCTION_CHECKPOINT).replace("\\", "/"),
                "expected_weights_sha256": EXPECTED_EXP04_SHA256,
                "nc": 2,
                "names": {0: "pothole", 1: "garbage_overflow"}
            },
            "hardware": {
                "device": 0,
                "workers": 2,
                "amp": True,
                "deterministic": True,
                "seed": 42
            },
            "training": {
                "epochs": 50,
                "patience": 15,
                "save": True,
                "project": "models",
                "name": "CivicFix_Enhanced_EXP11_V4_Transfer"
            },
            "conservative_profile": {
                "batch": 8,
                "imgsz": 640,
                "optimizer": "AdamW",
                "lr0": 0.002,
                "lrf": 0.01,
                "weight_decay": 0.0005,
                "close_mosaic": 10
            },
            "performance_profile": {
                "batch": 16,
                "imgsz": 640,
                "optimizer": "SGD",
                "lr0": 0.005,
                "lrf": 0.01,
                "weight_decay": 0.0005,
                "close_mosaic": 10
            }
        }

    def tearDown(self):
        # Clean up temporary test artifacts
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

        # Verify EXP04 checkpoint baseline after every test
        actual_hash = compute_sha256(EXP04_PRODUCTION_CHECKPOINT)
        self.assertEqual(actual_hash, EXPECTED_EXP04_SHA256, "EXP04 modified during test execution!")

    # ----------------------------------------------------
    # TEST 1: VALID CONFIGURATION
    # ----------------------------------------------------
    def test_01_valid_configuration(self):
        """Verifies that a valid training configuration loads and passes validation."""
        config = self.orchestrator.load_and_validate_config(self.valid_config)
        self.assertEqual(config["model"]["nc"], 2)
        self.assertEqual(config["conservative_profile"]["batch"], 8)
        self.assertEqual(self.orchestrator.state, TrainingRunState.INITIALIZED)

        # Also test loading from file
        cfg_file = self.test_dir / "valid_cfg.yaml"
        import yaml
        with open(cfg_file, "w", encoding="utf-8") as f:
            yaml.dump(self.valid_config, f)
        loaded = self.orchestrator.load_and_validate_config(cfg_file)
        self.assertEqual(loaded["model"]["names"][0], "pothole")

    # ----------------------------------------------------
    # TEST 2: INVALID CONFIGURATION
    # ----------------------------------------------------
    def test_02_invalid_configuration(self):
        """Verifies that malformed or incomplete configurations are rejected."""
        # Missing required section
        bad_config_1 = {"model": {}}
        with self.assertRaises(ValueError):
            self.orchestrator.load_and_validate_config(bad_config_1)

        # Missing profiles
        bad_config_2 = {
            "model": {"nc": 2},
            "hardware": {"workers": 2},
            "training": {"epochs": 10}
        }
        with self.assertRaises(ValueError):
            self.orchestrator.load_and_validate_config(bad_config_2)

        # Unsupported input type
        with self.assertRaises(TypeError):
            self.orchestrator.load_and_validate_config(12345)

        # Missing configuration file
        with self.assertRaises(FileNotFoundError):
            self.orchestrator.load_and_validate_config("non_existent_config.yaml")

    # ----------------------------------------------------
    # TEST 3: MISSING DATASET BLOCKS GATE
    # ----------------------------------------------------
    def test_03_missing_dataset_blocks_gate(self):
        """Verifies that missing dataset manifest blocks the pre-training gate."""
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            dataset_manifest=None
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate5 = next(g for g in report.gates if g.gate_id == "GATE_05_DATASET_PROVENANCE")
        self.assertEqual(gate5.status, GateStatus.BLOCKED)
        gate8 = next(g for g in report.gates if g.gate_id == "GATE_08_NEGATIVE_IMAGE_RATIO")
        self.assertEqual(gate8.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 4: MISSING C6 APPROVAL BLOCKS GATE
    # ----------------------------------------------------
    def test_04_missing_c6_approval_blocks_gate(self):
        """Verifies that lack of C6 QA signoff blocks the pre-training gate."""
        # Test None
        report_none = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            c6_signoff_record=None
        )
        self.assertEqual(report_none.overall_decision, "GATES_BLOCKED")
        gate2_none = next(g for g in report_none.gates if g.gate_id == "GATE_02_C6_QA_SIGNOFF")
        self.assertEqual(gate2_none.status, GateStatus.BLOCKED)

        # Test pending status
        pending_record = {"status": "PENDING_REVIEW", "signoff_verified": False}
        report_pending = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            c6_signoff_record=pending_record
        )
        gate2_pending = next(g for g in report_pending.gates if g.gate_id == "GATE_02_C6_QA_SIGNOFF")
        self.assertEqual(gate2_pending.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 5: MISSING REAL-TRAINING AUTHORIZATION BLOCKS GATE
    # ----------------------------------------------------
    def test_05_missing_real_training_authorization_blocks_gate(self):
        """Verifies that missing explicit real-training authorization blocks the pre-training gate."""
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            real_training_authorization=None
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate1 = next(g for g in report.gates if g.gate_id == "GATE_01_REAL_TRAINING_AUTH")
        self.assertEqual(gate1.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 6: INVALID DATASET QUALIFICATION BLOCKS GATE
    # ----------------------------------------------------
    def test_06_invalid_dataset_qualification_blocks_gate(self):
        """Verifies that a failing dataset qualification report blocks the gate."""
        qual_failed = {"qualification_status": "REJECTED_QUALITY_GATES", "quality_score": 0.42}
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            dataset_qualification_report=qual_failed
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate4 = next(g for g in report.gates if g.gate_id == "GATE_04_DATASET_QUALIFICATION")
        self.assertEqual(gate4.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 7: INCORRECT CHECKPOINT HASH BLOCKS GATE
    # ----------------------------------------------------
    def test_07_incorrect_checkpoint_hash_blocks_gate(self):
        """Verifies that a mutated or corrupted checkpoint hash halts execution."""
        fake_ckpt = self.test_dir / "mutated_checkpoint.pt"
        fake_ckpt.write_bytes(b"CORRUPTED_CHECKPOINT_DATA")
        
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            checkpoint_path=fake_ckpt
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate9 = next(g for g in report.gates if g.gate_id == "GATE_09_EXP04_CHECKPOINT_INTEGRITY")
        self.assertEqual(gate9.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 8: GPU UNAVAILABLE BLOCKS GATE
    # ----------------------------------------------------
    def test_08_gpu_unavailable_blocks_gate(self):
        """Verifies that absence of CUDA-capable GPU acceleration blocks the gate."""
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            gpu_resource_override={"cuda_available": False}
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate11 = next(g for g in report.gates if g.gate_id == "GATE_11_GPU_HARDWARE_RESOURCES")
        self.assertEqual(gate11.status, GateStatus.BLOCKED)

    # ----------------------------------------------------
    # TEST 9: INSUFFICIENT VRAM BLOCKS GATE
    # ----------------------------------------------------
    def test_09_insufficient_vram_blocks_gate(self):
        """Verifies that insufficient VRAM (<4GB) blocks the gate."""
        report = self.orchestrator.gate_validator.evaluate_all_gates(
            config=self.valid_config,
            gpu_resource_override={"cuda_available": True, "total_vram_mb": 2048.0}
        )
        self.assertEqual(report.overall_decision, "GATES_BLOCKED")
        gate11 = next(g for g in report.gates if g.gate_id == "GATE_11_GPU_HARDWARE_RESOURCES")
        self.assertEqual(gate11.status, GateStatus.BLOCKED)
        self.assertIn("Insufficient VRAM", gate11.message)

    # ----------------------------------------------------
    # TEST 10: DRY-RUN START AND COMPLETION
    # ----------------------------------------------------
    def test_10_dry_run_start_and_completion(self):
        """Verifies full synthetic dry-run execution and artifact generation."""
        summary = self.orchestrator.execute_dry_run(
            base_output_dir=self.test_dir,
            config=self.valid_config,
            epochs=3
        )
        self.assertEqual(summary["status"], TrainingRunState.COMPLETED.value)
        self.assertEqual(summary["epochs_completed"], 3)
        self.assertTrue(summary["is_dry_run"])
        self.assertFalse(summary["real_data_accessed"])
        self.assertFalse(summary["real_weights_modified"])

        # Check created artifacts
        run_dir = Path(summary["run_directory"])
        self.assertTrue((run_dir / "reports" / "run_summary.json").is_file())
        self.assertTrue((run_dir / "checkpoints" / "best_synthetic.pt").is_file())
        self.assertTrue((run_dir / "checkpoints" / "epoch_1_synthetic.pt").is_file())
        self.assertTrue((run_dir / "checkpoints" / "epoch_3_synthetic.pt").is_file())
        self.assertTrue((run_dir / "logs" / "orchestrator.log").is_file())
        self.assertTrue((run_dir / "training_state.json").is_file())

    # ----------------------------------------------------
    # TEST 11: SIMULATED INTERRUPTION AND STATE
    # ----------------------------------------------------
    def test_11_simulated_interruption(self):
        """Verifies clean interruption at specified epoch with resumption state preserved."""
        result = self.orchestrator.execute_dry_run(
            base_output_dir=self.test_dir,
            config=self.valid_config,
            epochs=4,
            simulate_interruption=True,
            interrupt_at_epoch=2
        )
        self.assertEqual(result["status"], TrainingRunState.INTERRUPTED.value)
        self.assertEqual(result["completed_epochs"], 2)
        self.assertTrue(result["can_resume"])

        run_dir = Path(result["run_dir"])
        state_file = run_dir / "training_state.json"
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["status"], TrainingRunState.INTERRUPTED.value)
        self.assertEqual(state["last_completed_epoch"], 2)
        self.assertTrue(state["can_resume"])

    # ----------------------------------------------------
    # TEST 12: SIMULATED FAILURE AND RECOVERY
    # ----------------------------------------------------
    def test_12_simulated_failure(self):
        """Verifies safe handling and error logging during simulated failure."""
        with self.assertRaises(RuntimeError):
            self.orchestrator.execute_dry_run(
                base_output_dir=self.test_dir,
                config=self.valid_config,
                epochs=4,
                simulate_failure=True,
                fail_at_epoch=2
            )
        self.assertEqual(self.orchestrator.state, TrainingRunState.FAILED)

        # Check state file recorded failure
        run_dir = self.orchestrator.current_run_dir
        state_file = run_dir / "training_state.json"
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["status"], TrainingRunState.FAILED.value)
        self.assertIn("Simulated CUDA device loss", state["error"])

    # ----------------------------------------------------
    # TEST 13: RESUME ELIGIBILITY AND RESUMPTION
    # ----------------------------------------------------
    def test_13_resume_eligibility_and_resumption(self):
        """Verifies resuming from an interrupted dry-run completes remaining epochs."""
        # 1. Run interrupted run (epochs 1-2)
        interrupted = self.orchestrator.execute_dry_run(
            base_output_dir=self.test_dir,
            config=self.valid_config,
            epochs=4,
            simulate_interruption=True,
            interrupt_at_epoch=2
        )
        run_dir = Path(interrupted["run_dir"])

        # 2. Resume run to target 4 epochs
        resumed_summary = self.orchestrator.resume_dry_run(run_dir, target_epochs=4)
        self.assertEqual(resumed_summary["status"], TrainingRunState.COMPLETED.value)
        self.assertEqual(resumed_summary["epochs_completed"], 4)

        # Verify state updated to COMPLETED
        with open(run_dir / "training_state.json", "r", encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["status"], TrainingRunState.COMPLETED.value)
        self.assertFalse(state["can_resume"])

    # ----------------------------------------------------
    # TEST 14: OUTPUT ISOLATION
    # ----------------------------------------------------
    def test_14_output_isolation(self):
        """Verifies that attempts to create run directories outside sandbox are blocked."""
        # Attempt to create run directory under protected models directory
        outside_dir = REPO_ROOT / "models"
        with self.assertRaises(SafetyViolationError):
            self.orchestrator.setup_run_directory(outside_dir, "UNAUTHORIZED_RUN")

        # Attempt to create run directory in repo root
        root_dir = REPO_ROOT
        with self.assertRaises(SafetyViolationError):
            self.orchestrator.setup_run_directory(root_dir, "UNAUTHORIZED_RUN")

    # ----------------------------------------------------
    # TEST 15: PRODUCTION ASSET INTEGRITY PRESERVED
    # ----------------------------------------------------
    def test_15_production_asset_integrity_preserved(self):
        """Verifies all production assets remain 100% frozen and unmutated."""
        issues = self.safety_guard.verify_production_assets()
        self.assertEqual(len(issues), 0, f"Production assets modified: {[i.message for i in issues]}")

        # Check quarantine labels
        q_issues = self.safety_guard.verify_quarantine_integrity()
        self.assertEqual(len(q_issues), 0, f"Quarantine labels modified: {[i.message for i in q_issues]}")


if __name__ == "__main__":
    unittest.main()
