# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# CYCLE 2 GO-LIVE OPERATIONAL CHECKLIST & EXECUTION RUNBOOK

**Document Reference:** `C6-GO-LIVE-CHECKLIST-001`  
**Governing Standard:** CivicFix AI Quality Assurance Charter & Rule G-04  
**Campaign Designation:** Phase 9.2.1-C6 Cycle 2 Independent Review Execution  
**Target Milestone:** Progression from `PORTAL_READY_FOR_EXTERNAL_REVIEWER` to `C6_COMPLETE`  
**Publication Date:** 2026-11-12  

---

## 1. Overview & Operational Principles

This checklist governs the live execution of **Cycle 2 Independent Quality Assurance**. It guides the Project Owner, Annotator Representative, and External Reviewer through every operational stage from initial reviewer onboarding to final cryptographic sealing.

```
[Phase A: Technical Pre-Flight] 
      ↓
[Phase B: Reviewer Onboarding & Authorization] 
      ↓
[Phase C: Cycle 2 Review Execution (85 Tasks / 163 Boxes)] 
      ↓
[Phase D: Tripartite Discrepancy Adjudication] 
      ↓
[Phase E: Final Dual Sign-Off & C6 Completion]
```

---

## 2. Phase A: Technical Pre-Flight Readiness

Verify system health prior to external reviewer connection:

- [ ] **A.1 Server Health:** Uvicorn server active on `127.0.0.1:8095` (`GET /api/system/health` returns `HEALTHY`).
  ```powershell
  & "C:\CivicFix_AI\.venv\Scripts\python.exe" "C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\backend\app.py"
  ```
- [ ] **A.2 C5 Database Read-Only Mount:** Verified read-only URI (`mode=ro`). Attempting write query triggers `sqlite3.OperationalError`.
- [ ] **A.3 Asset Availability:** All 85 candidate images ($3000 \times 4000$) accessible via `/api/images/{filename}`.
- [ ] **A.4 Historical Cycle 1 Lock:** Table `c6_box_reviews_v2 WHERE cycle_id = 1` contains 163 archived records with zero write permissions.
- [ ] **A.5 Protected Baselines Verified:** SHA-256 hashes of `best.pt`, `civicfix.db`, `embeddings.npy`, and holdout set match recorded baselines.

---

## 3. Phase B: Reviewer Recruitment, Onboarding & Authorization

Execute formal appointment of the independent human reviewer:

