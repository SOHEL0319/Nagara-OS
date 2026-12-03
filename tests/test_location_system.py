"""
CivicFix AI — Simple Automatic Location System Comprehensive Test Suite
Verifies all 12 test cases specified in the requirements:
1. GPS available (DEVICE_GPS)
2. GPS denied (graceful fallback)
3. GPS unavailable (graceful handling)
4. GPS low accuracy (accuracy tracking)
5. Photo with EXIF GPS (PHOTO_EXIF)
6. Photo without EXIF GPS (no fabrication)
7. User manually selects location (USER_SELECTED)
8. User cancels location
9. Invalid coordinates rejection
10. Existing report without location (remains valid)
11. Report successfully appears on map
12. Report without location does NOT appear at fake coordinates
"""

import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import urllib.error
from PIL import Image
from starlette.testclient import TestClient

import sys
sys.path.insert(0, r"C:\CivicFix_AI")

from core.database import DatabaseManager, DB_PATH
from core.location import extract_exif_gps, reverse_geocode, search_places, clear_location_caches
from civicfix_service.api import app

def make_image_with_exif_gps(lat: float, lon: float) -> bytes:
    """Creates an in-memory JPEG image with authentic GPS EXIF tags using native Pillow."""
    img = Image.new("RGB", (300, 300), color=(73, 109, 137))
    exif = img.getexif()
    gps_ifd = exif.get_ifd(0x8825)  # 0x8825 = GPSInfo IFD tag

    def to_dms(val, ref_pos, ref_neg):
        ref = ref_pos if val >= 0 else ref_neg
        val = abs(val)
        d = int(val)
        m = int((val - d) * 60)
        s = round(((val - d) * 60 - m) * 60, 2)
        return ref, (d, m, s)

    lat_ref, lat_dms = to_dms(lat, "N", "S")
    lon_ref, lon_dms = to_dms(lon, "E", "W")

    gps_ifd[1] = lat_ref
    gps_ifd[2] = lat_dms
    gps_ifd[3] = lon_ref
    gps_ifd[4] = lon_dms

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()

