# CIVICFIX AI — NEXT WORK PHASE DISCOVERY AND ACTION PLAN

**Document Reference:** `PLAN-CIVICFIX-NEXT-PHASE-2026-11-11`  
**System Designation:** CivicFix AI Infrastructure & Real-World Domain Adaptation (EXP11)  
**Project Root:** `C:\CivicFix_AI`  
**Current Date:** November 11, 2026  
**Auditor Roles:** Principal Systems Architect, CV Research Engineer, MLOps Reliability Specialist  
**Execution Boundary:** **READ-ONLY DISCOVERY & PLANNING — AWAITING USER APPROVAL**  

---

## 1. Executive Summary & Verification Context

Following the successful build (`C6_SYSTEM_BUILD_COMPLETE`) and runtime security certification (`C6_RUNTIME_SECURITY_PASS`) of the **EXP11 Phase 9.2.1-C6 Independent QA Platform**, the system is in an immutable, zero-fabrication waiting state.

Because the actual **independent human QA review** of the 163 pothole bounding boxes across the 85 candidate images is assigned to a separate independent human/agent reviewer, this discovery action plan identifies high-value, decoupled engineering, testing, and infrastructure tasks that can proceed immediately **without violating campaign governance, without modifying the frozen EXP04 production checkpoint, without altering the production database, and without releasing export quarantine**.

---

## 2. Current Verified Project Status

### 2.1 Production Baseline Status
- **Active Production Model:** `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt` (**FROZEN / GRADE A**).
- **Core Production Service:** FastAPI REST gateway (`civicfix_service/api.py`) running on `127.0.0.1:8000`, serving the 7-screen civic portal (`static/index.html`, `static/style.css`, `static/app.js`).
- **Production Database:** SQLite database at `storage/civicfix.db` with ACID transactions, formal report lifecycles (`NEW` → `VERIFIED` → `RESOLVED`), and decoupled user feedback logging.
- **Inference Pipeline:** In-memory GPU singleton (`core/detector.py`), Pre-Inference Quality Gate (`core/quality_gate.py`), Post-Inference Reliability & Estimated Severity Engine (`core/reliability_engine.py`), and EXIF Location Intelligence (`core/location.py`).

### 2.2 EXP11 Real-World Domain Adaptation Status
- **Phase EXP11-00 (Governance & Preflight):** 100% COMPLETE. Baselines verified, workspace established.
- **Phase EXP11-01 / 01B (Smartphone Acquisition & Curation):** COMPLETE. Curated 85 genuine pedestrian smartphone pothole images and 80 clean-road negative images.
- **Phase EXP11-02 (C1–C4 Setup & Calibration):** COMPLETE. Label Studio deployed on port 8090; Project 1 partitioned into Queue A (23) and Queue B (62).
- **Phase EXP11-02 (C5 First-Pass Human Annotation Campaign):** COMPLETE (`C5_COMPLETE`). 85/85 tasks submitted, 163 bounding boxes verified.
- **Phase EXP11-02 (C6 Independent QA Software Build):** COMPLETE (`C6_SYSTEM_BUILD_COMPLETE`). Dedicated FastAPI backend, 2D Canvas viewer, isolated SQLite database (`c6_qa.sqlite3`), port `8095`.
- **Phase EXP11-02 (C6 Post-Build Security & Runtime Verification):** COMPLETE (`C6_RUNTIME_SECURITY_PASS`). All 16 verification dimensions passed, reviewer namespace disambiguation verified, self-review prohibition enforced, 24/24 automated tests passing.
- **Export Quarantine:** Strictly enforced. All 85 canonical YOLO label files in `annotation/phase9/labels/` remain **0 bytes**.
- **C5 Database Hash:** `label_studio_data_real/label_studio.sqlite3` SHA-256 confirmed unchanged at `EA47F220E9A4F1B69658A6A96708B55668CA8D6C8B9816C0E800887CB295BA3E`.

---

## 3. Milestones Inventory