- [ ] **B.1 Candidate Identification:** External candidate selected per [`C6_EXTERNAL_REVIEWER_ONBOARDING_GUIDE.md`](file:///C:/CivicFix_AI/EXP11_RealWorld_Domain_Adaptation/C6_Independent_QA/recovery_preparation/C6_EXTERNAL_REVIEWER_ONBOARDING_GUIDE.md).
- [ ] **B.2 Two-Person Rule Check:** Confirmed candidate is NOT Sohel, User 2 (`sohelns1786`), User 3 (`sohel1786`), or Cycle 1 reviewer (`sohel_cv_reviewer`).
- [ ] **B.3 Independence Declaration Execution:** Candidate signs the Independence Declaration affidavit.
- [ ] **B.4 Attestation Hashing & Archiving:**
  ```powershell
  Get-FileHash -Algorithm SHA256 "evidence\reviewer_attestations\reviewer_declaration.md"
  ```
  File stored in `evidence/reviewer_attestations/`.
- [ ] **B.5 Candidate Registration:** Candidate account created via `POST /api/reviewers` (`verification_status = 'UNVERIFIED'`).
- [ ] **B.6 Project Owner Authorization:** Project Owner executes `POST /api/reviewers/{id}/authorize` with attestation hash and authorization notes (`is_active = 1`).
- [ ] **B.7 Secure Remote Access Provisioned:** SSH tunnel or VPN configured (`ssh -L 8095:127.0.0.1:8095`) from reviewer's workstation.
- [ ] **B.8 Reviewer Login Verified:** Reviewer opens `http://localhost:8095` and confirms header displays `Reviewer: [Full Name]` in emerald badge.

---

## 4. Phase C: Cycle 2 Review Execution (85 Tasks / 163 Boxes)

External reviewer conducts full-resolution appraisal:

- [ ] **C.1 Queue A Inspection:** 23 High-Confidence tasks reviewed at full resolution ($3000 \times 4000$).
- [ ] **C.2 Queue B Inspection:** 62 Wide / Complex tasks reviewed at full resolution.
- [ ] **C.3 Box Decision Taxonomy:** Every box assigned `PASS`, `NEEDS_REVIEW`, or `FAIL`.
  - Non-pass decisions contain authentic reason codes (`IMPRECISE_GEOMETRY`, `FALSE_POSITIVE_NON_DEFECT`, `DUPLICATE_DETECTION`, `INCORRECT_LABEL`).
- [ ] **C.4 Missed Defect Screening:** Pavement frames checked for unannotated potholes; missed defects flagged via key `M`.
- [ ] **C.5 Reviewer Sign-Off:** Reviewer handle appended to every submitted box and task review.
- [ ] **C.6 100% Progress Achieved:** Dashboard displays `Progress: 100.0% Complete` (85/85 Tasks, 163/163 Boxes).

---

## 5. Phase D: Tripartite Discrepancy Adjudication

Resolve all exceptions using [`C6_14_BOX_ADJUDICATION_WORKFLOW.md`](file:///C:/CivicFix_AI/EXP11_RealWorld_Domain_Adaptation/C6_Independent_QA/recovery_preparation/C6_14_BOX_ADJUDICATION_WORKFLOW.md):

- [ ] **D.1 Committee Convened:** Project Owner, Annotator Representative, and Independent Reviewer meet.
- [ ] **D.2 Discrepancy Inventory Audited:** Review all 14 baseline Cycle 1 exceptions plus any newly flagged Cycle 2 non-PASS boxes.
- [ ] **D.3 Label Studio Corrections Executed:**
  - Tasks 2, 31: Boundary vertices adjusted to tight bounds in Label Studio (`RESOLVED_PASS`).
  - Tasks 4, 10, 11, 15, 18: Redundant overlapping boxes deleted in Label Studio (`RESOLVED_DELETED`).
  - Tasks 34, 49, 64, 83: False positive non-potholes / vehicle overlaps deleted in Label Studio (`RESOLVED_DELETED`).
- [ ] **D.4 Adjudications Committed to Database:**
  - Each item inserted into `c6_box_adjudications`.
  - Both `project_owner_signoff` and `reviewer_signoff` populated.
  - Confirmed `adjudicator_id != annotator_rep_id` (anti-self-adjudication).
- [ ] **D.5 Zero Unresolved Exceptions:**
  ```sql
  SELECT count(*) FROM c6_box_reviews_v2 b
  LEFT JOIN c6_box_adjudications a ON a.task_id = b.task_id AND a.box_id = b.box_id
  WHERE b.cycle_id = 2 AND b.qa_decision IN ('FAIL', 'NEEDS_REVIEW') AND a.final_resolution IS NULL;
  ```
  Query must return strictly **0**.

---

## 6. Phase E: Final Dual Sign-Off & C6 Completion

Authorize campaign closure and dataset promotion:

- [ ] **E.1 Ledger Export:**
  - CSV Ledger: `GET /api/reports/ledger/csv` $\rightarrow$ `C6_FINAL_CERTIFIED_LEDGER.csv`
  - JSON Ledger: `GET /api/reports/ledger/json` $\rightarrow$ `C6_FINAL_CERTIFIED_LEDGER.json`
- [ ] **E.2 Five Quality Acceptance Gates (QAG) Verified:**
  - `QAG-1` (Task Coverage): Exactly 85 / 85 tasks reviewed in Cycle 2 (**PASS**)
  - `QAG-2` (Box Coverage): Exactly 163 / 163 boxes evaluated in Cycle 2 (**PASS**)
  - `QAG-3` (Defect Resolution): 0 unresolved exceptions (**PASS**)
  - `QAG-4` (Independent Provenance): External reviewer verified distinct from annotators (**PASS**)
  - `QAG-5` (Production Invariants): 100% hash match on all 7 protected production assets (**PASS**)
- [ ] **E.3 Dual Sign-Off Execution:**
  Project Owner and Independent Reviewer counter-sign `C6_FINAL_COMPLETION_CERTIFICATE.md`.
- [ ] **E.4 Status Transition:** Campaign transitions to **`C6_COMPLETE`**.
- [ ] **E.5 EXP11-03 Authorization:** Project Owner formally issues authorization to commence Phase EXP11-03 (CivicFix V4 Dataset Build & Pre-Flight Validation).

---

## 7. Sign-Off Authorization Block

| Role | Name | Affiliation | Digital Signature | Date |
|---|---|---|---|:---:|
| **Project Owner** | Sohel | CivicFix AI | `[ PENDING LIVE APPOINTMENT ]` | ---------- |
| **Independent Reviewer** | `[ PENDING ]` | `[ EXTERNAL INSTITUTION ]` | `[ PENDING LIVE REVIEW ]` | ---------- |

*(Runbook complete. Ready for live execution upon reviewer onboarding.)*
