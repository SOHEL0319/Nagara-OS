![Nagara OS Logo](static/assets/stratacivic-unity-logo.png)

# Nagara OS — AI-Powered Municipal Civic Issue Reporting & Governance Platform

[![Repository](https://img.shields.io/badge/GitHub-SOHEL0319%2FNagara--OS-0f172a?logo=github)](https://github.com/SOHEL0319/Nagara-OS)
[![FastAPI](https://img.shields.io/badge/FastAPI-ASGI-059669?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Vercel Ready](https://img.shields.io/badge/Vercel-Serverless%20ASGI-111827?logo=vercel)](vercel.json)

**Nagara OS** (built on the CivicFix AI engine) is an end-to-end municipal grievance intelligence, GIS spatial dispatch, and workforce coordination operating system tailored for urban wards and rural Gram Panchayats (`AP_KRN_ATM` — Atmakur Municipality controlled pilot).

It combines YOLO computer-vision road hazard & refuse detection (`pothole`, `garbage_overflow`), deterministic image quality gating, exact LocationIQ + local spatial reverse geocoding, and role-based command consoles.

---

## 1. Core Capabilities

### Four Dedicated RBAC Operational Portals
1. **Citizen Portal (`#citizen-view`)** — Mobile-friendly live camera capture, photo upload pre-validation, interactive Leaflet draggable GPS pin with Ward/GP auto-resolution, bilingual (English / Telugu) support, QR printable grievance receipts, and live repair timeline tracking.
2. **Reviewer Console (`#reviewer-view`)** — Full-width triage queue expanding into a dedicated inspection workspace with advisory AI bounding boxes, quality diagnostics, and strictly role-scoped triage decisions.
3. **Field Volunteer Hub (`#volunteer-view`)** — Claiming, on-site verification, resolution proof capture (subject to clarity gating), and GPS proximity checks across assigned corridors.
4. **Municipal Head Command (`#municipal-head-view`)** — Executive ward/GP telemetry overview, workforce allocation, rapid crew dispatch, SLA tracking, and governance policy audit controls.

### Dual-Layer Image Clarity Gate (Client `<canvas>` + Server OpenCV / PIL Parity)
- **Client-Side Pre-Validator (`static/app.js`)**: `precheckCitizenImageQuality(file)` inspects selected photos on an offscreen max-`256px` `<canvas>` in `< 30ms` (mean brightness, pixel standard deviation, and discrete 4-neighbor Laplacian variance) to block solid-black, blown-out white, uniform/lens-covered, or severely blurry images immediately before upload.
- **Server-Side Parity Gate (`core/detector.py` & `core/quality_gate.py`)**: `validate_image_clarity()` and `ImageQualityGate.assess_array()` normalize images to `512px` grayscale and enforce identical luminance (`< 22.0` dark / `> 242.0` whiteout), standard deviation (`< 14.0`), normalized Laplacian variance (`< 55.0`), and Shannon entropy checks across both full OpenCV (`HAS_CV2=True`) and lightweight Vercel PIL+NumPy (`HAS_CV2=False`), rejecting invalid uploads with `HTTP 422`.

### Zero-Fail GPS Reverse Geocoding (`GET /api/location/reverse`)
- Combines **LocationIQ** street/neighborhood reverse geocoding (via `LOCATIONIQ_API_KEY`) with the embedded **Atmakur GIS Spatial Database** covering **32 Municipal Wards** and **20 Rural Gram Panchayats** (`17` canonical SQLite GIS tables).
- Never fails offline or under missing/rate-limited API keys — automatically falling back to verified local Atmakur Ward/GP boundaries and generating `google_maps_url` navigation links (`200 OK`).

---

## 2. Repository Layout

```text
Nagara OS (C:\CivicFix_AI)
├── api/index.py                 # Vercel Serverless ASGI entrypoint (exports `app` with /tmp storage seeding)
├── vercel.json                  # Vercel Python build routing (/static/* and ASGI fallback)
├── requirements.txt             # Full local/GPU development dependencies
├── requirements-vercel.txt      # Slim serverless dependencies (<250 MB unzipped Lambda cap)
├── civicfix_service/api.py      # FastAPI application, RBAC, Auth/CSRF, Reports, GIS & Dispatch endpoints
├── core/
│   ├── detector.py              # YOLO singleton, clarify gate parity, reliability engine
│   ├── quality_gate.py          # 5-point resolution, sharpness, lighting, exposure & usability gate
│   ├── database.py              # Thread-safe SQLite repository manager with WAL & idempotency
│   ├── gis_db.py                # Atmakur Mandal spatial lookup (32 urban wards, 20 rural GPs)
│   └── ...
├── static/
│   ├── index.html               # Single-page portal shell across all RBAC consoles
│   ├── app.js                   # Client clarity pre-check, Leaflet map pin, offline queue & API client
│   ├── style.css                # Glassmorphic themes & responsive mobile/desktop console styling
│   ├── manifest.json            # PWA manifest (Nagara OS)
│   ├── sw.js                    # Service Worker offline shell cache
│   └── assets/                  # Logos, team illustrations & UI graphics
├── tools/verify_phase14_readiness.py  # Integrity, GIS spatial containment & security posture audit
└── tests/                       # Isolated unittest suites (location, R02–R10, concurrency, system)
```

---

## 3. Local Setup & Verification

### Local Development
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-local.txt

# Configure untracked .env with required local settings (never commit .env):
# CIVICFIX_ENV=ATMAKUR_DEMO
# LOCATIONIQ_API_KEY=<your_locationiq_key>

$env:CIVICFIX_ENV = "ATMAKUR_DEMO"
python -m uvicorn civicfix_service.api:app --host 127.0.0.1 --port 8000 --workers 1
```

Open `http://127.0.0.1:8000/` (API docs at `/docs`, health probe at `/api/health`).

### Running Automated Verification Tests
All regression suites run against isolated temporary databases (`c:\CivicFix_AI\temp`) without mutating protected datasets or baseline DBs:

```powershell
$env:CIVICFIX_ENV = "ATMAKUR_DEMO"
python tools/verify_phase14_readiness.py
python -m unittest tests.test_location_system tests.test_r05_resident_reporting_workflow tests.test_r07_atmakur_gis_map tests.test_r09_security_hardening tests.test_system tests.test_r02_ml_governance
```

---

## 4. Vercel Serverless Deployment

Vercel builds directly from [api/index.py](api/index.py) and [vercel.json](vercel.json) using the lightweight [requirements.txt](requirements.txt) (with full local ML wheels preserved in [requirements-local.txt](requirements-local.txt)), excluding heavy local weights/datasets and seeding writable runtime storage in `/tmp`.

1. **Install lightweight dependencies (for local serverless parity check):**
   ```bash
   pip install -r requirements-vercel.txt
   ```
2. **Configure Environment Variables in Vercel Project Settings:**
   - `CIVICFIX_ENV` = `ATMAKUR_DEMO`
   - `LOCATIONIQ_API_KEY` = `<your_locationiq_token>` *(set strictly in Vercel Environment Variables / untracked `.env`, never hardcoded in source)*
   - *(Optional)* `GROQ_API_KEY`, `FIREBASE_*` / `CIVICFIX_JWT_SECRET` as needed for production integrations.
3. **Deploy:** Connect the GitHub repository (`SOHEL0319/Nagara-OS`) in Vercel or run `vercel --prod`. Heavy model weights and local datasets stay excluded via `vercel.json` while PIL+NumPy ClarityGate, Atmakur GIS reverse geocoding, RBAC APIs, and static UI work out of the box.
