# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# EXTERNAL REVIEWER ACCESS CONTROL MATRIX & RBAC GOVERNANCE

**Document Reference:** `C6-ACCESS-MATRIX-001`  
**Governing Standard:** CivicFix AI Quality Assurance Charter & Rule G-04  
**Scope:** Role-Based Access Control (RBAC), Endpoint Authorization, and Database Permissions  
**Publication Date:** 2026-11-12  

---

## 1. Role Taxonomy & Security Profiles

The C6 Quality Assurance Platform enforces strict Separation of Duties across five distinct participant profiles:

| Role Identifier | Role Title | Physical Human Persona | Key Responsibilities | Governance Restrictions |
|---|---|---|---|---|
| **`ROLE_EXT_REVIEWER`** | External Independent Reviewer | Appointed external engineer / academic peer | Full-resolution visual inspection of 85 tasks (163 boxes) in Cycle 2; submission of `PASS`, `NEEDS_REVIEW`, `FAIL` decisions; participation in tripartite adjudication. | Strictly prohibited from authoring annotations in C5; cannot adjudicate unilaterally without Project Owner sign-off; cannot self-authorize account. |
| **`ROLE_PROJECT_OWNER`** | Project Owner / System Administrator | Project Owner (Sohel) | System hosting; reviewer identity vetting and formal authorization; tripartite adjudication committee chair; final campaign sign-off. | Disqualified from serving as `ROLE_EXT_REVIEWER`; cannot submit first-pass box review decisions in Cycle 2. |
| **`ROLE_ANNOTATOR_REP`** | C5 Annotator Representative | First-pass annotator (Sohel / C5 User 2 & 3) | Clarifying original annotation intent during dispute resolution; updating geometry or deleting false positives in Label Studio when instructed by adjudication committee. | Disqualified from serving as `ROLE_EXT_REVIEWER`; cannot serve as adjudicator of their own annotations (`adjudicator_id != annotator_rep_id`). |
| **`ROLE_DISQUALIFIED`** | Disqualified Annotator Accounts | `sohelns1786`, `sohel1786`, `sohel_cv_reviewer` | Historical reference only. | Blocked at database schema and API layer from registration, activation, and review submission. |
| **`ROLE_ANONYMOUS`** | Unauthenticated Client | Public / unverified visitor | Viewing basic dashboard summary and system health. | Blocked with HTTP 403 Forbidden from submitting review decisions or accessing administrative endpoints. |

---

## 2. API Endpoint Authorization Matrix

The matrix below defines access levels for all REST API endpoints across the five participant roles:

| API Route / Endpoint | HTTP Method | `ROLE_ANONYMOUS` | `ROLE_EXT_REVIEWER` (Active) | `ROLE_PROJECT_OWNER` | `ROLE_ANNOTATOR_REP` | `ROLE_DISQUALIFIED` |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `/` (Frontend SPA) | `GET` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/dashboard` | `GET` | **ALLOW** (Read-Only) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/tasks` | `GET` | **ALLOW** (Read-Only) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/tasks/{id}` | `GET` | **ALLOW** (Read-Only) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/tasks/{id}/nav` | `GET` | **ALLOW** (Read-Only) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/images/{filename}` | `GET` | **ALLOW** (Safe Stream) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/previews/{filename}`| `GET` | **ALLOW** (Safe Stream) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/reviewers` | `GET` | **ALLOW** (Public List) | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/reviewers/active` | `GET` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/reviewers` (Register)| `POST` | **ALLOW** (Creates UNVERIFIED) | **DENY** (Already Registered) | **ALLOW** (On behalf of candidate) | **DENY** | **DENY (BLOCKED)** |
| `/api/reviewers/{id}/authorize`| `POST` | **DENY (403)** | **DENY (403)** | **ALLOW (Mandatory Sign-off)**| **DENY (403)** | **DENY (403)** |
| `/api/reviewers/{id}/activate` | `POST` | **DENY (403)** | **DENY (403)** | **ALLOW** | **DENY (403)** | **DENY (403)** |
| `/api/reviewers/deactivate` | `POST` | **DENY (403)** | **ALLOW** (Self-Pause) | **ALLOW** (Admin Pause) | **DENY (403)** | **DENY (403)** |
| `/api/reviews/box` | `POST` | **DENY (403)** | **ALLOW (Cycle 2 Only)** | **DENY (403)** | **DENY (403)** | **DENY (403)** |
| `/api/reviews/task` | `POST` | **DENY (403)** | **ALLOW (Cycle 2 Only)** | **DENY (403)** | **DENY (403)** | **DENY (403)** |
| `/api/reviews/missed` | `POST` | **DENY (403)** | **ALLOW** | **DENY (403)** | **DENY (403)** | **DENY (403)** |
| `/api/adjudications` | `POST` | **DENY (403)** | **ALLOW (Tripartite Sign-off)**| **ALLOW (Tripartite Sign-off)**| **DENY (Cannot Adjudicate Self)**| **DENY (403)** |
| `/api/reports/ledger/csv`| `GET` | **DENY (403)** | **ALLOW** | **ALLOW** | **ALLOW** (Read-Only) | **DENY (403)** |
| `/api/reports/ledger/json`| `GET`| **DENY (403)** | **ALLOW** | **ALLOW** | **ALLOW** (Read-Only) | **DENY (403)** |
| `/api/reports/summary` | `GET` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/system/health` | `GET` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |
| `/api/system/governance` | `GET` | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** |

