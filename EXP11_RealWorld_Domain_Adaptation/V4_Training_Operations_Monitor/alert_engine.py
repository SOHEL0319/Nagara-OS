"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
ALERT ENGINE MODULE
Processes raw alerts, performs severity grouping, and formats operator warnings.
"""

from typing import List, Dict, Any


class AlertEngine:
    """Manages active alerts, deduplication, and severity formatting."""

    SEVERITY_ORDER = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}

    @classmethod
    def process_alerts(cls, alerts: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Sorts, counts, and groups alerts by severity.
        """
        # Deduplicate alerts based on code and message
        unique_alerts = []
        seen = set()
        for a in alerts:
            key = (a.get("code"), a.get("message"))
            if key not in seen:
                seen.add(key)
                unique_alerts.append(a)

        # Sort by severity priority (CRITICAL -> WARNING -> INFO)
        sorted_alerts = sorted(
            unique_alerts,
            key=lambda a: cls.SEVERITY_ORDER.get(a.get("severity", "INFO"), 99)
        )

        critical_count = sum(1 for a in sorted_alerts if a.get("severity") == "CRITICAL")
        warning_count = sum(1 for a in sorted_alerts if a.get("severity") == "WARNING")
        info_count = sum(1 for a in sorted_alerts if a.get("severity") == "INFO")

        has_critical = critical_count > 0
        overall_status = "CRITICAL" if has_critical else ("WARNING" if warning_count > 0 else "NOMINAL")

        return {
            "overall_status": overall_status,
            "critical_count": critical_count,
            "warning_count": warning_count,
            "info_count": info_count,
            "total_alerts": len(sorted_alerts),
            "alerts": sorted_alerts
        }

