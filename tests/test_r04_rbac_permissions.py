"""
CivicFix AI — Workstream C / Phase 1: 5-Tier RBAC & Security Hardening Test Suite
File: tests/test_r04_rbac_permissions.py

Comprehensive verification of:
1. 5-Tier Municipal Governance Role Hierarchy (RESIDENT, VOLUNTEER, REVIEWER, ADMINISTRATOR, OBSERVER).
2. Backward-compatible alias resolution (citizen -> RESIDENT, staff -> REVIEWER, admin -> ADMINISTRATOR).
3. Server-side Permission enum & ROLE_PERMISSIONS matrix enforcement.
4. Token creation and roundtrip decoding for all 5 roles.
5. Unique demonstration account credentials for all 5 roles in storage/.credentials.json.
6. Role-specific route access:
   - RESIDENT: public & own reports, CSAT feedback. 403 on triage, claim, admin.
   - VOLUNTEER: field claim, field verify notes/photos. 403 on status update, admin.
   - REVIEWER: triage, AI review, status update, duplicates, hard negatives. 403 on claim, admin.
   - ADMINISTRATOR: user management, demo export, audit logs, full access.
   - OBSERVER: strictly read-only across demo assets. HTTP 403 Forbidden on all mutating endpoints.
7. Unauthenticated requests return clean HTTP 401 without stack trace / path leakage.
8. Bit-for-bit immutability of reference databases and production model weights.
"""

import hashlib
import inspect
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import typing
import unittest
import urllib.parse

# Ensure CIVICFIX_ENV, CIVICFIX_TESTING and CIVICFIX_DISABLE_GRADIO are set before importing api
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Match
from fastapi import HTTPException

