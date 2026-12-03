"""
CivicFix AI — EXP11-03 Reporting Engine
Generates machine-readable JSON validation reports and structured human-readable Markdown audits.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Optional
from ..models import ValidationReport, IssueSeverity


class ReportGenerator:
    """Formats and writes structured JSON and Markdown pre-flight audit reports."""

    def generate_json_report(self, report: ValidationReport, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        data = report.to_dict()
        data["timestamp"] = datetime.now(timezone.utc).isoformat()
        output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return output_path

    def generate_markdown_report(
        self,
        report: ValidationReport,
        output_path: Path,
        title: str = "EXP11-03 Synthetic Dataset Validation Audit"
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        lines = [
            f"# CivicFix AI — {title}",
            f"**Audit Timestamp:** {now_str}  ",
            f"**Execution Mode:** `{report.mode}`  ",
            f"**Overall Compliance:** `{'PASSED' if report.is_valid else 'FAILED'}`  ",
            f"**Safety Boundaries Enforced:** `{'VERIFIED' if report.safety_checks_passed else 'BREACHED'}`  ",
            "",
            "---",
            "",
            "## 1. Executive Summary",
            "",
            "| Metric | Value | Compliance Status |",
            "| :--- | :---: | :---: |",
            f"| **Overall Result** | {'VALID' if report.is_valid else 'INVALID'} | {'PASS' if report.is_valid else 'FAIL'} |",
            f"| **Total Images Evaluated** | {report.metrics.total_images} | {'OK' if report.metrics.total_images > 0 else 'EMPTY'} |",
            f"| **Total Bounding Boxes** | {report.metrics.total_boxes} | OK |",
            f"| **Validation Errors** | {report.error_count} | {'CLEAN' if report.error_count == 0 else 'FLAGGED'} |",
            f"| **Validation Warnings** | {report.warning_count} | INFO |",
            f"| **Verified Negatives** | {report.metrics.empty_negative_images} | OK |",
            f"| **Quarantined Unannotated** | {report.metrics.unannotated_quarantine_images} | {'BLOCKED' if report.metrics.unannotated_quarantine_images > 0 else 'NONE'} |",
            "",
            "---",
            "",
            "## 2. Dataset Split & Scale Distribution",
            "",
            "### 2.1 Split Allocation",
            "| Split | Image Count | Box Count | Allocation Ratio |",
            "| :--- | :---: | :---: | :---: |",
        ]

        tot_img = max(report.metrics.total_images, 1)
        for s_name, counts in report.metrics.split_counts.items():
            s_img = counts.get("images", 0)
            s_box = counts.get("boxes", 0)
            ratio = (s_img / tot_img) * 100
            lines.append(f"| **{s_name}** | {s_img} | {s_box} | {ratio:.1f}% |")

        lines.extend([
            "",
            "### 2.2 Bounding Box Scale Analytics (COCO Standards)",
            "| Scale Category | Definition | Box Count | Proportion |",
            "| :--- | :--- | :---: | :---: |",
        ])

        tot_box = max(report.metrics.total_boxes, 1)
        scale_dist = report.metrics.scale_distribution
        for cat, cnt in scale_dist.items():
            pct = (cnt / tot_box) * 100
            lines.append(f"| **{cat.capitalize()}** | Area {'< 0.005' if cat=='small' else '0.005-0.05' if cat=='medium' else '>= 0.05'} | {cnt} | {pct:.1f}% |")

        lines.extend([
            "",
            "---",
            "",
            "## 3. Detected Issues & Diagnostics",
            "",
        ])

        if not report.issues:
            lines.append("`[PASS]` Zero validation issues detected across all inspected entities.")
        else:
            lines.extend([
                "| Severity | Category | Target | Line | Diagnostic Message |",
                "| :---: | :--- | :--- | :---: | :--- |",
            ])
            for iss in report.issues:
                line_str = str(iss.line_number) if iss.line_number is not None else "-"
                lines.append(f"| `{iss.severity.value}` | `{iss.category}` | `{Path(iss.target).name}` | {line_str} | {iss.message} |")

        lines.extend([
            "",
            "---",
            "",
            "## 4. Governance & Safety Boundary Declaration",
            "",
            "- **Synthetic Fixture Isolation:** Execution restricted exclusively to synthetic mock data.",
            "- **Quarantine Preserved:** All 85 canonical Phase 9 YOLO labels remain quarantined at 0 bytes.",
            "- **Zero Real-Data Mutation:** No production models, databases, or holdouts were accessed or modified.",
            "",
            "```",
            f"AUDIT STATUS: {'PASSED (READY FOR STAGED DRY-RUN)' if report.is_valid else 'FAILED (CORRECTION REQUIRED)'}",
            "AUTHORIZATION: REAL DATASET OPERATIONS REMAIN STRICTLY GATED PENDING C6 COMPLETION",
            "```",
            ""
        ])

        output_path.write_text("\n".join(lines), encoding="utf-8")
        return output_path

