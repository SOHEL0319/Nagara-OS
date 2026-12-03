# CivicFix AI — Quality Assurance & Testing Suite Documentation
**Document ID:** `TEST-CIVICFIX-2026-10-04`  
**Test Suite Path:** `C:\CivicFix_AI\tests\test_system.py`  
**Test Framework:** Python `unittest` + Starlette ASGI `TestClient`  
**Coverage Scope:** Pre-Inference Quality Gate, Model Singleton, REST API, Database Lifecycle, Security  

---

## 1. Automated Testing Architecture

The CivicFix AI test framework covers both deterministic computer vision algorithms and asynchronous client-server protocols:

```text
tests/
└── test_system.py
    ├── Test 01: Model Singleton In-Memory GPU Persistence
    ├── Test 02: Image Quality Gate — Uniform / Solid-Color Rejection
    ├── Test 03: Image Quality Gate — Severe Motion Blur Detection
    ├── Test 04: Image Quality Gate — Low Resolution Rejection (<256x256)
    ├── Test 05: Core Pipeline — End-to-End Image Inference & Reliability
    ├── Test 06: REST API — Health & Hardware Metrics Endpoint
    ├── Test 07: REST API — Model Specifications & Classes Endpoint
    ├── Test 08: REST API — Multipart Image Scan Pipeline
    ├── Test 09: REST API — Malicious / Unsupported File Rejection (Security)
    ├── Test 10: Lifecycle — Report Creation, Status Transition & Audit Logging
    ├── Test 11: Decoupled Feedback — Ground-Truth Inspector Logging
    └── Test 12: Analytics — Municipal Statistics Aggregation
```

---

## 2. Test Execution & Verification

### Running the Complete Test Suite
Execute the automated test runner in the dedicated virtual environment:

```powershell
C:\CivicFix_AI\.venv\Scripts\python.exe -m unittest tests/test_system.py -v
```

---

## 3. Test Cases & Expected Assertions

### 3.1 AI Inference & Quality Gate Unit Tests
- `test_01_model_loading_singleton`:
  - **Assertion:** Asserts that `detector.model` is not `None` and correctly binds Class 0 to `pothole` and Class 1 to `garbage_overflow`.
- `test_02_quality_gate_empty_or_solid_color`:
  - **Input:** $400 \times 400$ solid gray synthetic array ($\sigma_L = 0$).
  - **Assertion:** `qa.is_valid == False`, `status == "IMAGE_QUALITY_INSUFFICIENT"`, and `reason_code == "EMPTY_OR_UNIFORM"`.
- `test_03_quality_gate_extreme_blur`:
  - **Input:** Synthetic road pattern subjected to Gaussian Blur with $45 \times 45$ kernel ($\text{Var}(\Delta I) < 55$).
  - **Assertion:** `qa.is_valid == False`, `status == "IMAGE_QUALITY_INSUFFICIENT"`.
- `test_04_quality_gate_low_resolution`:
  - **Input:** $120 \times 120$ thumbnail image.
  - **Assertion:** `reason_code == "LOW_RESOLUTION"`.
- `test_05_valid_image_inference`:
  - **Input:** Authentic validation image from `CivicFix_EXP03_Clean`.
  - **Assertion:** Returns structured `CivicAnalysisResult` containing valid reliability enum, non-empty summary text, and annotated overlay image path.

### 3.2 REST API Integration Tests
- `test_06_api_health_endpoint`:
  - **Request:** `GET /api/health`
  - **Assertion:** `HTTP 200 OK`, `status == "HEALTHY"`, GPU device reported.
- `test_08_api_scan_image_success`:
  - **Request:** `POST /api/scan` with multipart form JPEG.
  - **Assertion:** `HTTP 200 OK`, returns public `/storage/*` URL paths, latency measured in milliseconds.
- `test_09_api_scan_invalid_extension_rejected`:
  - **Request:** `POST /api/scan` with `malware.exe` file.
  - **Assertion:** `HTTP 400 Bad Request` with explicit rejection detail.
- `test_10_api_report_lifecycle`:
  - **Request:** `POST /api/reports` followed by `PATCH /api/reports/{id}/status`.
  - **Assertion:** Generated report ID matches `CF-2026-XXXX`. Status updates from `NEW` to `VERIFIED` and appends an audit event to `status_history`.

---

## 4. Continuous Integration & Pre-Commit Gates
All future code contributions must pass the complete 12-test suite with zero errors and zero warnings before merging into the main branch.
