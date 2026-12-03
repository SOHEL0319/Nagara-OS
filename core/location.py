"""
CivicFix AI — Location Intelligence Engine
Provides safe EXIF GPS extraction, Nominatim reverse geocoding with caching,
and place search for municipal reporting.
Strict Rules:
- Never fabricate GPS coordinates.
- Never guess location from image content.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
from typing import Optional, Dict, Any, List, Union
import urllib.parse
import urllib.request
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

# In-memory LRU cache for reverse geocoding and search to minimize external calls
_GEO_CACHE_LOCK = threading.Lock()
_REVERSE_CACHE: Dict[str, Dict[str, Any]] = {}
_SEARCH_CACHE: Dict[str, List[Dict[str, Any]]] = {}

def clear_location_caches():
    """Clears in-memory reverse geocoding and search caches for testing."""
    with _GEO_CACHE_LOCK:
        _REVERSE_CACHE.clear()
        _SEARCH_CACHE.clear()

USER_AGENT = "CivicFix-AI-Platform/2.0 (municipal-inspection@civicfix.local)"

def extract_exif_gps(image_path: Union[str, Path]) -> Optional[Dict[str, Any]]:
    """Safely extracts and validates GPS coordinates from image EXIF metadata.

    Returns None if no EXIF or no valid GPS metadata exists.
    """
    path = Path(image_path)
    if not path.exists():
        return None

    try:
        with Image.open(path) as img:
            exif = img._getexif()
            if not exif:
                return None

            geotags: Dict[str, Any] = {}
            for (idx, tag) in TAGS.items():
                if tag == "GPSInfo" and idx in exif:
                    for (t_id, t_name) in GPSTAGS.items():
                        if t_id in exif[idx]:
                            geotags[t_name] = exif[idx][t_id]

            if not geotags or "GPSLatitude" not in geotags or "GPSLongitude" not in geotags:
                return None

            def dms_to_decimal(dms: Any, ref: str) -> float:
                d = float(dms[0])
                m = float(dms[1]) / 60.0
                s = float(dms[2]) / 3600.0
                val = d + m + s
                return -val if ref.upper() in ["S", "W"] else val

            lat_ref = geotags.get("GPSLatitudeRef", "N")
            lon_ref = geotags.get("GPSLongitudeRef", "E")
            lat = dms_to_decimal(geotags["GPSLatitude"], lat_ref)
            lon = dms_to_decimal(geotags["GPSLongitude"], lon_ref)

            # Validate physical geographic bounds
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                return None

            # Ignore (0.0, 0.0) placeholder GPS bugs
            if abs(lat) < 0.0001 and abs(lon) < 0.0001:
                return None

            return {
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "location_source": "PHOTO_EXIF",
                "accuracy_meters": None,
                "has_exif_gps": True
            }
    except Exception:
        return None

def format_human_location(address_data: Dict[str, Any], lat: float, lon: float) -> str:
    """Formats a concise, recognizable Indian municipal location string."""
    addr = address_data.get("address", {})
    road = addr.get("road") or addr.get("pedestrian") or addr.get("street") or addr.get("highway")
    neighbourhood = addr.get("neighbourhood") or addr.get("suburb") or addr.get("residential")
    city = addr.get("city") or addr.get("town") or addr.get("county") or addr.get("state_district")
    state = addr.get("state")

    parts = []
    if road:
        parts.append(f"Near {road}")
    if neighbourhood and neighbourhood != road:
        parts.append(neighbourhood)
    if city and city not in parts:
        parts.append(city)
    elif state and state not in parts:
        parts.append(state)

    if parts:
        return ", ".join(parts)

    display = address_data.get("display_name")
    if display:
        sub_parts = [p.strip() for p in display.split(",")]
        return ", ".join(sub_parts[:3])

    return f"Roadway near ({round(lat, 4)}, {round(lon, 4)})"

def reverse_geocode(lat: float, lon: float) -> Dict[str, Any]:
    """Reverse geocodes latitude/longitude to a human-readable street/area address.

    Uses caching and safe fallback if offline.
    """
    cache_key = f"{round(lat, 4)}_{round(lon, 4)}"
    with _GEO_CACHE_LOCK:
        if cache_key in _REVERSE_CACHE:
            return _REVERSE_CACHE[cache_key]

    url = f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat={lat}&lon={lon}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode())
            human_name = format_human_location(data, lat, lon)
            result = {
                "success": True,
                "human_readable": human_name,
                "display_name": data.get("display_name", ""),
                "road": data.get("address", {}).get("road", ""),
                "city": data.get("address", {}).get("city", ""),
                "state": data.get("address", {}).get("state", ""),
                "latitude": lat,
                "longitude": lon
            }
            with _GEO_CACHE_LOCK:
                _REVERSE_CACHE[cache_key] = result
            return result
    except Exception:
        fallback = {
            "success": True,
            "human_readable": f"Roadway coordinates ({round(lat, 4)}, {round(lon, 4)})",
            "display_name": f"Coordinates: {round(lat, 6)}, {round(lon, 6)}",
            "latitude": lat,
            "longitude": lon
        }
        return fallback

def search_places(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Searches for streets, landmarks, and localities for manual location picking."""
    clean_q = query.strip()
    if not clean_q or len(clean_q) < 2:
        return []

    cache_key = clean_q.lower()
    with _GEO_CACHE_LOCK:
        if cache_key in _SEARCH_CACHE:
            return _SEARCH_CACHE[cache_key]

    encoded = urllib.parse.quote_plus(clean_q)
    url = f"https://nominatim.openstreetmap.org/search?format=jsonv2&q={encoded}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            raw_list = json.loads(resp.read().decode())
            results = []
            for item in raw_list:
                results.append({
                    "display_name": item.get("display_name", ""),
                    "latitude": float(item["lat"]),
                    "longitude": float(item["lon"]),
                    "type": item.get("type", "location")
                })
            with _GEO_CACHE_LOCK:
                _SEARCH_CACHE[cache_key] = results
            return results
    except Exception:
        return []
