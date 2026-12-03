# CivicFix AI — Comprehensive System Audit & Production Readiness Assessment
**Document ID:** `AUDIT-CIVICFIX-2026-10-04`  
**Date:** October 4, 2026  
**Auditor:** Antigravity Senior Engineering & AI Systems Team  
**Workspace:** `C:\CivicFix_AI`  
**Status:** COMPLETE (Read-Only Inspection Passed)

---

## 1. Executive Summary

CivicFix AI originated as an empirical research and experimentation framework for computer vision-based municipal issue detection (focusing on road potholes and municipal garbage overflow). Across iterations (V1, EXP01, EXP02, EXP03, EXP04), significant engineering effort established rigorous data hygiene:
- Automated quarantine and human curation of real-world imagery.
- Zero-leakage cross-split deduplication (purging 37 legacy near-duplicate pairs).
- Successful transfer learning in EXP04 (`CivicFix_Enhanced_EXP04_Transfer`), yielding substantial gains in pothole precision (+5.07%) and pothole recall (+3.06%).

However, the software platform currently consists of **fragmented developer-facing CLI scripts and a basic diagnostic Gradio prototype**. It lacks:
1. An automated pre-inference Image Quality Gate.
2. A post-inference Detection Validation and Reliability Engine.
3. A production-grade backend service (REST API) with persistence.
4. A civic-tech user interface with end-to-end report lifecycle tracking, mapping, and citizen feedback loops.

This audit documents the exact current state, catalogs technical debt and failure points, and outlines the target production architecture.

---

## 2. Current Architecture & Component Inventory

### 2.1 File & Directory Inventory
```text
C:\CivicFix_AI\
├── .venv/                                # Python 3.12+ virtualenv with PyTorch 2.11+cu128, Ultralytics 8.4, FastAPI, Gradio
├── checkpoints/
│   └── V1_final/                         # Frozen initial baseline (CivicFix_V1_best.pt, CivicFix_V1_last.pt)
├── dataset/
│   ├── CivicFix_V1/                      # Frozen baseline benchmark (train: 1042, val: 224, test: 224)
│   ├── CivicFix_V2/                      # Active V2 benchmark + challenge holdout
│   ├── CivicFix_Enhanced/                # Experimental dataset iteration 1
│   ├── CivicFix_Enhanced_V2/             # Cleaned experimental dataset iteration 2
│   ├── CivicFix_EXP03/                   # Raw combined dataset (contained 37 legacy duplicate pairs)
│   ├── CivicFix_EXP03_Clean/             # [CANONICAL ACTIVE] 1,112 train, 249 val (zero leakage)
│   ├── EXP03_RealWorld_Staging/          # Staged and human-curated real-world additions (79 train, 20 val)
│   └── real_world_val_5img/              # Frozen 5-image challenge validation set
├── models/
│   ├── CivicFix_Enhanced_EXP01/          # Scratch baseline on Enhanced V1
│   ├── CivicFix_Enhanced_EXP02/          # Geometric augmentation baseline on Enhanced V2
│   ├── CivicFix_Enhanced_EXP03/          # Scratch YOLO26n on CivicFix_EXP03_Clean
│   └── CivicFix_Enhanced_EXP04_Transfer/ # [CURRENT PRIMARY] Transfer learning from V1 on EXP03_Clean
├── real_world_data/                      # Ingestion quarantine, metadata registry, and raw staging
├── reports/                              # Automated JSON, CSV, and TXT audit logs
├── tools/                                # Training, evaluation, curation, and validation tooling
├── civicfix_annotator.py                 # Desktop Tkinter bounding box annotation tool
├── civicfix_app.py                       # CLI inference demo script
├── civicfix_infer.py                     # Bare CLI inference script
├── civicfix_web.py                       # Prototype diagnostic Gradio interface
├── README.md                             # Architectural overview & workflow docs
└── yolo26n.pt                            # Raw base weights
```

---

## 3. Current Machine Learning Pipeline

