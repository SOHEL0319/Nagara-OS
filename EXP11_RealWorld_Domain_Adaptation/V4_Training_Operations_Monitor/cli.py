"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
CLI INTERFACE MODULE
Command-line interface for safe, read-only operational telemetry and diagnostics.
"""

import argparse
import sys
from pathlib import Path
from typing import Optional

from config import MONITOR_DIR, REPORTS_DIR, MonitorConfig
from monitor import V4TrainingMonitor


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CivicFix AI — V4 Training Operations Monitor (Read-Only)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="Monitoring commands")

    # Command: status
    status_parser = subparsers.add_parser("status", help="Displays current operational snapshot")
    status_parser.add_argument("--log-path", type=str, default=None, help="Path to training log (results.csv or stdout text)")
    status_parser.add_argument("--output-dir", type=str, default=None, help="Path to training output folder (with weights/)")

    # Command: check-integrity
    subparsers.add_parser("check-integrity", help="Verifies EXP04 checkpoint and all protected baselines")

    # Command: check-system
    subparsers.add_parser("check-system", help="Displays host CPU, RAM, Disk, and GPU hardware telemetry")

    # Command: parse-log
    parse_parser = subparsers.add_parser("parse-log", help="Parses a YOLO training log file")
    parse_parser.add_argument("--log-path", type=str, required=True, help="Path to results.csv or train.log")

    # Command: report
    report_parser = subparsers.add_parser("report", help="Generates Markdown and JSON monitoring reports")
    report_parser.add_argument("--log-path", type=str, default=None, help="Path to training log file")
    report_parser.add_argument("--out-dir", type=str, default=str(REPORTS_DIR), help="Destination folder for reports")

    return parser


def main(argv: Optional[list] = None):
    parser = build_parser()
    args = parser.parse_args(argv or sys.argv[1:])

    monitor = V4TrainingMonitor()

    if args.command == "check-integrity":
        print("=== CHECKING PROTECTED BASELINE INTEGRITY ===")
        res = monitor.integrity_monitor.check_all_protected_baselines()
        exp04 = monitor.integrity_monitor.check_exp04_checkpoint()
        print(f"EXP04 Checkpoint: {exp04['status']} ({exp04['actual_sha256'][:16]}...)")
        for k, v in res["details"].items():
            print(f"- {k}: {v.get('status')}")
        if res["all_protected_assets_verified"] and exp04["verified"]:
            print("\nRESULT: ALL PROTECTED ASSETS VERIFIED UNMODIFIED.")
            return 0
        else:
            print("\nRESULT: INTEGRITY FAILURE DETECTED!")
            return 1

    elif args.command == "check-system":
        print("=== SYSTEM & HARDWARE TELEMETRY ===")
        gpu = monitor.gpu_monitor.get_telemetry()
        sys_m = monitor.system_monitor.get_metrics()
        print(f"GPU Name:        {gpu.get('gpu_name')}")
        print(f"GPU Utilization: {gpu.get('utilization_gpu_pct')}%")
        print(f"GPU Temp:        {gpu.get('temperature_gpu_c')}°C")
        print(f"VRAM Used:       {gpu.get('memory_used_mb')} / {gpu.get('memory_total_mb')} MB ({gpu.get('memory_utilization_pct')}%)")
        print(f"CPU Utilization: {sys_m.get('cpu_utilization_pct')}%")
        print(f"RAM Available:   {sys_m.get('ram_available_gb')} / {sys_m.get('ram_total_gb')} GB")
        print(f"Disk Free:       {sys_m.get('disk_free_gb')} / {sys_m.get('disk_total_gb')} GB")
        return 0

    elif args.command == "parse-log":
        log_p = Path(args.log_path)
        print(f"=== PARSING TRAINING LOG: {log_p} ===")
        parsed = monitor.log_parser.parse_log_file(log_p)
        print(f"Status:           {parsed['status']}")
        print(f"Epochs Completed: {parsed['epochs_completed']}")
        print(f"Total Epochs:     {parsed['total_epochs']}")
        print(f"Early Stopped:    {parsed['early_stopped']}")
        print(f"CUDA OOM:         {parsed['cuda_oom_detected']}")
        print(f"Anomalies:        {parsed['anomalies']}")
        if parsed['latest_metrics']:
            print(f"Latest Metrics:   {parsed['latest_metrics']}")
        return 0

    elif args.command in ("status", "report", None):
        log_p = Path(args.log_path) if getattr(args, "log_path", None) else None
        out_d = Path(getattr(args, "output_dir", None)) if getattr(args, "output_dir", None) else None

        snapshot = monitor.collect_snapshot(log_path=log_p, training_output_dir=out_d)
        alerts = snapshot["alert_summary"]

        print(f"Status:   {alerts['overall_status']}")
        print(f"Alerts:   {alerts['critical_count']} Critical, {alerts['warning_count']} Warnings, {alerts['info_count']} Info")
        print(f"GPU:      {snapshot['gpu_telemetry'].get('gpu_name')} ({snapshot['gpu_telemetry'].get('status')})")
        print(f"RAM Free: {snapshot['system_metrics'].get('ram_available_gb')} GB")
        print(f"Disk Free:{snapshot['system_metrics'].get('disk_free_gb')} GB")

        if args.command == "report":
            dest_dir = Path(args.out_dir)
            json_out = dest_dir / "V4_TRAINING_MONITOR_SNAPSHOT.json"
            md_out = dest_dir / "V4_TRAINING_MONITOR_SNAPSHOT.md"
            monitor.generate_reports(snapshot, json_out, md_out)
            print(f"\nReports written to:\n- {json_out}\n- {md_out}")

        return 0


if __name__ == "__main__":
    sys.exit(main())

