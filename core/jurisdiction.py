"""
CivicFix AI — Multi-Jurisdiction Registry & Geofencing Subsystem
File: core/jurisdiction.py

Defines administrative jurisdictions, geofencing bounding boxes,
and report ID prefix routing for Andhra Pradesh municipal pilots:
- Atmakur Municipality (AP_KRN_ATM)
- Kurnool Municipal Corporation (AP_KRN_KRN)
- Nandyal Municipality (AP_NDL_NDL)
"""

from dataclasses import dataclass
from typing import Optional, Dict, Tuple, List


# ---------------------------------------------------------------------------
# Authoritative Administrative Directory: Atmakur Town Wards & Mandal Villages
# ---------------------------------------------------------------------------

ATMAKUR_TOWN_WARDS: List[Dict[str, any]] = [
    {"id": "ward_01", "name": "Ward 1 — Bus Stand & Market Hub", "ward_number": 1, "type": "URBAN_CORE"},
    {"id": "ward_05", "name": "Ward 5 — Clock Tower & Old Bazaar", "ward_number": 5, "type": "URBAN_CORE"},
    {"id": "ward_10", "name": "Ward 10 — Hospital & Municipal Office Road", "ward_number": 10, "type": "URBAN_CORE"},
    {"id": "ward_15", "name": "Ward 15 — Residential East", "ward_number": 15, "type": "URBAN_CORE"},
    {"id": "ward_general", "name": "General Town Wards (Wards 2-4, 6-9, 11-14, 16-20)", "ward_number": 0, "type": "URBAN_CORE"},
]

