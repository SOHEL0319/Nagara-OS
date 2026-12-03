# CivicFix AI — System Architecture & Production Specifications
**Document ID:** `ARCH-CIVICFIX-2026-10-04`  
**Version:** 2.0.0 (Production-Grade Release)  
**System Classification:** Municipal Edge-Vision & Infrastructure Decision Platform  
**Target Hardware:** Edge / On-Premise GPU Gateway (NVIDIA GeForce RTX 4050 / Cloud T4 / A10)  

---

## 1. High-Level System Architecture

CivicFix AI transforms raw computer vision detections into verified, explained, and actionable municipal infrastructure decisions. The architecture is strictly decoupled into distinct functional layers:

```mermaid
flowchart TD
    Client[Citizen Mobile Capture / Municipal Dashcam / Inspector Portal] -->|Multipart Upload| APIGateway[FastAPI Application Gateway]

    subgraph Layer1 [1. Pre-Inference Validation Layer]
        APIGateway --> FileSanitizer[MIME, Extension & File Size Sanitizer]
        FileSanitizer --> QualityGate[Image Quality Gate: Blur, Dark, Bright, Resolution, Uniformity]
    end

    QualityGate -->|Fails Gate| QualityError[IMAGE_QUALITY_INSUFFICIENT Response with User Guidance]
    QualityGate -->|Passes Gate| InferenceEngine[YOLO26 Model Singleton - In-Memory GPU Execution]

    subgraph Layer2 [2. Post-Inference Decision & Reliability Layer]
        InferenceEngine --> ConfFilter[Class-Calibrated Confidence Filter: 0.18 Triage]
        ConfFilter --> NMSValidator[Duplicate Suppression & IoU Validation]
        NMSValidator --> SeverityEngine[Heuristic Estimated Severity Engine: Area & Aspect Ratio]
        SeverityEngine --> ReliabilityAssessor[Reliability Classifier: High / Medium / Low / Uncertain]
    end

    subgraph Layer3 [3. Municipal Action & Intelligence Layer]
        ReliabilityAssessor --> CivicResult[Civic Analysis Synthesis: Action Recommendations & Visual Overlay]
        CivicResult --> ReportEngine[Sequential Report Generator: CF-2026-XXXX]
    end

    subgraph Layer4 [4. Persistence & Audit Layer]
        ReportEngine --> SQLiteDB[(SQLite Storage: Reports, Lifecycles, Audit Logs)]
        Client -->|Feedback: YES / NO| FeedbackStore[(Decoupled User Feedback Store)]
    end

    subgraph Layer5 [5. Presentation & Monitoring Layer]
        SQLiteDB --> Dashboards[Executive Dashboard & Real-Time Metrics]
        SQLiteDB --> HazardMap[Interactive Geospatial Hazard Map - Verified Coordinates]
        SQLiteDB --> ReportManager[Report Lifecycle Manager: NEW -> VERIFIED -> RESOLVED]
        SQLiteDB --> Analytics[Municipal Analytics Engine: Resolution Rates & Trends]
    end
```

---

## 2. Core Architectural Layers

### 2.1 Pre-Inference Validation Layer (`core/quality_gate.py`)
Prevents unreadable, degraded, or corrupt files from entering deep learning inference, eliminating false-negative responses.
- **Resolution Floor:** Minimum required dimension is $256 \times 256$ pixels.
- **Format Integrity:** Strictly verifies MIME types and headers (JPEG, PNG, WebP). Max file size capped at 25 MB to prevent memory exhaustion.
- **Blur Assessment:** Computes the variance of the Laplacian operator:
  $$\text{Var}(\Delta I) < 55.0 \implies \text{EXCESSIVE\_BLUR}$$
- **Illumination Boundaries:** Computes grayscale mean luminance $\mu_L$:
  $$\mu_L < 35.0 \implies \text{EXTREME\_DARKNESS}$$
  $$\mu_L > 225.0 \implies \text{EXTREME\_BRIGHTNESS}$$