---

## 3. Database Permission & Mutation Boundaries

To uphold zero-fabrication and immutability invariants:

| Database / Storage Asset | File Path | Connection Mode | Permitted Mutators | Invariant Rule |
|---|---|:---:|---|---|
| **C5 Database** | `label_studio_data_real/label_studio.sqlite3` | `file:...mode=ro` | **STRICTLY NONE (0 Writes)** | Read-only connection enforced in code. Any attempt to write triggers `sqlite3.OperationalError`. |
| **Historical Cycle 1** | `c6_qa.sqlite3` (`c6_box_reviews_v2 WHERE cycle_id = 1`) | SQLite Transaction | **STRICTLY NONE (Archived)** | Primary key / unique constraint prevents row modification or overwriting. |
| **Cycle 2 Reviews** | `c6_qa.sqlite3` (`c6_box_reviews_v2 WHERE cycle_id = 2`) | SQLite Transaction | Appointed `ROLE_EXT_REVIEWER` | Reviewer ID must be active and verified. Mandatory non-pass reason and sign-off. |
| **Adjudications** | `c6_qa.sqlite3` (`c6_box_adjudications`) | SQLite Transaction | Tripartite Committee | Must contain `project_owner_signoff`, `reviewer_signoff`, and `adjudicator_id != annotator_rep_id`. |
| **Audit Ledger** | `c6_qa.sqlite3` (`c6_audit_log_v2`) | SQLite Transaction | Backend System Service | Append-only table. SHA-256 hash chaining prevents retrospective row editing or deletion. |
| **Production DB** | `storage/civicfix.db` | Frozen Baseline | **STRICTLY NONE (0 Writes)** | Untouched by C6 QA operations. Verified by baseline SHA-256 digest. |
| **EXP04 Checkpoint** | `models/.../best.pt` | Frozen Baseline | **STRICTLY NONE (0 Writes)** | Untouched. Remains sole active production model checkpoint. |

---

## 4. Conflict-of-Interest Gating Rules

The backend service layer (`qa_ledger_service.py`) evaluates the following programmatic guards on every state-changing request:

```python
# Guard 1: Anti-Self-Review
if reviewer.get("c5_user_id") == task["c5_completed_by_id"]:
    raise SelfReviewViolationError("Reviewer cannot review their own C5 annotations.")

if reviewer["email"].lower() == task["c5_annotator_email"].lower():
    raise SelfReviewViolationError("Reviewer email matches C5 annotator on this task.")

# Guard 2: Unverified Reviewer Gate
if reviewer["verification_status"] != "VERIFIED_INDEPENDENT" or reviewer["is_active"] != 1:
    raise UnverifiedReviewerError("Reviewer is not authorized as an active independent reviewer.")

# Guard 3: Anti-Self-Adjudication
if payload.adjudicator_id == payload.annotator_rep_id:
    raise AdjudicationError("Adjudicator cannot represent both sides of dispute.")

# Guard 4: Dual-Signoff Validation
if not payload.project_owner_signoff or not payload.reviewer_signoff:
    raise AdjudicationError("Adjudication requires dual sign-off from Project Owner and Independent Reviewer.")
```

---

*(Access matrix complete. Ready for implementation.)*
