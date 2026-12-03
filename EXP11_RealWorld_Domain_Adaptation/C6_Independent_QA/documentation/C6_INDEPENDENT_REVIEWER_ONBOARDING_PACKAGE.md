# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENT HUMAN QUALITY ASSURANCE ONBOARDING PACKAGE
**Standard Operating Procedures, Eligibility Mandates & Review Protocol**

- **Project:** CivicFix AI (Pothole Detection & Civic Infrastructure Management)
- **Phase Designation:** EXP11 Phase 9.2.1-C6 (Independent QA Review & Verification)
- **Platform URL:** `http://127.0.0.1:8095`
- **Application Directory:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA`
- **Baseline Dataset Scope:** 85 Tasks (Queue A: 23, Queue B: 62) | 163 Bounding Boxes
- **Governing Standard:** CivicFix AI Quality Assurance & Model Governance Charter (Rule G-04)
- **Publication Date:** 2026-11-12

---

## 1. Reviewer Eligibility & Independence Mandates

To uphold rigorous scientific integrity, ensure regulatory auditability, and prevent confirmation bias, all reviewers appointed to Phase 9.2.1-C6 must strictly satisfy the following criteria:

### 1.1 Strict Provenance Separation (No Self-Review)
- **Absolute Disqualification of C5 Annotators:**  
  The independent reviewer **must NOT** be either human annotator who produced the first-pass annotations during Phase 9.2.1-C5:
  - **Disallowed Identity 1:** Label Studio User ID 2 (`sohelns1786` / `sohelns1786@gmail.com`) — First-pass annotator of 84 tasks (158 boxes).
  - **Disallowed Identity 2:** Label Studio User ID 3 (`sohel1786` / `sohel1786@gmail.com`) — First-pass annotator of Task 38 (5 boxes).
- **Automated Rejection:** The C6 system enforces this disqualification at three independent architectural layers:
  1. **Database Schema DDL:** Strict `CHECK` constraints on `c6_reviewers` prevent inserting disallowed usernames or emails.
  2. **Service Layer:** `_verify_reviewer_and_task_independence()` blocks any attempt by User 2 or 3 to register, activate, or review.
  3. **Task-Level Foreign Key Join:** Every review request validates that the reviewer's authenticated identity does not match the C5 task's `completed_by_id` or `annotator_email`. Self-review attempts trigger an immediate `HTTP 403 Forbidden` (`SelfReviewViolationError`).

### 1.2 Domain Competence Requirements
Reviewers should possess demonstrated familiarity with:
1. **Pavement Distress Standards:** ASTM D6433 (Standard Practice for Roads and Parking Lots Pavement Condition Index Surveys) definitions for potholes, weathering, raveling, and fatigue cracking.
2. **Computer Vision Annotation Criteria:** Ultralytics YOLO bounding box standards, object containment, aspect ratio tight bounds, and boundary edge precision.
3. **High-Resolution Defect Discrimination:** Ability to differentiate true asphalt cavity collapse from non-structural road features (manhole surrounds, utility trench patches, oil stains, leaf debris, water puddles, shadow occlusions).

### 1.3 Personal Accountability & Traceability
- Every review decision, coordinate modification, reason code, and timestamp is permanently recorded in `c6_audit_log` with the reviewer's registered user ID and cryptographic hash.
- **Under no circumstances may automated scripts, synthetic heuristic generators, or AI agents impersonate or substitute for the appointed human reviewer.**

---

## 2. Account Registration Instructions

The C6 QA application provides two registration mechanisms: a Web Graphical User Interface and a RESTful API.

### Option A: Web GUI Registration (Recommended)
1. **Ensure C6 Server is Active:**
   ```powershell
   & "C:\CivicFix_AI\.venv\Scripts\python.exe" "C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\backend\app.py"
   ```
2. **Open Browser:** Navigate to `http://127.0.0.1:8095`.
3. **Open Registration Modal:** Click the amber **`REVIEWER NOT ASSIGNED`** badge in the upper-right corner of the top navigation bar.
4. **Complete Registration Form:**
   - **Full Name:** Enter your real name (e.g., `Dr. Jane Doe`).
   - **Email:** Enter your organization email (e.g., `jane.doe@civicfix.org`). *Must not be a C5 annotator email.*
   - **Username:** Choose an alphanumeric handle (e.g., `jane_doe_qa`). *Must not conflict with C5 usernames.*
   - **Qualification Notes:** Document relevant credentials (e.g., `Senior Civil Engineer / Pavement Quality Auditor`).
   - **Active Status:** Ensure the checkbox **"Set as Active Reviewer upon registration"** is checked.
