# CivicFix AI — UI/UX Design System & Screen Specifications
**Document ID:** `UIUX-CIVICFIX-2026-10-04`  
**Interface Paradigm:** Civic Infrastructure Intelligence & Operational Dispatch  
**Target Form Factors:** Desktop Municipal Command Center & Mobile Field Tablet/Phone  
**Design Foundations:** Clean, High-Contrast Modern Civic-Tech Palette  

---

## 1. Design System & Principles

CivicFix AI adheres to modern civic software design guidelines:
- **Clarity over Clutter:** Essential metrics and detection confidence are prioritized; secondary diagnostics are accessible via structured drill-downs.
- **Explainable AI Presentation:** Never present raw bounding box coordinates without context. Every detection conveys class, confidence, estimated severity, and recommended municipal action.
- **Deterministic State Handling:** Every view handles 10 distinct states (Loading, Success, Empty, Error, Offline, Invalid Input, Unauthorized, Server Failure, AI Failure, Image Quality Failure, No Detection).

### Color Palette & Tokens
- **Canvas / Background:** Primary `#0b0f19` (Deep Slate), Secondary `#111827`, Cards `#1f2937`
- **Pothole Defect Accent:** `#f43f5e` (Crimson / Vibrant Red-Orange)
- **Garbage Overflow Accent:** `#f59e0b` (Amber) / `#06b6d4` (Cyan)
- **Verified / Resolved Accent:** `#10b981` (Emerald)
- **Action & Primary Elements:** `#3b82f6` (Vibrant Blue)

---

## 2. Screen Specifications & User Journeys

### Screen 1 — Operational Dashboard
- **Header:** Brand emblem, title `CIVICFIX AI`, subtitle `AI-powered civic issue detection`.
- **Key Metrics Grid:**
  - Total Reports Ingested
  - Confirmed Road Cavities (Potholes)
  - Refuse Accumulation Sites (Garbage Overflow)
  - Municipal Resolution Rate (Percentage of resolved field dispatches)
- **Recent Reports Feed:** Tabular display showing Report ID, Issue Type, Confidence, Estimated Severity, Status, and Timestamp.
- **Primary Actions:** `[New Scan]` (navigates directly to scanner) and `[View All Reports]`.

### Screen 2 — AI Detection Scanner
- **Ingestion Dropzone:** Supports Drag & Drop, Local File Browser, and Native Camera Capture (`getUserMedia` API).
- **Instant Preview:** Immediately renders the uploaded road scene before processing.
- **Progressive Multi-Stage Indicator:**
  - `Checking image quality...` (Tests resolution, blur variance, luminance histogram)
  - `Running AI detection...` (YOLO26n transfer inference on GPU)
  - `Validating detections...` (Duplicate suppression & confidence calibration)
  - `Generating results...` (Estimated severity & action recommendation synthesis)
  *(Notice: Driven by deterministic request milestones, eliminating deceptive fake percentage progress bars).*
- **Results Panel:**
  - High-visibility annotated overlay image with corner accents and dark-backing label badges.
  - Primary Issue Title (`POTHOLE DETECTED` or `GARBAGE OVERFLOW DETECTED`).
  - Reliability Badge (`High Reliability`, `Medium Reliability`, `Low Reliability`, `Uncertain`).
  - Estimated Severity Badge (`Estimated: High`, `Estimated: Medium`, `Estimated: Low`).
  - Action Recommendation Box.
  - Interactive Action Buttons: `[Generate Civic Report]`, `[YES — Correct]`, `[NO — Incorrect]`, and `[Scan Another]`.

### Screen 3 — Civic Hazard Map
- **Geospatial Canvas:** Integrated OpenStreetMap Leaflet layer.
- **Zero Fabrication Policy:** Markers are rendered **only** when verified latitude/longitude coordinates exist. If no GPS data is tagged, a dedicated overlay explains that locations are never fabricated.
- **Filter Controls:** `All`, `Potholes`, `Garbage`, `High Severity`, `Resolved`, `Pending Action`.
- **Interactive Popups:** Displays Report ID, Issue Type, Severity, and a direct `[View Report]` modal trigger.

### Screen 4 — Reports Manager
- **Comprehensive Filtering:** Filter by Lifecycle Status (`NEW`, `UNDER_REVIEW`, `VERIFIED`, `ASSIGNED`, `IN_PROGRESS`, `RESOLVED`, `REJECTED`), Issue Type, and Severity.
- **Real-Time Search:** Search by Report ID (`CF-2026-XXXX`) or location name with debounced query execution.
- **Action Triggers:** View detailed modal, inspect evidence photos, and audit status history.

### Screen 5 — Report Details Modal & Lifecycle Timeline
- **Status Stepper:** Six-stage interactive visual timeline:
  $$\text{1. New} \longrightarrow \text{2. Review} \longrightarrow \text{3. Verified} \longrightarrow \text{4. Assigned} \longrightarrow \text{5. In Progress} \longrightarrow \text{6. Resolved}$$
- **Full Evidence View:** Annotated image overlay, normalized box dimensions, and GPS coordinates.
- **Administrative Lifecycle Control:** Allows operators and inspectors to transition report statuses with mandatory audit notes.

### Screen 6 — Intelligence & Performance Analytics
- **Resolution Efficiency:** Quantitative ratio of resolved versus pending municipal issues.
- **Model Confidence Index:** Average prediction score across cataloged civic incidents.
- **Status Distribution:** Visual breakdown of reports across all lifecycle stages.
- **Empty State Guard:** If the database contains no recorded incidents, cleanly displays: *"Not enough data yet. Submit civic inspections to build genuine statistical intelligence."*

### Screen 7 — System Configuration & Model Specifications
- **Model Information:** Details active weights (`EXP04 Transfer` / `EXP05`), model architecture (`YOLO26n`), and class mapping.
- **Triage Threshold Slider:** Enables inspectors to fine-tune the candidate cutoff ($0.10$ to $0.50$).
- **Data Governance Policy:** Displays zero-leakage verification guarantees.

---

## 3. UI State Handling Matrix

| Condition | Visual Presentation | User Action / Remedy |
| :--- | :--- | :--- |
| **Loading** | Stage-by-stage progressive indicator with active spinners | Informs user which subsystem is executing |
| **Clean Roadway** | Green checkmark with `NO CIVIC ISSUES DETECTED` | Regular monitoring confirmed; no action needed |
| **Uncertain Detection** | Amber warning: `POSSIBLE ISSUE (UNCERTAIN)` | Field inspection recommended before dispatch |
| **Quality Failure** | Red alert: `IMAGE_QUALITY_INSUFFICIENT` with diagnostics | Explains exact failure (blur/dark) with upload prompt |
| **AI Inference Crash** | `AI analysis could not be completed. Please try again.` | Non-misleading error alert; allows retry |
| **Backend Offline** | `Unable to connect to CivicFix services.` | Network error banner |
| **Empty Records** | `Not enough data yet.` or `No reports matching filters.` | Guides user to adjust search or upload photos |