ATMAKUR_MANDAL_VILLAGES: List[Dict[str, any]] = [
    {"id": "vil_atmakur_rural", "name": "Atmakur (Rural / Outgrowth)", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_001"},
    {"id": "vil_dudayala", "name": "Dudayala", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_002"},
    {"id": "vil_indireswaram", "name": "Indireswaram", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_003"},
    {"id": "vil_karivena", "name": "Karivena", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_004"},
    {"id": "vil_krishnapuram", "name": "Krishnapuram", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_005"},
    {"id": "vil_kurukunda", "name": "Kurukunda", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_006"},
    {"id": "vil_mustepalle", "name": "Mustepalle", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_007"},
    {"id": "vil_nallakalva", "name": "Nallakalva", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_008"},
    {"id": "vil_pinnapuram", "name": "Pinnapuram", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_009"},
    {"id": "vil_siddapuram", "name": "Siddapuram", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_010"},
    {"id": "vil_vadla_ramapuram", "name": "Vadla Ramapuram", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_011"},
    {"id": "vil_vempenta", "name": "Vempenta", "type": "MANDAL_VILLAGE", "census_code": "AP_ATM_012"},
]


@dataclass(frozen=True)
class GeoBoundingBox:
    """Geographic bounding box for coordinate geofencing."""
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float

    def contains(self, lat: float, lon: float) -> bool:
        """Determines whether latitude and longitude fall strictly inside the bounding box."""
        return (self.min_lat <= lat <= self.max_lat) and (self.min_lon <= lon <= self.max_lon)


@dataclass(frozen=True)
class Jurisdiction:
    """Authoritative administrative jurisdiction definition."""
    code: str
    name: str
    district: str
    state: str
    prefix: str
    demo_prefix: str
    bounding_box: GeoBoundingBox
    center: Tuple[float, float]

    def to_dict(self) -> Dict[str, any]:
        is_active = (self.code == "AP_KRN_ATM")
        sub_areas = []
        if self.code == "AP_KRN_ATM":
            sub_areas = [
                {
                    "id": "town_wards",
                    "name": "Atmakur Town Wards",
                    "type": "URBAN_CORE",
                    "description": "Wards 1 through 20 covering municipal town core",
                    "wards": ATMAKUR_TOWN_WARDS,
                },
                {
                    "id": "mandal_villages",
                    "name": "Atmakur Mandal Villages",
                    "type": "RURAL_OUTSKIRTS",
                    "description": "12 registered Revenue Villages in Atmakur Mandal",
                    "villages": ATMAKUR_MANDAL_VILLAGES,
                }
            ]
        return {
            "code": self.code,
            "name": self.name,
            "district": self.district,
            "state": self.state,
            "prefix": self.prefix,
            "demo_prefix": self.demo_prefix,
            "is_active": is_active,
            "status": "ACTIVE_PILOT" if is_active else "COMING_SOON_UNAUTHORIZED",
            "bounding_box": {
                "min_lat": self.bounding_box.min_lat,
                "max_lat": self.bounding_box.max_lat,
                "min_lon": self.bounding_box.min_lon,
                "max_lon": self.bounding_box.max_lon,
            },
            "center": {
                "latitude": self.center[0],
                "longitude": self.center[1],
            },
            "sub_areas": sub_areas
        }


# Authoritative Jurisdiction Registry for Andhra Pradesh Pilot Jurisdictions
JURISDICTIONS: Dict[str, Jurisdiction] = {
    "AP_KRN_ATM": Jurisdiction(
        code="AP_KRN_ATM",
        name="Atmakur Municipality",
        district="Kurnool",
        state="Andhra Pradesh",
        prefix="CF-ATM-2026-",
        demo_prefix="CF-DEMO-2026-",
        bounding_box=GeoBoundingBox(
            min_lat=15.8600,
            max_lat=15.8950,
            min_lon=78.5600,
            max_lon=78.6050,
        ),
        center=(15.8770, 78.5830),
    ),
    "AP_KRN_KRN": Jurisdiction(
        code="AP_KRN_KRN",
        name="Kurnool Municipal Corporation",
        district="Kurnool",
        state="Andhra Pradesh",
        prefix="CF-KRN-2026-",
        demo_prefix="CF-KRN-DEMO-",
        bounding_box=GeoBoundingBox(
            min_lat=15.8000,
            max_lat=15.8600,
            min_lon=78.0100,
            max_lon=78.0700,
        ),
        center=(15.8281, 78.0373),
    ),
    "AP_NDL_NDL": Jurisdiction(
        code="AP_NDL_NDL",
        name="Nandyal Municipality",
        district="Nandyal",
        state="Andhra Pradesh",
        prefix="CF-NDL-2026-",
        demo_prefix="CF-NDL-DEMO-",
        bounding_box=GeoBoundingBox(
            min_lat=15.4600,
            max_lat=15.5100,
            min_lon=78.4600,
            max_lon=78.5100,
        ),
        center=(15.4850, 78.4850),
    ),
}

DEFAULT_JURISDICTION_CODE = "AP_KRN_ATM"


def get_jurisdiction(code: str) -> Optional[Jurisdiction]:
    """Retrieves a jurisdiction descriptor by code (case-insensitive)."""
    if not code or not isinstance(code, str):
        return None
    return JURISDICTIONS.get(code.strip().upper())


def resolve_jurisdiction_by_coordinates(lat: float, lon: float) -> Optional[Jurisdiction]:
    """Resolves the authoritative jurisdiction matching GPS coordinates via bounding-box geofencing."""
    if lat is None or lon is None:
        return None
    for jurisdiction in JURISDICTIONS.values():
        if jurisdiction.bounding_box.contains(lat, lon):
            return jurisdiction
    return None


def get_report_prefix_for_location(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    is_demo: bool = False,
    override_jurisdiction: Optional[str] = None
) -> str:
    """
    Resolves the report ID prefix according to geographic location or jurisdiction code.
    Defaults to Atmakur Municipality if coordinates fall outside registered pilot zones.
    """
    if override_jurisdiction:
        jur = get_jurisdiction(override_jurisdiction)
        if jur:
            return jur.demo_prefix if is_demo else jur.prefix

    if lat is not None and lon is not None:
        jur = resolve_jurisdiction_by_coordinates(lat, lon)
        if jur:
            return jur.demo_prefix if is_demo else jur.prefix

    default_jur = JURISDICTIONS[DEFAULT_JURISDICTION_CODE]
    return default_jur.demo_prefix if is_demo else default_jur.prefix


def classify_atmakur_subarea(
    address: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None
) -> str:
    """
    Classifies an Atmakur incident location into either 'town_wards' or 'mandal_villages'.
    Enables sub-area segmentation across town urban core and surrounding rural habitations.
    """
    addr_lower = (address or "").lower()
    mandal_keywords = (
        "village", "rural", "bypass", "highway", "outskirts", "karivena", "velgode",
        "dudayala", "indireswaram", "krishnapuram", "kurukunda", "mustepalle",
        "nallakalva", "pinnapuram", "siddapuram", "vadla ramapuram", "ramapuram", "vempenta"
    )
    if any(k in addr_lower for k in mandal_keywords):
        return "mandal_villages"
    if any(k in addr_lower for k in ("ward", "bazar", "stand", "hospital", "office", "clock tower", "bazaar")):
        return "town_wards"

    # Spatial bounding check: Atmakur urban center approximately (15.870-15.885 N, 78.575-78.592 E)
    if lat is not None and lon is not None:
        if 15.870 <= lat <= 15.885 and 78.575 <= lon <= 78.592:
            return "town_wards"
        return "mandal_villages"

    return "town_wards"

