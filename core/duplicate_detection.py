"""
CivicFix AI — Cross-Report Spatial & Temporal Duplicate Detection Engine
File: core/duplicate_detection.py

Provides strictly advisory spatial-temporal duplicate detection for citizen road defect reports.
Identifies reports within spatial proximity (<= 18.0m) and temporal window (<= 72.0h).
Advisory only: Never automatically merges, modifies, or deletes citizen reports.
"""

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import math
from typing import Optional, List, Dict, Any, Union

from core.database import DatabaseManager

DEFAULT_SPATIAL_THRESHOLD_METERS = 18.0
DEFAULT_TEMPORAL_THRESHOLD_HOURS = 72.0
EARTH_RADIUS_METERS = 6371000.0


def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculates great-circle distance between two GPS coordinates on Earth using Haversine formula.
    Returns distance in meters.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_METERS * c


def _parse_timestamp(ts: Union[str, int, float, datetime, None]) -> Optional[datetime]:
    """Parses various timestamp representations into a timezone-aware datetime."""
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, tz=timezone.utc)

    s = str(ts).strip()
    if not s:
        return None

    # Try ISO-8601 with Z or offset
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # Try common SQLite format YYYY-MM-DD HH:MM:SS
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None


@dataclass
class DuplicateCandidate:
    """Individual candidate report matching spatial and temporal proximity criteria."""
    report_id: str
    distance_meters: float
    time_delta_hours: float
    issue_type: str
    confidence: float
    status: str
    created_at: str
    similarity_score: float
    is_duplicate_candidate: bool
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DuplicateDetectionResult:
    """Advisory output container for duplicate detection queries."""
    target_report_id: Optional[str]
    target_coordinates: Dict[str, Optional[float]]
    spatial_threshold_meters: float
    temporal_threshold_hours: float
    total_candidates_examined: int
    duplicate_candidates_found: int
    candidates: List[DuplicateCandidate]
    advisory_notice: str = (
        "Duplicate detection is strictly advisory. "
        "No database records are modified, merged, or deleted."
    )

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["candidates"] = [c.to_dict() if hasattr(c, "to_dict") else c for c in self.candidates]
        return data


