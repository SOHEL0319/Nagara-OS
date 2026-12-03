"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
METRICS MONITOR MODULE
Aggregates training metrics, tracks trends, and detects early-stopping triggers.
"""

from typing import Dict, Any, List, Optional


class MetricsMonitor:
    """Analyzes parsed training records and computes performance summaries."""

    def __init__(self, patience_epochs: int = 10):
        self.patience_epochs = patience_epochs

    def summarize_metrics(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Summarizes progression, best values, and early stopping indicators.
        Returns a structured dictionary of training progress.
        """
        if not records:
            return {
                "epochs_recorded": 0,
                "best_epoch": None,
                "best_map50": None,
                "best_map50_95": None,
                "lowest_val_loss": None,
                "latest_train_loss": None,
                "latest_val_loss": None,
                "latest_map50": None,
                "latest_map50_95": None,
                "consecutive_epochs_without_improvement": 0,
                "early_stopping_triggered": False,
                "trend": "NO_DATA"
            }

        best_map50 = None
        best_map50_95 = None
        lowest_val_loss = None
        best_epoch = None
        epochs_without_improvement = 0

        for r in records:
            ep = r.get("epoch")
            m50 = r.get("map50")
            m95 = r.get("map50_95")
            vloss = r.get("val_loss")

            improved = False
            # Check improvement on mAP50 if available
            if isinstance(m50, (int, float)):
                if best_map50 is None or m50 > best_map50:
                    best_map50 = m50
                    best_epoch = ep
                    improved = True

            # Check improvement on mAP50-95
            if isinstance(m95, (int, float)):
                if best_map50_95 is None or m95 > best_map50_95:
                    best_map50_95 = m95

            # Check lowest val loss
            if isinstance(vloss, (int, float)):
                if lowest_val_loss is None or vloss < lowest_val_loss:
                    lowest_val_loss = vloss

            if improved:
                epochs_without_improvement = 0
            else:
                epochs_without_improvement += 1

        latest = records[-1]
        early_stopping_triggered = (epochs_without_improvement >= self.patience_epochs)

        # Trend estimation
        trend = "STABLE"
        if len(records) >= 3:
            recent_losses = [r.get("train_loss") for r in records[-3:] if isinstance(r.get("train_loss"), (int, float))]
            if len(recent_losses) == 3:
                if recent_losses[0] > recent_losses[1] > recent_losses[2]:
                    trend = "CONVERGING"
                elif recent_losses[0] < recent_losses[1] < recent_losses[2]:
                    trend = "DIVERGING"

        return {
            "epochs_recorded": len(records),
            "best_epoch": best_epoch,
            "best_map50": best_map50,
            "best_map50_95": best_map50_95,
            "lowest_val_loss": lowest_val_loss,
            "latest_train_loss": latest.get("train_loss"),
            "latest_val_loss": latest.get("val_loss"),
            "latest_map50": latest.get("map50"),
            "latest_map50_95": latest.get("map50_95"),
            "consecutive_epochs_without_improvement": epochs_without_improvement,
            "early_stopping_triggered": early_stopping_triggered,
            "trend": trend
        }

