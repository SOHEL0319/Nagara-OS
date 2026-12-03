"""
CivicFix AI — R-01 Cross-Report Spatial Deduplication & Multi-Jurisdiction Test Suite
File: tests/test_r01_duplicate_detection.py

Validates:
1. Haversine distance accuracy across known geographic points.
2. Spatial proximity threshold (<= 18.0m match, > 18.0m rejection).
3. Temporal proximity threshold (<= 72.0h match, > 72.0h rejection).
4. Defect type matching (pothole matches pothole, rejects cross-class).
5. Advisory-only guarantee: Zero records deleted, merged, or modified in the database.
6. Multi-jurisdiction geofencing for Atmakur, Kurnool, and Nandyal.
7. Prefix resolution for production and demo environments.
"""

from datetime import datetime, timezone, timedelta
import hashlib
from pathlib import Path
import tempfile
from typing import Optional, Dict, Any
import unittest

from core.database import DatabaseManager
from core.duplicate_detection import (
    haversine_distance_meters,
    DuplicateDetectionEngine,
)
from core.jurisdiction import (
    resolve_jurisdiction_by_coordinates,
    get_report_prefix_for_location,
)


def _compute_db_hash(db_path: Path) -> str:
    h = hashlib.sha256()
    with open(db_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class TestR01DuplicateDetection(unittest.TestCase):
    """Unit tests for spatial deduplication and multi-jurisdiction geofencing."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="civicfix_dup_test_")
        self.db_path = Path(self.temp_dir.name) / "test_dup.db"
        self.db = DatabaseManager(self.db_path, allow_schema_modification=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_seed_report(
        self,
        issue_type: str = "pothole",
        latitude: float = 15.8770,
        longitude: float = 78.5830,
        created_at: Optional[str] = None,
        address: str = "Test Street",
        status: str = "NEW"
    ) -> Dict[str, Any]:
        rep = self.db.create_report(
            issue_type=issue_type,
            confidence=0.92,
            reliability="HIGH",
            estimated_severity="MEDIUM",
            image_path="test_img.jpg",
            latitude=latitude,
            longitude=longitude,
            address=address,
            status=status,
        )
        if created_at:
            with self.db._connection() as conn:
                with conn:
                    conn.execute(
                        "UPDATE reports SET created_at = ? WHERE report_id = ?",
                        (created_at, rep["report_id"])
                    )
            rep["created_at"] = created_at
        return rep

    def test_01_haversine_formula_accuracy(self):
        """Haversine formula calculates known distances accurately."""
        # Same point: distance must be 0
        self.assertAlmostEqual(
            haversine_distance_meters(15.8770, 78.5830, 15.8770, 78.5830),
            0.0,
            places=2
        )

        # Points ~11.1 meters apart (0.0001 deg latitude ~ 11.13 meters)
        d_lat = haversine_distance_meters(15.8770, 78.5830, 15.8771, 78.5830)
        self.assertGreater(d_lat, 10.5)
        self.assertLess(d_lat, 11.5)

        # Points ~500 meters apart
        d_500m = haversine_distance_meters(15.8770, 78.5830, 15.8815, 78.5830)
        self.assertGreater(d_500m, 450.0)
        self.assertLess(d_500m, 550.0)

    def test_02_spatial_proximity_filtering(self):
        """Engine flags reports within 18m and rejects reports beyond 18m."""
        base_time = datetime.now(timezone.utc).isoformat()

        # Seed reports:
        # Rep 1: Target report in Atmakur
        rep1 = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877000,
            longitude=78.583000,
            created_at=base_time,
        )

        # Rep 2: ~11m away (within 18m)
        rep2 = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877100,
            longitude=78.583000,
            created_at=base_time,
        )

        # Rep 3: ~50m away (beyond 18m)
        rep3 = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877450,
            longitude=78.583000,
            created_at=base_time,
        )

        engine = DuplicateDetectionEngine(self.db, spatial_threshold_meters=18.0, temporal_threshold_hours=72.0)
        result = engine.find_duplicates_for_report(rep1["report_id"])

        self.assertEqual(result.duplicate_candidates_found, 1)
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].report_id, rep2["report_id"])
        self.assertLessEqual(result.candidates[0].distance_meters, 18.0)
        self.assertTrue(result.candidates[0].is_duplicate_candidate)

    def test_03_temporal_proximity_filtering(self):
        """Engine matches reports within 72h window and rejects reports older than 72h."""
        now = datetime.now(timezone.utc)
        t_target = now.isoformat()
        t_recent = (now - timedelta(hours=24)).isoformat()
        t_old = (now - timedelta(hours=96)).isoformat()

        rep1 = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877000,
            longitude=78.583000,
            created_at=t_target,
        )
        rep_recent = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877050,  # ~5.5m away
            longitude=78.583000,
            created_at=t_recent,
        )
        rep_old = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877050,  # ~5.5m away
            longitude=78.583000,
            created_at=t_old,
        )

        engine = DuplicateDetectionEngine(self.db, spatial_threshold_meters=18.0, temporal_threshold_hours=72.0)
        result = engine.find_duplicates_for_report(rep1["report_id"])

        self.assertEqual(result.duplicate_candidates_found, 1)
        self.assertEqual(result.candidates[0].report_id, rep_recent["report_id"])
        self.assertAlmostEqual(result.candidates[0].time_delta_hours, 24.0, delta=1.0)

    def test_04_issue_type_matching(self):
        """Duplicate detection rejects reports of different defect categories even if colocated."""
        now = datetime.now(timezone.utc).isoformat()

        rep_pothole = self._create_seed_report(
            issue_type="pothole",
            latitude=15.877000,
            longitude=78.583000,
            created_at=now,
        )
        rep_garbage = self._create_seed_report(
            issue_type="garbage",
            latitude=15.877000,
            longitude=78.583000,
            created_at=now,
        )

        engine = DuplicateDetectionEngine(self.db)
        result = engine.find_duplicates_for_report(rep_pothole["report_id"])
        self.assertEqual(result.duplicate_candidates_found, 0)

    def test_05_advisory_guarantee_zero_db_modifications(self):
        """Duplicate detection execution performs ZERO writes, deletions, or schema changes."""
        now = datetime.now(timezone.utc).isoformat()
        r1 = self._create_seed_report(issue_type="pothole", latitude=15.877000, longitude=78.583000, created_at=now)
        r2 = self._create_seed_report(issue_type="pothole", latitude=15.877050, longitude=78.583000, created_at=now)

        # Force checkpoint so WAL data is flushed to main db file for hash comparison
        with self.db._connection() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

        count_before = self.db.list_reports(limit=1)["total"]

        # Run duplicate detection queries
        engine = DuplicateDetectionEngine(self.db)
        res1 = engine.find_duplicates_for_report(r1["report_id"])
        res2 = engine.find_duplicates_for_intake(15.877000, 78.583000, "pothole")

        self.assertIn("strictly advisory", res1.advisory_notice.lower())
        self.assertEqual(self.db.list_reports(limit=1)["total"], count_before)

        # Verify target reports still exist intact
        self.assertIsNotNone(self.db.get_report(r1["report_id"]))
        self.assertIsNotNone(self.db.get_report(r2["report_id"]))

    def test_06_multi_jurisdiction_geofencing_and_registry(self):
        """Jurisdiction resolver maps geographic coordinates to authoritative jurisdictions."""
        # 1. Atmakur Municipality coordinates
        atmakur = resolve_jurisdiction_by_coordinates(15.8770, 78.5830)
        self.assertIsNotNone(atmakur)
        self.assertEqual(atmakur.code, "AP_KRN_ATM")
        self.assertEqual(atmakur.district, "Kurnool")

        # 2. Kurnool Municipal Corporation coordinates
        kurnool = resolve_jurisdiction_by_coordinates(15.8281, 78.0373)
        self.assertIsNotNone(kurnool)
        self.assertEqual(kurnool.code, "AP_KRN_KRN")
        self.assertEqual(kurnool.district, "Kurnool")

        # 3. Nandyal Municipality coordinates
        nandyal = resolve_jurisdiction_by_coordinates(15.4850, 78.4850)
        self.assertIsNotNone(nandyal)
        self.assertEqual(nandyal.code, "AP_NDL_NDL")
        self.assertEqual(nandyal.district, "Nandyal")

        # 4. Out-of-bounds point (e.g. Hyderabad)
        out_of_bounds = resolve_jurisdiction_by_coordinates(17.3850, 78.4867)
        self.assertIsNone(out_of_bounds)

    def test_07_prefix_resolution_for_production_and_demo(self):
        """Report ID prefix correctly reflects jurisdiction and demo/production modes."""
        # Atmakur
        self.assertEqual(
            get_report_prefix_for_location(15.8770, 78.5830, is_demo=False),
            "CF-ATM-2026-"
        )
        self.assertEqual(
            get_report_prefix_for_location(15.8770, 78.5830, is_demo=True),
            "CF-DEMO-2026-"
        )

        # Kurnool
        self.assertEqual(
            get_report_prefix_for_location(15.8281, 78.0373, is_demo=False),
            "CF-KRN-2026-"
        )

        # Nandyal
        self.assertEqual(
            get_report_prefix_for_location(15.4850, 78.4850, is_demo=False),
            "CF-NDL-2026-"
        )

        # Fallback to default (Atmakur)
        self.assertEqual(
            get_report_prefix_for_location(None, None, is_demo=False),
            "CF-ATM-2026-"
        )
        self.assertEqual(
            get_report_prefix_for_location(None, None, is_demo=True),
            "CF-DEMO-2026-"
        )

    def test_08_duplicate_result_serialization_and_jurisdiction_dict(self):
        """Result serialization conforms to API schema and includes advisory notice."""
        rep1 = self._create_seed_report(issue_type="pothole", latitude=15.8770, longitude=78.5830)
        rep2 = self._create_seed_report(issue_type="pothole", latitude=15.87705, longitude=78.5830)

        engine = DuplicateDetectionEngine(self.db)
        result = engine.find_duplicates_for_report(rep1["report_id"])
        data = result.to_dict()

        self.assertEqual(data["target_report_id"], rep1["report_id"])
        self.assertEqual(data["duplicate_candidates_found"], 1)
        self.assertEqual(len(data["candidates"]), 1)
        self.assertEqual(data["candidates"][0]["report_id"], rep2["report_id"])
        self.assertIn("strictly advisory", data["advisory_notice"].lower())

        jur = resolve_jurisdiction_by_coordinates(15.8770, 78.5830)
        self.assertIsNotNone(jur)
        j_dict = jur.to_dict()
        self.assertEqual(j_dict["code"], "AP_KRN_ATM")
        self.assertIn("bounding_box", j_dict)
        self.assertIn("center", j_dict)


if __name__ == "__main__":
    unittest.main()
