# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENT QUALITY ASSURANCE SYSTEM ARCHITECTURE

**System Designation:** C6 Independent Quality Assurance (QA) Platform  
**Target Milestone:** EXP11 Phase 9.2.1-C6 Verification  
**Base Platform:** FastAPI (Python 3.12) / SQLite3 / HTML5 Canvas / ES6  
**Dedicated Loopback Port:** `127.0.0.1:8095`  
**Status:** Software Infrastructure Built — Reviewer Assignment Pending  

---

## 1. Executive Summary & Design Philosophy

The C6 Independent QA System is an isolated, high-reliability web platform built to evaluate, verify, and audit the 163 human-annotated pothole bounding boxes across the 85 candidate images established during Phase 9.2.1-C5.

### Primary Architectural Principles:
1. **Total Campaign Isolation:**  
   The primary C5 database (`C:\CivicFix_AI\label_studio_data_real\label_studio.sqlite3`) is accessed strictly through read-only URI connections (`?mode=ro`). The C6 system possesses zero write permissions to the C5 database.
2. **Reviewer Independence Gate:**  
   First-pass annotators (C5 User IDs 2 and 3) are categorically prohibited by database-level check constraints and application-level middleware from serving as reviewers or submitting QA decisions.
3. **Deterministic Zero-Fabrication Baseline:**  
   Until a qualified independent reviewer is explicitly onboarded and appointed, the system displays `REVIEWER NOT ASSIGNED`, keeps all review counters at exactly zero, and rejects any review submission attempts.
4. **Preservation & Quarantine Enforcement:**  
   The 85 canonical YOLO label files in `annotation/phase9/labels/` remain quarantined at 0 bytes, and the EXP04 production checkpoint remains frozen.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TD
    subgraph Client ["Client Browser (Desktop 1920x1080+)"]
        UI["C6 SPA Interface (index.html)"]
        Canvas["QAAnnotationCanvas (2D Hardware Accelerated)"]
        Shortcuts["QAShortcutsManager (1, 2, 3, Tab, F, Z, M)"]
        UI --> Canvas
        UI --> Shortcuts
    end

    subgraph C6_Backend ["C6 Independent QA Service (Port 8095)"]
        API["FastAPI App (app.py)"]
        Router_Dash["/api/dashboard"]
        Router_Tasks["/api/tasks"]
        Router_Rev["/api/reviews"]
        Router_Gov["/api/system/governance"]
        Router_Exp["/api/reports"]
        
        API --> Router_Dash
        API --> Router_Tasks
        API --> Router_Rev
        API --> Router_Gov
        API --> Router_Exp
    end

    subgraph Data_Storage ["Data & Database Layer"]
        C6_DB[("c6_qa.sqlite3 (Isolated C6 Ledger & Audit)")]
        C5_DB[("label_studio.sqlite3 (C5 DB - Strictly READ-ONLY)")]
        Disk_Images["annotation/phase9/images/ (85 JPEGs)"]
        Disk_Labels["annotation/phase9/labels/ (85 Quarantined 0-byte TXT)"]
        EXP04["weights/best.pt (EXP04 Frozen Checkpoint)"]
    end

    Canvas <-->|REST API / HTTP| API
    UI <-->|REST API / HTTP| API
    
    Router_Rev -->|Read / Write / Audit| C6_DB
    Router_Tasks -->|Read-Only Queries (?mode=ro)| C5_DB
    Router_Tasks -->|Read Metadata| C6_DB
    Router_Gov -->|Quarantine Audit| Disk_Labels
    Router_Gov -->|SHA256 Audit| C5_DB
    Router_Gov -->|Integrity Check| EXP04
    API -->|Safe Image Stream| Disk_Images
```

---

## 3. Directory Layout & Module Responsibilities

```
C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\
├── backend\
│   ├── app.py                     # Main FastAPI application and static mount
│   ├── routes\                    # REST route controllers
│   │   ├── dashboard.py           # Campaign progress and metrics
│   │   ├── tasks.py               # Reconciled task inspection endpoints
│   │   ├── reviews.py             # Box, task, and missed finding submissions
│   │   ├── reviewers.py           # Reviewer registration and appointment
│   │   ├── reports.py             # CSV/JSON ledger download handlers
│   │   ├── images.py              # Safe image streaming with anti-traversal
│   │   └── system.py              # Health check and governance verification
│   └── services\                  # Domain logic and data access
│       ├── c5_reader.py           # Read-only C5 database parser
│       ├── qa_ledger_service.py   # C6 SQLite CRUD, decisions, metrics
│       ├── reviewer_service.py    # Reviewer eligibility & vetting logic
│       └── report_service.py      # CSV/JSON ledger serialization
├── configs\
│   └── c6_config.py               # Centralized path, port, and baseline constants
├── database\
│   ├── c6_qa_schema.sql           # SQLite DDL with tables, indexes, constraints
│   ├── c6_qa_database.py          # SQLite connection pooling and audit logger
│   └── c6_qa.sqlite3              # Active isolated C6 database
├── frontend\
│   ├── index.html                 # Single-page application entry point
│   ├── css\
│   │   └── c6_qa_style.css        # CivicFix AI Dark Mode design tokens
│   └── js\
│       ├── c6_api.js              # REST client wrapper
│       ├── c6_canvas.js           # Multi-layer 2D viewport pan/zoom/box canvas
│       ├── c6_shortcuts.js        # Keyboard event interceptor
│       └── c6_qa_app.js           # Main application state orchestrator
├── tests\
│   ├── test_c6_database.py        # Database schema and constraint tests
│   ├── test_c6_c5_reader.py       # Read-only C5 access tests
│   ├── test_c6_reviewer_eligibility.py # Reviewer isolation gate tests
│   ├── test_c6_api_endpoints.py   # FastAPI HTTP endpoint tests
│   ├── test_c6_governance.py      # Quarantine and checkpoint tests
│   └── run_all_tests.py           # Master test runner
├── documentation\                 # Operational guides and technical specs
├── evidence\                      # Reviewer-attached crops and diagnostics
└── exports\                       # Output ledger CSVs and JSONs
```

---

## 4. Security & Governance Invariants

- **Read-Only C5 Connection:** All connections to `label_studio.sqlite3` use URI mode `?mode=ro`.
- **Reviewer Gating:** Review submission endpoints return `403 Forbidden` unless an active reviewer is appointed.
- **Audit Logging:** Every registration, activation, box decision, and task signoff generates an immutable audit record in `c6_audit_log`.
- **Export Quarantine:** Zero canonical YOLO labels are modified during C6.

