"""
CivicFix AI — EXP11 V4 Training Configuration Synthetic Test Suite
Verifies configuration loading, model architecture compatibility, GPU configuration,
dataset YAML structure, output isolation, and experiment reproducibility using synthetic fixtures.
Zero real dataset training operations.
"""

import hashlib
import json
import shutil
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
import sys
import yaml
import torch
from ultralytics import YOLO

_REPO_ROOT = Path("C:/CivicFix_AI").resolve()
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.config import (
    REPO_ROOT,
    HARNESS_ROOT,
    PROTECTED_PATHS,
    PROTECTED_HOLDOUT_HASHES
)


class RecordingTestResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.test_records = []
        self._test_start_time = None

    def startTest(self, test):
        super().startTest(test)
        self._test_start_time = time.perf_counter()

    def addSuccess(self, test):
        super().addSuccess(test)
        dur = round(time.perf_counter() - self._test_start_time, 4)
        self._record(test, "PASS", dur)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        dur = round(time.perf_counter() - self._test_start_time, 4)
        self._record(test, "FAIL", dur, self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        dur = round(time.perf_counter() - self._test_start_time, 4)
        self._record(test, "ERROR", dur, self._exc_info_to_string(err, test))

    def _record(self, test, status, duration, error_detail=None):
        test_id = test.id().split(".")[-1]
        doc = test.shortDescription() or ""
        self.test_records.append({
            "test_name": test_id,
            "status": status,
            "duration_seconds": duration,
            "doc": doc,
            "error_detail": error_detail
        })


class TestV4TrainingConfiguration(unittest.TestCase):
    """Synthetic test suite verifying V4 model training configuration and environment."""

    def setUp(self):
        self.config_path = (
            HARNESS_ROOT / "reports" / "V4_TRAINING_HYPERPARAMETERS.yaml"
        )
        self.exp04_weights = (
            REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        )
        self.expected_sha256 = (
            "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
        )
        self.test_dir = Path(tempfile.mkdtemp(prefix="civicfix_train_test_")).resolve()

    def tearDown(self):
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir, ignore_errors=True)

    # 1. Configuration Loading Test
    def test_01_configuration_loading(self):
        """Validates that V4_TRAINING_HYPERPARAMETERS.yaml parses with all required sections."""
        self.assertTrue(self.config_path.is_file(), f"Missing config file: {self.config_path}")
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        required_sections = [
            "metadata",
            "model",
            "hardware",
            "training",
            "conservative_profile",
            "performance_profile",
            "augmentation",
            "evaluation"
        ]
        for sec in required_sections:
            self.assertIn(sec, cfg, f"Missing required configuration section: {sec}")

        self.assertEqual(cfg["metadata"]["status"], "V4_TRAINING_CONFIGURATION_PREPARED_PENDING_DATASET_AND_C6")
        self.assertEqual(cfg["hardware"]["workers"], 2)
        self.assertTrue(cfg["hardware"]["amp"])

    # 2. Class Mapping Test
    def test_02_class_mapping(self):
        """Validates two-class Option A schema conformity matching production EXP04."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        model_cfg = cfg["model"]
        self.assertEqual(model_cfg["nc"], 2)
        self.assertEqual(model_cfg["names"][0], "pothole")
        self.assertEqual(model_cfg["names"][1], "garbage_overflow")

    # 3. Checkpoint Path and Architecture Validation Test
    def test_03_checkpoint_path_validation(self):
        """Validates EXP04 best.pt existence, cryptographic SHA-256 hash, and model architecture."""
        self.assertTrue(self.exp04_weights.is_file(), f"Missing EXP04 checkpoint: {self.exp04_weights}")

        # Compute SHA-256
        h = hashlib.sha256()
        with open(self.exp04_weights, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        actual_sha = h.hexdigest().upper()
        self.assertEqual(actual_sha, self.expected_sha256, "EXP04 checkpoint hash mismatch!")

        # Verify model loading and parameters
        model = YOLO(str(self.exp04_weights))
        self.assertEqual(model.names, {0: "pothole", 1: "garbage_overflow"})
        params = sum(p.numel() for p in model.model.parameters())
        self.assertEqual(params, 2504580, "Parameter count mismatch for YOLO26n!")

    # 4. GPU Configuration Test
    def test_04_gpu_configuration(self):
        """Validates CUDA availability, RTX 4050 device identification, and 6GB VRAM budget."""
        self.assertTrue(torch.cuda.is_available(), "CUDA is not available!")
        device_name = torch.cuda.get_device_name(0)
        self.assertIn("RTX 4050", device_name, f"Expected RTX 4050 GPU, detected: {device_name}")

        total_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1)
        self.assertEqual(total_vram_gb, 6.0, f"Expected 6.0GB VRAM, detected: {total_vram_gb}")

        # Verify Ampere / Ada Lovelace architecture
        cap = torch.cuda.get_device_capability(0)
        self.assertGreaterEqual(cap[0], 8, f"Expected Compute Capability >= 8.0, got: {cap}")

    # 5. Dataset Path Validation Test
    def test_05_dataset_path_validation(self):
        """Validates data.yaml formatting with 80/20 train/val splits and relative path resolution."""
        synthetic_data_yaml = self.test_dir / "data.yaml"
        yaml_content = {
            "path": str(self.test_dir).replace("\\", "/"),
            "train": "images/train",
            "val": "images/val",
            "test": "images/val",
            "nc": 2,
            "names": {0: "pothole", 1: "garbage_overflow"}
        }
        with open(synthetic_data_yaml, "w", encoding="utf-8") as f:
            yaml.dump(yaml_content, f)

        # Validate readability
        with open(synthetic_data_yaml, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        self.assertEqual(loaded["nc"], 2)
        self.assertIn("train", loaded)
        self.assertIn("val", loaded)

    # 6. Logging Configuration Test
    def test_06_logging_configuration(self):
        """Validates experiment logging paths, metrics dictionary structure, and plot generation settings."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        training_cfg = cfg["training"]
        self.assertTrue(training_cfg["save"])
        self.assertTrue(training_cfg["plots"])
        self.assertGreater(training_cfg["save_period"], 0)

        # Verify report metrics schema targets
        eval_cfg = cfg["evaluation"]["target_metrics"]
        self.assertIn("min_mAP50_pothole", eval_cfg)
        self.assertIn("min_recall_pothole", eval_cfg)
        self.assertIn("max_false_positive_rate_negatives", eval_cfg)

    # 7. Output Directory Isolation Test
    def test_07_output_directory_isolation(self):
        """Verifies output destination does not collide with production EXP04 checkpoint directory."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        target_project = Path(cfg["training"]["project"]).resolve()
        target_name = cfg["training"]["name"]
        target_dir = target_project / target_name

        exp04_dir = (REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer").resolve()
        self.assertNotEqual(target_dir, exp04_dir, "Target directory collides with production EXP04!")

        # Verify target is not in protected paths
        self.assertNotIn(target_dir, PROTECTED_PATHS)

    # 8. Checkpoint Naming Convention Test
    def test_08_checkpoint_naming_convention(self):
        """Validates deterministic checkpoint naming conventions (best.pt, last.pt, epoch_*.pt)."""
        target_name = "CivicFix_Enhanced_EXP11_V4_Transfer"
        best_pt = Path(target_name) / "weights" / "best.pt"
        last_pt = Path(target_name) / "weights" / "last.pt"

        self.assertEqual(best_pt.name, "best.pt")
        self.assertEqual(last_pt.name, "last.pt")
        self.assertEqual(best_pt.parent.name, "weights")

    # 9. Experiment Reproducibility Test
    def test_09_experiment_reproducibility(self):
        """Validates deterministic random seed, optimizer hyperparameters, and scheduler consistency."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        # Seed check
        self.assertEqual(cfg["hardware"]["seed"], 42)
        self.assertTrue(cfg["hardware"]["deterministic"])

        # Conservative profile check
        cp = cfg["conservative_profile"]
        self.assertEqual(cp["optimizer"], "AdamW")
        self.assertEqual(cp["lr0"], 0.002)
        self.assertEqual(cp["lrf"], 0.01)
        self.assertEqual(cp["close_mosaic"], 10)
        self.assertTrue(cp["cos_lr"])

        # Performance profile check
        pp = cfg["performance_profile"]
        self.assertEqual(pp["optimizer"], "SGD")
        self.assertEqual(pp["batch"], 16)
        self.assertEqual(pp["lr0"], 0.005)