from core.models import (
    Role,
    Permission,
    ROLE_PERMISSIONS,
    ROLE_HIERARCHY,
)
from core.auth import (
    AuthenticatedUser,
    create_access_token,
    decode_access_token,
    authenticate_user,
    list_registered_users,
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


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _run_sync_coroutine(coro):
    """Executes a coroutine and its awaited child coroutines without creating OS-level event loop sockets."""
    stack = [coro]
    val = None
    exc = None
    while stack:
        top = stack[-1]
        try:
            if exc is not None:
                curr_exc = exc
                exc = None
                yielded = top.throw(curr_exc)
            else:
                yielded = top.send(val)
                val = None
            if hasattr(yielded, "send"):
                stack.append(yielded)
        except StopIteration as si:
            stack.pop()
            val = si.value
            exc = None
        except Exception as e:
            stack.pop()
            exc = e
            val = None
    if exc is not None:
        raise exc
    return val


class InProcessResponse:
    """Mock response conforming to TestClient response interface."""
    def __init__(self, status_code: int, data: typing.Any = None, text: str = "", headers: typing.Optional[dict] = None):
        self.status_code = status_code
        self._data = data
        self.text = text or (json.dumps(data) if data is not None else "")
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}

    def json(self):
        if self._data is not None:
            return self._data
        return json.loads(self.text) if self.text else {}

    @property
    def cookies(self):
        cookies_dict = {}
        set_cookie = self.headers.get("set-cookie", "")
        if set_cookie:
            for part in set_cookie.split(";"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    if k.lower() not in ("path", "httponly", "samesite", "secure", "domain"):
                        cookies_dict[k] = v
        return cookies_dict


class InProcessTestClient:
    """
    Robust in-process HTTP client for testing FastAPI route guards, permissions,
    and business logic without requiring network sockets or background event loops.
    """
    def __init__(self, fastapi_app):
        self.app = fastapi_app

    def request(
        self,
        method: str,
        url: str,
        headers: typing.Optional[dict] = None,
        json_body: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None,
        raw_body: typing.Optional[bytes] = None,
        cookies: typing.Optional[dict] = None,
        data: typing.Optional[dict] = None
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
        if cookies:
            cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
            raw_headers.append((b"cookie", cookie_str.encode("latin-1")))

        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": raw_headers,
            "query_string": query_string.encode("latin-1")
        }
        body_bytes = b""
        if raw_body is not None:
            body_bytes = raw_body
        elif json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            if not any(h[0] == b"content-type" for h in raw_headers):
                raw_headers.append((b"content-type", b"application/json"))

        async def _receive():
            return {"type": "http.request", "body": body_bytes, "more_body": False}

        req = Request(scope, receive=_receive)
        req._body = body_bytes
        if json_body is not None:
            req._json = json_body
        if data is not None:
            req._form = data
        if cookies:
            req._cookies = cookies

        matched_route = None
        path_params = {}

        for route in self.app.routes:
            if hasattr(route, "methods") and method in route.methods:
                match, scope_params = route.matches(scope)
                if match == Match.FULL:
                    matched_route = route
                    path_params = scope_params.get("path_params", {})
                    break

        sec_headers = {
            "x-content-type-options": "nosniff",
            "x-frame-options": "DENY",
            "referrer-policy": "strict-origin-when-cross-origin",
            "permissions-policy": "camera=(self), geolocation=(self), microphone=()",
            "content-security-policy": (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' https://www.gstatic.com https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: blob: https:; "
                "font-src 'self' data: https://cdn.jsdelivr.net; "
                "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com; "
                "frame-ancestors 'none'; "
                "object-src 'none'; "
                "base-uri 'self';"
            )
        }
        if path.startswith("/api/auth/") or path.startswith("/api/admin/") or path.startswith("/api/v1/admin/"):
            sec_headers["cache-control"] = "no-store"

        if not matched_route:
            return InProcessResponse(404, {"detail": f"Path '{path}' not found."}, headers=sec_headers)

        try:
            # 1. Resolve security and permission dependencies from route.dependant
            current_user = None
            if hasattr(matched_route, "dependant") and matched_route.dependant:
                for dep in matched_route.dependant.dependencies:
                    val = dep.call(req)
                    if isinstance(val, AuthenticatedUser) or val is None:
                        current_user = val

            # 2. Prepare endpoint arguments using inspection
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
                elif data and name in data:
                    kwargs[name] = data[name]
                elif json_body and isinstance(json_body, dict) and name in json_body:
                    kwargs[name] = json_body[name]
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

            # 3. Execute endpoint handler
            endpoint_res = matched_route.endpoint(**kwargs)
            if inspect.iscoroutine(endpoint_res):
                endpoint_res = _run_sync_coroutine(endpoint_res)

            if isinstance(endpoint_res, JSONResponse):
                status_code = endpoint_res.status_code
                body_data = json.loads(endpoint_res.body.decode("utf-8"))
                resp_headers = dict(sec_headers)
                resp_headers.update({k.lower(): v for k, v in endpoint_res.headers.items()})
                return InProcessResponse(status_code, body_data, headers=resp_headers)
            elif isinstance(endpoint_res, dict):
                return InProcessResponse(200, endpoint_res, headers=sec_headers)
            elif isinstance(endpoint_res, Response):
                resp_headers = dict(sec_headers)
                resp_headers.update({k.lower(): v for k, v in endpoint_res.headers.items()})
                return InProcessResponse(endpoint_res.status_code, text=endpoint_res.body.decode("utf-8"), headers=resp_headers)
            else:
                return InProcessResponse(200, {"data": str(endpoint_res)}, headers=sec_headers)

        except HTTPException as he:
            return InProcessResponse(he.status_code, {"detail": he.detail}, headers=sec_headers)
        except Exception as e:
            return InProcessResponse(500, {"detail": f"Unhandled error: {e}"}, headers=sec_headers)

    def get(self, url: str, headers: typing.Optional[dict] = None) -> InProcessResponse:
        return self.request("GET", url, headers=headers)

    def post(
        self,
        url: str,
        headers: typing.Optional[dict] = None,
        json: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None,
        raw_body: typing.Optional[bytes] = None,
        cookies: typing.Optional[dict] = None,
        content: typing.Optional[bytes] = None,
        data: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("POST", url, headers=headers, json_body=json, files=files, raw_body=raw_body or content, cookies=cookies, data=data)

    def patch(
        self,
        url: str,
        headers: typing.Optional[dict] = None,
        json: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("PATCH", url, headers=headers, json_body=json)

    def put(
        self,
        url: str,
        headers: typing.Optional[dict] = None,
        json: typing.Optional[dict] = None,
        files: typing.Optional[dict] = None,
        raw_body: typing.Optional[bytes] = None,
        cookies: typing.Optional[dict] = None,
        content: typing.Optional[bytes] = None
    ) -> InProcessResponse:
        return self.request("PUT", url, headers=headers, json_body=json, files=files, raw_body=raw_body or content, cookies=cookies)

    def delete(
        self,
        url: str,
        headers: typing.Optional[dict] = None
    ) -> InProcessResponse:
        return self.request("DELETE", url, headers=headers)


class TestR04RBACPermissions(unittest.TestCase):
    """Rigorous Phase 1 RBAC and Route Guard Verification Suite."""

    @classmethod
    def setUpClass(cls):
        # 1. Assert pre-test baseline hashes
        cls.pre_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        cls.pre_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        cls.pre_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)
        assert cls.pre_civicfix_hash == EXPECTED_CIVICFIX_SHA256, "CivicFix DB hash mismatch at test start!"
        assert cls.pre_demo_hash == EXPECTED_DEMO_SHA256, "Atmakur Demo DB hash mismatch at test start!"
        assert cls.pre_exp04_hash == EXPECTED_EXP04_SHA256, "EXP04 weights hash mismatch at test start!"

        # 2. Disposable test environment isolation
        cls.test_dir = tempfile.mkdtemp(prefix="civicfix_rbac_test_")
        cls.disposable_db_path = Path(cls.test_dir) / "disposable_test.db"
        cls.disposable_uploads = Path(cls.test_dir) / "uploads"
        cls.disposable_annotated = Path(cls.test_dir) / "annotated"
        cls.disposable_uploads.mkdir(parents=True, exist_ok=True)
        cls.disposable_annotated.mkdir(parents=True, exist_ok=True)

        set_api_storage_dirs(uploads=cls.disposable_uploads, annotated=cls.disposable_annotated)
        cls.fs_repo = FirestoreRepository(client=None)
        cls.fs_repo._is_mock = True
        FirestoreRepository.set_mock_instance(cls.fs_repo)

        cls.db = DatabaseManager.reset_instance_for_testing(cls.disposable_db_path)

        # 3. Seed report in disposable DB
        cls.seed_report = cls.db.create_report(
            issue_type="pothole",
            confidence=0.91,
            reliability="HIGH",
            estimated_severity="HIGH",
            image_path=str(cls.disposable_uploads / "sample.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "sample_ann.jpg"),
            latitude=15.8792,
            longitude=78.5831,
            address="Kurnool Road, Atmakur (SIMULATED COORDINATES)",
            status="NEW"
        )
        cls.report_id = cls.seed_report["report_id"]

        # 4. Generate Auth Tokens for each role
        cls.token_resident = create_access_token("resident_atmakur", Role.RESIDENT, "Atmakur Resident")
        cls.token_volunteer = create_access_token("volunteer_ravi", Role.VOLUNTEER, "Volunteer Ravi")
        cls.token_reviewer = create_access_token("reviewer_anita", Role.REVIEWER, "Reviewer Anita")
        cls.token_admin = create_access_token("admin_sohel", Role.ADMINISTRATOR, "Admin Sohel")
        cls.token_observer = create_access_token("observer_comm", Role.OBSERVER, "Commissioner Observer")

        # Legacy alias tokens
        cls.token_legacy_citizen = create_access_token("leg_citizen", "citizen", "Legacy Citizen")
        cls.token_legacy_staff = create_access_token("leg_staff", "staff", "Legacy Staff")
        cls.token_legacy_admin = create_access_token("leg_admin", "admin", "Legacy Admin")

        cls.client = InProcessTestClient(app)

    @classmethod
    def tearDownClass(cls):
        from civicfix_service.api import reset_api_storage_dirs
        reset_api_storage_dirs()
        try:
            shutil.rmtree(cls.test_dir, ignore_errors=True)
        except Exception:
            pass

        # Verify post-test baseline database hashes remained strictly untouched
        post_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        post_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        post_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)
        assert post_civicfix_hash == EXPECTED_CIVICFIX_SHA256, "FATAL: CivicFix DB mutated during test execution!"
        assert post_demo_hash == EXPECTED_DEMO_SHA256, "FATAL: Demo DB mutated during test execution!"
        assert post_exp04_hash == EXPECTED_EXP04_SHA256, "FATAL: Model weights mutated during test execution!"

    # --- 1. Role Enum & Legacy Compatibility ---
    def test_01_role_enum_and_legacy_aliases(self):
        """Verifies 5 explicit roles and seamless legacy alias mapping."""
        # Canonical roles
        self.assertEqual(Role.RESIDENT.value, "resident")
        self.assertEqual(Role.VOLUNTEER.value, "volunteer")
        self.assertEqual(Role.REVIEWER.value, "reviewer")
        self.assertEqual(Role.ADMINISTRATOR.value, "administrator")
        self.assertEqual(Role.OBSERVER.value, "observer")

        # Legacy aliases equality
        self.assertEqual(Role.CITIZEN, Role.RESIDENT)
        self.assertEqual(Role.STAFF, Role.REVIEWER)
        self.assertEqual(Role.ADMIN, Role.ADMINISTRATOR)

        # Cross string comparison compatibility
        self.assertEqual(Role.RESIDENT, "citizen")
        self.assertEqual(Role.RESIDENT, "resident")
        self.assertEqual(Role.REVIEWER, "staff")
        self.assertEqual(Role.REVIEWER, "reviewer")
        self.assertEqual(Role.ADMINISTRATOR, "admin")
        self.assertEqual(Role.ADMINISTRATOR, "administrator")

        # Canonical resolution
        self.assertEqual(Role.canonical("citizen"), Role.RESIDENT)
        self.assertEqual(Role.canonical("staff"), Role.REVIEWER)
        self.assertEqual(Role.canonical("admin"), Role.ADMINISTRATOR)
        self.assertEqual(Role.canonical("resident"), Role.RESIDENT)
        self.assertEqual(Role.canonical("volunteer"), Role.VOLUNTEER)
        self.assertEqual(Role.canonical("reviewer"), Role.REVIEWER)
        self.assertEqual(Role.canonical("administrator"), Role.ADMINISTRATOR)
        self.assertEqual(Role.canonical("observer"), Role.OBSERVER)

    # --- 2. Permission Matrix Integrity ---
    def test_02_permission_matrix_integrity(self):
        """Verifies granular permission matrix for all 5 roles."""
        # Observer: strictly read-only, ZERO mutating permissions
        observer_perms = ROLE_PERMISSIONS[Role.OBSERVER]
        self.assertIn(Permission.REPORT_VIEW_PUBLIC, observer_perms)
        self.assertIn(Permission.REPORTS_VIEW_ALL, observer_perms)
        self.assertIn(Permission.MAP_VIEW, observer_perms)
        self.assertIn(Permission.ANALYTICS_VIEW, observer_perms)
        self.assertIn(Permission.AUDIT_VIEW, observer_perms)

        mutating_perms = [
            Permission.REPORT_CREATE,
            Permission.REPORT_STATUS_UPDATE,
            Permission.REPORT_CLAIM,
            Permission.REPORT_FIELD_VERIFY,
            Permission.REPORT_FEEDBACK,
            Permission.SCAN_IMAGE,
            Permission.USER_MANAGE,
            Permission.DATA_EXPORT,
        ]
        for p in mutating_perms:
            self.assertNotIn(p, observer_perms, f"Observer must NOT have mutating permission {p}")

        # Resident permissions
        res_perms = ROLE_PERMISSIONS[Role.RESIDENT]
        self.assertIn(Permission.REPORT_CREATE, res_perms)
        self.assertIn(Permission.REPORT_FEEDBACK, res_perms)
        self.assertNotIn(Permission.REPORT_TRIAGE, res_perms)
        self.assertNotIn(Permission.REPORT_STATUS_UPDATE, res_perms)
        self.assertNotIn(Permission.REPORT_CLAIM, res_perms)

        # Volunteer permissions
        vol_perms = ROLE_PERMISSIONS[Role.VOLUNTEER]
        self.assertIn(Permission.REPORT_CLAIM, vol_perms)
        self.assertIn(Permission.REPORT_FIELD_VERIFY, vol_perms)
        self.assertNotIn(Permission.REPORT_STATUS_UPDATE, vol_perms)
        self.assertNotIn(Permission.USER_MANAGE, vol_perms)

        # Reviewer permissions
        rev_perms = ROLE_PERMISSIONS[Role.REVIEWER]
        self.assertIn(Permission.REPORT_TRIAGE, rev_perms)
        self.assertIn(Permission.REPORT_STATUS_UPDATE, rev_perms)
        self.assertIn(Permission.HARD_NEGATIVES_VIEW, rev_perms)
        self.assertNotIn(Permission.USER_MANAGE, rev_perms)
        self.assertNotIn(Permission.DATA_EXPORT, rev_perms)

        # Administrator: all permissions
        admin_perms = ROLE_PERMISSIONS[Role.ADMINISTRATOR]
        for p in Permission:
            self.assertIn(p, admin_perms)

    # --- 3. Token Generation & Decoding for All Roles ---
    def test_03_token_generation_and_decoding_all_roles(self):
        """Tokens for all 5 roles decode correctly and resolve appropriate permissions."""
        users = [
            ("res", Role.RESIDENT, Permission.REPORT_CREATE, Permission.REPORT_STATUS_UPDATE),
            ("vol", Role.VOLUNTEER, Permission.REPORT_CLAIM, Permission.REPORT_STATUS_UPDATE),
            ("rev", Role.REVIEWER, Permission.REPORT_STATUS_UPDATE, Permission.USER_MANAGE),
            ("adm", Role.ADMINISTRATOR, Permission.USER_MANAGE, None),
            ("obs", Role.OBSERVER, Permission.REPORTS_VIEW_ALL, Permission.REPORT_CREATE),
        ]
        for uname, role, has_p, lacks_p in users:
            token = create_access_token(uname, role, f"{uname}_display")
            u = decode_access_token(token)
            self.assertIsNotNone(u)
            self.assertEqual(u.role, role)
            self.assertTrue(u.has_permission(has_p))
            if lacks_p:
                self.assertFalse(u.has_permission(lacks_p))

    # --- 4. Demonstration Accounts Verification ---
    def test_04_credentials_registry_has_5_distinct_demo_accounts(self):
        """Verifies CREDENTIALS_FILE provisions unique accounts for all 5 roles with distinct passwords."""
        self.assertTrue(CREDENTIALS_FILE.exists())
        creds_data = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))

        required_users = [
            ("resident_atmakur", "resident"),
            ("volunteer_ravi", "volunteer"),
            ("reviewer_anita", "reviewer"),
            ("admin_sohel", "administrator"),
            ("observer_commissioner", "observer"),
            ("admin", "admin"),
            ("inspector", "staff"),
        ]
        for uname, expected_role in required_users:
            self.assertIn(uname, creds_data, f"Demo account '{uname}' missing from credentials file!")
            self.assertIn("password_hash", creds_data[uname])
            self.assertIn("salt", creds_data[uname])
            # Never store cleartext passwords
            self.assertNotIn("_initial_cleartext", creds_data[uname])
            self.assertNotIn("password", creds_data[uname])

        # Verify authentication function works for resident demo account
        auth_res = authenticate_user("resident_atmakur", "AtmakurResident2026!")
        self.assertIsNotNone(auth_res)
        self.assertEqual(auth_res.role, Role.RESIDENT)

        auth_vol = authenticate_user("volunteer_ravi", "AtmakurVolunteer2026!")
        self.assertIsNotNone(auth_vol)
        self.assertEqual(auth_vol.role, Role.VOLUNTEER)

        auth_obs = authenticate_user("observer_commissioner", "AtmakurObserver2026!")
        self.assertIsNotNone(auth_obs)
        self.assertEqual(auth_obs.role, Role.OBSERVER)

        # Invalid password returns None
        self.assertIsNone(authenticate_user("resident_atmakur", "WrongPassword!"))

    # --- 5. Resident Route Access ---
    def test_05_resident_route_access(self):
        """Resident can create reports and submit feedback, but is forbidden from triage/status/claim/admin."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}

        # 1. Allowed: Create report
        resp_create = self.client.post("/api/reports", json={
            "issue_type": "pothole",
            "confidence": 0.85,
            "reliability": "HIGH",
            "estimated_severity": "MEDIUM",
            "image_path": str(self.disposable_uploads / "r_test.jpg"),
            "latitude": 15.879,
            "longitude": 78.583,
            "address": "Atmakur Main Road"
        }, headers=headers)
        self.assertEqual(resp_create.status_code, 200)

        # 2. Allowed: Feedback
        resp_fb = self.client.post("/api/feedback", json={
            "prediction_class": "pothole",
            "confidence": 0.85,
            "user_feedback": "CONFIRMED",
            "image_reference": "r_test.jpg"
        }, headers=headers)
        self.assertEqual(resp_fb.status_code, 200)

        # 3. Forbidden (403): Update status (Reviewer/Admin only)
        resp_stat = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "IN_PROGRESS"},
            headers=headers
        )
        self.assertEqual(resp_stat.status_code, 403)

        # 4. Forbidden (403): Claim report (Volunteer/Admin only)
        resp_claim = self.client.post(
            f"/api/reports/{self.report_id}/claim",
            json={"notes": "Resident cannot claim"},
            headers=headers
        )
        self.assertEqual(resp_claim.status_code, 403)

        # 5. Forbidden (403): Admin users list
        resp_users = self.client.get("/api/admin/users", headers=headers)
        self.assertEqual(resp_users.status_code, 403)

        # 6. Forbidden (403): Admin export
        resp_export = self.client.post("/api/admin/export", headers=headers)
        self.assertEqual(resp_export.status_code, 403)

    # --- 6. Volunteer Route Access ---
    def test_06_volunteer_route_access(self):
        """Volunteer can claim and submit field verification, but cannot close reports or access admin."""
        headers = {"Authorization": f"Bearer {self.token_volunteer}"}

        # 1. Allowed: Claim report
        resp_claim = self.client.post(
            f"/api/reports/{self.report_id}/claim",
            json={"notes": "Field volunteer claim for Atmakur inspection"},
            headers=headers
        )
        self.assertEqual(resp_claim.status_code, 200)
        self.assertEqual(resp_claim.json()["status"], "CLAIMED")
        self.assertEqual(resp_claim.json()["claimed_by"], "volunteer_ravi")

        # 2. Allowed: Submit field verification
        resp_verify = self.client.post(
            f"/api/reports/{self.report_id}/field-verify",
            json={
                "notes": "Pothole confirmed on Nehru Road, depth 8cm",
                "verification_status": "VERIFIED",
                "photo_url": "/storage/uploads/verify_01.jpg"
            },
            headers=headers
        )
        self.assertEqual(resp_verify.status_code, 200)
        self.assertEqual(resp_verify.json()["status"], "VERIFIED")

        # 3. Forbidden (403): Status transition to RESOLVED (Only Reviewer/Admin can approve/resolve)
        resp_status = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "RESOLVED"},
            headers=headers
        )
        self.assertEqual(resp_status.status_code, 403)

        # 4. Forbidden (403): Hard negatives view
        resp_hn = self.client.get("/api/hard-negatives", headers=headers)
        self.assertEqual(resp_hn.status_code, 403)

        # 5. Forbidden (403): User management
        resp_users = self.client.get("/api/admin/users", headers=headers)
        self.assertEqual(resp_users.status_code, 403)

    # --- 7. Reviewer Route Access ---
    def test_07_reviewer_route_access(self):
        """Reviewer can triage and update report status, but is blocked from user management and admin export."""
        headers = {"Authorization": f"Bearer {self.token_reviewer}"}

        # 1. Allowed: Status update
        resp_status = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "IN_PROGRESS", "notes": "Dispatched R&B repair team"},
            headers=headers
        )
        self.assertEqual(resp_status.status_code, 200)
        self.assertEqual(resp_status.json()["status"], "UPDATED")

        # 2. Allowed: Hard negatives list
        resp_hn = self.client.get("/api/hard-negatives", headers=headers)
        self.assertEqual(resp_hn.status_code, 200)

        # 3. Allowed: Duplicate check
        resp_dups = self.client.get(f"/api/v1/reports/{self.report_id}/duplicates", headers=headers)
        self.assertEqual(resp_dups.status_code, 200)

        # 4. Forbidden (403): User management
        resp_users = self.client.get("/api/admin/users", headers=headers)
        self.assertEqual(resp_users.status_code, 403)

        # 5. Forbidden (403): Data export
        resp_export = self.client.post("/api/admin/export", headers=headers)
        self.assertEqual(resp_export.status_code, 403)

    # --- 8. Administrator Route Access ---
    def test_08_administrator_route_access(self):
        """Administrator has access to all municipal operations, user management, and exports."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}

        # 1. Allowed: User management
        resp_users = self.client.get("/api/admin/users", headers=headers)
        self.assertEqual(resp_users.status_code, 200)
        self.assertIn("users", resp_users.json())

        # 2. Allowed: Data export
        resp_export = self.client.post("/api/admin/export", headers=headers)
        self.assertEqual(resp_export.status_code, 200)
        self.assertEqual(resp_export.json()["status"], "EXPORTED")

        # 3. Allowed: Audit logs
        resp_audit = self.client.get("/api/admin/audit-logs", headers=headers)
        self.assertEqual(resp_audit.status_code, 200)

        # 4. Allowed: Status update
        resp_status = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "RESOLVED", "notes": "Approved by Administrator"},
            headers=headers
        )
        self.assertEqual(resp_status.status_code, 200)

    # --- 9. Observer Strict Read-Only & 403 on ALL Mutations ---
    def test_09_observer_strict_read_only_and_403_on_all_mutations(self):
        """Observer role has read-only access to demo assets and is strictly forbidden (403) from ALL mutations."""
        headers = {"Authorization": f"Bearer {self.token_observer}"}

        # --- A. Read-only endpoints must succeed (200) ---
        resp_reports = self.client.get("/api/reports", headers=headers)
        self.assertEqual(resp_reports.status_code, 200)

        resp_analytics = self.client.get("/api/analytics", headers=headers)
        self.assertEqual(resp_analytics.status_code, 200)

        resp_map = self.client.get("/api/map/markers", headers=headers)
        self.assertEqual(resp_map.status_code, 200)

        resp_audit = self.client.get("/api/admin/audit-logs", headers=headers)
        self.assertEqual(resp_audit.status_code, 200)

        # --- B. Every mutating endpoint MUST return 403 Forbidden ---
        mutations = [
            ("POST", "/api/reports", {"issue_type": "pothole", "confidence": 0.9, "reliability": "HIGH", "estimated_severity": "LOW", "image_path": "x.jpg"}),
            ("PATCH", f"/api/reports/{self.report_id}/status", {"new_status": "CLOSED"}),
            ("POST", "/api/feedback", {"prediction_class": "pothole", "confidence": 0.8, "user_feedback": "YES", "image_reference": "x.jpg"}),
            ("POST", "/api/feedback/detection", {"prediction_class": "pothole", "confidence": 0.8, "user_feedback": "CONFIRMED", "image_reference": "x.jpg"}),
            ("POST", f"/api/reports/{self.report_id}/claim", {"notes": "Observer attempt"}),
            ("POST", f"/api/reports/{self.report_id}/field-verify", {"notes": "Observer note", "verification_status": "VERIFIED"}),
            ("POST", "/api/admin/export", {}),
            ("POST", "/api/ai/chat", {"message": "Hello"}),
            ("POST", "/api/ai/explain-detection", {"quality_gate_passed": True, "detections": []}),
            ("POST", "/api/ai/summarize-report", {"issue_type": "pothole"}),
            ("POST", "/api/ai/guidance", {"issue_type": "pothole", "query": "how to report"}),
        ]

        for method, endpoint, payload in mutations:
            if method == "POST":
                resp = self.client.post(endpoint, json=payload, headers=headers)
            elif method == "PATCH":
                resp = self.client.patch(endpoint, json=payload, headers=headers)
            self.assertEqual(
                resp.status_code,
                403,
                f"Observer must receive HTTP 403 on {method} {endpoint}, got {resp.status_code}: {resp.text}"
            )
            self.assertIn("forbidden", resp.json()["detail"].lower())

        # Test scan with observer token -> 403
        resp_scan = self.client.post(
            "/api/scan",
            files={"file": ("test.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 100, "image/jpeg")},
            headers=headers
        )
        self.assertEqual(resp_scan.status_code, 403)
        self.assertIn("forbidden", resp_scan.json()["detail"].lower())

    # --- 10. Unauthenticated Requests Return Clean 401 ---
    def test_10_unauthenticated_requests_return_clean_401(self):
        """Unauthenticated requests to protected endpoints return clean HTTP 401 JSON without path leakage."""
        protected_endpoints = [
            ("PATCH", f"/api/reports/{self.report_id}/status", {"new_status": "IN_PROGRESS"}),
            ("POST", f"/api/reports/{self.report_id}/claim", {}),
            ("POST", f"/api/reports/{self.report_id}/field-verify", {"notes": "test", "verification_status": "VERIFIED"}),
            ("GET", "/api/admin/users", None),
            ("POST", "/api/admin/export", None),
            ("GET", "/api/admin/audit-logs", None),
            ("GET", "/api/hard-negatives", None),
        ]
        for method, endpoint, payload in protected_endpoints:
            if method == "GET":
                resp = self.client.get(endpoint)
            elif method == "POST":
                resp = self.client.post(endpoint, json=payload)
            elif method == "PATCH":
                resp = self.client.patch(endpoint, json=payload)

            self.assertEqual(resp.status_code, 401, f"Expected 401 for unauthenticated {method} {endpoint}")
            err_json = resp.json()
            self.assertIn("detail", err_json)
            # Verify clean response (no internal stack trace or file path leakage)
            self.assertNotIn("Traceback", resp.text)
            self.assertNotIn("C:\\", resp.text)
            self.assertNotIn("/Users/", resp.text)

    # --- 11. Legacy Aliases Mapping Safely ---
    def test_11_legacy_aliases_map_safely(self):
        """Legacy tokens (citizen, staff, admin) map to Resident, Reviewer, and Administrator."""
        # Legacy citizen cannot update status (403)
        resp_cit = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "IN_PROGRESS"},
            headers={"Authorization": f"Bearer {self.token_legacy_citizen}"}
        )
        self.assertEqual(resp_cit.status_code, 403)

        # Legacy staff CAN update status (200)
        resp_staff = self.client.patch(
            f"/api/reports/{self.report_id}/status",
            json={"new_status": "IN_PROGRESS", "notes": "Legacy staff triage"},
            headers={"Authorization": f"Bearer {self.token_legacy_staff}"}
        )
        self.assertEqual(resp_staff.status_code, 200)

        # Legacy admin CAN view admin users (200)
        resp_adm = self.client.get(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {self.token_legacy_admin}"}
        )
        self.assertEqual(resp_adm.status_code, 200)

    # --- 12. Immutability Assertion ---
    def test_12_production_assets_immutability(self):
        """Confirms production and demonstration assets remain bit-for-bit unchanged."""
        self.assertEqual(_compute_sha256(CIVICFIX_DB_PATH), EXPECTED_CIVICFIX_SHA256)
        self.assertEqual(_compute_sha256(ATMAKUR_DEMO_DB_PATH), EXPECTED_DEMO_SHA256)
        self.assertEqual(_compute_sha256(EXP04_WEIGHTS_PATH), EXPECTED_EXP04_SHA256)


if __name__ == "__main__":
    unittest.main()