- **Information Density:** Evaluates standard deviation of luminance:
  $$\sigma_L < 6.0 \implies \text{EMPTY\_OR\_UNIFORM}$$

### 2.2 Model Singleton Inference Engine (`core/detector.py`)
- Eliminates repeated cold-start disk loads (reducing latency from 1,800ms to ~15ms).
- Loads model weights once on startup into dedicated GPU VRAM using a thread-safe singleton pattern (`CivicFixDetector.get_instance()`).
- Executes FP16 Automatic Mixed Precision (AMP) on CUDA device 0.

### 2.3 Post-Inference Intelligence & Reliability Engine (`core/reliability_engine.py`)
Transforms raw bounding box coordinates into prioritized civic hazard intelligence:
- **Duplicate Suppression:** Enforces secondary IoU suppression ($IoU \ge 0.45$) to collapse multi-box artifacts.
- **Calibrated Reliability Scoring:**
  - `HIGH_CONFIDENCE`: $\text{conf} \ge 0.65$
  - `MEDIUM_CONFIDENCE`: $0.40 \le \text{conf} < 0.65$
  - `LOW_CONFIDENCE`: $0.25 \le \text{conf} < 0.40$
  - `UNCERTAIN`: $\text{conf} < 0.25$ or severe border distortion
- **Estimated Severity Engine:**
  - Evaluates normalized bounding box area ($A_{\text{norm}} = w_{\text{norm}} \times h_{\text{norm}}$) and aspect ratio ($w / h$).
  - For **Potholes**:
    - **High:** $A_{\text{norm}} \ge 0.06$ or ($w_{\text{norm}} \ge 0.35$ and $A_{\text{norm}} \ge 0.035$). Deep structural rupture or elongated crater across driving lane.
    - **Medium:** $0.015 \le A_{\text{norm}} < 0.06$. Moderate surface cavity.
    - **Low:** $A_{\text{norm}} < 0.015$. Minor surface spalling or early depression.
  - For **Garbage Overflow**:
    - **High:** $A_{\text{norm}} \ge 0.08$. Major accumulation obstructing transit or pedestrian pathways.
    - **Medium:** $0.025 \le A_{\text{norm}} < 0.08$. Overflowing municipal container or localized trash pile.
    - **Low:** $A_{\text{norm}} < 0.025$. Scattered roadside debris.

### 2.4 Persistence & Status Lifecycle Engine (`core/database.py`)
- SQLite database (`storage/civicfix.db`) with complete ACID transaction guarantees.
- **Formal Status Lifecycle:**
  $$\text{NEW} \longrightarrow \text{UNDER\_REVIEW} \longrightarrow \text{VERIFIED} \longrightarrow \text{ASSIGNED} \longrightarrow \text{IN\_PROGRESS} \longrightarrow \text{RESOLVED}$$
  $$( \text{Alternative:} \longrightarrow \text{REJECTED} )$$
- Every status transition is timestamped and recorded in `status_history` with operator identity and audit notes.

### 2.5 Decoupled Ground-Truth Feedback Loop
- User responses to "Was this detection correct?" (`YES` / `NO`) are written to an isolated table `user_feedback`.
- **Safety Policy:** Unverified feedback is **never** used for automatic model retraining. Instead, it enters a structured human-verification pipeline for future curated dataset iterations.

---

## 3. Communication & Interface Protocols

| Component | Protocol | Interface | Purpose |
| :--- | :--- | :--- | :--- |
| Client $\leftrightarrow$ Backend | HTTP/1.1 REST | JSON / Multipart Form | Image upload, reports query, lifecycle updates |
| Public Static Assets | HTTP GET | `/storage/*` | Secure relative paths for uploads & annotated overlays |
| Backend $\leftrightarrow$ AI Core | In-Process Python | Native Singleton Call | Zero-IPC, ultra-low latency inference |
| Backend $\leftrightarrow$ Database | In-Process SQLite | Thread-Safe Connection Pool | High-throughput ACID storage |
| Map Presentation | OpenStreetMap / Leaflet | Slippy Map Tiles | Geospatial incident visualization |
