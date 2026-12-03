"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
CONFIGURATION MODULE
Settings, thresholds, and governance invariants.
"""

import os
from pathlib import Path
from typing import Dict, Any

# Root paths
WORKSPACE_ROOT = Path(r"C:\CivicFix_AI").resolve()
MONITOR_DIR = WORKSPACE_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "V4_Training_Operations_Monitor"
REPORTS_DIR = MONITOR_DIR / "reports"
TESTS_DIR = MONITOR_DIR / "tests"

# Protected Production Checkpoint
EXP04_CHECKPOINT_PATH = WORKSPACE_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
EXP04_CHECKPOINT_SHA256 = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"

# Protected Baselines Registry
PROTECTED_BASELINES: Dict[str, Dict[str, Any]] = {
    "EXP04 Checkpoint": {
        "path": "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt",
        "sha256": "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0",
        "size_bytes": 5387845
    },
    "Production Database (civicfix.db)": {
        "path": "storage/civicfix.db",
        "sha256": "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057",
        "size_bytes": 32768
    },
    "C5 Database (label_studio.sqlite3)": {
        "path": "label_studio_data_real/label_studio.sqlite3",
        "sha256": "EA47F220E9A4F1B69658A6A96708B55668CA8D6C8B9816C0E800887CB295BA3E",
        "size_bytes": 774144
    },
    "C6 QA Database (c6_qa.sqlite3)": {
        "path": "EXP11_RealWorld_Domain_Adaptation/C6_Independent_QA/database/c6_qa.sqlite3",
        "sha256": "2CC425EC4E594CBCF4949A295C81F90FF8BF3C2BFC12F839FF3EAF006FB4D17C",
        "size_bytes": 151552
    },
    "Production RAG Index": {
        "path": "storage/rag_index/embeddings.npy",
        "sha256": "EEBF5EC213A0E9E7A109B5BCE518A2915314722461B5D4429E27F09339DC26A2",
        "size_bytes": 20608
    },
    "Protected Holdout Image": {
        "path": "dataset/CivicFix_V2/test/images/real_pothole_001.jpg",
        "sha256": "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196",
        "size_bytes": 56643
    },
    "Protected Holdout Label": {
        "path": "dataset/CivicFix_V2/test/labels/real_pothole_001.txt",
        "sha256": "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62",
        "size_bytes": 110
    }
}

QUARANTINE_LABELS_DIR = WORKSPACE_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "annotation" / "phase9" / "labels"
EXPECTED_QUARANTINE_LABEL_COUNT = 85

# Safety & Governance Invariants
TRAINING_AUTHORIZATION = "NOT_GRANTED"
C6_INDEPENDENT_HUMAN_QA = "PENDING"
REAL_V4_DATASET_BUILD = "NOT_AUTHORIZED"
MODEL_TRAINING = "NOT_EXECUTED"

ALLOW_TRAINING_EXECUTION = False
ALLOW_EXTERNAL_TELEMETRY = False
ALLOW_PRODUCTION_WRITES = False


class MonitorConfig:
    """Configurable monitoring parameters with environment variable overrides."""

    def __init__(
        self,
        gpu_temp_warning_c: float = 80.0,
        gpu_temp_critical_c: float = 88.0,
        vram_util_warning_pct: float = 85.0,
        vram_util_critical_pct: float = 95.0,
        ram_free_warning_gb: float = 2.0,
        ram_free_critical_gb: float = 1.0,
        disk_free_warning_gb: float = 20.0,
        disk_free_critical_gb: float = 5.0,
        cpu_util_warning_pct: float = 90.0,
        cpu_util_critical_pct: float = 98.0,
        stall_timeout_seconds: float = 300.0,
    ):
        self.gpu_temp_warning_c = float(os.getenv("MONITOR_GPU_TEMP_WARN", gpu_temp_warning_c))
        self.gpu_temp_critical_c = float(os.getenv("MONITOR_GPU_TEMP_CRIT", gpu_temp_critical_c))
        self.vram_util_warning_pct = float(os.getenv("MONITOR_VRAM_WARN_PCT", vram_util_warning_pct))
        self.vram_util_critical_pct = float(os.getenv("MONITOR_VRAM_CRIT_PCT", vram_util_critical_pct))
        self.ram_free_warning_gb = float(os.getenv("MONITOR_RAM_FREE_WARN_GB", ram_free_warning_gb))
        self.ram_free_critical_gb = float(os.getenv("MONITOR_RAM_FREE_CRIT_GB", ram_free_critical_gb))
        self.disk_free_warning_gb = float(os.getenv("MONITOR_DISK_FREE_WARN_GB", disk_free_warning_gb))
        self.disk_free_critical_gb = float(os.getenv("MONITOR_DISK_FREE_CRIT_GB", disk_free_critical_gb))
        self.cpu_util_warning_pct = float(os.getenv("MONITOR_CPU_WARN_PCT", cpu_util_warning_pct))
        self.cpu_util_critical_pct = float(os.getenv("MONITOR_CPU_CRIT_PCT", cpu_util_critical_pct))
        self.stall_timeout_seconds = float(os.getenv("MONITOR_STALL_TIMEOUT_SEC", stall_timeout_seconds))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gpu_temp_warning_c": self.gpu_temp_warning_c,
            "gpu_temp_critical_c": self.gpu_temp_critical_c,
            "vram_util_warning_pct": self.vram_util_warning_pct,
            "vram_util_critical_pct": self.vram_util_critical_pct,
            "ram_free_warning_gb": self.ram_free_warning_gb,
            "ram_free_critical_gb": self.ram_free_critical_gb,
            "disk_free_warning_gb": self.disk_free_warning_gb,
            "disk_free_critical_gb": self.disk_free_critical_gb,
            "cpu_util_warning_pct": self.cpu_util_warning_pct,
            "cpu_util_critical_pct": self.cpu_util_critical_pct,
            "stall_timeout_seconds": self.stall_timeout_seconds,
        }

