"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
SYSTEM MONITOR MODULE
Monitors CPU, RAM, and Disk space with zero write side effects.
Supports psutil and pure standard-library fallback.
"""

import sys
import shutil
import ctypes
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

from config import MonitorConfig, WORKSPACE_ROOT


class SystemMonitor:
    """Collects CPU, RAM, and Disk usage metrics safely."""

    def __init__(self, config: Optional[MonitorConfig] = None, target_drive_path: Optional[Path] = None):
        self.config = config or MonitorConfig()
        self.target_drive_path = target_drive_path or WORKSPACE_ROOT

    def get_metrics(
        self,
        mock_cpu: Optional[float] = None,
        mock_ram_total: Optional[float] = None,
        mock_ram_avail: Optional[float] = None,
        mock_disk_total: Optional[float] = None,
        mock_disk_free: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Retrieves system resource metrics.
        Accepts mock values for synthetic test isolation.
        """
        timestamp = datetime.now().isoformat()

        # CPU Utilization
        if mock_cpu is not None:
            cpu_pct = mock_cpu
        elif PSUTIL_AVAILABLE:
            try:
                cpu_pct = psutil.cpu_percent(interval=0.1)
            except Exception:
                cpu_pct = "UNAVAILABLE"
        else:
            cpu_pct = "UNAVAILABLE"

        # RAM Metrics
        if mock_ram_total is not None and mock_ram_avail is not None:
            ram_total_gb = round(mock_ram_total, 2)
            ram_avail_gb = round(mock_ram_avail, 2)
            ram_used_gb = round(ram_total_gb - ram_avail_gb, 2)
            ram_util_pct = round(((ram_total_gb - ram_avail_gb) / ram_total_gb) * 100.0, 2) if ram_total_gb > 0 else 0.0
        elif PSUTIL_AVAILABLE:
            try:
                vm = psutil.virtual_memory()
                ram_total_gb = round(vm.total / (1024**3), 2)
                ram_avail_gb = round(vm.available / (1024**3), 2)
                ram_used_gb = round(vm.used / (1024**3), 2)
                ram_util_pct = round(vm.percent, 2)
            except Exception:
                ram_total_gb, ram_avail_gb, ram_used_gb, ram_util_pct = self._get_windows_ram_fallback()
        else:
            ram_total_gb, ram_avail_gb, ram_used_gb, ram_util_pct = self._get_windows_ram_fallback()

        # Disk Metrics
        if mock_disk_total is not None and mock_disk_free is not None:
            disk_total_gb = round(mock_disk_total, 2)
            disk_free_gb = round(mock_disk_free, 2)
            disk_used_gb = round(disk_total_gb - disk_free_gb, 2)
            disk_util_pct = round(((disk_total_gb - disk_free_gb) / disk_total_gb) * 100.0, 2) if disk_total_gb > 0 else 0.0
        else:
            try:
                du = shutil.disk_usage(str(self.target_drive_path))
                disk_total_gb = round(du.total / (1024**3), 2)
                disk_free_gb = round(du.free / (1024**3), 2)
                disk_used_gb = round(du.used / (1024**3), 2)
                disk_util_pct = round((du.used / du.total) * 100.0, 2) if du.total > 0 else 0.0
            except Exception:
                disk_total_gb = "UNAVAILABLE"
                disk_free_gb = "UNAVAILABLE"
                disk_used_gb = "UNAVAILABLE"
                disk_util_pct = "UNAVAILABLE"

        return {
            "timestamp": timestamp,
            "target_drive": str(self.target_drive_path),
            "cpu_utilization_pct": cpu_pct,
            "ram_total_gb": ram_total_gb,
            "ram_available_gb": ram_avail_gb,
            "ram_used_gb": ram_used_gb,
            "ram_utilization_pct": ram_util_pct,
            "disk_total_gb": disk_total_gb,
            "disk_free_gb": disk_free_gb,
            "disk_used_gb": disk_used_gb,
            "disk_utilization_pct": disk_util_pct
        }

    def _get_windows_ram_fallback(self):
        """Standard-library ctypes fallback for Windows GlobalMemoryStatusEx."""
        if sys.platform == "win32":
            try:
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                stat = MEMORYSTATUSEX()
                stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                    total_gb = round(stat.ullTotalPhys / (1024**3), 2)
                    avail_gb = round(stat.ullAvailPhys / (1024**3), 2)
                    used_gb = round((stat.ullTotalPhys - stat.ullAvailPhys) / (1024**3), 2)
                    pct = round(float(stat.dwMemoryLoad), 2)
                    return total_gb, avail_gb, used_gb, pct
            except Exception:
                pass
        return "UNAVAILABLE", "UNAVAILABLE", "UNAVAILABLE", "UNAVAILABLE"

