"""
CivicFix AI — Workstream E / Combined Phase 5 & Phase 6 Test Suite
File: tests/test_r07_evidence_csat_profile_jurisdiction.py

Comprehensive automated verification for:
1. Module 10: Before-and-After Evidence Comparison (Verification photo retrieval).
2. Module 10: Non-Fabrication Rule (Strict null resolution photo when absent; zero stock photos).
3. Module 11: Resident CSAT Rating & Feedback Submission (1-5 stars & comment).
4. Module 11: CSAT Rating Range Validation (Rejects < 1 or > 5 with 400 Bad Request).
5. Module 11: CSAT RBAC Enforcement (Observer role strictly rejected with 403 Forbidden).
6. Module 11: CSAT Resident Ownership Validation (Resident rejected when attempting to rate another user's report).
7. Module 11: Demonstration Analytics Aggregation (CSAT average, resolution time, town vs mandal sub-area breakdown).
8. Module 12: Account & Profile Management Endpoint (Returns user identity, canonical role, permissions matrix, and jurisdiction).
9. Module 12: Profile Credential Hardening (Zero plaintext passwords, hashes, salts, or bearer tokens leaked).
10. Phase 6: Multi-Jurisdiction Registry (Atmakur AP_KRN_ATM active pilot, Kurnool & Nandyal inactive staged).
11. Phase 6: Atmakur Sub-Area Classification & Geofencing (Town Wards vs Mandal Villages classification).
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
)
from core.database import DatabaseManager, DB_PATH
from core.firestore_db import FirestoreRepository
from core.jurisdiction import (
    JURISDICTIONS,
    get_jurisdiction,
    classify_atmakur_subarea,
    Jurisdiction
)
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


class TestR07EvidenceCsatProfileJurisdiction(unittest.TestCase):
    """Full Combined Phase 5 & 6 (Modules 10, 11, 12, SYS6) Verification Suite."""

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
        cls.test_dir = tempfile.mkdtemp(prefix="civicfix_phase56_test_")
        cls.disposable_db_path = Path(cls.test_dir) / "disposable_demo.db"
        cls.disposable_uploads = Path(cls.test_dir) / "uploads"
        cls.disposable_annotated = Path(cls.test_dir) / "annotated"
        cls.disposable_uploads.mkdir(parents=True, exist_ok=True)
        cls.disposable_annotated.mkdir(parents=True, exist_ok=True)

        # Snapshot atmakur_demo.db into disposable_db using online backup API
        src_uri = f"file:{ATMAKUR_DEMO_DB_PATH.resolve()}?mode=ro"
        src_conn = sqlite3.connect(src_uri, uri=True)
        dst_conn = sqlite3.connect(str(cls.disposable_db_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        set_api_storage_dirs(uploads=cls.disposable_uploads, annotated=cls.disposable_annotated)
        cls.fs_repo = FirestoreRepository(client=None)
        cls.fs_repo._is_mock = True
        FirestoreRepository.set_mock_instance(cls.fs_repo)

        # Point DatabaseManager to disposable environment
        cls.db = DatabaseManager.reset_instance_for_testing(cls.disposable_db_path)

        # 3. Seed demonstration reports for testing
        # Report 1: RESOLVED with verification photo, reported by resident_atmakur
        cls.seed_report_resolved = cls.db.create_report(
            issue_type="pothole",
            confidence=0.92,
            reliability="HIGH",
            estimated_severity="High",
            image_path=str(cls.disposable_uploads / "seed_pothole_res.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "seed_pothole_res_ann.jpg"),
            latitude=15.8785,
            longitude=78.5830,
            address="Near RTC Bus Stand, Ward 4, Atmakur (SIMULATED COORDINATES)",
            status="RESOLVED",
            created_by="resident_atmakur"
        )
        cls.report_id_resolved = cls.seed_report_resolved["report_id"]

        # Update resolution details on seed_report_resolved
        with cls.db._connection() as conn:
            conn.execute(
                """UPDATE reports 
                   SET resolution_photo_path = ?, verified_by_user_id = ?, claimed_by_user_id = ?, field_verification_notes = ? 
                   WHERE report_id = ?""",
                (
                    "/storage/uploads/verification_resolved_01.jpg",
                    "volunteer_ravi",
                    "volunteer_ravi",
                    "Cold-mix asphalt patch compacted and cured.",
                    cls.report_id_resolved
                )
            )
            conn.commit()

        # Report 2: NEW without resolution photo, reported by resident_atmakur
        cls.seed_report_new = cls.db.create_report(
            issue_type="garbage_overflow",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="Medium",
            image_path=str(cls.disposable_uploads / "seed_garbage_new.jpg"),
            annotated_image_path=str(cls.disposable_annotated / "seed_garbage_new_ann.jpg"),
            latitude=15.8810,
            longitude=78.5790,
            address="Near Clock Tower, Atmakur (SIMULATED COORDINATES)",
            status="NEW",
            created_by="resident_atmakur"
        )
        cls.report_id_new = cls.seed_report_new["report_id"]

        # 4. Generate Auth Tokens for all 5 roles
        cls.token_resident = create_access_token("resident_atmakur", Role.RESIDENT, "Atmakur Resident")
        cls.token_resident_other = create_access_token("resident_kurnool", Role.RESIDENT, "Other Resident")
        cls.token_volunteer = create_access_token("volunteer_ravi", Role.VOLUNTEER, "Volunteer Ravi")
        cls.token_reviewer = create_access_token("reviewer_anita", Role.REVIEWER, "Reviewer Anita")
        cls.token_admin = create_access_token("admin_sohel", Role.ADMINISTRATOR, "Admin Sohel")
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

    def test_01_evidence_comparison_retrieval_when_resolution_photo_present(self):
        """Module 10: Before-and-after evidence retrieval returns verification photo for resolved report."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        resp = self.client.get(f"/api/v1/reports/{self.report_id_resolved}", headers=headers)
        self.assertEqual(resp.status_code, 200, f"Get report response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["report_id"], self.report_id_resolved)
        self.assertEqual(data["status"], "RESOLVED")
        self.assertIsNotNone(data.get("resolution_photo_path"))
        self.assertEqual(data["resolution_photo_path"], "/storage/uploads/verification_resolved_01.jpg")
        self.assertTrue("verified_by" in data or "verified_by_user_id" in data)

    def test_02_evidence_non_fabrication_contract_when_no_resolution_photo(self):
        """Module 10: Non-fabrication contract: resolution_photo_path is strictly null when absent."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        resp = self.client.get(f"/api/v1/reports/{self.report_id_new}", headers=headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["report_id"], self.report_id_new)
        # Non-fabrication invariant: must be None / null, NEVER synthetic stock photo
        self.assertIsNone(data.get("resolution_photo_path"))

    def test_03_resident_csat_feedback_submission_success(self):
        """Module 11: Resident submits valid 1-5 star CSAT feedback and comment on their report."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        payload = {
            "rating": 5,
            "comment": "Pothole repaired quickly by municipal team. Very satisfied!"
        }
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_resolved}/feedback",
            headers=headers,
            json=payload
        )
        self.assertEqual(resp.status_code, 200, f"CSAT submit response: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertEqual(data["rating"], 5)
        self.assertEqual(data["comment"], payload["comment"])

        # Check in DB
        rep = self.db.get_report(self.report_id_resolved)
        self.assertEqual(rep["feedback_rating"], 5)
        self.assertEqual(rep["feedback_text"], payload["comment"])

    def test_04_csat_feedback_validation_out_of_range(self):
        """Module 11: Rating outside [1, 5] is rejected with 400 Bad Request."""
        headers = {"Authorization": f"Bearer {self.token_resident}"}
        for bad_rating in [0, 6, -1, 10]:
            resp = self.client.post(
                f"/api/v1/reports/{self.report_id_resolved}/feedback",
                headers=headers,
                json={"rating": bad_rating, "comment": "Invalid rating test"}
            )
            self.assertEqual(resp.status_code, 400, f"Expected 400 for rating {bad_rating}")
            self.assertIn("between 1 and 5", resp.json().get("detail", ""))

    def test_05_csat_rbac_observer_denied(self):
        """Module 11: Observer role lacks Permission.REPORT_FEEDBACK and is rejected with 403."""
        headers = {"Authorization": f"Bearer {self.token_observer}"}
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_resolved}/feedback",
            headers=headers,
            json={"rating": 4, "comment": "Observer feedback attempt"}
        )
        self.assertEqual(resp.status_code, 403, f"Observer should get 403, got {resp.status_code}")

    def test_06_csat_resident_ownership_enforcement(self):
        """Module 11: Resident attempting feedback on another resident's report receives 403."""
        headers = {"Authorization": f"Bearer {self.token_resident_other}"}
        resp = self.client.post(
            f"/api/v1/reports/{self.report_id_resolved}/feedback",
            headers=headers,
            json={"rating": 4, "comment": "Unauthorized feedback on other's report"}
        )
        self.assertEqual(resp.status_code, 403, f"Cross-resident feedback should get 403, got {resp.status_code}")
        self.assertIn("own reports", resp.json().get("detail", "").lower())

    def test_07_analytics_csat_and_subarea_aggregation(self):
        """Module 11: Demonstration Analytics endpoint aggregates CSAT and sub-area metrics."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.get("/api/analytics", headers=headers)
        self.assertEqual(resp.status_code, 200, f"Analytics response: {resp.text}")
        data = resp.json()

        # Check CSAT metrics presence
        self.assertIn("csat", data)
        self.assertIn("average_rating", data["csat"])
        self.assertIn("total_ratings", data["csat"])
        self.assertGreaterEqual(data["csat"]["total_ratings"], 1)
        self.assertEqual(data["csat"]["average_rating"], 5.0)

        # Check sub-area metrics presence
        self.assertIn("sub_areas", data)
        self.assertIn("town_wards", data["sub_areas"])
        self.assertIn("mandal_villages", data["sub_areas"])
        self.assertGreaterEqual(data["sub_areas"]["town_wards"], 1)

        # Check jurisdiction
        self.assertEqual(data.get("jurisdiction"), "AP_KRN_ATM")

    def test_08_profile_endpoint_retrieval_for_all_roles(self):
        """Module 12: GET /api/v1/auth/profile returns accurate role, permissions matrix, and jurisdiction."""
        roles_tokens = [
            (Role.RESIDENT, self.token_resident, "resident_atmakur"),
            (Role.VOLUNTEER, self.token_volunteer, "volunteer_ravi"),
            (Role.REVIEWER, self.token_reviewer, "reviewer_anita"),
            (Role.ADMINISTRATOR, self.token_admin, "admin_sohel"),
            (Role.OBSERVER, self.token_observer, "observer_commissioner"),
        ]

        for role, token, expected_username in roles_tokens:
            headers = {"Authorization": f"Bearer {token}"}
            resp = self.client.get("/api/v1/auth/profile", headers=headers)
            self.assertEqual(resp.status_code, 200, f"Profile response for {role.value}: {resp.text}")
            data = resp.json()
            profile = data.get("profile", {})
            self.assertEqual(profile.get("username"), expected_username)
            self.assertEqual(profile.get("role"), role.value)
            self.assertIsInstance(profile.get("permissions"), list)
            self.assertGreater(len(profile["permissions"]), 0)
            self.assertEqual(profile.get("jurisdiction", {}).get("code"), "AP_KRN_ATM")
            self.assertEqual(profile.get("jurisdiction", {}).get("status"), "ACTIVE_PILOT")

    def test_09_profile_endpoint_zero_credential_leakage(self):
        """Module 12: Profile endpoint strictly sanitizes credentials (no password/hash/salt/secret)."""
        headers = {"Authorization": f"Bearer {self.token_admin}"}
        resp = self.client.get("/api/v1/auth/profile", headers=headers)
        self.assertEqual(resp.status_code, 200)
        raw_text = resp.text.lower()
        forbidden_keys = ["password", "password_hash", "salt", "secret_key", "jwt_secret", "access_token"]
        for key in forbidden_keys:
            self.assertNotIn(f'"{key}"', raw_text, f"Forbidden credential key '{key}' found in profile response!")

    def test_10_multi_jurisdiction_registry(self):
        """Phase 6: Multi-Jurisdiction registry marks Atmakur as active and others as coming soon."""
        resp = self.client.get("/api/v1/jurisdictions")
        self.assertEqual(resp.status_code, 200, f"Jurisdictions response: {resp.text}")
        data = resp.json()
        self.assertEqual(data.get("status"), "SUCCESS")
        jurisdictions = data.get("jurisdictions", [])
        self.assertEqual(len(jurisdictions), 3)

        atmakur = next((j for j in jurisdictions if j["code"] == "AP_KRN_ATM"), None)
        self.assertIsNotNone(atmakur, "Atmakur AP_KRN_ATM missing from jurisdictions!")
        self.assertTrue(atmakur.get("is_active"))
        self.assertEqual(atmakur.get("status"), "ACTIVE_PILOT")
        self.assertIn("sub_areas", atmakur)
        sub_ids = [sa["id"] if isinstance(sa, dict) else sa for sa in atmakur["sub_areas"]]
        self.assertIn("town_wards", sub_ids)
        self.assertIn("mandal_villages", sub_ids)

        kurnool = next((j for j in jurisdictions if j["code"] == "AP_KRN_KRN"), None)
        self.assertIsNotNone(kurnool)
        self.assertFalse(kurnool.get("is_active"))
        self.assertEqual(kurnool.get("status"), "COMING_SOON_UNAUTHORIZED")

        nandyal = next((j for j in jurisdictions if j["code"] == "AP_NDL_NDL"), None)
        self.assertIsNotNone(nandyal)
        self.assertFalse(nandyal.get("is_active"))
        self.assertEqual(nandyal.get("status"), "COMING_SOON_UNAUTHORIZED")

    def test_11_subarea_classification_and_geofencing(self):
        """Phase 6: classify_atmakur_subarea accurately segments Town Wards vs Mandal Villages."""
        # Town Wards
        self.assertEqual(
            classify_atmakur_subarea("RTC Bus Stand Road, Ward 4, Atmakur", 15.8785, 78.5830),
            "town_wards"
        )
        self.assertEqual(
            classify_atmakur_subarea("Main Bazaar Street, Atmakur Town", 15.8770, 78.5810),
            "town_wards"
        )

        # Mandal Villages
        self.assertEqual(
            classify_atmakur_subarea("Kothapalli Village Road, Rural Mandal", 15.8900, 78.5650),
            "mandal_villages"
        )
        self.assertEqual(
            classify_atmakur_subarea("National Highway Bypass, Outskirts", 15.8620, 78.6010),
            "mandal_villages"
        )

        # Geofence validation
        atmakur_jur = get_jurisdiction("AP_KRN_ATM")
        self.assertIsNotNone(atmakur_jur)
        self.assertTrue(atmakur_jur.bounding_box.contains(15.8785, 78.5830))
        self.assertFalse(atmakur_jur.bounding_box.contains(15.1000, 77.5000))

    def test_12_mandatory_safeguards_and_immutability(self):
        """Mandatory Safeguards: Production DB, demo DB, and model weights remain bit-for-bit invariant."""
        civicfix_now = _compute_sha256(CIVICFIX_DB_PATH)
        demo_now = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        exp04_now = _compute_sha256(EXP04_WEIGHTS_PATH)

        self.assertEqual(
            civicfix_now,
            EXPECTED_CIVICFIX_SHA256,
            "CRITICAL VIOLATION: storage/civicfix.db SHA-256 has been modified!"
        )
        self.assertEqual(
            demo_now,
            EXPECTED_DEMO_SHA256,
            "CRITICAL VIOLATION: storage/atmakur_demo.db SHA-256 has been modified!"
        )
        self.assertEqual(
            exp04_now,
            EXPECTED_EXP04_SHA256,
            "CRITICAL VIOLATION: EXP04 weights best.pt SHA-256 has been modified!"
        )


if __name__ == "__main__":
    unittest.main()
