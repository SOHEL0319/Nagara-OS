"""
CivicFix AI — Workstream D / Phase 4: Role-Specific Workspaces Test Suite
File: tests/test_r06_role_workspaces.py

Comprehensive automated verification for Phase 4:
1. Module 6: Field Volunteer Dashboard (Task claim workflow & status update to ASSIGNED).
2. Module 6: Field Volunteer Verification (Photo & notes submission, status transition to VERIFIED).
3. Module 6: Volunteer Boundary & RBAC Enforcement (Strict block on status updates, triage, user management, and exports).
4. Module 7: Reviewer Triage Workflow (Report approval advancing to IN_PROGRESS with operator notes).
5. Module 7: Reviewer Category & Severity Reclassification (Reclassification audit note in status_history).
6. Module 7: Reviewer Advisory Spatial Duplicate Linking (Link candidate duplicate to parent report).
7. Module 7: Reviewer Mandatory Reason for Rejection (400 Bad Request on empty notes; 200 on valid justification).
8. Module 8: Administrator User & Role Management (Zero credential/token/password leakage in GET /api/v1/admin/users).
9. Module 8: Administrator Demonstration Role Assignment (PATCH /api/v1/admin/users/{username}/role).
10. Module 8: Administrator Controlled Demonstration Data Export (Strictly writes to authorized demo exports directory).
11. Module 9: Municipal Observer Strictly Read-Only Mode (200 on read views; 403 Forbidden on all mutation endpoints).
12. Mandatory Safeguards & Immutability assertions (civicfix.db, atmakur_demo.db, best.pt invariant).
"""

import hashlib
import inspect
import json
import os
from pathlib import Path
import sqlite3
import tempfile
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
from core.auth import (
    AuthenticatedUser,
    create_access_token,
    CREDENTIALS_FILE,
)
from core.database import DatabaseManager, DB_PATH
from core.firestore_db import FirestoreRepository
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
    def __init__(
        self,
        status_code: int,
        data: typing.Any = None,
        text: str = "",
        headers: typing.Optional[dict] = None,
        content: bytes = b""
    ):
        self.status_code = status_code
        self._data = data
        self.headers = headers or {}
        if content:
            self.content = content
        elif text:
            self.content = text.encode("utf-8", errors="replace")
        elif data is not None:
            self.content = json.dumps(data).encode("utf-8")
        else:
            self.content = b""

        if text:
            self.text = text
        elif data is not None:
            self.text = json.dumps(data)
        elif content:
            try:
                self.text = content.decode("utf-8")
            except UnicodeDecodeError:
                self.text = content.decode("latin-1", errors="replace")
        else:
            self.text = ""

    def json(self):
        if self._data is not None:
            return self._data
        return json.loads(self.text) if self.text else {}