### 3.1 Model Architecture & Specifications
- **Model Family:** YOLO26 Nano (`YOLO26n`)
- **Input Resolution:** `640 x 640 x 3` (RGB)
- **Active Weights Baseline:** `C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt`
- **Starting Checkpoint:** `C:\CivicFix_AI\checkpoints\V1_final\CivicFix_V1_best.pt` (Read-Only)
- **Parameters:** ~3.0M (nano-scale for edge and real-time execution)
- **Target Classes:**
  - `0`: `pothole`
  - `1`: `garbage_overflow`

### 3.2 Dataset Structure (`CivicFix_EXP03_Clean`)
- **Location:** `C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\data.yaml`
- **Training Partition:** 1,112 images (potholes, garbage piles, hard negatives, real-world Indian urban captures)
- **Validation Partition:** 249 images (isolated, zero cross-split perceptual hash overlap)
- **Annotation Format:** Normalized YOLO bounding boxes (`class x_center y_center width height`)
- **Validation Health:** Verified with `validate_dataset.py` (0 corrupt images, 0 out-of-bounds coordinates, 0 label syntax errors).

### 3.3 Training Configuration (EXP04)
- **Epochs:** 50 (Best checkpoint converged at **Epoch 37**)
- **Batch Size:** 8
- **Optimizer & LR:** AdamW, `lr0 = 0.002` (Conservative fine-tuning schedule)
- **Patience:** 15 epochs early stopping
- **Precision:** AMP (FP16 mixed precision enabled)
- **Augmentation Provenance:** `degrees=5.0`, `perspective=0.0005`, `shear=2.0`, `close_mosaic=10`
- **Hardware Profile:** NVIDIA GeForce RTX 4050 Laptop GPU (1.19 GB peak VRAM allocated, total training time 26.8 minutes)

### 3.4 Inference Configuration & Runtime
- Current scripts invoke `model.predict(source, imgsz=640, conf=0.35, device=0)`.
- Static hardcoded confidence threshold of `0.35` across both classes.
- Model re-instantiated from disk on every invocation in CLI scripts (`civicfix_infer.py`, `civicfix_app.py`).

---

## 4. Software & System Inventory

### 4.1 Frontend State
- **Current Implementation:** A single Gradio application script (`civicfix_web.py`).
- **Capabilities:** Allows single-image upload, performs multi-threshold diagnostic sweep (`[0.05, 0.10, 0.15, 0.20, 0.25, 0.35]`), displays an annotated image and a markdown text summary.
- **Deficiencies:**
  - Strictly a diagnostic developer tool; does not provide a municipal user journey.
  - Lacks navigation, issue management, geographic mapping, reports history, analytics, or administrative status updates.
  - No mobile responsiveness or modern civic portal aesthetics.

### 4.2 Backend & API State
- **Current Implementation:** **None.** There is no decoupled web service, no REST or GraphQL API, and no background job runner.
- **Execution Model:** Direct synchronous execution inside Python process.

