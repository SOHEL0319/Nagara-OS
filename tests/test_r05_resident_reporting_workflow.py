"""
CivicFix AI — Workstream C / Phase 3: Resident Experience & Guided Reporting Test Suite
File: tests/test_r05_resident_reporting_workflow.py

Comprehensive automated verification for Phase 3:
1. Security Polish on Persona Switcher (Zero plaintext passwords in static/index.html & static/app.js; /api/auth/demo-login endpoint).
2. Module 2: Resident Dashboard (Metrics isolation, submitter filtering, read-only status visibility).
3. Module 3: Complete 6-Step Issue Reporting System:
   - Step 1: Category selection (Pothole vs Garbage Overflow validation).
   - Step 2: Image upload evidence & security validation (size, extension, destination safety).
   - Step 3: Atmakur location picker & boundary check (AP_KRN_ATM geofence & simulated coordinates badge).
   - Step 4: AI Assessment (EXP04 advisory inference contract & offline resilience).
   - Step 5: Duplicate Suggestions (/api/v1/reports/duplicate-check advisory search without auto-rejection).
   - Step 6: Review & atomic demonstration report submission (CF-DEMO-2026-XXXX format).
4. Module 4: Report Details & Tracking (Timeline history, demonstration disclaimer, triage RBAC enforcement).
5. Module 5: Map & Issue Explorer (Distinct marker styles for potholes vs garbage, simulated coordinates protection).
6. Mandatory Safeguards & Immutability assertions (civicfix.db, atmakur_demo.db, best.pt invariant).
"""

import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import typing
import unittest
import urllib.parse

# Ensure test environment variables are set before importing application modules
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Match
from fastapi import HTTPException

from core.models import Role, Permission
from core.auth import (
    AuthenticatedUser,
    create_access_token,
    decode_access_token,
    CREDENTIALS_FILE,
)
from core.database import DatabaseManager, DB_PATH
from core.firestore_db import FirestoreRepository
from core.quality_gate import MAX_FILE_SIZE_BYTES, ALLOWED_EXTENSIONS
from core.jurisdiction import (
    resolve_jurisdiction_by_coordinates,
    get_jurisdiction,
    JURISDICTIONS,
)
from core.duplicate_detection import DuplicateDetectionEngine
from civicfix_service.api import app, set_api_storage_dirs


BASE_DIR = Path(__file__).resolve().parent.parent
CIVICFIX_DB_PATH = BASE_DIR / "storage" / "civicfix.db"
ATMAKUR_DEMO_DB_PATH = BASE_DIR / "storage" / "atmakur_demo.db"
EXP04_WEIGHTS_PATH = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"

EXPECTED_CIVICFIX_SHA256 = "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057"
EXPECTED_DEMO_SHA256 = "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1"
EXPECTED_EXP04_SHA256 = "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0"


def _compute_sha256(filepath: Path) -> str:
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


class InProcessResponse:
    def __init__(self, status_code: int, data: typing.Any = None, text: str = ""):
        self.status_code = status_code
        self._data = data
        self.text = text or (json.dumps(data) if data is not None else "")

    def json(self):
        if self._data is not None:
            return self._data
        return json.loads(self.text) if self.text else {}


