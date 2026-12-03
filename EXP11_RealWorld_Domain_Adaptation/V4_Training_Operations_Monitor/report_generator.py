"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
REPORT GENERATOR MODULE
Generates Markdown and JSON operations monitoring reports.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from config import (
    TRAINING_AUTHORIZATION,
    C6_INDEPENDENT_HUMAN_QA,
    REAL_V4_DATASET_BUILD,
    MODEL_TRAINING
)


class ReportGenerator:
    """Generates structured JSON and formatted Markdown operations reports."""

    @staticmethod
    def generate_json_report(snapshot: Dict[str, Any], output_path: Optional[Path] = None) -> str:
        """Serializes monitoring snapshot to JSON string and optionally writes to file."""
        json_str = json.dumps(snapshot, indent=2, default=str)
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json_str, encoding="utf-8")
        return json_str

    @staticmethod
    def generate_markdown_report(snapshot: Dict[str, Any], output_path: Optional[Path] = None) -> str:
        """Renders comprehensive Markdown status report."""
        timestamp = snapshot.get("timestamp", datetime.now().isoformat())
        gpu = snapshot.get("gpu_telemetry", {})
        sys_m = snapshot.get("system_metrics", {})
        integ = snapshot.get("integrity_status", {})
        logs = snapshot.get("training_log", {})
        metrics = snapshot.get("metrics_summary", {})
        alert_summary = snapshot.get("alert_summary", {})
        status = alert_summary.get("overall_status", "NOMINAL")

        lines = [
            "# CIVICFIX AI — V4 TRAINING OPERATIONS MONITOR",
            "## LIVE OPERATIONS & TELEMETRY SNAPSHOT REPORT",
            "",
            f"**Report Generated:** `{timestamp}`  ",
            f"**Operational Status:** **`{status}`**  ",
            f"**Critical Alerts:** `{alert_summary.get('critical_count', 0)}` | **Warnings:** `{alert_summary.get('warning_count', 0)}`  ",
            "",
            "---",
            "",
            "## 1. Governance & Training Authorization Invariants",
            "",
            "> [!IMPORTANT]",
            "> **MANDATORY GOVERNANCE STATE:**",
            f"> - **TRAINING_AUTHORIZATION:** `{TRAINING_AUTHORIZATION}`",
            f"> - **C6_INDEPENDENT_HUMAN_QA:** `{C6_INDEPENDENT_HUMAN_QA}`",
            f"> - **REAL_V4_DATASET_BUILD:** `{REAL_V4_DATASET_BUILD}`",
            f"> - **MODEL_TRAINING:** `{MODEL_TRAINING}`",
            ">",
            "> *The monitor acts strictly in read-only observation mode. Readiness of monitoring tools does NOT constitute authorization to train.*",
            "",
            "---",
            "",
            "## 2. Active Alert Summary",
            ""
        ]

        alerts = alert_summary.get("alerts", [])
        if not alerts:
            lines.append("`No active alerts. All monitored subsystems operating within nominal thresholds.`")
        else:
            lines.append("| Severity | Component | Code | Message |")
            lines.append("|:---:|:---:|---|---|")
            for a in alerts:
                lines.append(f"| **{a.get('severity')}** | `{a.get('component')}` | `{a.get('code')}` | {a.get('message')} |")

        lines.extend([
            "",
            "---",
            "",
            "## 3. Hardware & System Resources",
            "",
            "### 3.1 GPU Telemetry (NVIDIA GeForce RTX 4050)",
            f"- **GPU Status:** `{gpu.get('status')}`",
            f"- **Device Name:** `{gpu.get('gpu_name')}`",
            f"- **Core Utilization:** `{gpu.get('utilization_gpu_pct')}%`",
            f"- **GPU Temperature:** `{gpu.get('temperature_gpu_c')}°C`",
            f"- **VRAM Memory Used:** `{gpu.get('memory_used_mb')} MB / {gpu.get('memory_total_mb')} MB` ({gpu.get('memory_utilization_pct')}%)",
            f"- **Power Draw:** `{gpu.get('power_draw_w')} W`",
            "",
            "### 3.2 Host System Telemetry (Windows 11 / x86_64)",
            f"- **CPU Utilization:** `{sys_m.get('cpu_utilization_pct')}%`",
            f"- **System RAM:** `{sys_m.get('ram_used_gb')} GB used / {sys_m.get('ram_total_gb')} GB total` (Free: `{sys_m.get('ram_available_gb')} GB`)",
            f"- **Disk Storage (Target Drive):** `{sys_m.get('disk_free_gb')} GB free` of `{sys_m.get('disk_total_gb')} GB total` ({sys_m.get('disk_utilization_pct')}% used)",
            "",
            "---",
            "",
            "## 4. Protected Assets Cryptographic Integrity",
            ""
        ])

        all_integ = integ.get("all_protected_assets_verified", False)
        integ_verdict = "**VERIFIED PASSED (100% UNTOUCHED)**" if all_integ else "**INTEGRITY ALERT DETECTED**"
        lines.append(f"**Overall Integrity Status:** {integ_verdict}  \n")
        lines.append("| Protected Asset | Expected SHA256 (Truncated) | Status |")
        lines.append("|---|---|:---:|")

        details = integ.get("details", {})
        for name, d in details.items():
            exp = str(d.get("expected_sha256", "N/A"))[:16] + "..." if d.get("expected_sha256") else "N/A"
            st = d.get("status", "UNKNOWN")
            lines.append(f"| **{name}** | `{exp}` | `{st}` |")

        lines.extend([
            "",
            "---",
            "",
            "## 5. Training Progress & Metrics Telemetry",
            f"- **Log Stream Status:** `{logs.get('status', 'NO_LOG')}`",
            f"- **Log File Path:** `{logs.get('path', 'NONE')}`",
            f"- **Epochs Completed:** `{logs.get('epochs_completed', 0)} / {logs.get('total_epochs', 'UNSPECIFIED')}`",
            f"- **Early Stopping Triggered:** `{logs.get('early_stopped', False)}`",
            f"- **CUDA OOM Detected:** `{logs.get('cuda_oom_detected', False)}`",
            f"- **Abnormal Termination:** `{logs.get('abnormal_termination', False)}`",
            "",
            "### 5.1 Performance Indicators",
            f"- **Best mAP50:** `{metrics.get('best_map50', 'N/A')}` (at Epoch `{metrics.get('best_epoch', 'N/A')}`)",
            f"- **Best mAP50-95:** `{metrics.get('best_map50_95', 'N/A')}`",
            f"- **Lowest Validation Loss:** `{metrics.get('lowest_val_loss', 'N/A')}`",
            f"- **Latest Training Loss:** `{metrics.get('latest_train_loss', 'N/A')}`",
            f"- **Latest Validation Loss:** `{metrics.get('latest_val_loss', 'N/A')}`",
            f"- **Consecutive Epochs Without Improvement:** `{metrics.get('consecutive_epochs_without_improvement', 0)}`",
            f"- **Convergence Trend:** `{metrics.get('trend', 'NO_DATA')}`",
            "",
            "---",
            "",
            "*(Monitoring report generated automatically. Strictly read-only operation.)*"
        ])

        md_str = "\n".join(lines)
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(md_str, encoding="utf-8")
        return md_str

