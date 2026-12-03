"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
TRAINING LOG PARSER MODULE
Robust, read-only parsing of YOLO training logs (results.csv, stdout logs, console lines).
Zero metric fabrication; explicit detection of malformed, incomplete, and non-finite records.
"""

import re
import csv
import math
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple


class TrainingLogParser:
    """Parses YOLO training logs in read-only mode."""

    # Common regex patterns for stdout logs
    EPOCH_HEADER_PATTERN = re.compile(r"^\s*(\d+)/(\d+)\s+")
    EARLY_STOPPING_PATTERN = re.compile(r"EarlyStopping:\s*Training stopped early", re.IGNORECASE)
    CUDA_OOM_PATTERN = re.compile(r"(?:CUDA out of memory|OutOfMemoryError:\s*CUDA out of memory)", re.IGNORECASE)
    ABNORMAL_TERMINATION_PATTERN = re.compile(r"(?:Traceback \(most recent call last\)|RuntimeError|Error:\s*CUDA|Killed|Terminated|SIGSEGV|core dumped)", re.IGNORECASE)

    def parse_log_file(self, log_path: Path) -> Dict[str, Any]:
        """
        Parses a complete log file (CSV or plain text stdout).
        Returns aggregated progress, latest epoch metrics, all epoch records, and detected failure flags.
        """
        if not log_path.is_file():
            return {
                "status": "MISSING_LOG_FILE",
                "path": str(log_path),
                "epochs_completed": 0,
                "total_epochs": None,
                "latest_metrics": None,
                "records": [],
                "anomalies": ["FILE_NOT_FOUND"],
                "early_stopped": False,
                "cuda_oom_detected": False,
                "abnormal_termination": False
            }

        # Check if CSV format by suffix or first line
        if log_path.suffix.lower() == ".csv":
            return self._parse_csv_log(log_path)
        else:
            return self._parse_text_log(log_path)

    def _parse_csv_log(self, csv_path: Path) -> Dict[str, Any]:
        """Parses Ultralytics results.csv format."""
        records: List[Dict[str, Any]] = []
        anomalies: List[str] = []
        cuda_oom = False
        early_stopped = False
        abnormal_term = False

        try:
            with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.reader(f)
                header_row = next(reader, None)
                if not header_row:
                    return self._empty_parse_result(csv_path, ["EMPTY_CSV_LOG"])

                # Normalize headers (strip whitespace)
                headers = [h.strip() for h in header_row]

                for row_idx, row in enumerate(reader, start=2):
                    if not row or not any(row):
                        continue

                    # Check for incomplete / length-mismatched row
                    if len(row) < len(headers):
                        anomalies.append(f"INCOMPLETE_ROW_{row_idx}")
                        continue

                    # Parse row into key-value map
                    row_data = {}
                    has_non_finite = False

                    for h, val in zip(headers, row):
                        val_str = val.strip()
                        cleaned_val = self._parse_numeric_value(val_str)
                        row_data[h] = cleaned_val

                        # Check for non-finite values (NaN / Inf)
                        if isinstance(cleaned_val, float) and (math.isnan(cleaned_val) or math.isinf(cleaned_val)):
                            has_non_finite = True
                            anomalies.append(f"NON_FINITE_METRIC_{h}_AT_ROW_{row_idx}")

                    # Extract standardized metrics
                    record = self._extract_standard_metrics_from_dict(row_data)
                    record["row_index"] = row_idx
                    record["has_non_finite"] = has_non_finite
                    records.append(record)

        except Exception as e:
            anomalies.append(f"CSV_PARSING_ERROR: {str(e)}")

        latest = records[-1] if records else None
        epochs_completed = len(records)
        total_epochs = latest.get("total_epochs") if latest else None

        return {
            "status": "PARSED_SUCCESS" if not anomalies else "PARSED_WITH_ANOMALIES",
            "path": str(csv_path),
            "epochs_completed": epochs_completed,
            "total_epochs": total_epochs,
            "latest_metrics": latest,
            "records": records,
            "anomalies": anomalies,
            "early_stopped": early_stopped,
            "cuda_oom_detected": cuda_oom,
            "abnormal_termination": abnormal_term
        }

    def _parse_text_log(self, text_path: Path) -> Dict[str, Any]:
        """Parses plain-text stdout/console log file."""
        records: List[Dict[str, Any]] = []
        anomalies: List[str] = []
        cuda_oom = False
        early_stopped = False
        abnormal_term = False
        total_epochs: Optional[int] = None

        try:
            with open(text_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()

            for line_idx, line in enumerate(lines, start=1):
                clean_line = line.strip()
                if not clean_line:
                    continue

                # Check CUDA OOM
                if self.CUDA_OOM_PATTERN.search(clean_line):
                    cuda_oom = True
                    anomalies.append(f"CUDA_OOM_AT_LINE_{line_idx}")

                # Check Early Stopping
                if self.EARLY_STOPPING_PATTERN.search(clean_line):
                    early_stopped = True

                # Check Abnormal Termination / Tracebacks
                if self.ABNORMAL_TERMINATION_PATTERN.search(clean_line):
                    abnormal_term = True
                    anomalies.append(f"ABNORMAL_TERMINATION_AT_LINE_{line_idx}")

                # Check non-finite NaN/Inf in line
                if "nan" in clean_line.lower() or "inf" in clean_line.lower():
                    # Validate if it's a numeric token
                    tokens = clean_line.split()
                    for t in tokens:
                        t_clean = t.strip(",:;()[]")
                        if t_clean.lower() in ("nan", "inf", "-inf"):
                            anomalies.append(f"NON_FINITE_TOKEN_AT_LINE_{line_idx}")

                # Parse Epoch line if match
                epoch_match = self.EPOCH_HEADER_PATTERN.match(clean_line)
                if epoch_match:
                    ep_curr = int(epoch_match.group(1))
                    ep_tot = int(epoch_match.group(2))
                    total_epochs = ep_tot
                    parsed_rec = self._parse_stdout_epoch_line(clean_line, ep_curr, ep_tot, line_idx)
                    records.append(parsed_rec)

        except Exception as e:
            anomalies.append(f"TEXT_LOG_PARSING_ERROR: {str(e)}")

        latest = records[-1] if records else None
        epochs_completed = len(records)

        return {
            "status": "PARSED_SUCCESS" if not anomalies else "PARSED_WITH_ANOMALIES",
            "path": str(text_path),
            "epochs_completed": epochs_completed,
            "total_epochs": total_epochs,
            "latest_metrics": latest,
            "records": records,
            "anomalies": anomalies,
            "early_stopped": early_stopped,
            "cuda_oom_detected": cuda_oom,
            "abnormal_termination": abnormal_term
        }

    def _parse_stdout_epoch_line(self, line: str, epoch: int, total_epochs: int, line_num: int) -> Dict[str, Any]:
        """Parses numbers out of a typical YOLO training progress line."""
        tokens = line.split()
        numeric_tokens: List[float] = []

        for t in tokens:
            cleaned = t.strip(",:;()[]%")
            val = self._parse_numeric_value(cleaned)
            if isinstance(val, (int, float)) and not math.isnan(val) and not math.isinf(val):
                numeric_tokens.append(float(val))

        # Attempt to map standard metric positions if sufficient tokens present
        train_loss = numeric_tokens[2] if len(numeric_tokens) > 2 else None
        val_loss = numeric_tokens[3] if len(numeric_tokens) > 3 else None

        return {
            "epoch": epoch,
            "total_epochs": total_epochs,
            "train_loss": train_loss,
            "val_loss": val_loss,
            "precision": None,
            "recall": None,
            "map50": None,
            "map50_95": None,
            "learning_rate": None,
            "duration_seconds": None,
            "line_number": line_num
        }

    def _extract_standard_metrics_from_dict(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Maps diverse Ultralytics header aliases to canonical metric fields."""
        epoch = None
        for k in ("epoch", "Epoch"):
            if k in row and isinstance(row[k], (int, float)):
                epoch = int(row[k])
                break

        # Losses
        train_loss = None
        # Sum of box, cls, dfl if present
        box_loss = row.get("train/box_loss")
        cls_loss = row.get("train/cls_loss")
        dfl_loss = row.get("train/dfl_loss")
        if all(isinstance(v, (int, float)) for v in (box_loss, cls_loss, dfl_loss) if v is not None):
            train_loss = round(sum(v for v in (box_loss, cls_loss, dfl_loss) if v is not None), 5)
        elif "train_loss" in row and isinstance(row["train_loss"], (int, float)):
            train_loss = row["train_loss"]

        val_loss = None
        val_box = row.get("val/box_loss")
        val_cls = row.get("val/cls_loss")
        val_dfl = row.get("val/dfl_loss")
        if all(isinstance(v, (int, float)) for v in (val_box, val_cls, val_dfl) if v is not None):
            val_loss = round(sum(v for v in (val_box, val_cls, val_dfl) if v is not None), 5)
        elif "val_loss" in row and isinstance(row["val_loss"], (int, float)):
            val_loss = row["val_loss"]

        precision = row.get("metrics/precision(B)") or row.get("precision")
        recall = row.get("metrics/recall(B)") or row.get("recall")
        map50 = row.get("metrics/mAP50(B)") or row.get("mAP50")
        map50_95 = row.get("metrics/mAP50-95(B)") or row.get("mAP50-95")
        lr = row.get("lr/pg0") or row.get("lr/pg1") or row.get("lr")

        return {
            "epoch": epoch,
            "train_loss": train_loss,
            "val_loss": val_loss,
            "precision": precision,
            "recall": recall,
            "map50": map50,
            "map50_95": map50_95,
            "learning_rate": lr,
            "duration_seconds": row.get("duration_seconds")
        }

    @staticmethod
    def _parse_numeric_value(val_str: str) -> Any:
        """Parses numeric string into int, float, or returns as-is."""
        lowered = val_str.lower()
        if lowered == "nan":
            return float("nan")
        if lowered in ("inf", "+inf"):
            return float("inf")
        if lowered == "-inf":
            return float("-inf")

        try:
            if "." in val_str or "e" in lowered:
                return float(val_str)
            return int(val_str)
        except ValueError:
            return val_str

    def _empty_parse_result(self, log_path: Path, anomalies: List[str]) -> Dict[str, Any]:
        return {
            "status": "PARSED_WITH_ANOMALIES",
            "path": str(log_path),
            "epochs_completed": 0,
            "total_epochs": None,
            "latest_metrics": None,
            "records": [],
            "anomalies": anomalies,
            "early_stopped": False,
            "cuda_oom_detected": False,
            "abnormal_termination": False
        }