def make_image_without_exif() -> bytes:
    """Creates an in-memory JPEG image with zero EXIF metadata."""
    img = Image.new("RGB", (300, 300), color=(100, 150, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()

class TestAutomaticLocationSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Database & Storage Isolation: Dedicated temporary directories (SEC-02 & Phase 2A Remediation)
        cls.test_db_dir = tempfile.mkdtemp(prefix="civicfix_test_loc_")
        cls.test_db_path = Path(cls.test_db_dir) / "test_isolated_loc.db"
        cls.db = DatabaseManager.reset_instance_for_testing(cls.test_db_path)
        assert cls.db.db_path != DB_PATH, "CRITICAL: Location test database must not be production civicfix.db!"

        cls.test_uploads_dir = Path(cls.test_db_dir) / "uploads"
        cls.test_annotated_dir = Path(cls.test_db_dir) / "annotated"
        cls.test_hn_dir = Path(cls.test_db_dir) / "hard_negatives"

        from civicfix_service.api import set_api_storage_dirs
        from core.detector import CivicFixDetector
        from core.hard_negative_miner import HardNegativeMiner
        set_api_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        CivicFixDetector.set_storage_dirs(uploads=cls.test_uploads_dir, annotated=cls.test_annotated_dir)
        HardNegativeMiner.set_storage_dir(cls.test_hn_dir)

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        from civicfix_service.api import reset_api_storage_dirs
        from core.detector import CivicFixDetector
        from core.hard_negative_miner import HardNegativeMiner
        DatabaseManager.restore_production_instance()
        reset_api_storage_dirs()
        CivicFixDetector.reset_storage_dirs()
        HardNegativeMiner.reset_storage_dir()
        shutil.rmtree(cls.test_db_dir, ignore_errors=True)

    # CASE 1: Device GPS available
    def test_case_01_device_gps_flow(self):
        """Device GPS provides coordinates, accuracy, source, and is confirmed."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.88,
            "reliability": "HIGH",
            "estimated_severity": "High",
            "image_path": "/storage/uploads/test_gps.jpg",
            "latitude": 17.4375,
            "longitude": 78.4482,
            "accuracy_meters": 12.5,
            "location_source": "DEVICE_GPS",
            "location_verified": True,
            "location_timestamp": "2026-10-05T01:00:00Z",
            "address": "Near Srinagar Colony Road, Hyderabad"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        report = data["report"]
        self.assertEqual(report["location_source"], "DEVICE_GPS")
        self.assertEqual(report["latitude"], 17.4375)
        self.assertEqual(report["longitude"], 78.4482)
        self.assertEqual(report["accuracy_meters"], 12.5)
        self.assertEqual(report["location_verified"], 1)

    # CASE 2: GPS denied fallback
    def test_case_02_gps_denied_flow(self):
        """When GPS permission is denied, report can still be created without breaking scanner."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "garbage_overflow",
            "confidence": 0.75,
            "reliability": "MEDIUM",
            "estimated_severity": "Low",
            "image_path": "/storage/uploads/test_denied.jpg",
            "latitude": None,
            "longitude": None,
            "accuracy_meters": None,
            "location_source": "NONE",
            "location_verified": False,
            "address": "Location unavailable"
        })
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertIsNone(report["latitude"])
        self.assertIsNone(report["longitude"])
        self.assertEqual(report["location_source"], "NONE")
        self.assertEqual(report["location_verified"], 0)

    # CASE 3: GPS unavailable
    def test_case_03_gps_unavailable(self):
        """When GPS is unavailable, coordinates remain None without fabricating data."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.70,
            "reliability": "MEDIUM",
            "estimated_severity": "Medium",
            "image_path": "/storage/uploads/test_unavail.jpg",
            "location_source": "NONE",
            "location_verified": False
        })
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertIsNone(report["latitude"])
        self.assertIsNone(report["longitude"])

    # CASE 4: GPS low accuracy
    def test_case_04_gps_low_accuracy(self):
        """GPS accuracy information is accurately recorded and persisted."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.81,
            "reliability": "HIGH",
            "estimated_severity": "Medium",
            "image_path": "/storage/uploads/test_low_acc.jpg",
            "latitude": 17.4400,
            "longitude": 78.4500,
            "accuracy_meters": 75.0,  # > 50m: low accuracy
            "location_source": "DEVICE_GPS",
            "location_verified": True
        })
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertEqual(report["accuracy_meters"], 75.0)

    # CASE 5: Photo with EXIF GPS
    def test_case_05_photo_exif_gps_extraction(self):
        """Uploaded photo containing EXIF GPS is safely extracted by /api/scan."""
        target_lat = 17.4486
        target_lon = 78.4352
        img_bytes = make_image_with_exif_gps(target_lat, target_lon)

        resp = self.client.post(
            "/api/scan",
            files={"file": ("exif_test.jpg", io.BytesIO(img_bytes), "image/jpeg")}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsNotNone(data["photo_exif_gps"])
        exif = data["photo_exif_gps"]
        self.assertAlmostEqual(exif["latitude"], target_lat, places=3)
        self.assertAlmostEqual(exif["longitude"], target_lon, places=3)
        self.assertEqual(exif["location_source"], "PHOTO_EXIF")

    # CASE 6: Photo without EXIF GPS
    def test_case_06_photo_without_exif_gps(self):
        """Photo without EXIF returns None for photo_exif_gps without hallucinating coordinates."""
        img_bytes = make_image_without_exif()
        resp = self.client.post(
            "/api/scan",
            files={"file": ("no_exif.jpg", io.BytesIO(img_bytes), "image/jpeg")}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsNone(data["photo_exif_gps"])

    # CASE 7: User manually selects location
    def test_case_07_user_selected_location(self):
        """Manual location selection stores USER_SELECTED source."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.79,
            "reliability": "HIGH",
            "estimated_severity": "High",
            "image_path": "/storage/uploads/test_user_pick.jpg",
            "latitude": 17.4320,
            "longitude": 78.4410,
            "accuracy_meters": None,
            "location_source": "USER_SELECTED",
            "location_verified": True,
            "address": "Near Ameerpet Metro, Hyderabad"
        })
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertEqual(report["location_source"], "USER_SELECTED")
        self.assertEqual(report["latitude"], 17.4320)
        self.assertEqual(report["longitude"], 78.4410)

    # CASE 8: User cancels location
    def test_case_08_user_cancels_location(self):
        """Canceling location picker keeps coordinates unpopulated without breaking report creation."""
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.72,
            "reliability": "MEDIUM",
            "estimated_severity": "Low",
            "image_path": "/storage/uploads/test_cancelled.jpg",
            "location_source": "NONE",
            "location_verified": False
        })
        self.assertEqual(resp.status_code, 200)
        report = resp.json()["report"]
        self.assertIsNone(report["latitude"])

    # CASE 9: Invalid coordinates rejected
    def test_case_09_invalid_coordinates_validation(self):
        """API endpoints reject out-of-bounds latitude/longitude."""
        # Latitude > 90
        resp = self.client.get("/api/location/reverse-geocode?lat=95.0&lon=78.0")
        self.assertEqual(resp.status_code, 400)

        # Longitude > 180
        resp = self.client.get("/api/location/reverse-geocode?lat=17.0&lon=195.0")
        self.assertEqual(resp.status_code, 400)

        # Missing params
        resp = self.client.get("/api/location/reverse-geocode")
        self.assertEqual(resp.status_code, 400)

    # CASE 10: Existing reports without location remain valid
    def test_case_10_existing_reports_without_location_remain_valid(self):
        """Legacy/unlocated reports can be fetched, updated, and queried without error."""
        # Create unlocated report
        resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.65,
            "reliability": "MEDIUM",
            "estimated_severity": "Low",
            "image_path": "/storage/uploads/test_legacy.jpg",
            "latitude": None,
            "longitude": None
        })
        rep_id = resp.json()["report"]["report_id"]

        # Fetch detail
        detail = self.client.get(f"/api/reports/{rep_id}").json()
        self.assertIsNone(detail["latitude"])
        self.assertIsNone(detail["longitude"])
        self.assertEqual(detail["location_source"], "NONE")

        # Update status (SEC-02 requires staff or admin authentication)
        from core.auth import create_access_token, Role
        staff_token = create_access_token("test_inspector", Role.STAFF, "Location Inspector")
        up_resp = self.client.patch(
            f"/api/reports/{rep_id}/status",
            json={"new_status": "VERIFIED"},
            headers={"Authorization": f"Bearer {staff_token}"}
        )
        self.assertEqual(up_resp.status_code, 200)
        up = up_resp.json()
        self.assertEqual(up["report"]["status"], "VERIFIED")

    # CASE 11: Report successfully appears on map
    def test_case_11_report_appears_on_map(self):
        """Reports with coordinates appear in /api/map/markers, coarsened for public and exact for staff."""
        rep_lat = 17.4422
        rep_lon = 78.4488
        create_resp = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.92,
            "reliability": "HIGH",
            "estimated_severity": "High",
            "image_path": "/storage/uploads/test_marker.jpg",
            "latitude": rep_lat,
            "longitude": rep_lon,
            "accuracy_meters": 10.0,
            "location_source": "DEVICE_GPS",
            "location_verified": True,
            "address": "Balkampet Main Road, Ameerpet"
        })
        rep_id = create_resp.json()["report"]["report_id"]

        # Check anonymous public map markers: must receive coarsened coordinates and no address/accuracy
        map_resp = self.client.get("/api/map/markers")
        self.assertEqual(map_resp.status_code, 200)
        markers = map_resp.json()
        
        found = next((m for m in markers if m["report_id"] == rep_id), None)
        self.assertIsNotNone(found, f"Report {rep_id} should appear in map markers")
        self.assertEqual(found["latitude"], round(rep_lat, 2))
        self.assertEqual(found["longitude"], round(rep_lon, 2))
        self.assertEqual(found["location_source"], "DEVICE_GPS")
        self.assertNotIn("address", found)
        self.assertNotIn("accuracy_meters", found)
        self.assertNotIn("location_timestamp", found)

        # Authorized staff request must receive exact coordinates, address, and accuracy
        from core.auth import create_access_token, Role
        staff_token = create_access_token("inspector_map", Role.STAFF, "Inspector Map QA")
        staff_resp = self.client.get("/api/map/markers", headers={"Authorization": f"Bearer {staff_token}"})
        self.assertEqual(staff_resp.status_code, 200)
        staff_markers = staff_resp.json()
        staff_found = next((m for m in staff_markers if m["report_id"] == rep_id), None)
        self.assertIsNotNone(staff_found)
        self.assertEqual(staff_found["latitude"], rep_lat)
        self.assertEqual(staff_found["longitude"], rep_lon)
        self.assertEqual(staff_found["accuracy_meters"], 10.0)
        self.assertEqual(staff_found["address"], "Balkampet Main Road, Ameerpet")

    # CASE 12: Report without location does NOT appear at fake coordinates
    def test_case_12_no_location_report_omitted_from_map(self):
        """Reports with NULL latitude/longitude must NEVER appear on the Civic Hazard Map."""
        create_resp = self.client.post("/api/reports", json={
            "issue_type": "garbage_overflow",
            "confidence": 0.85,
            "reliability": "HIGH",
            "estimated_severity": "Medium",
            "image_path": "/storage/uploads/test_nomap.jpg",
            "latitude": None,
            "longitude": None,
            "location_source": "NONE",
            "location_verified": False
        })
        rep_id = create_resp.json()["report"]["report_id"]

        map_resp = self.client.get("/api/map/markers")
        self.assertEqual(map_resp.status_code, 200)
        markers = map_resp.json()

        # The unlocated report MUST NOT be in map markers
        found = next((m for m in markers if m["report_id"] == rep_id), None)
        self.assertIsNone(found, f"Report {rep_id} without location must NOT be plotted on the Hazard Map!")

        # Verify no marker in the entire database has (0,0) or fabricated coordinates
        for m in markers:
            self.assertIsNotNone(m["latitude"])
            self.assertIsNotNone(m["longitude"])
            self.assertFalse(m["latitude"] == 0.0 and m["longitude"] == 0.0)


class TestLocationOfflineIntelligence(unittest.TestCase):
    """Deterministic offline unit tests for location intelligence services."""

    def setUp(self):
        clear_location_caches()

    def tearDown(self):
        clear_location_caches()

    # 1. Reverse Geocode Success (Mocked Nominatim HTTP 200)
    @patch("urllib.request.urlopen")
    def test_01_reverse_geocode_success(self, mock_urlopen):
        payload = {
            "display_name": "Road No 1, Banjara Hills, Hyderabad, Telangana, 500034, India",
            "address": {
                "road": "Road No 1",
                "suburb": "Banjara Hills",
                "city": "Hyderabad",
                "state": "Telangana",
                "country": "India"
            }
        }
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(payload).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = reverse_geocode(17.4156, 78.4350)
        self.assertTrue(res["success"])
        self.assertEqual(res["road"], "Road No 1")
        self.assertEqual(res["city"], "Hyderabad")
        self.assertIn("Road No 1", res["human_readable"])
        self.assertEqual(mock_urlopen.call_count, 1)

    # 2. Reverse Geocode In-Memory Caching (Zero redundant HTTP calls)
    @patch("urllib.request.urlopen")
    def test_02_reverse_geocode_caching(self, mock_urlopen):
        payload = {"display_name": "Cached Street, City", "address": {"road": "Cached Street", "city": "City"}}
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(payload).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        # First call hits mock
        res1 = reverse_geocode(17.4200, 78.4300)
        self.assertEqual(mock_urlopen.call_count, 1)

        # Second call with same coordinates must hit cache
        res2 = reverse_geocode(17.4200, 78.4300)
        self.assertEqual(mock_urlopen.call_count, 1)
        self.assertEqual(res1["human_readable"], res2["human_readable"])

    # 3. Reverse Geocode Network Timeout Resilience
    @patch("urllib.request.urlopen")
    def test_03_reverse_geocode_timeout_resilience(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("Connection to Nominatim timed out after 3.5s")
        res = reverse_geocode(17.5000, 78.5000)
        self.assertTrue(res["success"])
        self.assertIn("Roadway coordinates (17.5, 78.5)", res["human_readable"])
        self.assertEqual(res["latitude"], 17.5000)
        self.assertEqual(res["longitude"], 78.5000)

    # 4. Reverse Geocode HTTP 503 Service Unavailable Resilience
    @patch("urllib.request.urlopen")
    def test_04_reverse_geocode_http_error_resilience(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.HTTPError("https://nominatim.openstreetmap.org/reverse", 503, "Service Unavailable", {}, None)
        res = reverse_geocode(17.6000, 78.6000)
        self.assertTrue(res["success"])
        self.assertIn("Roadway coordinates", res["human_readable"])

    # 5. Reverse Geocode Malformed JSON Response Resilience
    @patch("urllib.request.urlopen")
    def test_05_reverse_geocode_malformed_json_resilience(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"<html>Gateway Timeout</html>"
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = reverse_geocode(17.7000, 78.7000)
        self.assertTrue(res["success"])
        self.assertIn("Roadway coordinates", res["human_readable"])

    # 6. Place Search Success
    @patch("urllib.request.urlopen")
    def test_06_search_places_success(self, mock_urlopen):
        payload = [
            {"display_name": "Ameerpet Metro Station, Hyderabad", "lat": "17.4375", "lon": "78.4482", "type": "station"},
            {"display_name": "Ameerpet Crossroads, Hyderabad", "lat": "17.4380", "lon": "78.4490", "type": "junction"}
        ]
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(payload).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        results = search_places("Ameerpet", limit=2)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["latitude"], 17.4375)
        self.assertEqual(results[0]["longitude"], 78.4482)
        self.assertEqual(mock_urlopen.call_count, 1)

    # 7. Place Search Query Boundary (Empty, Whitespace, Single Char)
    @patch("urllib.request.urlopen")
    def test_07_search_places_short_query_rejection(self, mock_urlopen):
        self.assertEqual(search_places(""), [])
        self.assertEqual(search_places("   "), [])
        self.assertEqual(search_places("A"), [])
        mock_urlopen.assert_not_called()

    # 8. Place Search Network Failure Resilience
    @patch("urllib.request.urlopen")
    def test_08_search_places_network_failure_resilience(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError("DNS resolution failed: temporary failure in name resolution")
        results = search_places("Somajiguda")
        self.assertEqual(results, [])

    # 9. EXIF GPS Extraction Nonexistent File Safe Handling
    def test_09_exif_gps_nonexistent_file(self):
        result = extract_exif_gps("non_existent_image_12345.jpg")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