```mermaid
flowchart TD
    subgraph Completed_Milestones ["1. Completed Milestones"]
        M1["V2 Production Platform (FastAPI, 7-Screen UI, Quality Gate)"]
        M2["EXP01–EXP10 Research Benchmarks"]
        M3["EXP11-00 & 01B: Acquisition & Curation (85 candidates, 80 clean roads)"]
        M4["EXP11-C5: First-Pass Annotation Campaign (85 tasks, 163 boxes)"]
        M5["EXP11-C6: QA Platform Build (C6_SYSTEM_BUILD_COMPLETE)"]
        M6["EXP11-C6: Security Verification (C6_RUNTIME_SECURITY_PASS)"]
    end

    subgraph Agent_Pending ["2. Agent-Owned Pending Tasks (Assigned to Independent Reviewer)"]
        A1["Independent Reviewer Appointment & Onboarding (non-User 2/3)"]
        A2["Independent Human QA Inspection (85 tasks, 163 boxes)"]
        A3["Review Decision Logging (PASS / NEEDS_REVIEW / FAIL)"]
        A4["Adjudication Review & Controlled Label Studio Corrections"]
        A5["Final C6 Verification Re-Audit & C6_COMPLETE Sign-off"]
    end

    subgraph Blocked_Tasks ["3. Blocked Downstream Milestones"]
        B1["Phase C7: Quarantine Release & Label Export (85 TXT files)"]
        B2["EXP11-03: CivicFix V4 Dataset Build (80/20 train/val splits)"]
        B3["EXP11-04: Controlled Transfer Learning from Frozen EXP04"]
        B4["EXP11-05: Multi-Suite Evaluation & Bootstrap CIs"]
        B5["EXP11-06: Sealed Holdout Qualification & Production Gate"]
    end

    Completed_Milestones --> Agent_Pending
    Agent_Pending -->|Requires Verified C6 Sign-off| Blocked_Tasks
```

---

## 4. Agent-Owned Pending Tasks (Separate QA Reviewer Scope)

The following tasks are strictly reserved for the external independent reviewer and project owner:

1. **Reviewer Identity Appointment:** Appointing a qualified human reviewer whose identity is mathematically and semantically distinct from C5 User ID 2 (`sohelns1786`) and User ID 3 (`sohel1786`).
2. **Independent Bounding-Box Inspection:** Systematically evaluating all 163 boxes across 5 dimensions (True Defect, Tightness/Coverage, Duplicate Suppression, Omission Screening, Environmental Ambiguity).
3. **Ledger Decision Recording:** Populating `C6_INDEPENDENT_QA_REVIEW_LEDGER.csv` with attributable decisions, reason codes, and correction instructions.
4. **Adjudication & Controlled Correction:** Resolving `NEEDS_REVIEW` and `FAIL` items via the Label Studio UI (`127.0.0.1:8090`).
5. **C6 Final Closure Re-Audit:** Verifying that 100% of approved bounding boxes satisfy the zero-defect gate to achieve `C6_COMPLETE`.

---

## 5. Blocked Tasks and Dependencies

The following downstream activities **cannot proceed** until verified C6 closure is documented:

| Blocked Task | Blocking Dependency | Reason for Gate |
| :--- | :--- | :--- |
| **Phase C7 Quarantine Release** | Verified `C6_COMPLETE` audit report | Canonical label files must remain 0 bytes until every bounding box is verified by the independent reviewer. |
| **YOLO Label Export** | C6 Review Ledger Sign-off | Exporting unreviewed or rejected C5 boxes would corrupt the gold standard with false positives. |
| **CivicFix V4 Dataset Assembly** | Phase C7 exported labels | Cannot assemble the 80/20 train/val splits without final verified label files. |
| **Model Fine-Tuning (EXP11-04)** | Validated CivicFix V4 dataset | Training on unverified annotations risks catastrophic forgetting and invalidates transfer learning comparisons. |
| **Production Model Replacement** | EXP11-06 Sealed Holdout Gate | EXP04 remains the immutable production checkpoint until an empirical replacement satisfies all multi-suite gates. |

---

## 6. Next 3 Recommended Development Tasks (Eligible to Proceed Now)

To maximize engineering momentum while C6 human QA is underway, the following three decoupled tasks are recommended. None of these tasks touch the quarantined annotations, modify model weights, or alter production data:

---

### Task 1: Production Core Test Suite Modernization & Sandbox Decoupling

- **Problem:**
  The core test suite (`tests/test_system.py`, `tests/test_location_system.py`, `tests/test_firebase_integration.py`) currently relies on Starlette's `TestClient`. On Windows under Python 3.12 (and within sandboxed developer environments), `TestClient`'s underlying `anyio` thread-blocking portal deadlocks when establishing local loopback transport. Furthermore, `tests/test_rag_retriever.py` attempts live external downloads from Hugging Face (`fastembed`), failing in offline/sandboxed setups.
- **Proposed Solution:**
  Refactor the production test harnesses to use direct ASGI dispatch (as demonstrated in the sub-second C6 test suite) and provide an offline mock fixture for FastEmbed embeddings in `test_rag_retriever.py`.