5. **Submit:** Click **`Register & Appoint`**.
6. **Confirmation:** The header badge will immediately transition from amber `REVIEWER NOT ASSIGNED` to emerald **`Reviewer: Dr. Jane Doe`**.

### Option B: REST API Registration
Reviewer accounts may also be registered programmatically:
```http
POST http://127.0.0.1:8095/api/reviewers
Content-Type: application/json

{
  "username": "jane_doe_qa",
  "email": "jane.doe@civicfix.org",
  "full_name": "Dr. Jane Doe",
  "qualification_notes": "Senior Civil Engineer / Pavement Quality Auditor",
  "is_active": true
}
```

---

## 3. Authentication & Session Verification

The C6 QA system maintains active reviewer session state server-side in `c6_qa.sqlite3`:
1. **Server-Side Enforcement:**  
   Every review submission to `/api/reviews/box`, `/api/reviews/task`, or `/api/reviews/missed` queries the database for an active reviewer (`is_active = 1`). If no reviewer is active, the server strictly rejects the submission with `HTTP 403 Forbidden` (`REVIEWER NOT ASSIGNED`).
2. **Visual Session Indicator:**  
   The web dashboard dynamically polls `/api/reviewers/current`. While active, the UI displays the reviewer's full name in the header.
3. **Switching / Deactivating Reviewers:**  
   To pause a session or switch reviewers, click the reviewer badge, select the desired reviewer from the dropdown, or click **`Deactivate Current Reviewer`**.

---

## 4. Review Workflow Protocol

Reviewers must inspect each of the 85 candidate images following a standardized 6-step protocol:

```mermaid
flowchart TD
    S1["1. Open Task (Select from Task Table or press [ / ])"] --> S2["2. Inspect Image at Full Resolution (3000x4000)"]
    S2 --> S3["3. Inspect Each Bounding Box Individually"]
    S3 --> S4{"Evaluate Box Geometry & Cavity Depth"}
    S4 -- "Tight Box on Real Pothole" --> D1["Decision: PASS (Key '1')"]
    S4 -- "Loose Box / Clipped Cavity" --> D2["Decision: NEEDS_REVIEW (Key '2') + Reason & Correction"]
    S4 -- "Manhole / Stain / Duplicate" --> D3["Decision: FAIL (Key '3') + Reason Code"]
    D1 --> S5["4. Screen Entire Pavement Frame for Missed Potholes"]
    D2 --> S5
    D3 --> S5
    S5 --> S6{"Unannotated Potholes Present?"}
    S6 -- "Yes" --> M1["Press 'M' -> Draw Box -> Specify Rationale"]
    S6 -- "No" --> S7["5. Record Overall Task Decision & Submit Sign-off"]
    M1 --> S7
    S7 --> S8["6. Advance to Next Task (Key ']')"]
```

### Detailed Step-by-Step Instructions:

1. **Step 1: Open Task**
   - Use the sidebar task list or keyboard shortcuts `[` (previous) and `]` (next).
   - Filter by Queue if desired: **Queue A** (23 tasks, high-confidence candidates) or **Queue B** (62 tasks, wide/complex candidates).
2. **Step 2: Full-Resolution Visual Appraisal**
   - Images are captured at **$3000 \times 4000$ pixels**. Use zoom controls (`Scroll Wheel` or keyboard shortcut `Z`) to inspect pothole texture, edge boundaries, cavity depth, and asphalt degradation. Press `F` or `0` to re-center and fit to screen.
3. **Step 3: Evaluate Bounding Boxes**
   - Click on a bounding box in the viewport or press `Tab` / `Shift+Tab` to cycle through annotations.
   - Verify whether the box correctly encloses an authentic structural cavity.
4. **Step 4: Record Box Decision**
   - Press `1` for **`PASS`**, `2` for **`NEEDS_REVIEW`**, or `3` for **`FAIL`**.
   - If selecting `NEEDS_REVIEW` or `FAIL`, a non-pass reason code is mandatory.
5. **Step 5: Screen for Missed Defects**
   - Scan the entire asphalt surface in the frame. If an unannotated pothole exists, press `M` to activate Draw Mode, click and drag to outline the missed cavity, and specify a brief description.
6. **Step 6: Overall Task Decision & Signoff**
   - In the right-hand panel, select the overall task disposition (`APPROVED`, `MODIFIED`, or `REJECTED`).
   - Enter optional review notes and click **`Submit Task Review`**.

---

## 5. Decision Taxonomy & Discrepancy Guidance

### 5.1 Decision Definitions