### 4.3 Database & Storage State
- **Current Implementation:** Flat files only. Reports and audits are written as standalone JSON/CSV files in `C:\CivicFix_AI\reports\`. Uploads in the Gradio tool overwrite a single static file: `C:\CivicFix_AI\debug_uploads\last_upload.jpg`.
- **Deficiencies:** No ACID-compliant relational or document store, no indexation of detected civic issues, no persistence of municipal workflows.

### 4.4 Installed Dependencies
- Core ML: `torch 2.11.0+cu128`, `torchvision 0.26.0+cu128`, `ultralytics 8.4.171`
- Vision & Image: `opencv-python 5.0.0.93`, `pillow 12.3.0`
- Web & Server: `fastapi 0.142.2`, `uvicorn 0.54.0`, `gradio 6.29.0`, `pydantic 2.13.5`, `starlette 1.7.0`
- Data Analysis: `pandas 3.0.6`, `numpy 2.5.2`, `polars 1.44.2`, `matplotlib 3.11.2`
- Desktop GUI: `PyQt5 5.15.11`, native `tkinter`

---

## 5. Technical Debt, Bottlenecks & Failure Modes

### 5.1 Critical Reliability Gaps
1. **Model Drift & Desynchronization:** CLI and Web applications (`civicfix_infer.py`, `civicfix_app.py`, `civicfix_web.py`) are still pointing to `checkpoints\V1_final\CivicFix_V1_best.pt`, completely ignoring the improved EXP04 checkpoint (`models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt`).
2. **Missing Image Quality Gate:** Unusable images (completely dark, severe motion blur, low resolution, corrupted JPEG headers) proceed straight into YOLO inference, resulting in false negatives and claiming "No civic issues detected" when the input was simply unreadable.
3. **Absence of Uncertainty / Reliability Scoring:** Raw bounding boxes with marginal confidence (e.g. 0.36) are presented identically to high-certainty detections (e.g. 0.94), giving users no basis for trust.
4. **Lack of Severity / Civic Prioritization:** The model only outputs coordinates and raw class IDs. There is no estimation of area, aspect ratio, road hazard index, or municipal urgency.

### 5.2 Security & Operational Vulnerabilities
1. **Static File Collision & Race Condition:** `civicfix_web.py` overwrites `C:\CivicFix_AI\debug_uploads\last_upload.jpg` on every call. Multiple users will corrupt each other's uploads.
2. **Unrestricted File Ingestion:** No file size limits, MIME type verification, or image dimension sanity checks. Large files (>50MB) can trigger Out-Of-Memory (OOM) errors.
3. **Direct Exposure of Internal Paths:** CLI and web interfaces dump local Windows file system paths (`C:\CivicFix_AI\...`) directly to the user.

### 5.3 Performance Bottlenecks
1. **Cold-Start Latency:** Loading `model = YOLO(...)` per CLI run takes 1.2 to 2.0 seconds, dominating the 15ms GPU inference time.
2. **Synchronous Execution:** Long sweeps block the event loop, causing web interface freezes under load.

---

## 6. Recommended Target Production Architecture

To transform CivicFix AI into a resilient, production-ready civic technology platform, the system must follow a modular, layered architecture:

```mermaid
flowchart TD
    Client[Web UI / Citizen / Municipal Inspector] -->|Upload / View / Update| API[FastAPI Application Gateway]
    
    subgraph Ingestion_Gate [Pre-Inference Validation Layer]
        API --> ValMIME[MIME & Format Validator]
        ValMIME --> QualityGate[Image Quality Gate: Blur, Dark, Bright, Resolution]
    end
    
    QualityGate -->|Pass| InferenceEngine[YOLO26 Inference Engine - Persistent Model Singleton]
    QualityGate -->|Fail| QualityError[IMAGE_QUALITY_INSUFFICIENT Response]
    
    subgraph Decision_Engine [Post-Inference Intelligence Layer]
        InferenceEngine --> ConfFilter[Class-Calibrated Confidence Filter]
        ConfFilter --> NMSFilter[Duplicate Suppression & Boundary Validation]
        NMSFilter --> SeverityEngine[Estimated Severity & Area Estimator]
        SeverityEngine --> ReliabilityEngine[Reliability Assessor: High / Med / Low / Uncertain]
    end
    
    ReliabilityEngine --> CivicReport[Structured Civic Incident Engine]
    CivicReport --> DB[(SQLite / Storage Repository)]
    DB --> Dispatcher[Civic Dashboard, Live Map, Reports API, Feedback Store]
```

### Key Architectural Tenets
1. **Model Singleton:** The active model (`EXP04` / `EXP05`) is loaded once into GPU VRAM on server start and served via an in-memory singleton.
2. **Quality Gate:** OpenCV-based Laplacian blur variance, luminance histogram evaluation, and resolution checks.
3. **Structured Reliability Schema:** Classifies detections into `HIGH_CONFIDENCE`, `MEDIUM_CONFIDENCE`, `LOW_CONFIDENCE`, `UNCERTAIN`, `IMAGE_QUALITY_INSUFFICIENT`, or `NO_ISSUE_DETECTED`.
4. **Civic Lifecycle Management:** Reports transition through verified states (`NEW` → `UNDER_REVIEW` → `VERIFIED` → `ASSIGNED` → `IN_PROGRESS` → `RESOLVED` → `REJECTED`).
5. **Decoupled User Feedback:** Ground-truth user corrections are logged to a segregated audit table for future curated review, never used for unverified auto-retraining.