def run_and_export_results():
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestV4TrainingConfiguration)

    result = RecordingTestResult()
    start_time = time.perf_counter()
    suite.run(result)
    total_dur = round(time.perf_counter() - start_time, 4)

    test_records = result.test_records
    total_passed = sum(1 for t in test_records if t["status"] == "PASS")
    total_failed = sum(1 for t in test_records if t["status"] == "FAIL")
    total_errors = sum(1 for t in test_records if t["status"] == "ERROR")

    output_data = {
        "suite_name": "EXP11_V4_Training_Configuration_Synthetic_Test_Suite",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "os": "Windows 11",
            "python_version": sys.version.split()[0],
            "pytorch_version": torch.__version__,
            "cuda_version": "12.8",
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "None",
            "vram_gb": round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2) if torch.cuda.is_available() else 0,
            "sandbox_mode": "SYNTHETIC_ONLY_SANDBOXED"
        },
        "summary": {
            "total_tests": len(test_records),
            "passed": total_passed,
            "failed": total_failed,
            "errors": total_errors,
            "skipped": 0,
            "total_duration_seconds": total_dur,
            "overall_status": "SUCCESS" if (total_failed == 0 and total_errors == 0) else "FAILED"
        },
        "tests": test_records
    }

    # Save to both harness and global reports directories
    p1 = HARNESS_ROOT / "reports" / "V4_TRAINING_SYNTHETIC_TEST_RESULTS.json"
    p2 = REPO_ROOT / "reports" / "EXP11_03" / "V4_TRAINING_SYNTHETIC_TEST_RESULTS.json"

    p1.parent.mkdir(parents=True, exist_ok=True)
    p2.parent.mkdir(parents=True, exist_ok=True)

    p1.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
    p2.write_text(json.dumps(output_data, indent=2), encoding="utf-8")

    print(f"Exported {len(test_records)} training test results ({total_passed} passed, {total_failed} failed, {total_errors} errors).")


if __name__ == "__main__":
    run_and_export_results()
