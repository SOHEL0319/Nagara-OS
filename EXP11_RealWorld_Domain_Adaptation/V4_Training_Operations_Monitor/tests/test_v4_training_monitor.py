"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
SYNTHETIC TEST SUITE (15 TEST CASES)
Tests all monitor capabilities using synthetic logs and mocked telemetry in temporary directories.
ZERO ACCESS OR MUTATION TO PRODUCTION DATA.
"""

import unittest
import tempfile
import json
import hashlib
from pathlib import Path
import sys

# Add monitor directory to sys.path
MONITOR_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MONITOR_DIR))

from config import MonitorConfig, PROTECTED_BASELINES, WORKSPACE_ROOT
from monitor import V4TrainingMonitor
from gpu_monitor import GpuMonitor
from system_monitor import SystemMonitor
from integrity_monitor import IntegrityMonitor
from training_log_parser import TrainingLogParser
from metrics_monitor import MetricsMonitor
from failure_detector import FailureDetector
from alert_engine import AlertEngine
from report_generator import ReportGenerator


class TestV4TrainingMonitor(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.temp_path = Path(self.temp_dir.name)
        self.monitor = V4TrainingMonitor()

    def tearDown(self):
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_01_normal_epoch_progression(self):
        """1. Normal epoch progression parsing."""
        csv_file = self.temp_path / "results_normal.csv"
        csv_file.write_text(
            "epoch,train/box_loss,train/cls_loss,train/dfl_loss,metrics/precision(B),metrics/recall(B),metrics/mAP50(B),metrics/mAP50-95(B),val/box_loss,val/cls_loss,val/dfl_loss,lr/pg0\n"
            "1,1.500,1.200,1.100,0.650,0.600,0.620,0.380,1.450,1.150,1.050,0.001\n"
            "2,1.300,1.000,0.950,0.720,0.680,0.710,0.440,1.280,0.980,0.920,0.0009\n"
            "3,1.150,0.850,0.820,0.780,0.740,0.760,0.490,1.120,0.840,0.810,0.0008\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(csv_file)
        self.assertEqual(parsed["epochs_completed"], 3)
        self.assertEqual(parsed["latest_metrics"]["epoch"], 3)
        self.assertAlmostEqual(parsed["latest_metrics"]["map50"], 0.760)

        summary = self.monitor.metrics_monitor.summarize_metrics(parsed["records"])
        self.assertEqual(summary["best_epoch"], 3)
        self.assertAlmostEqual(summary["best_map50"], 0.760)
        self.assertEqual(summary["trend"], "CONVERGING")

    def test_02_missing_metrics(self):
        """2. Missing metrics handled gracefully without fabrication."""
        csv_file = self.temp_path / "results_partial.csv"
        # CSV with only epoch and train losses, no precision/recall/mAP
        csv_file.write_text(
            "epoch,train/box_loss,train/cls_loss,train/dfl_loss\n"
            "1,1.500,1.200,1.100\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(csv_file)
        rec = parsed["latest_metrics"]
        self.assertEqual(rec["epoch"], 1)
        self.assertIsNone(rec["precision"], "Missing precision must not be fabricated")
        self.assertIsNone(rec["recall"], "Missing recall must not be fabricated")
        self.assertIsNone(rec["map50"], "Missing mAP50 must not be fabricated")

    def test_03_incomplete_log_lines(self):
        """3. Incomplete log lines detected and quarantined."""
        csv_file = self.temp_path / "results_incomplete.csv"
        csv_file.write_text(
            "epoch,train/box_loss,train/cls_loss,train/dfl_loss,metrics/mAP50(B)\n"
            "1,1.500,1.200,1.100,0.650\n"
            "2,1.300,1.000\n",  # Truncated row
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(csv_file)
        self.assertEqual(parsed["epochs_completed"], 1)
        self.assertTrue(any("INCOMPLETE_ROW" in a for a in parsed["anomalies"]))

    def test_04_malformed_log_records(self):
        """4. Malformed log records handled without unhandled crash."""
        txt_file = self.temp_path / "corrupt.log"
        txt_file.write_bytes(b"\x00\xff\xfe\xaa corrupted binary garbage inside log\n")
        parsed = self.monitor.log_parser.parse_log_file(txt_file)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["epochs_completed"], 0)

    def test_05_cuda_oom_detection(self):
        """5. CUDA Out of Memory detection."""
        txt_file = self.temp_path / "oom.log"
        txt_file.write_text(
            "Epoch 1/100: 50%|#####     | 25/50 [00:15<00:15]\n"
            "torch.cuda.OutOfMemoryError: CUDA out of memory. Tried to allocate 2.00 GiB\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(txt_file)
        self.assertTrue(parsed["cuda_oom_detected"])

        alerts = self.monitor.failure_detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE"},
            system_metrics={"disk_free_gb": 100.0, "ram_available_gb": 8.0},
            log_parse_result=parsed,
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "CUDA_OUT_OF_MEMORY" and a["severity"] == "CRITICAL" for a in alerts))

    def test_06_high_temperature_warning(self):
        """6. High GPU temperature warning and critical detection."""
        detector = FailureDetector(MonitorConfig(gpu_temp_warning_c=75.0, gpu_temp_critical_c=85.0))
        alerts_warn = detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE", "temperature_gpu_c": 78.0},
            system_metrics={},
            log_parse_result={},
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "GPU_TEMP_WARNING" and a["severity"] == "WARNING" for a in alerts_warn))

        alerts_crit = detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE", "temperature_gpu_c": 88.0},
            system_metrics={},
            log_parse_result={},
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "GPU_TEMP_CRITICAL" and a["severity"] == "CRITICAL" for a in alerts_crit))

    def test_07_low_disk_space_warning(self):
        """7. Low disk space warning and critical detection."""
        detector = FailureDetector(MonitorConfig(disk_free_warning_gb=20.0, disk_free_critical_gb=5.0))
        alerts_warn = detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE"},
            system_metrics={"disk_free_gb": 15.0},
            log_parse_result={},
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "DISK_SPACE_WARNING" and a["severity"] == "WARNING" for a in alerts_warn))

        alerts_crit = detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE"},
            system_metrics={"disk_free_gb": 3.2},
            log_parse_result={},
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "DISK_SPACE_CRITICAL" and a["severity"] == "CRITICAL" for a in alerts_crit))

    def test_08_gpu_telemetry_unavailable(self):
        """8. GPU telemetry unavailable reported as UNAVAILABLE without failure."""
        gpu_mon = GpuMonitor(nvidia_smi_path="nonexistent_binary_xyz")
        res = gpu_mon.get_telemetry()
        self.assertEqual(res["status"], "UNAVAILABLE")
        self.assertEqual(res["gpu_name"], "UNAVAILABLE")
        self.assertEqual(res["temperature_gpu_c"], "UNAVAILABLE")

    def test_09_checkpoint_hash_mismatch_detection(self):
        """9. Checkpoint hash mismatch detection using temporary synthetic checkpoint."""
        fake_ckpt = self.temp_path / "fake_best.pt"
        fake_ckpt.write_bytes(b"SYNTHETIC_MODEL_CHECKPOINT_BYTES_12345")
        fake_sha = hashlib.sha256(b"SYNTHETIC_MODEL_CHECKPOINT_BYTES_12345").hexdigest().upper()

        integ = IntegrityMonitor()
        # Test match
        res_ok = integ.check_exp04_checkpoint(fake_ckpt, expected_sha256=fake_sha)
        self.assertTrue(res_ok["verified"])
        self.assertEqual(res_ok["status"], "VALID")

        # Test mismatch
        wrong_sha = "0000000000000000000000000000000000000000000000000000000000000000"
        res_bad = integ.check_exp04_checkpoint(fake_ckpt, expected_sha256=wrong_sha)
        self.assertFalse(res_bad["verified"])
        self.assertEqual(res_bad["status"], "HASH_MISMATCH")

    def test_10_configuration_hash_mismatch_detection(self):
        """10. Configuration hash mismatch detection using temporary test files."""
        fake_cfg = self.temp_path / "fake_train_cfg.yaml"
        fake_cfg.write_text("model: yolo26n.yaml\nepochs: 100\nbatch: 16\n", encoding="utf-8")
        real_sha = hashlib.sha256(fake_cfg.read_bytes()).hexdigest().upper()

        integ = IntegrityMonitor()
        res_ok = integ.check_configuration_file(fake_cfg, real_sha)
        self.assertTrue(res_ok["verified"])

        res_bad = integ.check_configuration_file(fake_cfg, "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF")
        self.assertFalse(res_bad["verified"])
        self.assertEqual(res_bad["status"], "HASH_MISMATCH")

    def test_11_early_stopping_detection(self):
        """11. Early-stopping indicator detection."""
        txt_file = self.temp_path / "early_stop.log"
        txt_file.write_text(
            "Epoch 45/100: 100%|##########| 50/50 [00:30<00:00]\n"
            "EarlyStopping: Training stopped early as no improvement observed in last 10 epochs.\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(txt_file)
        self.assertTrue(parsed["early_stopped"])

        # Also test metrics_monitor patience exhaustion
        recs = [{"epoch": i, "map50": 0.50} for i in range(1, 15)]
        metrics_mon = MetricsMonitor(patience_epochs=10)
        summary = metrics_mon.summarize_metrics(recs)
        self.assertTrue(summary["early_stopping_triggered"])

    def test_12_interrupted_training_log_detection(self):
        """12. Interrupted training log detection."""
        txt_file = self.temp_path / "crashed.log"
        txt_file.write_text(
            "Epoch 10/100: 25%|##        | 12/50 [00:08<00:24]\n"
            "Traceback (most recent call last):\n"
            "  File \"train.py\", line 102, in <module>\n"
            "RuntimeError: DataLoader worker (pid 1234) is killed by signal: Killed.\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(txt_file)
        self.assertTrue(parsed["abnormal_termination"])
        self.assertTrue(any("ABNORMAL_TERMINATION" in a for a in parsed["anomalies"]))

    def test_13_non_finite_metric_detection(self):
        """13. Non-finite metric detection (NaN / Inf)."""
        csv_file = self.temp_path / "nan_loss.csv"
        csv_file.write_text(
            "epoch,train/box_loss,train/cls_loss,train/dfl_loss,metrics/mAP50(B)\n"
            "1,1.500,1.200,1.100,0.650\n"
            "2,nan,0.850,inf,0.400\n",
            encoding="utf-8"
        )
        parsed = self.monitor.log_parser.parse_log_file(csv_file)
        self.assertTrue(any("NON_FINITE" in a for a in parsed["anomalies"]))

        alerts = self.monitor.failure_detector.evaluate_all(
            gpu_telemetry={"status": "AVAILABLE"},
            system_metrics={},
            log_parse_result=parsed,
            integrity_status={"all_protected_assets_verified": True}
        )
        self.assertTrue(any(a["code"] == "NON_FINITE_METRIC" and a["severity"] == "CRITICAL" for a in alerts))

    def test_14_report_generation(self):
        """14. Report generation produces valid Markdown and JSON."""
        snapshot = self.monitor.collect_snapshot(
            mock_gpu="NVIDIA GeForce RTX 4050 Laptop GPU, 15, 42.0, 1024, 6141, 10.5",
            mock_system={"cpu": 12.5, "ram_total": 16.0, "ram_avail": 4.5, "disk_total": 512.0, "disk_free": 120.0}
        )
        json_path = self.temp_path / "test_report.json"
        md_path = self.temp_path / "test_report.md"

        self.monitor.generate_reports(snapshot, json_output_path=json_path, md_output_path=md_path)

        self.assertTrue(json_path.is_file())
        self.assertTrue(md_path.is_file())

        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            self.assertEqual(data["gpu_telemetry"]["gpu_name"], "NVIDIA GeForce RTX 4050 Laptop GPU")
            self.assertIn("TRAINING_AUTHORIZATION", md_path.read_text(encoding="utf-8"))

    def test_15_confirmation_protected_assets_remain_unchanged(self):
        """15. Confirmation that protected production assets remain strictly unchanged."""
        integ = IntegrityMonitor()
        res = integ.check_all_protected_baselines()
        self.assertTrue(res["all_protected_assets_verified"], "All production baselines must match expected SHA-256")


if __name__ == "__main__":
    unittest.main()

