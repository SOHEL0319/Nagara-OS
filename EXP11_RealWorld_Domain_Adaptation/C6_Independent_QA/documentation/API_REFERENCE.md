# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# REST API SPECIFICATION REFERENCE

**Base URL:** `http://127.0.0.1:8095`  
**API Specification:** OpenAPI 3.1 / JSON  
**Interactive Docs:** `http://127.0.0.1:8095/docs` (when server is running)  

---

## 1. Dashboard & Campaign Progress

### `GET /api/dashboard`
Returns live campaign metrics, progress ratios, and reviewer status.

**Response `200 OK`:**
```json
{
  "reviewer_status": "REVIEWER NOT ASSIGNED",
  "active_reviewer": null,
  "is_reviewer_assigned": false,
  "baseline_tasks": 85,
  "baseline_boxes": 163,
  "reviewed_boxes": 0,
  "pending_boxes": 163,
  "pass_boxes": 0,
  "fail_boxes": 0,
  "needs_review_boxes": 0,
  "reviewed_tasks": 0,
  "pending_tasks": 85,
  "pass_tasks": 0,
  "fail_tasks": 0,
  "needs_review_tasks": 0,
  "missed_findings_count": 0,
  "box_progress_pct": 0.0,
  "task_progress_pct": 0.0,
  "governance_status": "LOCKED_ZERO_TOLERANCE"
}
```

---

## 2. Tasks & Inspection

### `GET /api/tasks`
Lists all 85 tasks with high-level QA status and box counts.

**Query Parameters:**
- `queue`: Optional string (`"Queue A"` or `"Queue B"`)
- `status`: Optional string (`"PENDING"`, `"PASS"`, `"NEEDS_REVIEW"`, `"FAIL"`)
- `search`: Optional string (search by candidate ID or task ID)

### `GET /api/tasks/{task_id}`
Returns complete task detail including original 3000x4000 image dimensions, all C5 bounding boxes, review evaluations, and missed findings.

### `GET /api/tasks/{task_id}/nav`
Returns previous and next task IDs for single-click keyboard navigation.

---

## 3. Reviews & Decisions

### `POST /api/reviews/box`
Records a review decision for an individual bounding box.  
*Guarded: Requires active reviewer.*

**Request Body:**
```json
{
  "task_id": 1,
  "candidate_id": "EXP11_PUB_RAD_POT_0003",
  "box_id": "_B7ukeMfke",
  "box_index": 0,
  "qa_decision": "PASS",
  "non_pass_reason": null,
  "required_correction": null,
  "reviewer_signoff": "qa_reviewer"
}
```

### `POST /api/reviews/task`
Records overall task evaluation and signoff notes.  
*Guarded: Requires active reviewer.*

### `POST /api/reviews/missed`
Submits an unannotated defect drawn on the canvas.  
*Guarded: Requires active reviewer.*

### `DELETE /api/reviews/missed/{finding_id}`
Deletes a previously logged missed finding.

---

## 4. Reviewer Management

### `GET /api/reviewers`
Returns list of registered reviewers.

### `GET /api/reviewers/active`
Returns the currently designated active reviewer, or null.

### `POST /api/reviewers`
Registers a new reviewer. Rejects C5 annotator identities with `403 Forbidden`.

### `POST /api/reviewers/{reviewer_id}/activate`
Activates an eligible reviewer.

### `POST /api/reviewers/deactivate`
Deactivates all reviewers, reverting system to `REVIEWER NOT ASSIGNED`.

---

## 5. Reports & Governance

### `GET /api/reports/ledger/csv`
Streams the 164-row CSV review ledger matching `C6_INDEPENDENT_QA_REVIEW_LEDGER_TEMPLATE.csv`.

### `GET /api/reports/ledger/json`
Returns full structured JSON ledger with all 85 tasks and 163 boxes.

### `GET /api/system/health`
Verifies database connections, image directory availability, and server health.

### `GET /api/system/governance`
Audits export quarantine (85 zero-byte label files), C5 database hash integrity, and EXP04 checkpoint freeze.

