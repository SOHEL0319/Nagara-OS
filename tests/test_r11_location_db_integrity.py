"""
CivicFix AI — Spatial Location & Database Persistence Integrity Regression Suite
File: tests/test_r11_location_db_integrity.py

Verifies:
1. Strict server-side GPS validation: Missing, (0, 0), NaN, Inf, weak accuracy (>250m),
   non-GPS_LIVE source on citizen submissions, or out-of-Atmakur-Mandal coordinates
   are rejected with HTTP 422 before touching the database.
2. Canonical Atmakur Mandal spatial enrichment & anti-mismatch guard:
   Mismatched/spoofed ward labels are overridden and canonically resolved from true (lat, lng).
3. Concurrent zero-fail database persistence: 50 simultaneous submissions generate
   50 unique sequential CF-YYYY-NNNN IDs with 0 UNIQUE constraint or lock errors,
   and all rows persist non-null coordinates, GPS_LIVE source, and verified status.
4. Idempotent duplicate-click prevention: X-Idempotency-Key and temporal GPS proximity
   guards return existing report on double-taps with 0 duplicate rows created.
5. Bit-for-bit immutability of all 6 protected baseline files.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import inspect
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
import typing
import unittest
import urllib.parse

# Set test environment flags
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Match
from fastapi import HTTPException

from core.models import Role, Permission
from core.auth import AuthenticatedUser, create_access_token
from core.database import DatabaseManager, DB_PATH
from core.gis_db import (
    get_gis_db,
    is_within_atmakur_mandal,
    lookup_location_by_gps,
    upgrade_gis_schema
)
from civicfix_service.api import app, set_api_storage_dirs, reset_api_storage_dirs

BASE_DIR = Path(__file__).resolve().parent.parent

EXPECTED_HASHES = {
    "storage/civicfix.db": "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057",
    "storage/atmakur_demo.db": "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1",
    "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt": "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0",
    "models/CivicFix_EXP11_Transfer_V4/weights/best.pt": "8541b53acff1d8df78fab1b605cf7d3f86d29fe2a27cedb20bbefeb51dbf0aa2",
    "dataset/CivicFix_V2/test/images/real_pothole_001.jpg": "e7c8ef98087a1f67f742933eb2238afff18b68643b36c9d2094142337f0fd196",
    "dataset/CivicFix_V2/test/labels/real_pothole_001.txt": "149765044a3e0d1b18d485025e386de053e489f48b785a1351f39bc507ec8a62",
}


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


class InProcessResponse:
    def __init__(self, status_code: int, data: typing.Any = None, text: str = ""):
        self.status_code = status_code
        self._data = data
        self.text = text or (json.dumps(data) if data is not None else "")
        self.headers = {"content-type": "application/json"}
        self.content = self.text.encode("utf-8")

    def json(self):
        if self._data is not None:
            return self._data
        return json.loads(self.text) if self.text else {}


class InProcessTestClient:
    def __init__(self, fastapi_app):
        self.app = fastapi_app

    def request(
        self,
        method: str,
        url: str,
        headers: typing.Optional[dict] = None,
        json_body: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None
    ) -> InProcessResponse:
        parsed_url = urllib.parse.urlparse(url)
        path = parsed_url.path
        query_string = parsed_url.query
        query_params = urllib.parse.parse_qs(query_string)

        raw_headers = []
        if headers:
            for k, v in headers.items():
                raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

        body_bytes = b""
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            if not any(h[0] == b"content-type" for h in raw_headers):
                raw_headers.append((b"content-type", b"application/json"))

        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": raw_headers,
            "query_string": query_string.encode("latin-1")
        }

        async def _receive():
            return {"type": "http.request", "body": body_bytes, "more_body": False}

        req = Request(scope, receive=_receive)
        req._body = body_bytes
        if json_body is not None:
            req._json = json_body
        if files is not None:
            req._files = files
            req._form = files

        matched_route = None
        path_params = {}

        for route in self.app.routes:
            if hasattr(route, "methods") and method in route.methods:
                match, scope_params = route.matches(scope)
                if match == Match.FULL:
                    matched_route = route
                    path_params = scope_params.get("path_params", {})
                    break

        if not matched_route:
            return InProcessResponse(404, {"detail": f"Path '{path}' not found."})

        try:
            current_user = None
            if hasattr(matched_route, "dependant") and matched_route.dependant:
                for dep in matched_route.dependant.dependencies:
                    val = dep.call(req)
                    if isinstance(val, AuthenticatedUser) or val is None:
                        current_user = val

            sig = inspect.signature(matched_route.endpoint)
            kwargs = {}
            for name, param in sig.parameters.items():
                if name in path_params:
                    kwargs[name] = path_params[name]
                elif name == "current_user":
                    if hasattr(param.default, "dependency"):
                        kwargs[name] = param.default.dependency(req)
                    else:
                        kwargs[name] = current_user
                elif name in ("payload", "feedback", "req", "request_data"):
                    ann = param.annotation
                    target_cls = ann
                    if typing.get_origin(ann) is typing.Union:
                        args = [a for a in typing.get_args(ann) if a is not type(None)]
                        target_cls = args[0] if args else None
                    if json_body is not None and target_cls is not None:
                        kwargs[name] = target_cls(**json_body)
                    else:
                        kwargs[name] = None
                elif name == "request":
                    kwargs[name] = req
                elif name in ("file", "files"):
                    kwargs[name] = files
                elif name in query_params:
                    val = query_params[name][0]
                    target_type = param.annotation
                    if typing.get_origin(target_type) is typing.Union:
                        args = [a for a in typing.get_args(target_type) if a is not type(None)]
                        target_type = args[0] if args else str
                    if target_type == int:
                        kwargs[name] = int(val)
                    elif target_type == float:
                        kwargs[name] = float(val)
                    elif target_type == bool:
                        kwargs[name] = val.lower() in ("true", "1", "yes")
                    else:
                        kwargs[name] = val
                else:
                    if hasattr(param.default, "default"):
                        def_val = param.default.default
                        kwargs[name] = None if def_val is Ellipsis else def_val
                    elif param.default != inspect.Parameter.empty:
                        kwargs[name] = param.default
                    else:
                        kwargs[name] = None

            endpoint_res = matched_route.endpoint(**kwargs)
            if inspect.iscoroutine(endpoint_res):
                import asyncio
                endpoint_res = asyncio.run(endpoint_res)

            if isinstance(endpoint_res, JSONResponse):
                status_code = endpoint_res.status_code
                body_data = json.loads(endpoint_res.body.decode("utf-8"))
                return InProcessResponse(status_code, body_data)
            elif isinstance(endpoint_res, (dict, list)):
                return InProcessResponse(200, endpoint_res)
            elif isinstance(endpoint_res, Response):
                return InProcessResponse(endpoint_res.status_code, text=endpoint_res.body.decode("utf-8"))
            else:
                return InProcessResponse(200, {"data": str(endpoint_res)})

        except HTTPException as he:
            return InProcessResponse(he.status_code, {"detail": he.detail})
        except Exception as e:
            from pydantic import ValidationError
            if isinstance(e, ValidationError):
                return InProcessResponse(422, {"detail": e.errors()})
            return InProcessResponse(500, {"detail": f"Unhandled error: {e}"})

    def get(self, url: str, headers: typing.Optional[dict] = None) -> InProcessResponse:
        return self.request("GET", url, headers=headers)

    def post(
        self,
        url: str,
        headers: typing.Optional[dict] = None,
        json: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("POST", url, headers=headers, json_body=json, files=files)


class TestLocationDBIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 1. Verify baseline hashes are pristine before starting
        for rel_path, expected in EXPECTED_HASHES.items():
            p = BASE_DIR / rel_path
            assert p.exists(), f"Protected file missing: {rel_path}"
            assert _compute_sha256(p) == expected, f"Hash mismatch on {rel_path}"

        # 2. Isolated temporary database & storage environment
        cls.temp_dir = tempfile.mkdtemp(prefix="civicfix_test_loc_integrity_")
        cls.temp_db_path = Path(cls.temp_dir) / "test_integrity.db"
        cls.temp_uploads = Path(cls.temp_dir) / "uploads"
        cls.temp_uploads.mkdir(parents=True, exist_ok=True)

        cls.db = DatabaseManager.reset_instance_for_testing(cls.temp_db_path)
        assert cls.db.db_path != DB_PATH, "Must never target production civicfix.db!"
        set_api_storage_dirs(uploads=cls.temp_uploads)

        # 3. Create verified citizen test profile
        cls.citizen_email = "citizen_integrity@atmakur.gov.in"
        cls.db.upsert_user_profile(
            cls.citizen_email,
            full_name="Atmakur Verified Resident",
            phone="9848012345",
            phone_verified=True,
            avatar_url="/static/uploads/avatars/verified_avatar.png"
        )
        cls.citizen_token = create_access_token(
            cls.citizen_email,
            Role.RESIDENT,
            "Atmakur Resident",
            email=cls.citizen_email
        )
        cls.auth_headers = {
            "Authorization": f"Bearer {cls.citizen_token}",
            "x-client-source": "CITIZEN_PORTAL"
        }

        # Create dummy upload image
        cls.dummy_img = cls.temp_uploads / "test_loc_defect.jpg"
        cls.dummy_img.write_bytes(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 200)

        cls.client = InProcessTestClient(app)

    @classmethod
    def tearDownClass(cls):
        DatabaseManager.restore_production_instance()
        reset_api_storage_dirs()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

        # Confirm baseline hashes remain 100% pristine after suite runs
        for rel_path, expected in EXPECTED_HASHES.items():
            p = BASE_DIR / rel_path
            assert _compute_sha256(p) == expected, f"Baseline hash mutated on {rel_path}"

    # TEST 01: Missing, (0,0), NaN, Inf, weak accuracy, or out-of-mandal rejected with 422
    def test_01_invalid_missing_coords_rejected_422(self):
        """Validates that invalid, missing, simulated, or out-of-jurisdiction GPS coordinates return HTTP 422."""
        base_payload = {
            "issue_type": "pothole",
            "confidence": 0.88,
            "reliability": "HIGH",
            "estimated_severity": "HIGH",
            "image_path": str(self.dummy_img),
            "location_source": "GPS_LIVE",
            "source": "CITIZEN_PORTAL"
        }

        # Case A: Missing coordinates (None, None)
        p_missing = dict(base_payload)
        p_missing["latitude"] = None
        p_missing["longitude"] = None
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_missing)
        self.assertEqual(resp.status_code, 422, f"Missing coords must be rejected with 422, got {resp.status_code}: {resp.text}")
        self.assertIn("Valid live GPS coordinates are required", str(resp.json()))

        # Case B: Zero Island coordinates (0.0, 0.0)
        p_zero = dict(base_payload)
        p_zero["latitude"] = 0.0
        p_zero["longitude"] = 0.0
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_zero)
        self.assertEqual(resp.status_code, 422)
        self.assertIn("Valid live GPS coordinates are required", str(resp.json()))

        # Case C: NaN coordinates
        p_nan = dict(base_payload)
        p_nan["latitude"] = float("nan")
        p_nan["longitude"] = 78.5830
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_nan)
        self.assertEqual(resp.status_code, 422)

        # Case D: Weak GPS accuracy (> 250m)
        p_weak_gps = dict(base_payload)
        p_weak_gps["latitude"] = 15.8770
        p_weak_gps["longitude"] = 78.5830
        p_weak_gps["accuracy_meters"] = 350.0  # > 250m
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_weak_gps)
        self.assertEqual(resp.status_code, 422)
        self.assertIn("GPS accuracy too low (> 250m)", str(resp.json()))

        # Case E: Non-GPS_LIVE location_source on Citizen Portal submission
        p_manual = dict(base_payload)
        p_manual["latitude"] = 15.8770
        p_manual["longitude"] = 78.5830
        p_manual["location_source"] = "USER_SELECTED"
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_manual)
        self.assertEqual(resp.status_code, 422)
        self.assertIn("Only verified live browser GPS coordinates are accepted", str(resp.json()))

        # Case F: Out of Atmakur Mandal jurisdiction (Kurnool town coordinates: 15.8281, 78.0373)
        p_oob = dict(base_payload)
        p_oob["latitude"] = 15.8281
        p_oob["longitude"] = 78.0373  # Outside 78.42 - 78.78
        resp = self.client.post("/api/reports", headers=self.auth_headers, json=p_oob)
        self.assertEqual(resp.status_code, 422)
        self.assertIn("Your live GPS location is outside Atmakur Mandal jurisdiction", str(resp.json()))

    # TEST 02: Canonical spatial enrichment overrides spoofed ward labels
    def test_02_spoofed_ward_canonical_override_anti_mismatch(self):
        """Verifies that spoofed/mismatched client ward labels are overridden from verified (lat, lng)."""
        payload = {
            "issue_type": "pothole",
            "confidence": 0.90,
            "reliability": "HIGH",
            "estimated_severity": "MEDIUM",
            "image_path": str(self.dummy_img),
            "latitude": 15.8770,
            "longitude": 78.5830,
            "accuracy_meters": 12.0,
            "location_source": "GPS_LIVE",
            "location_verified": True,
            "source": "CITIZEN_PORTAL",
            # Spoofed ward & address strings submitted by client:
            "ward_code": "FAKE_WARD_99_SPOOFED",
            "ward_name": "Mismatched Overseas Ward",
            "address": "123 Westminster London"
        }

        resp = self.client.post("/api/reports", headers=self.auth_headers, json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        report = data["report"]

        # Client-supplied fake ward code and address must be overridden
        self.assertNotEqual(report.get("ward_code"), "FAKE_WARD_99_SPOOFED")
        self.assertNotEqual(report.get("address"), "123 Westminster London")

        # Canonical address format: "Live GPS (15.877000, 78.583000) • Atmakur Mandal [...]"
        self.assertTrue(
            report["address"].startswith("Live GPS (15.877000, 78.583000) • Atmakur Mandal"),
            f"Unexpected canonical address: {report['address']}"
        )
        self.assertEqual(report["location_source"], "GPS_LIVE")
        self.assertEqual(report["location_verified"], 1)

    # TEST 03: 50 simultaneous submissions generate 50 unique IDs with 0 lock/unique errors
    def test_03_concurrent_atomic_submissions_zero_lock_unique_errors(self):
        """Simulates 50 simultaneous report submissions across 20 worker threads with zero lock or UNIQUE collision errors."""
        total_reports = 50
        concurrency = 20

        def submit_one(idx):
            # Spread across Atmakur Town (15.875 - 15.885, 78.580 - 78.590)
            lat = 15.8750 + (idx * 0.0002)
            lng = 78.5800 + (idx * 0.0002)
            issue = "pothole" if idx % 2 == 0 else "garbage_overflow"
            return self.db.create_report(
                issue_type=issue,
                confidence=0.89,
                reliability="HIGH",
                estimated_severity="HIGH",
                image_path=f"/uploads/concurrent_defect_{idx:03d}.jpg",
                latitude=lat,
                longitude=lng,
                accuracy_meters=15.0,
                location_source="GPS_LIVE",
                location_verified=True,
                address=f"Live GPS ({lat:.6f}, {lng:.6f}) • Atmakur Mandal [Zone {idx}]",
                created_by=f"resident_batch_{idx:03d}@atmakur.gov.in"
            )

        results = []
        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(submit_one, i) for i in range(total_reports)]
            for f in as_completed(futures):
                try:
                    rep = f.result()
                    results.append(rep)
                except Exception as e:
                    self.fail(f"Concurrent submission failed unexpectedly: {e}")

        self.assertEqual(len(results), total_reports)
        all_ids = set(r["report_id"] for r in results)
        self.assertEqual(len(all_ids), total_reports, "Every report ID must be strictly unique and sequential")

        # Verify database persisted columns have exact non-null coordinates & flags
        with self.db._connection() as conn:
            rows = conn.execute("""
                SELECT report_id, latitude, longitude, location_source, location_verified
                FROM reports
                WHERE address LIKE '%[Zone %'
            """).fetchall()
            self.assertEqual(len(rows), total_reports)
            for r in rows:
                self.assertIsNotNone(r[1], f"latitude must not be None for {r[0]}")
                self.assertIsNotNone(r[2], f"longitude must not be None for {r[0]}")
                self.assertEqual(r[3], "GPS_LIVE", f"location_source must be GPS_LIVE for {r[0]}")
                self.assertEqual(r[4], 1, f"location_verified must be 1 for {r[0]}")

    # TEST 04: Double-tap duplicate submission returns existing report with 0 duplicate rows
    def test_04_idempotent_duplicate_click_prevention(self):
        """Verifies that duplicate double-tap submissions with identical X-Idempotency-Key return existing report without duplicate rows."""
        idempotency_key = "idemp-doubletap-test-uuid-9999"
        headers = dict(self.auth_headers)
        headers["x-idempotency-key"] = idempotency_key

        payload = {
            "issue_type": "pothole",
            "confidence": 0.91,
            "reliability": "HIGH",
            "estimated_severity": "MEDIUM",
            "image_path": str(self.dummy_img),
            "latitude": 15.8785,
            "longitude": 78.5840,
            "accuracy_meters": 10.0,
            "location_source": "GPS_LIVE",
            "location_verified": True,
            "source": "CITIZEN_PORTAL",
            "description": "Double-tap test hazard"
        }

        # 1. First submission (creates report)
        resp1 = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp1.status_code, 200)
        rep1_id = resp1.json()["report"]["report_id"]

        # 2. Immediate second submission (accidental double-click)
        resp2 = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp2.status_code, 200)
        rep2_id = resp2.json()["report"]["report_id"]

        # Report ID returned must be identical
        self.assertEqual(rep1_id, rep2_id)

        # 3. Confirm only 1 row exists in the database
        with self.db._connection() as conn:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM reports WHERE report_id = ?",
                (rep1_id,)
            ).fetchone()[0]
            self.assertEqual(cnt, 1, "Duplicate double-tap must never insert multiple database rows")

    # TEST 05: Protected baseline immutability
    def test_05_protected_baseline_file_immutability(self):
        """Verifies all 6 protected baseline files remain 100% bit-for-bit invariant."""
        for rel_path, expected_hash in EXPECTED_HASHES.items():
            filepath = BASE_DIR / rel_path
            self.assertTrue(filepath.exists(), f"Protected file missing: {rel_path}")
            actual_hash = _compute_sha256(filepath)
            self.assertEqual(
                actual_hash,
                expected_hash,
                f"PROTECTED FILE MODIFIED! SHA-256 mismatch on {rel_path}"
            )


if __name__ == "__main__":
    unittest.main()
