"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
FAILURE DETECTOR MODULE
Detects anomalies, resource exhaustion, log corruptions, and termination faults.
Strictly reports issues; never attempts automated remediation or training restart.
"""

from typing import Dict, Any, List, Optional
from pathlib import Path

from config import MonitorConfig


class FailureDetector:
    """Evaluates telemetry, logs, and checkpoints to detect and classify failures."""

    def __init__(self, config: Optional[MonitorConfig] = None):
        self.config = config or MonitorConfig()

    def evaluate_all(
        self,
        gpu_telemetry: Dict[str, Any],
        system_metrics: Dict[str, Any],
        log_parse_result: Dict[str, Any],
        integrity_status: Dict[str, Any],
        training_output_dir: Optional[Path] = None,
        process_alive: Optional[bool] = None
    ) -> List[Dict[str, Any]]:
        """
        Executes failure detection across all subsystems.
        Returns a prioritized list of alerts with code, severity (INFO/WARNING/CRITICAL), and detail.
        """
        alerts: List[Dict[str, Any]] = []

        # 1. GPU Telemetry Checks
        self._check_gpu(gpu_telemetry, alerts)

        # 2. System Resource Checks (Disk, RAM, CPU)
        self._check_system(system_metrics, alerts)

        # 3. Integrity Checks
        self._check_integrity(integrity_status, alerts)

        # 4. Training Log Checks (OOM, NaN, Corruptions, Incomplete lines)
        self._check_logs(log_parse_result, alerts)

        # 5. Checkpoint directory inspection (if supplied)
        if training_output_dir is not None:
            self._check_checkpoints_dir(training_output_dir, alerts)

        # 6. Process Monitoring (if explicitly supplied)
        if process_alive is not None and not process_alive:
            alerts.append({
                "code": "PROCESS_TERMINATED_ABNORMALLY",
                "severity": "CRITICAL",
                "component": "PROCESS",
                "message": "Training process unexpectedly terminated or is not running."
            })

        return alerts

    def _check_gpu(self, gpu: Dict[str, Any], alerts: List[Dict[str, Any]]) -> None:
        if gpu.get("status") == "UNAVAILABLE":
            alerts.append({
                "code": "GPU_TELEMETRY_UNAVAILABLE",
                "severity": "WARNING",
                "component": "GPU",
                "message": f"NVIDIA GPU telemetry unavailable: {gpu.get('reason', 'UNKNOWN')}"
            })
            return

        temp = gpu.get("temperature_gpu_c")
        if isinstance(temp, (int, float)):
            if temp >= self.config.gpu_temp_critical_c:
                alerts.append({
                    "code": "GPU_TEMP_CRITICAL",
                    "severity": "CRITICAL",
                    "component": "GPU",
                    "message": f"GPU temperature ({temp}°C) exceeds critical threshold ({self.config.gpu_temp_critical_c}°C)."
                })
            elif temp >= self.config.gpu_temp_warning_c:
                alerts.append({
                    "code": "GPU_TEMP_WARNING",
                    "severity": "WARNING",
                    "component": "GPU",
                    "message": f"GPU temperature ({temp}°C) exceeds warning threshold ({self.config.gpu_temp_warning_c}°C)."
                })

        vram_pct = gpu.get("memory_utilization_pct")
        if isinstance(vram_pct, (int, float)):
            if vram_pct >= self.config.vram_util_critical_pct:
                alerts.append({
                    "code": "VRAM_CRITICAL_PRESSURE",
                    "severity": "CRITICAL",
                    "component": "GPU_VRAM",
                    "message": f"VRAM utilization ({vram_pct}%) exceeds critical threshold ({self.config.vram_util_critical_pct}%)."
                })
            elif vram_pct >= self.config.vram_util_warning_pct:
                alerts.append({
                    "code": "VRAM_HIGH_PRESSURE",
                    "severity": "WARNING",
                    "component": "GPU_VRAM",
                    "message": f"VRAM utilization ({vram_pct}%) exceeds warning threshold ({self.config.vram_util_warning_pct}%)."
                })

    def _check_system(self, sys_m: Dict[str, Any], alerts: List[Dict[str, Any]]) -> None:
        disk_free = sys_m.get("disk_free_gb")
        if isinstance(disk_free, (int, float)):
            if disk_free <= self.config.disk_free_critical_gb:
                alerts.append({
                    "code": "DISK_SPACE_CRITICAL",
                    "severity": "CRITICAL",
                    "component": "DISK",
                    "message": f"Free disk space ({disk_free} GB) is below critical threshold ({self.config.disk_free_critical_gb} GB)."
                })
            elif disk_free <= self.config.disk_free_warning_gb:
                alerts.append({
                    "code": "DISK_SPACE_WARNING",
                    "severity": "WARNING",
                    "component": "DISK",
                    "message": f"Free disk space ({disk_free} GB) is below warning threshold ({self.config.disk_free_warning_gb} GB)."
                })

        ram_free = sys_m.get("ram_available_gb")
        if isinstance(ram_free, (int, float)):
            if ram_free <= self.config.ram_free_critical_gb:
                alerts.append({
                    "code": "RAM_FREE_CRITICAL",
                    "severity": "CRITICAL",
                    "component": "RAM",
                    "message": f"Available RAM ({ram_free} GB) is below critical threshold ({self.config.ram_free_critical_gb} GB)."
                })
            elif ram_free <= self.config.ram_free_warning_gb:
                alerts.append({
                    "code": "RAM_FREE_WARNING",
                    "severity": "WARNING",
                    "component": "RAM",
                    "message": f"Available RAM ({ram_free} GB) is below warning threshold ({self.config.ram_free_warning_gb} GB)."
                })

    def _check_integrity(self, integrity: Dict[str, Any], alerts: List[Dict[str, Any]]) -> None:
        if not integrity.get("all_protected_assets_verified", True):
            alerts.append({
                "code": "INTEGRITY_VIOLATION",
                "severity": "CRITICAL",
                "component": "INTEGRITY",
                "message": "One or more protected production baselines failed cryptographic verification."
            })

    def _check_logs(self, log_res: Dict[str, Any], alerts: List[Dict[str, Any]]) -> None:
        if log_res.get("status") == "MISSING_LOG_FILE":
            alerts.append({
                "code": "LOG_FILE_MISSING",
                "severity": "WARNING",
                "component": "TRAINING_LOG",
                "message": f"Supplied training log path does not exist: {log_res.get('path')}"
            })
            return

        if log_res.get("cuda_oom_detected"):
            alerts.append({
                "code": "CUDA_OUT_OF_MEMORY",
                "severity": "CRITICAL",
                "component": "CUDA_ENGINE",
                "message": "CUDA out-of-memory error detected in training log."
            })

        if log_res.get("abnormal_termination"):
            alerts.append({
                "code": "ABNORMAL_LOG_TERMINATION",
                "severity": "CRITICAL",
                "component": "TRAINING_LOG",
                "message": "Fatal traceback or unexpected error pattern identified in log stream."
            })

        for anomaly in log_res.get("anomalies", []):
            if "NON_FINITE" in anomaly:
                alerts.append({
                    "code": "NON_FINITE_METRIC",
                    "severity": "CRITICAL",
                    "component": "MODEL_METRICS",
                    "message": f"Non-finite loss/metric (NaN/Inf) detected: {anomaly}"
                })
            elif "INCOMPLETE_ROW" in anomaly or "MALFORMED" in anomaly:
                alerts.append({
                    "code": "MALFORMED_LOG_RECORD",
                    "severity": "WARNING",
                    "component": "TRAINING_LOG",
                    "message": f"Malformed or incomplete log entry detected: {anomaly}"
                })

    def _check_checkpoints_dir(self, output_dir: Path, alerts: List[Dict[str, Any]]) -> None:
        if not output_dir.is_dir():
            alerts.append({
                "code": "OUTPUT_DIR_MISSING",
                "severity": "WARNING",
                "component": "OUTPUT_DIR",
                "message": f"Training output directory does not exist: {output_dir}"
            })
            return

        weights_dir = output_dir / "weights"
        if not weights_dir.is_dir():
            alerts.append({
                "code": "WEIGHTS_DIR_MISSING",
                "severity": "INFO",
                "component": "CHECKPOINT",
                "message": "Weights subfolder not yet created in training output directory."
            })
        else:
            best_pt = weights_dir / "best.pt"
            last_pt = weights_dir / "last.pt"
            if not best_pt.is_file() and not last_pt.is_file():
                alerts.append({
                    "code": "NO_CHECKPOINTS_FOUND",
                    "severity": "WARNING",
                    "component": "CHECKPOINT",
                    "message": "Weights directory exists but neither best.pt nor last.pt was found."
                })

