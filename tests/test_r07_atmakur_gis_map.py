"""
CivicFix AI — Phase F, G & H GIS Spatial Hierarchy & Interactive Leaflet Verification Suite
File: tests/test_r07_atmakur_gis_map.py

Comprehensive automated verification for all 18 required test scenarios:
1. Atmakur Mandal selection
2. Municipality vs Rural jurisdiction separation
3. Municipal Ward 01–32 authoritative lookup
4. Gram Panchayat lookup
5. Village-to-GP mapping
6. Habitation & Thanda lookup
7. Street lookup & Unnamed Road fallback
8. GPS validation & user coordinate separation
9. Atmakur Mandal boundary containment
10. Invalid/neighboring mandal rejection & out-of-bounds warning
11. Duplicate detection
12. Unverified & quarantine handling
13. RBAC jurisdiction enforcement
14. API validation & response schemas
15. Migration rollback & reversible DDL
16. Backward compatibility with existing reports
17. Mobile viewport map controls
18. Map fallback behavior & offline banner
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
from fastapi import HTTPException

from core.models import Role, Permission
from core.auth import AuthenticatedUser, create_access_token
from core.database import DatabaseManager, upgrade_gis_schema, rollback_gis_schema
from core.gis_db import (
    get_gis_db,
    is_within_atmakur_mandal,
    is_within_atmakur_municipality,
    point_in_polygon,
    import_gis_staging,
    GIS_TABLES,
    ATMAKUR_MANDAL_BBOX,
    ATMAKUR_MUNI_BBOX
)
from civicfix_service.api import app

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
        self.headers = {"content-type": "application/json"}
        self.content = self.text.encode("utf-8")

    def json(self):
        if self._data is not None:
            return self._data
        return json.loads(self.text) if self.text else {}


from starlette.routing import Match

class InProcessTestClient:
    """Socket-free in-process client for testing FastAPI endpoints within the sandbox."""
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
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        query_params = urllib.parse.parse_qs(parsed.query)

        raw_headers = []
        if headers:
            for k, v in headers.items():
                raw_headers.append((k.lower().encode("latin1"), v.encode("latin1")))

        req_scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": raw_headers,
            "query_string": parsed.query.encode("latin1"),
        }
        req = Request(req_scope)

        matched_route = None
        path_params = {}
        for route in self.app.routes:
            if hasattr(route, "methods") and method in route.methods:
                match, scope_params = route.matches(req_scope)
                if match == Match.FULL:
                    matched_route = route
                    path_params = scope_params.get("path_params", {})
                    break

        if not matched_route:
            return InProcessResponse(404, {"detail": f"Route '{method} {path}' not found."})

        try:
            current_user = None
            auth_header = (headers or {}).get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
                from core.auth import decode_access_token
                user = decode_access_token(token)
                if user is not None:
                    current_user = user

            sig = inspect.signature(matched_route.endpoint)
            kwargs = {}
            for name, param in sig.parameters.items():
                if name in path_params:
                    kwargs[name] = path_params[name]
                elif name == "current_user":
                    if param.default is not inspect.Parameter.empty and hasattr(param.default, "dependency"):
                        dep = param.default.dependency
                        kwargs[name] = dep(req)
                    else:
                        kwargs[name] = current_user
                elif name in ("payload", "request_data", "loc_data"):
                    ann = param.annotation
                    target_cls = ann
                    if typing.get_origin(ann) is typing.Union:
                        args = [a for a in typing.get_args(ann) if a is not type(None)]
                        target_cls = args[0] if args else None
                    if json_body is not None and target_cls is not None and hasattr(target_cls, "__dict__"):
                        try:
                            kwargs[name] = target_cls(**json_body)
                        except Exception:
                            kwargs[name] = json_body
                    else:
                        kwargs[name] = json_body
                elif name == "request":
                    kwargs[name] = req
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

            res = matched_route.endpoint(**kwargs)
            if isinstance(res, JSONResponse):
                return InProcessResponse(res.status_code, json.loads(res.body.decode("utf-8")))
            elif isinstance(res, (dict, list)):
                return InProcessResponse(200, res)
            elif isinstance(res, Response):
                return InProcessResponse(res.status_code, text=res.body.decode("utf-8"))
            else:
                return InProcessResponse(200, res)
        except HTTPException as he:
            return InProcessResponse(he.status_code, {"detail": he.detail})
        except Exception as e:
            return InProcessResponse(500, {"detail": str(e)})

    def get(self, url: str, headers: typing.Optional[dict] = None) -> InProcessResponse:
        return self.request("GET", url, headers=headers)

    def post(self, url: str, headers: typing.Optional[dict] = None, json: typing.Optional[dict] = None) -> InProcessResponse:
        return self.request("POST", url, headers=headers, json_body=json)


class TestR07AtmakurGisMap(unittest.TestCase):
    """Full 18-Scenario Automated Verification Suite for Atmakur GIS Spatial Hierarchy & Interactive Map."""

    @classmethod
    def setUpClass(cls):
        # Assert invariant hashes of protected assets
        cls.pre_civicfix_hash = _compute_sha256(CIVICFIX_DB_PATH)
        cls.pre_demo_hash = _compute_sha256(ATMAKUR_DEMO_DB_PATH)
        cls.pre_exp04_hash = _compute_sha256(EXP04_WEIGHTS_PATH)

        assert cls.pre_civicfix_hash == EXPECTED_CIVICFIX_SHA256, "CivicFix DB baseline hash altered!"
        assert cls.pre_demo_hash == EXPECTED_DEMO_SHA256, "Atmakur Demo DB baseline hash altered!"
        assert cls.pre_exp04_hash == EXPECTED_EXP04_SHA256, "EXP04 weights baseline hash altered!"

        cls.client = InProcessTestClient(app)
        cls.gis = get_gis_db()

        # Auth tokens for RBAC tests
        cls.admin_token = create_access_token("admin_test", Role.ADMIN, "Admin User", email="admin@atmakur.gov.in")
        cls.head_token = create_access_token("head_test", Role.MUNICIPAL_HEAD, "Municipal Head", email="head@atmakur.gov.in")
        cls.resident_token = create_access_token("resident_test", Role.RESIDENT, "Resident User", email="resident@example.com")

    @classmethod
    def tearDownClass(cls):
        # Verify protected assets remained 100% bit-for-bit invariant
        assert _compute_sha256(CIVICFIX_DB_PATH) == EXPECTED_CIVICFIX_SHA256
        assert _compute_sha256(ATMAKUR_DEMO_DB_PATH) == EXPECTED_DEMO_SHA256
        assert _compute_sha256(EXP04_WEIGHTS_PATH) == EXPECTED_EXP04_SHA256

    # 1. Atmakur Mandal selection
    def test_01_atmakur_mandal_selection(self):
        mandals = self.gis.get_mandals("AP_NDL")
        self.assertTrue(len(mandals) >= 1)
        mandal = next((m for m in mandals if m["mandal_code"] == "AP_NDL_ATM"), None)
        self.assertIsNotNone(mandal)
        self.assertEqual(mandal["mandal_name"], "Atmakur")
        self.assertEqual(mandal["mandal_name_te"], "ఆత్మకూరు")
        self.assertAlmostEqual(mandal["center_lat"], 15.8770, places=3)
        self.assertAlmostEqual(mandal["center_lon"], 78.5830, places=3)

    # 2. Municipality vs Rural jurisdiction separation
    def test_02_jurisdiction_municipality_vs_rural(self):
        jurisdictions = self.gis.get_jurisdictions()
        self.assertEqual(len(jurisdictions), 2)
        codes = [j["jurisdiction_code"] for j in jurisdictions]
        self.assertIn("URBAN_MUNICIPALITY", codes)
        self.assertIn("RURAL_PANCHAYAT", codes)

        urban = next(j for j in jurisdictions if j["jurisdiction_code"] == "URBAN_MUNICIPALITY")
        rural = next(j for j in jurisdictions if j["jurisdiction_code"] == "RURAL_PANCHAYAT")
        self.assertEqual(urban["jurisdiction_type"], "MUNICIPALITY")
        self.assertEqual(rural["jurisdiction_type"], "GRAM_PANCHAYAT")

    # 3. Municipal Ward 01–32 authoritative lookup
    def test_03_municipal_ward_01_32_lookup(self):
        wards = self.gis.get_wards("AP_ATM_ULB")
        self.assertEqual(len(wards), 32)
        ward_numbers = [w["ward_number"] for w in wards]
        self.assertEqual(ward_numbers, list(range(1, 33)))

        # Verify Ward 01 and Ward 32
        w1 = wards[0]
        self.assertEqual(w1["ward_code"], "ATM_WARD_01")
        self.assertEqual(w1["ward_number"], 1)
        self.assertEqual(w1["verification_status"], "OFFICIAL_BOUNDARY_VERIFIED")

        w32 = wards[31]
        self.assertEqual(w32["ward_code"], "ATM_WARD_32")
        self.assertEqual(w32["ward_number"], 32)
        self.assertEqual(w32["verification_status"], "OFFICIAL_BOUNDARY_VERIFIED")

    # 4. Gram Panchayat lookup
    def test_04_gram_panchayat_lookup(self):
        gps = self.gis.get_gram_panchayats("AP_NDL_ATM")
        self.assertEqual(len(gps), 20)
        gp_names = [gp["gp_name"] for gp in gps]
        self.assertTrue(any("Karivena" in n for n in gp_names))
        self.assertTrue(any("Aamalapuram" in n for n in gp_names))
        self.assertTrue(any("Bapanathapuram" in n for n in gp_names))
        self.assertTrue(any("Sripathirao Peta" in n for n in gp_names))
        self.assertTrue(any("Bairluty" in n for n in gp_names))
        self.assertTrue(any("Nallakalva" in n for n in gp_names))

    # 5. Village-to-GP mapping
    def test_05_village_to_gp_mapping(self):
        karivena_villages = self.gis.get_revenue_villages(gp_code="GP_KARIVENA")
        self.assertEqual(len(karivena_villages), 1)
        v = karivena_villages[0]
        self.assertEqual(v["village_code"], "VILL_KARIVENA")
        self.assertEqual(v["village_name"], "Karivena")
        self.assertEqual(v["gp_code"], "GP_KARIVENA")

        all_villages = self.gis.get_revenue_villages()
        self.assertEqual(len(all_villages), 20)
        for vill in all_villages:
            self.assertTrue(vill["gp_code"].startswith("GP_"))

    # 6. Habitation & Thanda lookup
    def test_06_habitation_lookup(self):
        habs = self.gis.get_habitations("VILL_KARIVENA")
        self.assertEqual(len(habs), 2)
        types = [h["habitation_type"] for h in habs]
        self.assertIn("HABITATION", types)
        self.assertIn("THANDA", types)

        thanda = next(h for h in habs if h["habitation_type"] == "THANDA")
        self.assertIn("Sugali Thanda", thanda["habitation_name"])
        self.assertEqual(thanda["verification_status"], "GIS_SOURCE_VERIFIED")

    # 7. Street lookup & Unnamed Road fallback
    def test_07_street_lookup_and_unnamed_fallback(self):
        streets = self.gis.get_streets(ward_code="ATM_WARD_03")
        self.assertTrue(len(streets) >= 2)
        names = [s["street_name"] for s in streets]
        self.assertIn("Main Bazaar Street", names)
        self.assertIn("Clock Tower Road", names)

        # Verify fallback for unnamed roads
        all_streets = self.gis.get_streets()
        unnamed = next((s for s in all_streets if s["is_named"] == 0), None)
        self.assertIsNotNone(unnamed)
        self.assertEqual(unnamed["street_name"], "Unnamed Road")

    # 8. GPS validation & user coordinate separation
    def test_08_gps_validation_and_coordinate_separation(self):
        loc_input = {
            "district_code": "AP_NDL",
            "mandal_code": "AP_NDL_ATM",
            "jurisdiction_type": "MUNICIPALITY",
            "ward_code": "ATM_WARD_13",
            "street_name": "Market Road",
            "landmark": "Near Clock Tower",
            "user_latitude": 15.8778,
            "user_longitude": 78.5832
        }
        res = self.gis.validate_location(loc_input)
        self.assertTrue(res["valid"])
        # User coordinates must be preserved distinctly
        self.assertEqual(res["user_gps"]["latitude"], 15.8778)
        self.assertEqual(res["user_gps"]["longitude"], 78.5832)
        # Zone center must also be present and distinct
        self.assertIsNotNone(res["admin_center"]["latitude"])
        self.assertIn("Market Road", res["structured_address"])
        self.assertIn("Ward 13", res["structured_address"])
        self.assertIn("Atmakur Municipality", res["structured_address"])

    # 9. Atmakur Mandal boundary containment
    def test_09_atmakur_mandal_boundary_containment(self):
        # Center of Atmakur Town
        self.assertTrue(is_within_atmakur_mandal(15.8770, 78.5830))
        self.assertTrue(is_within_atmakur_municipality(15.8770, 78.5830))

        # Rural village Karivena
        self.assertTrue(is_within_atmakur_mandal(15.8920, 78.5520))
        self.assertFalse(is_within_atmakur_municipality(15.8920, 78.5520))

        # Ray-casting check
        polygon = [[78.48, 15.75], [78.75, 15.75], [78.75, 16.05], [78.48, 16.05], [78.48, 15.75]]
        self.assertTrue(point_in_polygon(15.8770, 78.5830, polygon))

    # 10. Invalid/neighboring mandal rejection & out-of-bounds warning
    def test_10_neighboring_mandal_rejection(self):
        # Kurnool town coordinates (AP_KRN_KRN)
        kurnool_lat, kurnool_lon = 15.8281, 78.0373
        self.assertFalse(is_within_atmakur_mandal(kurnool_lat, kurnool_lon))

        val = self.gis.validate_coordinates(kurnool_lat, kurnool_lon)
        self.assertFalse(val["is_within_mandal"])
        self.assertEqual(val["spatial_status"], "OUT_OF_BOUNDS_WARNING")
        self.assertIn("Warning", val["message"])

        # Nandyal town coordinates (AP_NDL_NDL)
        nandyal_lat, nandyal_lon = 15.4850, 78.4850
        self.assertFalse(is_within_atmakur_mandal(nandyal_lat, nandyal_lon))

    # 11. Duplicate detection
    def test_11_duplicate_detection(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            temp_db = Path(f.name)
        try:
            upgrade_gis_schema(db_path=temp_db)
            conn = sqlite3.connect(str(temp_db))
            conn.execute("INSERT INTO gis_districts (district_code, district_name, created_at) VALUES ('AP_NDL', 'Nandyal', '2026-11-17T00:00:00Z')")
            conn.execute("INSERT INTO gis_mandals (mandal_code, district_code, mandal_name, created_at) VALUES ('AP_NDL_ATM', 'AP_NDL', 'Atmakur', '2026-11-17T00:00:00Z')")
            conn.execute("INSERT INTO gis_gram_panchayats (gp_code, mandal_code, gp_name, created_at) VALUES ('GP_KARIVENA', 'AP_NDL_ATM', 'Karivena', '2026-11-17T00:00:00Z')")
            conn.commit()

            # Attempting duplicate insert with same gp_code must raise IntegrityError
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO gis_gram_panchayats (gp_code, mandal_code, gp_name, created_at) VALUES ('GP_KARIVENA', 'AP_NDL_ATM', 'Duplicate Karivena', '2026-11-17T00:00:00Z')")
            conn.close()
        finally:
            if temp_db.exists():
                temp_db.unlink()

    # 12. Unverified & quarantine handling
    def test_12_unverified_quarantine_handling(self):
        records = self.gis.get_quarantine_records()
        self.assertTrue(len(records) >= 3)
        statuses = [r["quarantine_status"] for r in records]
        self.assertIn("FIELD_VERIFICATION_PENDING", statuses)
        self.assertIn("GEOCODED_NEEDS_REVIEW", statuses)
        self.assertIn("CONFLICT_REJECTED", statuses)

        # Quarantined records must not leak into verified wards or GPs
        wards = self.gis.get_wards()
        ward_names = [w["ward_name"] for w in wards]
        self.assertNotIn("Duplicate Karivena Sub-Division", ward_names)

    # 13. RBAC jurisdiction enforcement
    def test_13_rbac_jurisdiction_enforcement(self):
        # Anonymous request to /api/gis/quarantine rejected (401)
        res_anon = self.client.get("/api/gis/quarantine")
        self.assertEqual(res_anon.status_code, 401)

        # Resident request rejected with 403 Forbidden
        res_resident = self.client.get("/api/gis/quarantine", headers={"Authorization": f"Bearer {self.resident_token}"})
        self.assertEqual(res_resident.status_code, 403)
        self.assertIn("insufficient", res_resident.json().get("detail", "").lower())

        # Admin and Municipal Head succeed (200)
        res_admin = self.client.get("/api/gis/quarantine", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_admin.status_code, 200)
        self.assertEqual(res_admin.json()["status"], "SUCCESS")

        res_head = self.client.get("/api/gis/quarantine", headers={"Authorization": f"Bearer {self.head_token}"})
        self.assertEqual(res_head.status_code, 200)
        self.assertEqual(res_head.json()["status"], "SUCCESS")

    # 14. API validation & response schemas
    def test_14_api_validation(self):
        # Hierarchy endpoint
        res = self.client.get("/api/gis/hierarchy")
        self.assertEqual(res.status_code, 200)
        d = res.json()
        self.assertEqual(d["status"], "SUCCESS")
        self.assertEqual(d["wards_count"], 32)
        self.assertEqual(d["gram_panchayats_count"], 20)

        # Search endpoint
        res_search = self.client.get("/api/gis/search?query=Karivena")
        self.assertEqual(res_search.status_code, 200)
        self.assertTrue(res_search.json()["count"] >= 1)

        # Validate location POST endpoint
        payload = {
            "district_code": "AP_NDL",
            "mandal_code": "AP_NDL_ATM",
            "jurisdiction_type": "URBAN_MUNICIPALITY",
            "ward_code": "ATM_WARD_01",
            "street_name": "Old Bus Stand Road",
            "landmark": "Near Bus Stand"
        }
        res_loc = self.client.post("/api/gis/validate-location", json=payload)
        self.assertEqual(res_loc.status_code, 200)
        self.assertTrue(res_loc.json()["data"]["valid"])
        self.assertIn("Atmakur Municipality", res_loc.json()["data"]["structured_address"])

    # 15. Migration rollback & reversible DDL
    def test_15_migration_rollback(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            temp_db = Path(f.name)
        try:
            # Upgrade creates 17 tables
            up_res = upgrade_gis_schema(db_path=temp_db)
            self.assertEqual(up_res["status"], "SUCCESS")
            self.assertEqual(up_res["tables_created"], 17)

            conn = sqlite3.connect(str(temp_db))
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in GIS_TABLES:
                self.assertIn(tbl, tables)
            conn.close()

            # Rollback drops all 17 tables
            down_res = rollback_gis_schema(db_path=temp_db)
            self.assertEqual(down_res["status"], "SUCCESS")
            self.assertEqual(down_res["tables_dropped"], 17)

            conn = sqlite3.connect(str(temp_db))
            remaining_tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in GIS_TABLES:
                self.assertNotIn(tbl, remaining_tables)
            conn.close()
        finally:
            if temp_db.exists():
                temp_db.unlink()

    # 16. Backward compatibility with existing reports
    def test_16_backward_compatibility_with_existing_reports(self):
        # DatabaseManager against atmakur_demo.db must continue returning existing seed reports
        reports_res = self.client.get("/api/reports?limit=10")
        self.assertEqual(reports_res.status_code, 200)
        data = reports_res.json()
        self.assertTrue(len(data.get("reports", [])) > 0)
        first_rep = data["reports"][0]
        self.assertIn("report_id", first_rep)
        self.assertIn("issue_type", first_rep)
        self.assertIn("status", first_rep)

        # Map markers endpoint must still function cleanly
        markers_res = self.client.get("/api/map/markers")
        self.assertEqual(markers_res.status_code, 200)
        self.assertTrue(isinstance(markers_res.json(), list))

    # 17. Mobile viewport map controls
    def test_17_mobile_viewport_map_controls(self):
        index_html = (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")
        # Assert mobile map control bar, drawer button, and reset button are present
        self.assertIn("mobile-map-floating-bar", index_html)
        self.assertIn("toggleMapLayersDrawer()", index_html)
        self.assertIn("resetAtmakurMapView()", index_html)
        self.assertIn("map-layer-drawer", index_html)

        # Assert CSS contains mobile viewport rules for map controls
        style_css = (BASE_DIR / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".mobile-map-floating-bar", style_css)

    # 18. Map fallback behavior & offline banner
    def test_18_map_fallback_behavior(self):
        index_html = (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("map-offline-banner", index_html)
        self.assertIn("Offline Map Mode", index_html)

        app_js = (BASE_DIR / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("tileerror", app_js)
        self.assertIn("offlineBanner.style.display", app_js)

    # 19. Quarantine review RBAC enforcement
    def test_19_quarantine_review_rbac_enforced(self):
        # Anonymous request rejected with 401
        res_anon = self.client.post("/api/gis/quarantine/STAGE_PENDING_001/review", json={"action": "APPROVE_FIELD_VERIFIED"})
        self.assertEqual(res_anon.status_code, 401)

        # Resident request rejected with 403 Forbidden
        res_resident = self.client.post(
            "/api/gis/quarantine/STAGE_PENDING_001/review",
            headers={"Authorization": f"Bearer {self.resident_token}"},
            json={"action": "APPROVE_FIELD_VERIFIED"}
        )
        self.assertEqual(res_resident.status_code, 403)
        self.assertIn("insufficient", res_resident.json().get("detail", "").lower())

    # 20. Quarantine approval & field verification audit
    def test_20_quarantine_approve_field_verified_and_audit(self):
        # Municipal Head approves valid pending Atmakur record
        res_head = self.client.post(
            "/api/gis/quarantine/STAGE_PENDING_001/review",
            headers={"Authorization": f"Bearer {self.head_token}"},
            json={"action": "APPROVE_FIELD_VERIFIED", "notes": "Ground truth survey verified by Municipal Head"}
        )
        self.assertEqual(res_head.status_code, 200)
        data = res_head.json()
        self.assertEqual(data["status"], "SUCCESS")
        self.assertEqual(data["data"]["status"], "FIELD_VERIFIED")
        self.assertEqual(data["data"]["action"], "APPROVE_FIELD_VERIFIED")

        # Check audit ledger
        with self.gis._connection() as conn:
            audit_row = conn.execute(
                "SELECT * FROM gis_verification_audit WHERE verification_action = 'APPROVE_FIELD_VERIFIED' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(audit_row)
            self.assertEqual(audit_row["status_after"], "FIELD_VERIFIED")

            # Check that the entity was inserted into gis_habitations with FIELD_VERIFIED
            hab = conn.execute(
                "SELECT * FROM gis_habitations WHERE verification_status = 'FIELD_VERIFIED'"
            ).fetchone()
            self.assertIsNotNone(hab)

            # Cleanup / restore to preserve idempotency for subsequent runs
            conn.execute("DELETE FROM gis_habitations WHERE verification_status = 'FIELD_VERIFIED'")
            conn.execute("""
                UPDATE gis_quarantine
                SET resolved = 0, resolved_by = NULL, resolved_at = NULL, quarantine_status = 'FIELD_VERIFICATION_PENDING'
                WHERE staging_record_id = 'STAGE_PENDING_001'
            """)
            conn.commit()

    # 21. Quarantine rejection & out-of-bounds / conflict blocking
    def test_21_quarantine_reject_oob_or_conflict_promotion(self):
        # Promoting an out-of-bounds record (STAGE_REJECTED_004 / STG_HAB_NELLORE_OOB) is blocked with 409 Conflict
        res_oob = self.client.post(
            "/api/gis/quarantine/STAGE_REJECTED_004/review",
            headers={"Authorization": f"Bearer {self.head_token}"},
            json={"action": "APPROVE_FIELD_VERIFIED"}
        )
        self.assertEqual(res_oob.status_code, 409)
        self.assertIn("CONFLICT_REJECTED", res_oob.json().get("detail", ""))

        # Promoting with alias STG_HAB_NELLORE_OOB
        res_oob_alias = self.client.post(
            "/api/gis/quarantine/STG_HAB_NELLORE_OOB/review",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json={"action": "APPROVE_FIELD_VERIFIED"}
        )
        self.assertEqual(res_oob_alias.status_code, 409)

        # Promoting duplicate conflict record (STAGE_CONFLICT_003 / STG_WARD_013_DUP) is blocked with 409 Conflict
        res_dup = self.client.post(
            "/api/gis/quarantine/STAGE_CONFLICT_003/review",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json={"action": "APPROVE_FIELD_VERIFIED"}
        )
        self.assertEqual(res_dup.status_code, 409)
        self.assertIn("CONFLICT_REJECTED", res_dup.json().get("detail", ""))

        # Test explicit REJECT_CONFLICT action works cleanly
        res_reject = self.client.post(
            "/api/gis/quarantine/STAGE_NEEDS_REVIEW_002/review",
            headers={"Authorization": f"Bearer {self.head_token}"},
            json={"action": "REJECT_CONFLICT", "notes": "Survey revealed patta land acquisition dispute"}
        )
        self.assertEqual(res_reject.status_code, 200)
        self.assertEqual(res_reject.json()["data"]["status"], "CONFLICT_REJECTED")

        # Restore STAGE_NEEDS_REVIEW_002 to maintain DB pristine state
        with self.gis._connection() as conn:
            conn.execute("""
                UPDATE gis_quarantine
                SET resolved = 0, resolved_by = NULL, resolved_at = NULL, quarantine_status = 'GEOCODED_NEEDS_REVIEW'
                WHERE staging_record_id = 'STAGE_NEEDS_REVIEW_002'
            """)
            conn.commit()


if __name__ == "__main__":
    unittest.main()
