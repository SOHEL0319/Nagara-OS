"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
GPU MONITOR MODULE
Safe, read-only telemetry extraction via nvidia-smi.
Graceful degradation: unavailable metrics reported as UNAVAILABLE without failure.
"""

import subprocess
import shutil
from typing import Dict, Any, Optional


class GpuMonitor:
    """Extracts GPU telemetry using nvidia-smi without benchmarks or stress tests."""

    def __init__(self, nvidia_smi_path: Optional[str] = None):
        self.nvidia_smi_bin = nvidia_smi_path or shutil.which("nvidia-smi") or "nvidia-smi"

    def get_telemetry(self, mock_output: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves GPU telemetry.
        If mock_output is provided, parses mock string (for synthetic unit tests).
        Returns a dictionary with status and individual sensor metrics.
        """
        if mock_output is not None:
            return self._parse_smi_csv(mock_output)

        if not shutil.which(self.nvidia_smi_bin):
            return self._unavailable_telemetry("NVIDIA_SMI_NOT_FOUND")

        cmd = [
            self.nvidia_smi_bin,
            "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw",
            "--format=csv,noheader,nounits"
        ]

        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False
            )
            if res.returncode != 0:
                return self._unavailable_telemetry(f"NVIDIA_SMI_EXIT_{res.returncode}")

            output = res.stdout.strip()
            if not output:
                return self._unavailable_telemetry("EMPTY_TELEMETRY_OUTPUT")

            return self._parse_smi_csv(output)

        except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError, OSError) as e:
            return self._unavailable_telemetry(f"EXCEPTION_{type(e).__name__}")

    def _parse_smi_csv(self, csv_line: str) -> Dict[str, Any]:
        """Parses CSV output from nvidia-smi into typed metrics."""
        parts = [p.strip() for p in csv_line.split(",")]
        telemetry: Dict[str, Any] = {
            "status": "AVAILABLE",
            "gpu_name": "UNAVAILABLE",
            "utilization_gpu_pct": "UNAVAILABLE",
            "temperature_gpu_c": "UNAVAILABLE",
            "memory_used_mb": "UNAVAILABLE",
            "memory_total_mb": "UNAVAILABLE",
            "memory_utilization_pct": "UNAVAILABLE",
            "power_draw_w": "UNAVAILABLE"
        }

        # 0: name
        if len(parts) > 0 and parts[0] and parts[0] != "[Not Supported]":
            telemetry["gpu_name"] = parts[0]

        # 1: utilization.gpu
        if len(parts) > 1 and parts[1] and parts[1] != "[Not Supported]":
            try:
                telemetry["utilization_gpu_pct"] = float(parts[1])
            except ValueError:
                pass

        # 2: temperature.gpu
        if len(parts) > 2 and parts[2] and parts[2] != "[Not Supported]":
            try:
                telemetry["temperature_gpu_c"] = float(parts[2])
            except ValueError:
                pass

        # 3: memory.used
        used_mb: Optional[float] = None
        if len(parts) > 3 and parts[3] and parts[3] != "[Not Supported]":
            try:
                used_mb = float(parts[3])
                telemetry["memory_used_mb"] = used_mb
            except ValueError:
                pass

        # 4: memory.total
        total_mb: Optional[float] = None
        if len(parts) > 4 and parts[4] and parts[4] != "[Not Supported]":
            try:
                total_mb = float(parts[4])
                telemetry["memory_total_mb"] = total_mb
            except ValueError:
                pass

        # Calculate memory_utilization_pct
        if used_mb is not None and total_mb is not None and total_mb > 0:
            telemetry["memory_utilization_pct"] = round((used_mb / total_mb) * 100.0, 2)

        # 5: power.draw
        if len(parts) > 5 and parts[5] and parts[5] != "[Not Supported]":
            try:
                telemetry["power_draw_w"] = float(parts[5])
            except ValueError:
                pass

        return telemetry

    def _unavailable_telemetry(self, reason: str) -> Dict[str, Any]:
        return {
            "status": "UNAVAILABLE",
            "reason": reason,
            "gpu_name": "UNAVAILABLE",
            "utilization_gpu_pct": "UNAVAILABLE",
            "temperature_gpu_c": "UNAVAILABLE",
            "memory_used_mb": "UNAVAILABLE",
            "memory_total_mb": "UNAVAILABLE",
            "memory_utilization_pct": "UNAVAILABLE",
            "power_draw_w": "UNAVAILABLE"
        }