- **Engineering Value:**
  Restores a 100% deterministic, sub-second automated test suite for the primary CivicFix AI production platform that runs anywhere without hanging or requiring external internet access.
- **Files Involved:**
  - `tests/test_system.py`
  - `tests/test_location_system.py`
  - `tests/test_rag_retriever.py`
  - `tests/test_firebase_integration.py`
  - `core/rag_retriever.py` (offline fallback toggle)
- **Risk Assessment:** **LOW**. Affects only test fixtures and mock transports. Zero production database or model exposure.

---

### Task 2: EXP11-03 Dataset Build Harness & Pre-Flight Validation Engine (Staging Mode)

- **Problem:**
  Once C6 human QA completes, assembling `dataset/CivicFix_V4` requires sequence-aware grouping (to avoid burst leakage between video frames), exact 10% clean-road negative balancing (80 images), and verification of 14 automated YOLO format checks. Developing this pipeline after C6 introduces unnecessary turnaround latency.
- **Proposed Solution:**
  Pre-build the dataset compilation and validation tool (`EXP11_RealWorld_Domain_Adaptation/tools/build_civicfix_v4_dataset.py` and `validate_v4_dataset.py`) with a dedicated `--dry-run` and synthetic simulation mode. This pre-verifies the sequence grouping algorithms, split manifests, and directory creation logic ahead of time.
- **Engineering Value:**
  Enables zero-friction, instantaneous dataset assembly the moment C6 human QA finishes and quarantine is lifted.
- **Files Involved:**
  - `EXP11_RealWorld_Domain_Adaptation/tools/build_civicfix_v4_dataset.py`
  - `EXP11_RealWorld_Domain_Adaptation/tools/validate_v4_dataset.py`
  - `EXP11_RealWorld_Domain_Adaptation/configs/v4_dataset_spec.yaml`
- **Risk Assessment:** **ZERO**. Operates in dry-run mode against isolated staging paths. Quarantine label files in `annotation/phase9/labels/` remain 0 bytes and untouched.

---

### Task 3: Production Location Intelligence Hardening & Municipal Offline Boundary Cache

- **Problem:**
  In `core/location.py` and `static/app.js`, reverse-geocoding relies on external OpenStreetMap Nominatim HTTP queries. When deployed on on-premise municipal servers, air-gapped workstations, or networks with intermittent connectivity, Nominatim requests timeout or get rate-limited, creating latency spikes in the reporting pipeline.
- **Proposed Solution:**
  Add a persistent SQLite/JSON disk cache for geocoded coordinates, implement offline administrative boundary lookup (using lightweight local bounding boxes for target municipal wards/districts), and introduce a strict 2.0-second timeout with graceful fallback to raw GPS coordinates.
- **Engineering Value:**
  Guarantees consistent sub-20ms response times for incident reports even when external geocoding providers are unreachable, while preserving 100% of existing UI design tokens, animations, and Leaflet map features.
- **Files Involved:**
  - `core/location.py`
  - `tests/test_location_system.py`
  - `storage/geo_cache.sqlite3` (isolated location cache)
- **Risk Assessment:** **LOW**. Strictly additive fallback logic in `core/location.py`. Preserves all existing UI/UX and API response contracts.

---

## 7. Recommended Execution Order & Governance Safeguards

```mermaid
flowchart LR
    Task1["Task 1: Core Test Suite Modernization (tests/)"] --> Task3["Task 3: Location Intelligence Hardening (core/location.py)"]
    Task3 --> Task2["Task 2: EXP11-03 Dataset Build Harness (tools/)"]
```

### Strict Governance Constraints Maintained:
1. **EXP04 Checkpoint Unaltered:** No modifications to `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt`.
2. **Quarantine Preserved:** All 85 files in `annotation/phase9/labels/` remain strictly 0 bytes.
3. **No Training Initiated:** No transfer learning, fine-tuning, or hyperparameter sweeps executed.
4. **No Real C6 Review Decisions:** Zero human review decisions populated into `c6_qa.sqlite3`.
5. **No Production UI Disruption:** All styles, animations, design tokens, and components in `static/` preserved.

---

## 8. Report Status

This action plan has been committed to:
- [`CIVICFIX_NEXT_PHASE_ACTION_PLAN.md`](file:///c:/CivicFix_AI/CIVICFIX_NEXT_PHASE_ACTION_PLAN.md)
- [`reports/CIVICFIX_NEXT_PHASE_ACTION_PLAN.md`](file:///c:/CivicFix_AI/reports/CIVICFIX_NEXT_PHASE_ACTION_PLAN.md)

**Awaiting Project Owner review and explicit approval before initiating Task 1.**