class InProcessTestClient:
    """Fast, socket-free in-process client for testing FastAPI endpoints within the sandbox."""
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
        method = method.upper()
        parsed_url = urllib.parse.urlparse(url)
        path = parsed_url.path
        query_string = parsed_url.query
        query_params = urllib.parse.parse_qs(query_string)

        raw_headers = []
        if headers:
            for k, v in headers.items():
                raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": raw_headers,
            "query_string": query_string.encode("latin-1")
        }
        req = Request(scope)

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
                    if json_body is not None:
                        try:
                            from pydantic import BaseModel
                            if target_cls is not None and inspect.isclass(target_cls) and issubclass(target_cls, BaseModel):
                                kwargs[name] = target_cls(**json_body)
                            else:
                                kwargs[name] = json_body
                        except Exception:
                            kwargs[name] = json_body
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

            if isinstance(endpoint_res, JSONResponse):
                status_code = endpoint_res.status_code
                body_data = json.loads(endpoint_res.body.decode("utf-8"))
                headers_dict = dict(endpoint_res.headers) if hasattr(endpoint_res, "headers") else {}
                return InProcessResponse(status_code, body_data, headers=headers_dict, content=endpoint_res.body)
            elif isinstance(endpoint_res, (dict, list)):
                return InProcessResponse(200, endpoint_res)
            elif isinstance(endpoint_res, Response):
                headers_dict = dict(endpoint_res.headers) if hasattr(endpoint_res, "headers") else {}
                try:
                    text_content = endpoint_res.body.decode("utf-8")
                except UnicodeDecodeError:
                    text_content = endpoint_res.body.decode("latin-1", errors="replace")
                return InProcessResponse(endpoint_res.status_code, text=text_content, headers=headers_dict, content=endpoint_res.body)
            else:
                return InProcessResponse(200, {"data": str(endpoint_res)})

        except HTTPException as he:
            return InProcessResponse(he.status_code, {"detail": he.detail})
        except Exception as e:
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

    def delete(
        self,
        url: str,
        headers: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("DELETE", url, headers=headers)


class TestR06RoleWorkspaces(unittest.TestCase):
    """Full Phase 4 Role Workspaces (Modules 6, 7, 8, 9) Verification Suite."""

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
        cls.test_dir = tempfile.mkdtemp(prefix="civicfix_phase4_test_")
        cls.disposable_db_path = Path(cls.test_dir) / "disposable_demo.db"
        cls.disposable_uploads = Path(cls.test_dir) / "uploads"
        cls.disposable_annotated = Path(cls.test_dir) / "annotated"
        cls.disposable_exports = Path(cls.test_dir) / "exports"
        cls.disposable_uploads.mkdir(parents=True, exist_ok=True)
        cls.disposable_annotated.mkdir(parents=True, exist_ok=True)
        cls.disposable_exports.mkdir(parents=True, exist_ok=True)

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

        # 3. Create Seed Reports in disposable DB for role workflows
        cls.seed_report_1 = cls.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="High",
            image_path=str(cls.disposable_uploads / "seed_pothole_1.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "seed_pothole_ann_1.jpg"),
            latitude=15.8785,
            longitude=78.5830,
            address="Near RTC Bus Stand, Atmakur (SIMULATED COORDINATES)",
            status="NEW"
        )
        cls.report_id_1 = cls.seed_report_1["report_id"]

        cls.seed_report_2 = cls.db.create_report(
            issue_type="pothole",
            confidence=0.85,
            reliability="HIGH",
            estimated_severity="Medium",
            image_path=str(cls.disposable_uploads / "seed_pothole_2.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "seed_pothole_ann_2.jpg"),
            latitude=15.8786,
            longitude=78.5831,
            address="Near Clock Tower, Atmakur (SIMULATED COORDINATES)",
            status="NEW"
        )
        cls.report_id_2 = cls.seed_report_2["report_id"]

        # 4. Generate Auth Tokens for all roles
        cls.token_resident = create_access_token("resident_atmakur", Role.RESIDENT, "Atmakur Resident")
        cls.token_volunteer = create_access_token("volunteer_ravi", Role.VOLUNTEER, "Volunteer Ravi")
        cls.token_reviewer = create_access_token("reviewer_anita", Role.REVIEWER, "Reviewer Anita")
        cls.token_admin = create_access_token("admin_sohel", Role.ADMINISTRATOR, "Admin Sohel")
        cls.token_head = create_access_token("head_commissioner", Role.MUNICIPAL_HEAD, "Head Commissioner")
        cls.token_observer = create_access_token("observer_commissioner", Role.OBSERVER, "Observer Commissioner")

        cls.client = InProcessTestClient(app)

    @classmethod
    def tearDownClass(cls):
        # Reset DB instance to original
        DatabaseManager.restore_production_instance()

        # Clean up temporary test directory
        try:
            import shutil
            shutil.rmtree(cls.test_dir, ignore_errors=True)
        except Exception:
            pass

    def test_01_volunteer_claims_open_task(self):
        """Module 6: Volunteer claims an open report task and status updates to ASSIGNED."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_1}/claim",
            headers=headers,
            json={"claimed_by": "volunteer_ravi", "notes": "Volunteer Ravi claimed for field verification"}
        )
        self.assertEqual(resp.status_code, 200, f"Claim response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "CLAIMED")
        self.assertEqual(data["report_id"], self.report_id_1)
        self.assertEqual(data["claimed_by"], "volunteer_ravi")

        # Verify DB state
        rep = self.db.get_report(self.report_id_1)
        self.assertEqual(rep["claimed_by_user_id"], "volunteer_ravi")
        self.assertEqual(rep["status"], "ASSIGNED")

    def test_02_volunteer_submits_field_verification(self):
        """Module 6: Volunteer submits on-site field verification notes and evidence photo."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_1}/field-verify",
            headers=headers,
            json={
                "verified_by": "volunteer_ravi",
                "notes": "Ground truth verified: ~40cm road crater with loose asphalt edges near RTC Bus Stand.",
                "photo_url": "/storage/uploads/verification_demo_01.jpg",
                "verification_status": "VERIFIED"
            }
        )
        self.assertEqual(resp.status_code, 200, f"Field verify response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "VERIFIED")
        self.assertEqual(data["report_status"], "VERIFIED")

        # Verify DB state
        rep = self.db.get_report(self.report_id_1)
        self.assertEqual(rep["status"], "VERIFIED")
        self.assertEqual(rep["verified_by_user_id"], "volunteer_ravi")
        self.assertIn("Ground truth verified", rep["field_verification_notes"])

    def test_03_volunteer_strictly_forbidden_from_admin_and_triage_actions(self):
        """Module 6: Volunteer cannot execute reviewer triage, status update, user management, or exports."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}

        # Status update forbidden
        resp = self.client.patch(
            f"/api/reports/{self.report_id_1}/status",
            headers=headers,
            json={"new_status": "RESOLVED", "notes": "Volunteer trying to resolve"}
        )
        self.assertEqual(resp.status_code, 403)

        # Reclassify forbidden
        resp = self.client.patch(
            f"/api/v1/reports/{self.report_id_1}/reclassify",
            headers=headers,
            json={"issue_type": "garbage_overflow", "estimated_severity": "High", "notes": "Volunteer trying to reclassify"}
        )
        self.assertEqual(resp.status_code, 403)

        # User management forbidden
        resp = self.client.get("/api/v1/admin/users", headers=headers)
        self.assertEqual(resp.status_code, 403)

        # Data export forbidden
        resp = self.client.post("/api/v1/admin/export", headers=headers)
        self.assertEqual(resp.status_code, 403)

    def test_04_reviewer_approves_report_to_in_progress(self):
        """Module 7: Reviewer approves report, transitioning status to IN_PROGRESS with operator notes."""
        headers = {"Authorization": f"Bearer {self.token_reviewer}"}
        resp = self.client.patch(
            f"/api/reports/{self.report_id_1}/status",
            headers=headers,
            json={"new_status": "IN_PROGRESS", "notes": "Approved by Reviewer Anita for municipal works"}
        )
        self.assertEqual(resp.status_code, 200, f"Approve response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "UPDATED")
        self.assertEqual(data["report"]["status"], "IN_PROGRESS")

        # Verify DB state
        rep = self.db.get_report(self.report_id_1)
        self.assertEqual(rep["status"], "IN_PROGRESS")

    def test_05_reviewer_reclassifies_category_and_severity(self):
        """Module 7: Reviewer reclassifies report category and severity with audit notes."""
        headers = {"Authorization": f"Bearer {self.token_reviewer}"}
        resp = self.client.patch(
            f"/api/v1/reports/{self.report_id_2}/reclassify",
            headers=headers,
            json={
                "issue_type": "garbage_overflow",
                "estimated_severity": "High",
                "notes": "Reclassified to municipal garbage overflow based on evidence photo."
            }
        )
        self.assertEqual(resp.status_code, 200, f"Reclassify response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "RECLASSIFIED")
        self.assertEqual(data["issue_type"], "garbage_overflow")
        self.assertEqual(data["estimated_severity"], "High")

        # Verify DB state
        rep = self.db.get_report(self.report_id_2)
        self.assertEqual(rep["issue_type"], "garbage_overflow")
        self.assertEqual(rep["estimated_severity"], "High")

    def test_06_reviewer_links_advisory_duplicate(self):
        """Module 7: Reviewer links a secondary report as a duplicate of the primary report."""
        headers = {"Authorization": f"Bearer {self.token_reviewer}"}
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_2}/link-duplicate",
            headers=headers,
            json={
                "duplicate_of_report_id": self.report_id_1,
                "notes": "Advisory match confirmed: duplicate submission of same hazard within 15 meters."
            }
        )
        self.assertEqual(resp.status_code, 200, f"Link duplicate response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "DUPLICATE_LINKED")
        self.assertEqual(data["report_id"], self.report_id_2)
        self.assertEqual(data["duplicate_of_report_id"], self.report_id_1)

        # Verify DB state
        rep = self.db.get_report(self.report_id_2)
        self.assertEqual(rep["duplicate_of_report_id"], self.report_id_1)

    def test_07_reviewer_rejection_requires_mandatory_audit_reason(self):
        """Module 7: Rejection without notes is rejected with HTTP 400; valid notes succeeds with REJECTED."""
        headers = {"Authorization": f"Bearer {self.token_reviewer}"}

        # Attempt rejection with empty notes -> Expect 400 Bad Request
        resp_fail = self.client.patch(
            f"/api/reports/{self.report_id_2}/status",
            headers=headers,
            json={"new_status": "REJECTED", "notes": "  "}
        )
        self.assertEqual(resp_fail.status_code, 400)
        self.assertIn("mandatory", resp_fail.json().get("detail", "").lower())

        # Attempt rejection with valid justification notes -> Expect 200 OK
        resp_ok = self.client.patch(
            f"/api/reports/{self.report_id_2}/status",
            headers=headers,
            json={"new_status": "REJECTED", "notes": "False positive: road shadow across painted line, not cavity."}
        )
        self.assertEqual(resp_ok.status_code, 200)
        data = resp_ok.json()
        self.assertEqual(data["status"], "UPDATED")
        self.assertEqual(data["report"]["status"], "REJECTED")

        # Verify DB state
        rep = self.db.get_report(self.report_id_2)
        self.assertEqual(rep["status"], "REJECTED")

    def test_08_admin_lists_users_zero_credential_leakage(self):
        """Module 8: Administrator retrieves registered users; zero password hashes or tokens leaked."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.get("/api/v1/admin/users", headers=headers)
        self.assertEqual(resp.status_code, 200)
        resp_data = resp.json()
        self.assertEqual(resp_data["status"], "SUCCESS")
        users = resp_data["users"]
        self.assertIsInstance(users, list)
        self.assertGreaterEqual(len(users), 4)

        for u in users:
            self.assertIn("username", u)
            self.assertIn("role", u)
            self.assertIn("display_name", u)
            # Verify ZERO credential fields
            self.assertNotIn("password", u)
            self.assertNotIn("password_hash", u)
            self.assertNotIn("salt", u)
            self.assertNotIn("token", u)
            self.assertNotIn("_initial_cleartext", u)

    def test_09_admin_updates_user_role(self):
        """Module 8: Administrator updates demonstration account role assignment."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}

        # Update volunteer_ravi to REVIEWER
        resp = self.client.patch(
            "/api/v1/admin/users/volunteer_ravi/role",
            headers=headers,
            json={"role": "REVIEWER"}
        )
        self.assertEqual(resp.status_code, 200, f"Role update response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "UPDATED")
        self.assertEqual(data["user"]["username"], "volunteer_ravi")
        self.assertEqual(data["user"]["role"], "reviewer")

        # Revert back to VOLUNTEER
        resp_revert = self.client.patch(
            "/api/v1/admin/users/volunteer_ravi/role",
            headers=headers,
            json={"role": "VOLUNTEER"}
        )
        self.assertEqual(resp_revert.status_code, 200)
        self.assertEqual(resp_revert.json()["user"]["role"], "volunteer")

    def test_10_admin_exports_demonstration_data_strictly_to_exports_directory(self):
        """Module 8: Administrator exports demonstration data to authorized storage/atmakur_demo_exports/."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.post("/api/v1/admin/export", headers=headers)
        self.assertEqual(resp.status_code, 200, f"Export response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "EXPORTED")
        self.assertGreaterEqual(data["count"], 1)

        destination = Path(data["destination"])
        export_file = destination / data["export_file"]
        self.assertTrue(export_file.exists(), f"Export file does not exist: {export_file}")
        self.assertIn("atmakur_demo_exports", str(destination))

        # Check export content format
        content = json.loads(export_file.read_text(encoding="utf-8"))
        self.assertIsInstance(content, dict)
        self.assertIn("reports", content)
        self.assertIsInstance(content["reports"], list)

    def test_11_observer_strictly_read_only_oversight(self):
        """Module 9: Observer has read access to reports and audits, but HTTP 403 on all mutating actions."""
        headers = {"Authorization": f"Bearer {self.token_observer}"}

        # 1. Read views succeed with 200 OK
        resp_reports = self.client.get("/api/reports?limit=10", headers=headers)
        self.assertEqual(resp_reports.status_code, 200)

        resp_analytics = self.client.get("/api/analytics", headers=headers)
        self.assertEqual(resp_analytics.status_code, 200)

        resp_audits = self.client.get("/api/v1/admin/audit-logs?limit=10", headers=headers)
        self.assertEqual(resp_audits.status_code, 200)

        # 2. All mutating endpoints strictly reject Observer with 403 Forbidden
        mutations = [
            ("POST", f"/api/v1/reports/{self.report_id_1}/claim", {"claimed_by": "obs", "notes": "n"}),
            ("POST", f"/api/v1/reports/{self.report_id_1}/field-verify", {"verified_by": "obs", "notes": "n"}),
            ("PATCH", f"/api/reports/{self.report_id_1}/status", {"new_status": "RESOLVED", "notes": "n"}),
            ("PATCH", f"/api/v1/reports/{self.report_id_1}/reclassify", {"issue_type": "garbage", "notes": "n"}),
            ("POST", f"/api/v1/reports/{self.report_id_1}/link-duplicate", {"duplicate_of_report_id": "CF-1", "notes": "n"}),
            ("PATCH", "/api/v1/admin/users/volunteer_ravi/role", {"role": "ADMINISTRATOR"}),
            ("POST", "/api/v1/admin/export", None),
        ]

        for method, endpoint, body in mutations:
            r = self.client.request(method, endpoint, headers=headers, json_body=body)
            self.assertEqual(
                r.status_code, 403,
                f"Observer was NOT blocked with 403 on {method} {endpoint} (Got {r.status_code})"
            )

    def test_12_volunteer_field_verification_true_and_gps_proximity(self):
        """Phase 3: Volunteer physically verifies report with on-site GPS distance and field photo."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}
        resp = self.client.post(
            f"/api/volunteer/reports/{self.report_id_2}/ground-truth",
            headers=headers,
            json={
                "verdict": "TRUE",
                "notes": "Physical ground verification confirmed pothole.",
                "additional_evidence_notes": "Measured 45cm diameter, 8cm depth.",
                "gps_distance_meters": 18.5,
                "volunteer_latitude": 15.8787,
                "volunteer_longitude": 78.5832,
                "field_evidence_url": "/uploads/test_verification_02.jpg"
            }
        )
        self.assertEqual(resp.status_code, 200, f"Ground-truth verify response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "FIELD_TRUE_VERIFIED")
        self.assertEqual(data["report_id"], self.report_id_2)
        self.assertEqual(data["gps_distance_meters"], 18.5)
        self.assertEqual(data["field_evidence_url"], "/uploads/test_verification_02.jpg")

        rep = self.db.get_report(self.report_id_2)
        self.assertEqual(rep["status"], "FIELD_TRUE_VERIFIED")
        self.assertIn("On-Site Proximity: 18m from site", rep["field_verification_notes"])

    def test_13_volunteer_proxy_rejection_and_reasons(self):
        """Phase 3: Volunteer rejects false / fabricated report with PROXY_SUBMISSION reason."""
        fake_report = self.db.create_report(
            issue_type="pothole",
            confidence=0.75,
            reliability="MEDIUM",
            estimated_severity="Low",
            image_path=str(self.disposable_uploads / "fake_pothole.jpg"),
            latitude=15.8790,
            longitude=78.5840,
            address="Near Bus Stand, Atmakur",
            status="REVIEWER_VERIFIED"
        )
        fake_id = fake_report["report_id"]

        headers = {"Authorization": f"Bearer {self.token_volunteer}"}
        resp = self.client.post(
            f"/api/volunteer/reports/{fake_id}/ground-truth",
            headers=headers,
            json={
                "verdict": "FALSE",
                "notes": "Inspected exact site; clean asphalt, zero damage.",
                "rejection_reason": "PROXY_SUBMISSION",
                "gps_distance_meters": 12.0
            }
        )
        self.assertEqual(resp.status_code, 200, f"Rejection response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "FIELD_FALSE_REJECTED")
        self.assertEqual(data["rejection_reason"], "PROXY_SUBMISSION")

        rep = self.db.get_report(fake_id)
        self.assertEqual(rep["status"], "FIELD_FALSE_REJECTED")

    def test_14_admin_sla_status_and_export_csv(self):
        """Phase 4: Admin SLA countdown monitoring and municipal operations CSV export."""
        headers_admin = {"Authorization": f"Bearer {self.token_admin}"}
        headers_obs = {"Authorization": f"Bearer {self.token_observer}"}

        # 1. SLA Telemetry endpoint
        sla_resp = self.client.get("/api/admin/reports/sla", headers=headers_admin)
        self.assertEqual(sla_resp.status_code, 200)
        sla_data = sla_resp.json()
        self.assertIn("counts", sla_data)
        self.assertIn("sla_reports", sla_data)

        # 2. Operational CSV Export endpoint
        csv_resp = self.client.get("/api/admin/reports/export-csv", headers=headers_admin)
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("report_id,created_at,category,ward_village,status", csv_resp.text)
        self.assertIn("assigned_crew,sla_status,csat_rating", csv_resp.text)

        # 3. RBAC: Observer must receive HTTP 403 Forbidden
        csv_obs_resp = self.client.get("/api/admin/reports/export-csv", headers=headers_obs)
        self.assertEqual(csv_obs_resp.status_code, 403)

    def test_15_municipal_head_ward_coverage_and_audit_export_csv(self):
        """Phase 5: Municipal Head multi-ward coverage matrix and governance audit CSV export."""
        headers_head = {"Authorization": f"Bearer {self.token_head}"}
        headers_resident = {"Authorization": f"Bearer {self.token_resident}"}

        # 1. Multi-ward coverage matrix (20 town wards + 6 villages = 26 zones)
        cov_resp = self.client.get("/api/admin/ward-coverage", headers=headers_head)
        self.assertEqual(cov_resp.status_code, 200)
        cov_data = cov_resp.json()
        self.assertEqual(cov_data["status"], "SUCCESS")
        self.assertEqual(cov_data["total_zones"], 26)
        self.assertEqual(len(cov_data["coverage"]), 26)
        zone_names = [z["zone_name"] for z in cov_data["coverage"]]
        self.assertIn("Ward 1", zone_names)
        self.assertIn("Ward 20", zone_names)
        self.assertIn("Karivena", zone_names)
        self.assertIn("Nallakalva", zone_names)

        # 2. RBAC check on ward coverage: Resident must receive HTTP 403
        cov_res_resp = self.client.get("/api/admin/ward-coverage", headers=headers_resident)
        self.assertEqual(cov_res_resp.status_code, 403)

        # 3. Governance Audit CSV export
        audit_csv_resp = self.client.get("/api/admin/audit-logs/export-csv", headers=headers_head)
        self.assertEqual(audit_csv_resp.status_code, 200)
        self.assertIn("timestamp,report_id,event_type,actor,old_status,new_status,details", audit_csv_resp.text)

        # 4. RBAC check on audit CSV: Resident must receive HTTP 403
        audit_res_resp = self.client.get("/api/admin/audit-logs/export-csv", headers=headers_resident)
        self.assertEqual(audit_res_resp.status_code, 403)

    def test_17_volunteer_4point_checklist_verification(self):
        """Volunteer ground-truth with structured 4-point field checklist."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}
        checklist = {
            "location_match": True,
            "severity_verified": True,
            "safety_hazard": True,
            "authentic_non_proxy": True
        }
        resp = self.client.post(
            f"/api/volunteer/reports/{self.report_id_1}/ground-truth",
            headers=headers,
            json={
                "verdict": "TRUE",
                "notes": "Verified on-site with 4-point physical checklist.",
                "gps_distance_meters": 15.0,
                "checklist_results": checklist
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "FIELD_TRUE_VERIFIED")
        self.assertEqual(data["checklist_results"], checklist)
        rep = self.db.get_report(self.report_id_1)
        self.assertIn("Checklist: Location=OK, Severity=OK, Safety=OK, NonProxy=OK", rep["field_verification_notes"])

    def test_18_whatsapp_webhook_verification_and_delivery_status(self):
        """WhatsApp Meta hub challenge and status webhook receipt."""
        # 1. GET hub challenge verification
        resp_get = self.client.get(
            "/api/whatsapp/webhook?hub.mode=subscribe&hub.challenge=123456&hub.verify_token=civicfix_verify_token"
        )
        self.assertEqual(resp_get.status_code, 200)
        self.assertIn("123456", resp_get.text)

        # 2. Record a test dispatch log first
        from core.personnel import get_personnel_store
        store = get_personnel_store()
        test_mid = "wamid_test_delivery_receipt_999"
        store.record_dispatch_log({
            "report_id": self.report_id_1,
            "recipient_name": "Test Vol",
            "recipient_phone": "919182736329",
            "zone": "Ward 13",
            "message_id": test_mid,
            "delivery_status": "SENT_CLOUD_API"
        })

        # 3. POST webhook event (Meta Cloud API status format)
        resp_post = self.client.post(
            "/api/whatsapp/webhook",
            json={
                "entry": [{
                    "changes": [{
                        "value": {
                            "statuses": [{
                                "id": test_mid,
                                "status": "delivered",
                                "timestamp": "1731850000"
                            }]
                        }
                    }]
                }]
            }
        )
        self.assertEqual(resp_post.status_code, 200)
        self.assertEqual(resp_post.json()["records_updated"], 1)

        # Verify updated delivery status
        logs = store.list_dispatch_logs(report_id=self.report_id_1)
        matched = [l for l in logs if l.get("message_id") == test_mid]
        self.assertTrue(len(matched) > 0)
        self.assertEqual(matched[0]["delivery_status"], "DELIVERED")

    def test_19_whatsapp_diagnostic_test_dispatch(self):
        """Admin triggers diagnostic test WhatsApp alert from +919182736329."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.post(
            "/api/whatsapp/test-dispatch",
            headers=headers,
            json={
                "recipient_phone": "919182736329",
                "recipient_name": "Test Officer",
                "zone": "Ward 13"
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertEqual(data["sender"], "+919182736329")
        self.assertEqual(data["dispatch"]["recipient_phone"], "919182736329")

    def test_20_admin_sla_escalation(self):
        """Admin escalates overdue grievance SLA to CRITICAL."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.post(
            f"/api/admin/reports/{self.report_id_1}/escalate-sla",
            headers=headers,
            json={
                "escalation_reason": "48h SLA breached without repair crew arrival",
                "priority": "CRITICAL"
            }
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ESCALATED_URGENT")
        self.assertEqual(data["priority"], "CRITICAL")
        rep = self.db.get_report(self.report_id_1)
        self.assertEqual(rep["status"], "ESCALATED_URGENT")

    def test_21_pure_python_municipal_pdf_export(self):
        """Admin exports pure-Python PDF 1.4 binary report."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.get("/api/admin/reports/export-pdf", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("content-type"), "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF-1.4"))
        self.assertTrue(resp.content.rstrip().endswith(b"%%EOF"))

        # Verify RBAC: Resident must get 403
        resp_res = self.client.get("/api/admin/reports/export-pdf", headers={"Authorization": f"Bearer {self.token_resident}"})
        self.assertEqual(resp_res.status_code, 403)

    def test_22_municipal_head_rbac_policy_governance(self):
        """Municipal Head views and updates governance and RBAC policy."""
        headers = {"Authorization": f"Bearer {self.token_head}"}
        # 1. Get current policy
        resp_get = self.client.get("/api/admin/rbac-policy", headers=headers)
        self.assertEqual(resp_get.status_code, 200)
        self.assertIn("policy", resp_get.json())

        # 2. Update policy
        resp_post = self.client.post(
            "/api/admin/rbac-policy",
            headers=headers,
            json={
                "require_dual_reviewer_signoff": True,
                "require_volunteer_gps_proximity": True,
                "auto_whatsapp_dispatch_on_review": True,
                "proximity_tolerance_meters": 120.0,
                "sla_hours_window": 36.0,
                "notes": "Tightened municipal turnaround SLA"
            }
        )
        self.assertEqual(resp_post.status_code, 200)
        updated_policy = resp_post.json()["policy"]
        self.assertEqual(updated_policy["proximity_tolerance_meters"], 120.0)
        self.assertEqual(updated_policy["sla_hours_window"], 36.0)

    def test_23_staff_onboard_uniqueness_and_clean_delete(self):
        """Staff onboarding uniqueness guard & idempotent 409 conflict check, plus clean deletion."""
        headers = {
            "Authorization": f"Bearer {self.token_head}",
            "X-User-Email": "sohelpersonal319@gmail.com"
        }
        candidate_email = "test.volunteer.unique@atmakur.gov.in"
        candidate_phone = "919988776655"
        payload = {
            "full_name": "Unique Test Volunteer",
            "role": "Field Volunteer",
            "department": "Citizen Field Corps",
            "assigned_ward": "Ward 5",
            "phone": candidate_phone,
            "email": candidate_email,
            "status": "ACTIVE"
        }

        # 1. First submission should succeed with 200 or 201
        resp_first = self.client.post("/api/admin/personnel", headers=headers, json=payload)
        self.assertIn(resp_first.status_code, (200, 201))
        data_first = resp_first.json()
        self.assertEqual(data_first.get("status"), "SUCCESS")
        created_person = data_first.get("personnel", {})
        person_id = created_person.get("id") or created_person.get("employee_id")
        self.assertTrue(person_id)

        # 2. Duplicate submission with same email & phone must return 409 Conflict
        resp_dup = self.client.post("/api/admin/personnel", headers=headers, json=payload)
        self.assertEqual(resp_dup.status_code, 409)
        self.assertIn("already registered", resp_dup.json().get("detail", ""))

        # 3. Duplicate submission with same phone but different email must also return 409 Conflict
        dup_phone_payload = dict(payload, email="another.email@atmakur.gov.in")
        resp_dup_phone = self.client.post("/api/admin/personnel", headers=headers, json=dup_phone_payload)
        self.assertEqual(resp_dup_phone.status_code, 409)
        self.assertIn("already registered", resp_dup_phone.json().get("detail", ""))

        # 4. Duplicate submission with same email but different phone must also return 409 Conflict
        dup_email_payload = dict(payload, phone="919111222333")
        resp_dup_email = self.client.post("/api/admin/personnel", headers=headers, json=dup_email_payload)
        self.assertEqual(resp_dup_email.status_code, 409)
        self.assertIn("already registered", resp_dup_email.json().get("detail", ""))

        # 5. Clean deletion via DELETE /api/admin/personnel/{person_id}
        resp_del = self.client.delete(f"/api/admin/personnel/{person_id}", headers=headers)
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(resp_del.json().get("status"), "SUCCESS")

        # 6. Subsequent submission after deletion should succeed again
        resp_after_del = self.client.post("/api/admin/personnel", headers=headers, json=payload)
        self.assertIn(resp_after_del.status_code, (200, 201))
        new_person_id = resp_after_del.json().get("personnel", {}).get("id")

        # Clean up created record
        self.client.delete(f"/api/admin/personnel/{new_person_id}", headers=headers)

    def test_24_mandatory_safeguards_and_immutability(self):
        """Mandatory Safeguards: Production & Demo assets remain bit-for-bit invariant."""
        post_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        post_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        post_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)

        self.assertEqual(
            post_civicfix_hash, EXPECTED_CIVICFIX_SHA256,
            "CRITICAL: Production civicfix.db was modified during Phase 4 test execution!"
        )
        self.assertEqual(
            post_demo_hash, EXPECTED_DEMO_SHA256,
            "CRITICAL: Demonstration atmakur_demo.db was modified during Phase 4 test execution!"
        )
        self.assertEqual(
            post_exp04_hash, EXPECTED_EXP04_SHA256,
            "CRITICAL: Model weights best.pt were modified during Phase 4 test execution!"
        )


if __name__ == "__main__":
    unittest.main()