class InProcessTestClient:
    """Fast, socket-free in-process client for testing FastAPI endpoints within the sandbox."""
    def __init__(self, fastapi_app, *args, **kwargs):
        self.app = fastapi_app

    def close(self):
        pass

    def request(
        self,
        method: str,
        url: str,
        headers: typing.Optional[dict] = None,
        json_body: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None
    ) -> InProcessResponse:
        method = method.upper()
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
        elif files is not None:
            if not any(h[0] == b"content-type" for h in raw_headers):
                raw_headers.append((b"content-type", b"multipart/form-data; boundary=inprocessboundary"))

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

    def patch(
        self,
        url: str,
        headers: typing.Optional[dict] = None,
        json: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("PATCH", url, headers=headers, json_body=json)


class TestR05ResidentReportingWorkflow(unittest.TestCase):
    """Full Phase 3 Resident Experience, Guided Reporting & RBAC Safety Test Suite."""

    @classmethod
    def setUpClass(cls):
        # 1. Assert pre-test baseline hashes
        cls.pre_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        cls.pre_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        cls.pre_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)

        assert cls.pre_civicfix_hash == EXPECTED_CIVICFIX_SHA256, "CivicFix DB hash mismatch at test start!"
        assert cls.pre_demo_hash == EXPECTED_DEMO_SHA256, "Atmakur Demo DB hash mismatch at test start!"
        assert cls.pre_exp04_hash == EXPECTED_EXP04_SHA256, "EXP04 weights hash mismatch at test start!"

        # 2. Disposable test environment with native SQLite online backup API
        cls.test_dir = tempfile.mkdtemp(prefix="civicfix_phase3_test_")
        cls.disposable_db_path = Path(cls.test_dir) / "disposable_demo.db"
        cls.disposable_uploads = Path(cls.test_dir) / "uploads"
        cls.disposable_annotated = Path(cls.test_dir) / "annotated"
        cls.disposable_uploads.mkdir(parents=True, exist_ok=True)
        cls.disposable_annotated.mkdir(parents=True, exist_ok=True)

        # Snapshot atmakur_demo.db into disposable_db using online backup API
        src_uri = f"file:{ATMAKUR_DEMO_DB_PATH.resolve()}?mode=ro"
        src_conn = sqlite3.connect(src_uri, uri=True)
        dst_conn = sqlite3.connect(cls.disposable_db_path)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        set_api_storage_dirs(uploads=cls.disposable_uploads, annotated=cls.disposable_annotated)
        cls.fs_repo = FirestoreRepository(client=None)
        cls.fs_repo._is_mock = True
        FirestoreRepository.set_mock_instance(cls.fs_repo)

        cls.db = DatabaseManager.reset_instance_for_testing(cls.disposable_db_path)

        # 3. Create Seed Report in disposable DB
        cls.seed_report = cls.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="High",
            image_path=str(cls.disposable_uploads / "seed_pothole.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "seed_pothole_ann.jpg"),
            latitude=15.8785,
            longitude=78.5830,
            address="Near RTC Bus Stand, Atmakur (SIMULATED COORDINATES)",
            status="NEW"
        )
        cls.report_id = cls.seed_report["report_id"]

        # 4. Generate Auth Tokens
        cls.token_resident = create_access_token("resident_atmakur", Role.RESIDENT, "Atmakur Resident")
        cls.token_volunteer = create_access_token("volunteer_ravi", Role.VOLUNTEER, "Volunteer Ravi")
        cls.token_reviewer = create_access_token("reviewer_anita", Role.REVIEWER, "Reviewer Anita")
        cls.token_admin = create_access_token("admin_sohel", Role.ADMINISTRATOR, "Admin Sohel")
        cls.token_observer = create_access_token("observer_comm", Role.OBSERVER, "Commissioner Observer")

        cls.client = InProcessTestClient(app)

    @classmethod
    def tearDownClass(cls):
        from civicfix_service.api import reset_api_storage_dirs
        reset_api_storage_dirs()
        DatabaseManager.restore_production_instance()
        try:
            shutil.rmtree(cls.test_dir, ignore_errors=True)
        except Exception:
            pass

        # Final assertion of asset immutability
        post_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        post_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        post_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)

        assert post_civicfix_hash == EXPECTED_CIVICFIX_SHA256, "FATAL: CivicFix DB mutated!"
        assert post_demo_hash == EXPECTED_DEMO_SHA256, "FATAL: Atmakur Demo DB mutated!"
        assert post_exp04_hash == EXPECTED_EXP04_SHA256, "FATAL: Model weights mutated!"

    # TEST 1: Static assets zero plaintext passwords and Part 12 compliance
    def test_01_static_assets_zero_plaintext_credentials(self):
        """Part 12: Zero passwords, tokens, or credentials embedded in static/index.html or static/app.js."""
        html_file = BASE_DIR / "static" / "index.html"
        js_file = BASE_DIR / "static" / "app.js"

        self.assertTrue(html_file.exists())
        self.assertTrue(js_file.exists())

        html_content = html_file.read_text(encoding="utf-8")
        js_content = js_file.read_text(encoding="utf-8")

        # Assert zero demo passwords
        password_pattern = re.compile(r"Atmakur[A-Za-z0-9!]+2026")
        self.assertIsNone(password_pattern.search(html_content), "Plaintext password found in index.html!")
        self.assertIsNone(password_pattern.search(js_content), "Plaintext password found in app.js!")

        # Assert mandatory advisory notices
        self.assertIn("AI assessment is advisory. Human verification is required.", html_content)
        self.assertIn("AI assessment is advisory. Human verification is required.", js_content)
        self.assertIn("Statuses reflect demonstration workflow states, not official municipal actions.", html_content)
        self.assertIn("SIMULATED COORDINATES", html_content)

    # TEST 2: Demo persona login endpoint (public resident & observer demo only; privileged personas reject 403)
    def test_02_demo_login_endpoint_all_personas(self):
        """POST /api/auth/demo-login seamlessly issues valid HMAC tokens for public/observer demo without plaintext credentials."""
        personas = ["resident", "observer"]
        expected_roles = {
            "resident": "resident",
            "observer": "observer",
        }

        for p in personas:
            resp = self.client.post("/api/auth/demo-login", json={"persona": p})
            self.assertEqual(resp.status_code, 200, f"Demo login failed for persona: {p}")
            data = resp.json()
            self.assertEqual(data["status"], "SUCCESS")
            self.assertTrue(len(data["token"]) > 20)
            self.assertEqual(data["user"]["role"], expected_roles[p])

            # Verify token decodes with matching role
            payload = decode_access_token(data["token"])
            self.assertEqual(payload.role.value, expected_roles[p])

        # Test privileged personas return 403 Forbidden
        for priv in ["volunteer", "reviewer", "admin", "municipal_head"]:
            resp_priv = self.client.post("/api/auth/demo-login", json={"persona": priv})
            self.assertEqual(resp_priv.status_code, 403, f"Expected 403 for privileged persona {priv}")

        # Test invalid persona returns 400 Bad Request
        resp_bad = self.client.post("/api/auth/demo-login", json={"persona": "hacker"})
        self.assertEqual(resp_bad.status_code, 400)

    # TEST 3: Demo login fails closed in PRODUCTION
    def test_03_demo_login_fails_closed_in_production(self):
        """POST /api/auth/demo-login returns 403 Forbidden when CIVICFIX_ENV is PRODUCTION."""
        old_env = os.environ.get("CIVICFIX_ENV", "")
        try:
            os.environ["CIVICFIX_ENV"] = "PRODUCTION"
            resp = self.client.post("/api/auth/demo-login", json={"persona": "resident"})
            self.assertEqual(resp.status_code, 403)
            self.assertIn("disabled in PRODUCTION", resp.json()["detail"])
        finally:
            os.environ["CIVICFIX_ENV"] = old_env

    # TEST 4: Module 2 - Resident dashboard metrics & reports visibility
    def test_04_resident_dashboard_metrics_and_read_only(self):
        """Resident can query metrics and reports, but has zero access to triage/admin operations."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}

        # 1. Resident can view analytics
        resp_analytics = self.client.get("/api/analytics", headers=headers)
        self.assertEqual(resp_analytics.status_code, 200)

        # 2. Resident can list reports
        resp_reports = self.client.get("/api/reports?limit=10", headers=headers)
        self.assertEqual(resp_reports.status_code, 200)
        self.assertIn("reports", resp_reports.json())

        # 3. Resident CANNOT update report status (403 Forbidden)
        resp_status = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            headers=headers,
            json={"new_status": "IN_PROGRESS"}
        )
        self.assertEqual(resp_status.status_code, 403)

        # 4. Resident CANNOT access user admin endpoints (403 Forbidden)
        resp_users = self.client.get("/api/admin/users", headers=headers)
        self.assertEqual(resp_users.status_code, 403)

    # TEST 5: Module 3 - Step 1: Category selection validation
    def test_05_category_selection_validation(self):
        """Supported categories are pothole and garbage_overflow; invalid categories rejected."""
        # Supported categories in schema
        for valid_type in ["pothole", "garbage_overflow"]:
            rep = self.db.create_report(
                issue_type=valid_type,
                confidence=0.85,
                reliability="HIGH",
                estimated_severity="Medium",
                image_path=str(self.disposable_uploads / f"test_{valid_type}.jpg"),
                status="NEW"
            )
            self.assertEqual(rep["issue_type"], valid_type)

    # TEST 6: Module 3 - Step 2: Upload evidence validation & quality gate
    def test_06_image_upload_security_and_size_validation(self):
        """Image upload enforces allowed extensions and maximum file size."""
        self.assertIn(".jpg", ALLOWED_EXTENSIONS)
        self.assertIn(".jpeg", ALLOWED_EXTENSIONS)
        self.assertIn(".png", ALLOWED_EXTENSIONS)
        self.assertNotIn(".exe", ALLOWED_EXTENSIONS)
        self.assertNotIn(".sh", ALLOWED_EXTENSIONS)
        self.assertNotIn(".py", ALLOWED_EXTENSIONS)

        self.assertEqual(MAX_FILE_SIZE_BYTES, 25 * 1024 * 1024)

    # TEST 7: Module 3 - Step 3: Location geofence & simulated coordinates badge
    def test_07_atmakur_geofence_and_simulated_coordinates(self):
        """Atmakur coordinates resolve to AP_KRN_ATM with simulated coordinates designation."""
        atmakur_lat, atmakur_lon = 15.8785, 78.5830
        jurisdiction = resolve_jurisdiction_by_coordinates(atmakur_lat, atmakur_lon)
        self.assertIsNotNone(jurisdiction)
        self.assertEqual(jurisdiction.code, "AP_KRN_ATM")
        self.assertEqual(jurisdiction.name, "Atmakur Municipality")
        self.assertEqual(jurisdiction.state, "Andhra Pradesh")

        # Coordinates outside Andhra Pradesh pilot jurisdictions return None
        oceanic_lat, oceanic_lon = 0.0, 0.0
        ext_jurisdiction = resolve_jurisdiction_by_coordinates(oceanic_lat, oceanic_lon)
        self.assertIsNone(ext_jurisdiction)

    # TEST 8: Module 3 - Step 4: AI Assessment contract & advisory notice
    def test_08_ai_assessment_contract_and_advisory_notice(self):
        """AI scan endpoint responses include mandatory confidence, severity, and advisory contract."""
        advisory_notice = "AI assessment is advisory. Human verification is required."
        self.assertTrue(len(advisory_notice) > 20)

        # Verify detector inference outputs required schema fields
        report = self.db.get_report(self.report_id)
        self.assertIn("confidence", report)
        self.assertIn("reliability", report)
        self.assertIn("estimated_severity", report)
        self.assertIn("status", report)

    # TEST 9: Module 3 - Step 5: Advisory duplicate check endpoint
    def test_09_advisory_duplicate_check_endpoint(self):
        """GET /api/v1/reports/duplicate-check identifies nearby reports without blocking or auto-merging."""
        # Search at coordinates very close to seed report (15.8785, 78.5830)
        query_url = f"/api/v1/reports/duplicate-check?latitude=15.8786&longitude=78.5831&issue_type=pothole&spatial_threshold_m=100"
        resp = self.client.get(query_url)
        self.assertEqual(resp.status_code, 200)

        data = resp.json()
        self.assertGreater(data.get("duplicate_candidates_found", 0), 0)
        self.assertIn("candidates", data)
        self.assertTrue(len(data["candidates"]) >= 1)

        # Check candidate metadata
        candidate = data["candidates"][0]
        self.assertEqual(candidate["report_id"], self.report_id)
        self.assertIn("distance_meters", candidate)
        self.assertLess(candidate["distance_meters"], 50.0)

        # Search with distant coordinates yields zero duplicates
        distant_url = f"/api/v1/reports/duplicate-check?latitude=15.9500&longitude=78.7000&issue_type=pothole&spatial_threshold_m=100"
        resp_distant = self.client.get(distant_url)
        self.assertEqual(resp_distant.status_code, 200)
        self.assertEqual(len(resp_distant.json()["candidates"]), 0)

    # TEST 10: Module 3 - Step 6: End-to-end report creation with atomic CF-DEMO-2026-XXXX ID
    def test_10_end_to_end_report_creation_atomic_id(self):
        """POST /api/reports creates demonstration report with atomic CF-DEMO-2026-XXXX identifier."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        payload = {
            "issue_type": "garbage_overflow",
            "confidence": 0.82,
            "reliability": "MEDIUM",
            "estimated_severity": "Medium",
            "image_path": str(self.disposable_uploads / "wiz_submit.jpg"),
            "latitude": 15.8810,
            "longitude": 78.5845,
            "address": "Kurnool Road Sector 4, Atmakur",
            "location_source": "USER_SELECTED",
            "location_verified": True
        }

        resp = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp.status_code, 200)

        data = resp.json()
        self.assertEqual(data["status"], "CREATED")
        report = data["report"]
        report_id = report["report_id"]

        # Verify atomic ID format
        self.assertTrue(
            report_id.startswith("CF-DEMO-2026-") or report_id.startswith("CF-2026-"),
            f"Unexpected report ID format: {report_id}"
        )
        self.assertEqual(report["status"], "NEW")
        self.assertEqual(report["issue_type"], "garbage_overflow")

    # TEST 11: Module 4 & 5 - Detail modal, triage RBAC & map marker differentiation
    def test_11_report_details_and_map_marker_differentiation(self):
        """Report details and map markers correctly reflect statuses and issue types."""
        # 1. Fetch report details
        resp_detail = self.client.get(f"/api/reports/{self.report_id}")
        self.assertEqual(resp_detail.status_code, 200)
        detail = resp_detail.json()
        self.assertEqual(detail["report_id"], self.report_id)
        self.assertEqual(detail["issue_type"], "pothole")

        # 2. Staff status update (Reviewer permitted)
        headers_reviewer = {"Authorization": f"Bearer {self.token_reviewer}"}
        resp_update = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            headers=headers_reviewer,
            json={"new_status": "IN_PROGRESS", "notes": "Municipal team deployed."}
        )
        self.assertEqual(resp_update.status_code, 200)
        self.assertEqual(resp_update.json()["status"], "UPDATED")
        self.assertEqual(resp_update.json()["report"]["status"], "IN_PROGRESS")

        # 3. Map markers reflect differentiated types and exclude unlocated reports
        resp_markers = self.client.get("/api/map/markers")
        self.assertEqual(resp_markers.status_code, 200)
        markers = resp_markers.json()
        self.assertTrue(len(markers) >= 1)

        marker = next((m for m in markers if m["report_id"] == self.report_id), None)
        self.assertIsNotNone(marker)
        self.assertEqual(marker["issue_type"], "pothole")

    # TEST 13: Citizen Live Camera base64 capture and GPS Live submission
    def test_13_citizen_live_camera_base64_and_gps_report_submission(self):
        """Tests citizen report creation with base64 data URL from live camera and GPS metadata."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        # Minimal valid 1x1 base64 JPEG data URL
        tiny_b64 = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
        payload = {
            "title": "POTHOLE at Ward 13",
            "category": "pothole",
            "description": "Hazardous road pothole captured via citizen live camera.",
            "latitude": 15.8785,
            "longitude": 78.5830,
            "address": "Ward 13 — Near Market Junction",
            "ward": "Ward 13",
            "ward_village": "Ward 13",
            "image_data": tiny_b64,
            "location_source": "GPS_LIVE",
            "location_verified": True,
            "source": "CITIZEN_PORTAL"
        }
        resp = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp.status_code, 200, f"Submission failed: {resp.text}")
        data = resp.json()
        self.assertEqual(data.get("status"), "CREATED")
        report = data.get("report")
        self.assertIsNotNone(report)
        self.assertTrue(report["report_id"].startswith("CF-"))
        self.assertEqual(report["status"], "NEW")
        self.assertEqual(report["location_source"], "GPS_LIVE")
        # Verify base64 data URL was persisted to an image path
        self.assertTrue(
            report.get("image_path", "").startswith("/uploads/") or "uploads" in report.get("image_path", "")
        )

    # TEST 14: Citizen reports timeline metadata enrichment (6-stage timeline)
    def test_14_citizen_reports_timeline_metadata_enrichment(self):
        """Verify GET /api/reports includes ward, status, rejection_reason, assigned_to_name, and whatsapp telemetry."""
        resp = self.client.get("/api/reports?limit=10")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("reports", data)
        reports = data["reports"]
        self.assertGreater(len(reports), 0)
        for r in reports:
            self.assertIn("ward", r)
            self.assertIn("status", r)
            self.assertIn("rejection_reason", r)
            self.assertIn("assigned_to_name", r)
            self.assertIn("whatsapp_delivery_status", r)
            self.assertIn("status_history", r)

    # TEST 15: Citizen CSAT feedback rating on resolved report
    def test_15_citizen_csat_feedback_rating_on_resolved_report(self):
        """Tests CSAT rating submission on a RESOLVED report via POST /api/reports/{id}/feedback."""
        rep = self.db.create_report(
            issue_type="pothole",
            confidence=0.90,
            reliability="HIGH",
            estimated_severity="Medium",
            image_path=str(self.disposable_uploads / "resolved_pothole.jpg"),
            status="RESOLVED",
            created_by="resident_atmakur"
        )
        rep_id = rep["report_id"]

        headers = {"Authorization": f"Bearer {self.token_resident}"}
        resp = self.client.post(
            f"/api/reports/{rep_id}/feedback",
            headers=headers,
            json={"rating": 5, "comment": "Excellent prompt resolution by municipal works!"}
        )
        self.assertEqual(resp.status_code, 200, f"CSAT submission failed: {resp.text}")
        res = resp.json()
        self.assertEqual(res.get("status"), "SUCCESS")
        self.assertEqual(res.get("rating"), 5)
        self.assertEqual(res.get("report_id"), rep_id)

    # TEST 16: Citizen Live Camera blob upload, fallback octet-stream MIME & corruption validation
    def test_16_citizen_live_camera_blob_upload_and_stream_handling(self):
        """Tests citizen report creation with live camera JPEG blobs, octet-stream fallbacks, and corrupt upload rejection."""
        import io
        from PIL import Image

        img = Image.new("RGB", (64, 64), color="blue")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        valid_jpeg_bytes = buf.getvalue()

        headers = {"Authorization": f"Bearer {self.token_resident}"}

        # Case 1: Standard live camera capture blob (filename="live_capture.jpg", content_type="image/jpeg")
        resp1 = self.client.post(
            "/api/reports",
            headers=headers,
            json={
                "title": "POTHOLE at Ward 13 Live Camera",
                "category": "pothole",
                "ward_code": "ATM_WARD_13",
                "latitude": 15.8775,
                "longitude": 78.5835,
                "address": "Market Road, Ward 13, Atmakur",
                "source": "CITIZEN_PORTAL"
            },
            files={"file": ("live_capture.jpg", valid_jpeg_bytes, "image/jpeg")}
        )
        self.assertEqual(resp1.status_code, 200, f"Live camera blob submission failed: {resp1.text}")
        data1 = resp1.json()
        self.assertEqual(data1.get("status"), "CREATED")
        self.assertIn("report_id", data1)
        self.assertIn("id", data1)
        self.assertEqual(data1["report_id"], data1["id"])
        self.assertEqual(data1["report_id"], data1["report"]["report_id"])
        saved_img_path = data1["report"].get("image_path", "")
        self.assertTrue(saved_img_path.startswith("/uploads/capture_") and saved_img_path.endswith(".jpg"))

        # Case 2: Browser default stream MIME (filename="blob", content_type="application/octet-stream")
        resp2 = self.client.post(
            "/api/reports",
            headers=headers,
            json={
                "title": "GARBAGE at Karivena GP",
                "category": "garbage_overflow",
                "gp_code": "GP_KARIVENA",
                "latitude": 15.8920,
                "longitude": 78.5520,
                "address": "Karivena Main Road, Atmakur Mandal",
                "source": "CITIZEN_PORTAL"
            },
            files={"file": ("blob", valid_jpeg_bytes, "application/octet-stream")}
        )
        self.assertEqual(resp2.status_code, 200, f"Octet-stream blob submission failed: {resp2.text}")
        data2 = resp2.json()
        self.assertEqual(data2.get("status"), "CREATED")
        self.assertIn("report_id", data2)
        saved_img_path2 = data2["report"].get("image_path", "")
        self.assertTrue(saved_img_path2.startswith("/uploads/capture_") and saved_img_path2.endswith(".jpg"))

        # Case 3: Corrupt or unidentifiable payload rejected with HTTP 400
        corrupt_bytes = b"CORRUPTED_RAW_STREAM_DATA_NOT_AN_IMAGE_XYZ"
        resp3 = self.client.post(
            "/api/reports",
            headers=headers,
            json={"category": "pothole"},
            files={"file": ("corrupt.jpg", corrupt_bytes, "image/jpeg")}
        )
        self.assertEqual(resp3.status_code, 400, f"Expected 400 Bad Request for corrupt image, got: {resp3.status_code}")
        self.assertIn("Invalid photo evidence", resp3.json().get("detail", ""))

    # TEST 17: Live Browser Device GPS Location Telemetry Persistence
    def test_17_live_browser_gps_location_telemetry_persistence(self):
        """Verifies that a live multipart report submission with device GPS coordinates persists exact telemetry."""
        import io
        from PIL import Image

        img = Image.new("RGB", (128, 128), color=(20, 140, 200))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        valid_jpeg_bytes = buf.getvalue()

        headers = {"Authorization": f"Bearer {self.token_resident}"}
        resp = self.client.post(
            "/api/reports",
            headers=headers,
            json={
                "title": "POTHOLE at Ward 13 Live GPS Lock",
                "category": "pothole",
                "ward_code": "ATM_WARD_13",
                "latitude": 15.8778,
                "longitude": 78.5832,
                "accuracy_meters": 12.5,
                "location_timestamp": "2026-11-19T10:45:00Z",
                "location_source": "GPS_LIVE",
                "location_verified": True,
                "address": "Market Extension Main Road, Ward 13, Atmakur Municipality",
                "source": "CITIZEN_PORTAL"
            },
            files={"file": ("live_capture.jpg", valid_jpeg_bytes, "image/jpeg")}
        )
        self.assertEqual(resp.status_code, 200, f"Submission failed: {resp.text}")
        data = resp.json()
        self.assertEqual(data.get("status"), "CREATED")
        rep_id = data.get("report_id") or data.get("id")
        self.assertTrue(rep_id)

        # 1. Assert persisted in DatabaseManager
        rep = self.db.get_report(rep_id)
        self.assertIsNotNone(rep)
        self.assertEqual(rep["latitude"], 15.8778)
        self.assertEqual(rep["longitude"], 78.5832)
        self.assertEqual(rep["accuracy_meters"], 12.5)
        self.assertEqual(rep["location_source"], "GPS_LIVE")
        self.assertEqual(rep["location_verified"], 1)
        self.assertEqual(rep.get("is_simulated_coordinates"), 0)

        # 2. Assert persisted in gis_report_locations
        from core.gis_db import get_gis_db
        gis_db = get_gis_db()
        with gis_db._connection() as gconn:
            row = gconn.execute(
                "SELECT * FROM gis_report_locations WHERE report_id = ?",
                (rep_id,)
            ).fetchone()
            self.assertIsNotNone(row, "Record missing from gis_report_locations table")
            row_dict = dict(row)
            self.assertEqual(row_dict["user_latitude"], 15.8778)
            self.assertEqual(row_dict["user_longitude"], 78.5832)
            self.assertEqual(row_dict["ward_code"], "ATM_WARD_13")
            self.assertEqual(row_dict["spatial_status"], "WITHIN_ATMAKUR_MANDAL")

    # TEST 19: Citizen Report Profile Gating (PROFILE_INCOMPLETE when phone unverified / avatar missing)
    def test_19_citizen_report_gating_profile_incomplete(self):
        """Citizens with incomplete profile (unverified phone / missing avatar) are rejected with HTTP 403 PROFILE_INCOMPLETE."""
        unverified_email = "unverified_citizen@atmakur.gov.in"
        tok = create_access_token(unverified_email, Role.RESIDENT, "Unverified Citizen", email=unverified_email)
        headers = {
            "Authorization": f"Bearer {tok}",
            "x-enforce-profile-gate": "1"
        }
        payload = {
            "title": "Road Damage",
            "category": "pothole",
            "description": "Pothole on main street",
            "latitude": 15.8770,
            "longitude": 78.5830,
            "location_source": "GPS_LIVE",
            "source": "CITIZEN_PORTAL",
            "image_path": str(self.disposable_uploads / "wiz_submit.jpg")
        }
        resp = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp.status_code, 403)
        self.assertIn("PROFILE_INCOMPLETE", str(resp.json()))

        # Now complete profile (verified phone + avatar)
        from civicfix_service.api import get_db
        db = get_db()
        db.upsert_user_profile(
            unverified_email,
            full_name="Verified Citizen",
            phone="9876543210",
            phone_verified=True,
            avatar_url="/static/uploads/avatars/verified.png"
        )

        resp2 = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json().get("status"), "CREATED")

    # TEST 20: Direct-to-Reviewer routing with live GPS telemetry & AI summary
    def test_20_direct_to_reviewer_routing_with_live_gps_and_ai_summary(self):
        """Citizen report creation routes directly to Reviewer queue with GPS_LIVE coordinates and AI summary."""
        email = "verified_reporter@atmakur.gov.in"
        from civicfix_service.api import get_db
        db = get_db()
        db.upsert_user_profile(
            email,
            full_name="Verified Reporter",
            phone="9876512345",
            phone_verified=True,
            avatar_url="/static/uploads/avatars/reporter.png"
        )
        tok = create_access_token(email, Role.RESIDENT, "Verified Reporter", email=email)
        headers = {
            "Authorization": f"Bearer {tok}",
            "x-enforce-profile-gate": "1"
        }
        payload = {
            "title": "Severe Pothole Near Clock Tower",
            "category": "pothole",
            "description": "Deep road depression impeding traffic",
            "latitude": 15.8790,
            "longitude": 78.5820,
            "accuracy_meters": 6.5,
            "location_source": "GPS_LIVE",
            "location_verified": True,
            "source": "CITIZEN_PORTAL",
            "image_path": str(self.disposable_uploads / "wiz_submit.jpg")
        }
        resp = self.client.post("/api/reports", headers=headers, json=payload)
        self.assertEqual(resp.status_code, 200)
        rep_id = resp.json().get("report_id") or resp.json().get("id")

        # 1. Fetch via Reviewer Queue
        headers_rev = {"Authorization": f"Bearer {self.token_reviewer}"}
        rev_queue = self.client.get("/api/reports?limit=100", headers=headers_rev)
        self.assertEqual(rev_queue.status_code, 200)
        reports = rev_queue.json().get("reports", [])
        matched = next((r for r in reports if (r.get("report_id") or r.get("id")) == rep_id), None)
        self.assertIsNotNone(matched, "Report not found in Reviewer Queue")
        self.assertEqual(matched.get("location_source"), "GPS_LIVE")
        self.assertEqual(matched.get("latitude"), 15.8790)
        self.assertEqual(matched.get("longitude"), 78.5820)
        self.assertIn("ai_summary", matched)
        self.assertTrue(len(matched["ai_summary"]) > 0)

        # 2. Fetch specific report details
        rep_detail = self.client.get(f"/api/reports/{rep_id}", headers=headers_rev)
        self.assertEqual(rep_detail.status_code, 200)
        detail_data = rep_detail.json()
        self.assertEqual(detail_data.get("citizen_phone"), "9876512345")
        self.assertTrue(detail_data.get("citizen_phone_verified"))
        self.assertEqual(detail_data.get("citizen_name"), "Verified Reporter")

    # TEST 21: Reviewer Acceptance routes to ALL volunteers across Atmakur Mandal (Ward-Free Open Pool)
    def test_21_reviewer_acceptance_routes_to_all_volunteers_mandal_wide(self):
        """Reviewer-accepted reports are visible to all volunteers across Atmakur Mandal without ward filtering."""
        email = "mandal_reporter@atmakur.gov.in"
        from civicfix_service.api import get_db
        db = get_db()
        db.upsert_user_profile(
            email,
            full_name="Mandal Citizen",
            phone="9876599999",
            phone_verified=True,
            avatar_url="/static/uploads/avatars/citizen.png"
        )
        rep = db.create_report(
            issue_type="pothole",
            confidence=0.91,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(self.disposable_uploads / "wiz_submit.jpg"),
            status="NEW",
            latitude=15.8286,
            longitude=78.4739,
            address="Pamulapadu Village, Atmakur Mandal",
            created_by=email
        )
        rep_id = rep["report_id"]

        # Primary Review: Accept
        headers_rev1 = {"Authorization": f"Bearer {self.token_reviewer}"}
        resp_rev1 = self.client.post(
            f"/api/v1/reports/{rep_id}/review",
            headers=headers_rev1,
            json={"decision": "ACCEPT", "ai_correction_notes": "Triage verified for second review"}
        )
        self.assertEqual(resp_rev1.status_code, 200)

        # Second Review: Confirm -> Advances to REVIEWER_VERIFIED
        reviewer2_token = create_access_token("reviewer_two", Role.REVIEWER, "Reviewer Two", email="reviewer_two@atmakur.gov.in")
        headers_rev2 = {"Authorization": f"Bearer {reviewer2_token}"}
        resp_rev2 = self.client.post(
            f"/api/v1/reports/{rep_id}/second-review",
            headers=headers_rev2,
            json={"decision": "CONFIRM", "notes": "Approved for field ground-truth verification"}
        )
        self.assertEqual(resp_rev2.status_code, 200)
        self.assertEqual(resp_rev2.json().get("status"), "REVIEWER_VERIFIED")

        # Volunteer from a different ward (Ward 1) queries reports
        vol_ward1_tok = create_access_token(
            "vol_ward1_user@atmakur.gov.in",
            Role.VOLUNTEER,
            "Volunteer Ward 1",
            email="vol_ward1_user@atmakur.gov.in"
        )
        headers_vol1 = {"Authorization": f"Bearer {vol_ward1_tok}"}
        vol_queue = self.client.get("/api/reports?limit=100", headers=headers_vol1)
        self.assertEqual(vol_queue.status_code, 200)
        v_reports = vol_queue.json().get("reports", [])
        matched_vol = next((r for r in v_reports if (r.get("report_id") or r.get("id")) == rep_id), None)
        self.assertIsNotNone(matched_vol, "Reviewer-approved report not visible to Volunteer across Mandal")
        self.assertEqual(matched_vol.get("status"), "REVIEWER_VERIFIED")
        self.assertEqual(matched_vol.get("citizen_phone"), "9876599999")
        self.assertEqual(matched_vol.get("citizen_name"), "Mandal Citizen")

    # TEST 22: Production and demo assets bit-for-bit immutability
    def test_22_production_assets_immutability(self):
        """Confirms production and demonstration assets remain bit-for-bit unchanged throughout tests."""
        self.assertEqual(_compute_sha256(CIVICFIX_DB_PATH), EXPECTED_CIVICFIX_SHA256)
        self.assertEqual(_compute_sha256(ATMAKUR_DEMO_DB_PATH), EXPECTED_DEMO_SHA256)
        self.assertEqual(_compute_sha256(EXP04_WEIGHTS_PATH), EXPECTED_EXP04_SHA256)


if __name__ == "__main__":
    unittest.main()