class DuplicateDetectionEngine:
    """
    Advisory duplicate detection engine evaluating cross-report spatial and temporal proximity.
    Guarantees strict read-only operation against the database.
    """

    def __init__(
        self,
        db_manager: DatabaseManager,
        spatial_threshold_meters: float = DEFAULT_SPATIAL_THRESHOLD_METERS,
        temporal_threshold_hours: float = DEFAULT_TEMPORAL_THRESHOLD_HOURS,
    ):
        self.db = db_manager
        self.spatial_threshold = float(spatial_threshold_meters)
        self.temporal_threshold = float(temporal_threshold_hours)

    def find_duplicates_for_report(self, report_id: str) -> DuplicateDetectionResult:
        """
        Analyzes a specific existing report by ID against all historical reports in the database.
        Returns advisory candidates matching spatial (<=18m), temporal (<=72h), and issue type.
        """
        target = self.db.get_report(report_id)
        if not target:
            return DuplicateDetectionResult(
                target_report_id=report_id,
                target_coordinates={"latitude": None, "longitude": None},
                spatial_threshold_meters=self.spatial_threshold,
                temporal_threshold_hours=self.temporal_threshold,
                total_candidates_examined=0,
                duplicate_candidates_found=0,
                candidates=[],
            )

        t_lat = target.get("latitude")
        t_lon = target.get("longitude")
        t_issue = (target.get("issue_type") or "").strip().lower()
        t_time = _parse_timestamp(target.get("created_at"))

        if t_lat is None or t_lon is None:
            return DuplicateDetectionResult(
                target_report_id=report_id,
                target_coordinates={"latitude": None, "longitude": None},
                spatial_threshold_meters=self.spatial_threshold,
                temporal_threshold_hours=self.temporal_threshold,
                total_candidates_examined=0,
                duplicate_candidates_found=0,
                candidates=[],
            )

        return self._evaluate_candidates(
            target_report_id=report_id,
            target_lat=float(t_lat),
            target_lon=float(t_lon),
            target_issue=t_issue,
            target_time=t_time,
        )

    def find_duplicates_for_intake(
        self,
        latitude: float,
        longitude: float,
        issue_type: str,
        timestamp: Optional[Union[str, datetime]] = None,
    ) -> DuplicateDetectionResult:
        """
        Pre-submission or ingestion duplicate check for candidate coordinates and issue type.
        Advisory only: Used to display warning or suggestions during report intake.
        """
        t_time = _parse_timestamp(timestamp) or datetime.now(timezone.utc)
        return self._evaluate_candidates(
            target_report_id=None,
            target_lat=float(latitude),
            target_lon=float(longitude),
            target_issue=(issue_type or "").strip().lower(),
            target_time=t_time,
        )

    def _evaluate_candidates(
        self,
        target_report_id: Optional[str],
        target_lat: float,
        target_lon: float,
        target_issue: str,
        target_time: Optional[datetime],
    ) -> DuplicateDetectionResult:
        """Evaluates database reports against target coordinates, time, and defect type."""
        reports_resp = self.db.list_reports(limit=5000)
        all_reports = reports_resp.get("reports", []) if isinstance(reports_resp, dict) else reports_resp
        examined_count = 0
        matches: List[DuplicateCandidate] = []

        for rep in all_reports:
            r_id = rep.get("report_id")
            if target_report_id and r_id == target_report_id:
                continue

            r_lat = rep.get("latitude")
            r_lon = rep.get("longitude")
            if r_lat is None or r_lon is None:
                continue

            examined_count += 1
            r_issue = (rep.get("issue_type") or "").strip().lower()

            # Defect type matching (pothole vs pothole)
            if target_issue and r_issue and target_issue != r_issue:
                continue

            # Calculate spatial distance
            dist_m = haversine_distance_meters(target_lat, target_lon, float(r_lat), float(r_lon))
            if dist_m > self.spatial_threshold:
                continue

            # Calculate temporal delta
            r_time = _parse_timestamp(rep.get("created_at"))
            time_delta_h = 0.0
            if target_time and r_time:
                time_delta_h = abs((target_time - r_time).total_seconds()) / 3600.0
                if time_delta_h > self.temporal_threshold:
                    continue

            # Calculate normalized similarity score (0.0 to 1.0)
            spatial_factor = max(0.0, 1.0 - (dist_m / self.spatial_threshold))
            temporal_factor = max(0.0, 1.0 - (time_delta_h / self.temporal_threshold)) if self.temporal_threshold > 0 else 1.0
            similarity = round(0.6 * spatial_factor + 0.4 * temporal_factor, 3)

            rec = (
                f"ADVISORY: Likely duplicate report ({r_id}) detected "
                f"{dist_m:.1f}m away, recorded {time_delta_h:.1f}h apart. "
                f"Review manually before dispatch."
            )

            candidate = DuplicateCandidate(
                report_id=r_id,
                distance_meters=round(dist_m, 2),
                time_delta_hours=round(time_delta_h, 2),
                issue_type=rep.get("issue_type", "unknown"),
                confidence=float(rep.get("confidence", 0.0)),
                status=rep.get("status", "NEW"),
                created_at=rep.get("created_at", ""),
                similarity_score=similarity,
                is_duplicate_candidate=True,
                recommendation=rec,
            )
            matches.append(candidate)

        # Sort matches by similarity score descending (closest & most recent first)
        matches.sort(key=lambda c: c.similarity_score, reverse=True)

        return DuplicateDetectionResult(
            target_report_id=target_report_id,
            target_coordinates={"latitude": target_lat, "longitude": target_lon},
            spatial_threshold_meters=self.spatial_threshold,
            temporal_threshold_hours=self.temporal_threshold,
            total_candidates_examined=examined_count,
            duplicate_candidates_found=len(matches),
            candidates=matches,
        )
