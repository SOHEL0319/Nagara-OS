"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
MONITOR COORDINATOR MODULE
Main orchestrator for read-only training operations monitoring and alerting.
"""

from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

from config import MonitorConfig, WORKSPACE_ROOT
from gpu_monitor import GpuMonitor
from system_monitor import SystemMonitor
from integrity_monitor import IntegrityMonitor
from training_log_parser import TrainingLogParser
from metrics_monitor import MetricsMonitor
from failure_detector import FailureDetector
from alert_engine import AlertEngine
from report_generator import ReportGenerator


class V4TrainingMonitor:
    """Coordinates read-only operations monitoring for YOLO training runs."""

    def __init__(self, config: Optional[MonitorConfig] = None):
        self.config = config or MonitorConfig()
        self.gpu_monitor = GpuMonitor()
        self.system_monitor = SystemMonitor(self.config)
        self.integrity_monitor = IntegrityMonitor()
        self.log_parser = TrainingLogParser()
        self.metrics_monitor = MetricsMonitor(patience_epochs=10)
        self.failure_detector = FailureDetector(self.config)

    def collect_snapshot(
        self,
        log_path: Optional[Path] = None,
        checkpoint_path: Optional[Path] = None,
        expected_checkpoint_sha256: Optional[str] = None,
        config_path: Optional[Path] = None,
        expected_config_sha256: Optional[str] = None,
        training_output_dir: Optional[Path] = None,
        mock_gpu: Optional[str] = None,
        mock_system: Optional[Dict[str, float]] = None,
        process_alive: Optional[bool] = None
    ) -> Dict[str, Any]:
        """
        Gathers live or synthetic telemetry across all monitoring subsystems.
        Strictly read-only; zero mutation of inspected assets.
        """
        timestamp = datetime.now().isoformat()

        # 1. GPU Telemetry
        gpu_telemetry = self.gpu_monitor.get_telemetry(mock_output=mock_gpu)

        # 2. System Metrics
        if mock_system:
            sys_metrics = self.system_monitor.get_metrics(
                mock_cpu=mock_system.get("cpu"),
                mock_ram_total=mock_system.get("ram_total"),
                mock_ram_avail=mock_system.get("ram_avail"),
                mock_disk_total=mock_system.get("disk_total"),
                mock_disk_free=mock_system.get("disk_free")
            )
        else:
            sys_metrics = self.system_monitor.get_metrics()

        # 3. Integrity Checks
        if checkpoint_path and expected_checkpoint_sha256:
            ckpt_check = self.integrity_monitor.check_exp04_checkpoint(checkpoint_path, expected_checkpoint_sha256)
        else:
            ckpt_check = self.integrity_monitor.check_exp04_checkpoint()

        config_check = None
        if config_path and expected_config_sha256:
            config_check = self.integrity_monitor.check_configuration_file(config_path, expected_config_sha256)

        protected_baselines_check = self.integrity_monitor.check_all_protected_baselines()

        integrity_status = {
            "all_protected_assets_verified": protected_baselines_check["all_protected_assets_verified"] and ckpt_check["verified"] and (config_check["verified"] if config_check else True),
            "exp04_checkpoint": ckpt_check,
            "training_configuration": config_check,
            "protected_baselines": protected_baselines_check
        }

        # 4. Training Log Analysis
        if log_path:
            log_result = self.log_parser.parse_log_file(log_path)
            metrics_summary = self.metrics_monitor.summarize_metrics(log_result.get("records", []))
        else:
            log_result = {
                "status": "NO_LOG_SUPPLIED",
                "epochs_completed": 0,
                "total_epochs": None,
                "latest_metrics": None,
                "records": [],
                "anomalies": [],
                "early_stopped": False,
                "cuda_oom_detected": False,
                "abnormal_termination": False
            }
            metrics_summary = self.metrics_monitor.summarize_metrics([])

        # 5. Failure Detection & Alert Processing
        raw_alerts = self.failure_detector.evaluate_all(
            gpu_telemetry=gpu_telemetry,
            system_metrics=sys_metrics,
            log_parse_result=log_result,
            integrity_status=integrity_status,
            training_output_dir=training_output_dir,
            process_alive=process_alive
        )
        alert_summary = AlertEngine.process_alerts(raw_alerts)

        snapshot = {
            "timestamp": timestamp,
            "gpu_telemetry": gpu_telemetry,
            "system_metrics": sys_metrics,
            "integrity_status": integrity_status,
            "training_log": log_result,
            "metrics_summary": metrics_summary,
            "alert_summary": alert_summary
        }

        return snapshot

    def generate_reports(self, snapshot: Dict[str, Any], json_output_path: Optional[Path] = None, md_output_path: Optional[Path] = None) -> Tuple[str, str]:
        """Produces both JSON and Markdown reports from snapshot."""
        json_str = ReportGenerator.generate_json_report(snapshot, json_output_path)
        md_str = ReportGenerator.generate_markdown_report(snapshot, md_output_path)
        return json_str, md_str