| Decision Code | Meaning | Criteria | Required Form Fields |
| :---: | :--- | :--- | :--- |
| **`PASS`** | Approved | Bounding box tightly and accurately encapsulates an authentic structural cavity with distinct edges and visible depth. | None |
| **`NEEDS_REVIEW`** | Revision Required | Defect is an authentic pothole, but the box geometry is suboptimal: clips $>10\%$ of cavity edge, or includes $>25\%$ background pavement. | Non-Pass Reason Code + Required Correction Text |
| **`FAIL`** | Rejected | Bounding box does NOT represent a valid pothole: targets a utility cover, shadow, water puddle, tire mark, or is a redundant duplicate. | Non-Pass Reason Code |

### 5.2 Standard Non-Pass Reason Taxonomy
When marking a box as `NEEDS_REVIEW` or `FAIL`, the reviewer must select one of the standardized reason codes:
- **`FALSE_POSITIVE_NON_DEFECT`**: Target is not a pothole (e.g., manhole cover, storm drain grate, asphalt patch sealant, oil stain, shadow).
- **`IMPRECISE_GEOMETRY`**: Bounding box is excessively loose or severely clips the perimeter of the cavity.
- **`DUPLICATE_DETECTION`**: Two or more bounding boxes overlap the exact same physical depression.
- **`OMITTED_DEFECT_DETECTED`**: Distinct unannotated pothole identified elsewhere in the frame.
- **`AMBIGUOUS_VISUAL_EVIDENCE`**: Motion blur, extreme glare, or resolution limits make determination uncertain.
- **`INCORRECT_LABEL`**: Object tagged with an incorrect classification label (must be strictly `pothole`).

---

## 6. Keyboard Shortcuts Reference

| Shortcut Key | Function | Description |
| :---: | :--- | :--- |
| **`1`** | **PASS** | Approves currently selected bounding box |
| **`2`** | **NEEDS_REVIEW** | Flags selected box for geometry adjustment |
| **`3`** | **FAIL** | Rejects selected box as false positive / duplicate |
| **`Tab`** | Next Box | Cycles forward through bounding boxes on image |
| **`Shift + Tab`** | Previous Box | Cycles backward through bounding boxes |
| **`[`** | Previous Task | Navigates to preceding task in active queue |
| **`]`** | Next Task | Navigates to subsequent task in active queue |
| **`Z`** | Zoom Box | Centers and zooms to 200% on active bounding box |
| **`F` / `0`** | Fit Screen | Fits entire image within the canvas viewport |
| **`B`** | Toggle Boxes | Toggles bounding box visual overlays on/off |
| **`M`** | Draw Missed | Toggles draw mode to annotate an omitted pothole |
| **`?`** | Help | Displays interactive keyboard shortcuts reference |

---

## 7. Campaign Completion & Sign-Off Criteria

To achieve formal C6 campaign closure, the reviewer must satisfy **100% completion**:

1. **85/85 Tasks Reviewed:** Every single task from Task 1 through Task 85 must have an overall task review recorded.
2. **163/163 Boxes Evaluated:** Every submitted C5 bounding box must have an individual disposition (`PASS`, `NEEDS_REVIEW`, or `FAIL`).
3. **Zero Unresolved Exceptions:** All flagged discrepancies must contain attributable reason codes and correction notes.
4. **Dashboard Progress:** The dashboard metric must reach **`100.0% Complete`**.
5. **Ledger Export:** The reviewer or Project Owner must export the certified review ledger:
   - CSV Ledger: `GET /api/reports/ledger/csv`
   - JSON Ledger: `GET /api/reports/ledger/json`
6. **Formal Acceptance Handover:** The final ledger and signed C6 audit report must be submitted to the Project Owner to authorize Phase EXP11-03.

---

## 8. Mandatory Independence Declaration & Attestation

> [!IMPORTANT]
> ### Reviewer Personal Inspection Attestation
> **The independent reviewer must personally inspect each image and submit their own evaluative decisions.**  
> - Automated decision generation, programmatic bulk-approval scripts, or AI-generated reviews are **STRICTLY PROHIBITED** by project governance.
> - The validity of downstream model fine-tuning (EXP11-03) depends entirely upon genuine, unbiased human visual appraisal.
> - By submitting review decisions, the reviewer certifies that they have visually inspected the full-resolution imagery, evaluated cavity boundaries in accordance with engineering defect standards, and exercised independent professional judgment.

---

```
========================================================================================
STATUS: ONBOARDING PACKAGE ISSUED
GATING CONDITION: AWAITING APPOINTMENT & REGISTRATION OF INDEPENDENT HUMAN REVIEWER
APPLICATION READY: http://127.0.0.1:8095 (HEALTHY & LOCKED)
========================================================================================
```

