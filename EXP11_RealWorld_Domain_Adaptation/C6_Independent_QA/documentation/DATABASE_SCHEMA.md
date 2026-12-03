# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENT QA DATABASE SCHEMA SPECIFICATION

**Target Database:** `c6_qa.sqlite3`  
**Physical Path:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\database\c6_qa.sqlite3`  
**Journal Mode:** WAL (Write-Ahead Logging)  
**Foreign Keys:** Strictly Enforced (`PRAGMA foreign_keys = ON;`)  

---

## 1. Relational Entity Diagram

```mermaid
erDiagram
    c6_reviewers ||--o{ c6_task_reviews : "conducts"
    c6_reviewers ||--o{ c6_box_reviews : "evaluates"
    c6_reviewers ||--o{ c6_missed_findings : "identifies"
    c6_reviewers ||--o{ c6_audit_log : "triggers"

    c6_reviewers {
        INTEGER id PK "Auto-increment (Check: id NOT IN (2, 3))"
        TEXT username UK "Unique identifier"
        TEXT email UK "Verified email"
        TEXT full_name "Full legal name"
        TEXT role "Default: INDEPENDENT_REVIEWER"
        TEXT qualification_notes "Vetting summary"
        INTEGER is_active "1=Active, 0=Inactive"
        TIMESTAMP created_at "Registration time"
    }

    c6_task_reviews {
        INTEGER task_id PK "1 to 85"
        TEXT candidate_id "e.g. EXP11_PUB_RAD_POT_0003"
        INTEGER reviewer_id FK "References c6_reviewers(id)"
        TEXT overall_decision "PASS, FAIL, or NEEDS_REVIEW"
        TEXT review_notes "Image-level assessment"
        TEXT reviewer_signoff "Attributable signature"
        TIMESTAMP updated_at "Decision timestamp"
    }

    c6_box_reviews {
        INTEGER id PK "Auto-increment"
        INTEGER task_id "1 to 85"
        TEXT candidate_id "e.g. EXP11_PUB_RAD_POT_0003"
        TEXT box_id "Unique C5 box hash"
        INTEGER box_index "0-indexed within task"
        INTEGER reviewer_id FK "References c6_reviewers(id)"
        TEXT qa_decision "PASS, FAIL, or NEEDS_REVIEW"
        TEXT non_pass_reason "Standard taxonomy code"
        TEXT required_correction "Specific geometry adjustment"
        TEXT final_resolution "Adjudication disposition"
        TEXT reviewer_signoff "Attributable signature"
        TIMESTAMP updated_at "Decision timestamp"
    }

    c6_missed_findings {
        INTEGER id PK "Auto-increment"
        INTEGER task_id "1 to 85"
        TEXT candidate_id "e.g. EXP11_PUB_RAD_POT_0003"
        INTEGER reviewer_id FK "References c6_reviewers(id)"
        REAL x_percent "0.0 - 100.0"
        REAL y_percent "0.0 - 100.0"
        REAL width_percent "0.0 - 100.0"
        REAL height_percent "0.0 - 100.0"
        TEXT label "Default: pothole"
        TEXT reason "Rationale for omission"
        TEXT uncertainty_note "Visual ambiguity notes"
        TEXT evidence_ref "Reference file/crop"
        TIMESTAMP created_at "Finding timestamp"
    }

    c6_audit_log {
        INTEGER id PK "Auto-increment"
        TEXT entity_type "TASK_REVIEW, BOX_REVIEW, etc."
        TEXT entity_id "Entity identifier"
        TEXT action "CREATE, UPDATE, ACTIVATE, etc."
        INTEGER actor_id FK "References c6_reviewers(id)"
        TEXT details_json "Structured snapshot"
        TIMESTAMP timestamp "Immutable record time"
    }
```

---

## 2. Table Specifications

### 2.1 `c6_reviewers`
Maintains verified independent reviewer identities.
- `CONSTRAINT check_no_c5_annotators CHECK (id NOT IN (2, 3))`: Hard database-level guarantee preventing C5 annotator accounts from ever occupying reviewer slots.

### 2.2 `c6_task_reviews`
Maintains overall sign-off status and notes for each of the 85 tasks.
- `task_id` is the primary key (1:1 with C5 baseline tasks).
- `overall_decision` must be one of `'PASS'`, `'FAIL'`, or `'NEEDS_REVIEW'`.

### 2.3 `c6_box_reviews`
Tracks independent evaluations for each of the 163 human-submitted bounding boxes.
- `UNIQUE(task_id, box_id)` guarantees idempotent updates for any box evaluation.
- `qa_decision` must be one of `'PASS'`, `'FAIL'`, or `'NEEDS_REVIEW'`.

### 2.4 `c6_missed_findings`
Captures reviewer-drawn bounding boxes for unannotated road surface cavities.
- Coordinates are stored as normalized percentages ($0-100\%$) matching Label Studio's coordinate system.

### 2.5 `c6_audit_log`
Immutable append-only ledger recording all reviewer actions with timestamps, actor IDs, and JSON state diffs.

