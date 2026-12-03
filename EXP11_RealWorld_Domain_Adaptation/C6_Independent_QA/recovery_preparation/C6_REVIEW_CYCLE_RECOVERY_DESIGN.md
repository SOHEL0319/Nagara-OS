# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# REVIEW CYCLE RECOVERY DESIGN: MULTI-CYCLE ARCHITECTURE

**Document Reference:** `C6-RECOVERY-CYCLE-001`  
**Governing Milestone:** EXP11 Phase 9.2.1-C6 Recovery  
**Target Workspaces:** `EXP11_RealWorld_Domain_Adaptation/C6_Independent_QA`  
**Design Status:** Complete Technical Architecture & Migration Design  
**Date:** 2026-11-12  

---

## 1. Executive Summary & Design Motivation

The previous C6 system operated on an assumption of a single review pass. Bounding box reviews and task reviews were keyed directly on `(task_id, box_id)` and `task_id` without a cycle partition.

Under strict governance rules:
1. **Historical Immutability:** Historical records of the unverified review pass (Cycle 1) **must NOT be erased, overwritten, or modified**. They represent authentic data points in the project's development history.
2. **Fresh Independent Review:** A genuine independent reviewer must inspect all **85 tasks** and **163 bounding boxes** afresh (Cycle 2), without their decisions being pre-populated or biased by Cycle 1 outcomes.
3. **Discrepancy Segregation:** The system must distinguish between:
   - Cycle 1 determinations (unverified/superseded).
   - Cycle 2 determinations (independent second-party review).
   - Tripartite adjudication records (resolutions for discrepancies).
   - Final campaign acceptance status.

This document details the multi-cycle technical design, schema migration strategy, and operational execution protocol.

---

## 2. Multi-Cycle State Machine Architecture

```mermaid
stateDiagram-v2
    [*] --> Cycle1_Archived: Migration from Legacy c6_qa.sqlite3
    
    state Cycle1_Archived {
        C1_Tasks: 85 Tasks Reviewed (80 PASS, 3 NEEDS_REV, 2 FAIL)
        C1_Boxes: 163 Boxes Reviewed (149 PASS, 8 NEEDS_REV, 6 FAIL)
        C1_Status: SUPERSEDED_UNVERIFIED (Read-Only)
    }

    state Cycle2_Independent {
        C2_Onboarding: Verified Independent Reviewer Appointed
        C2_Inspection: Fresh Inspection of 85 Tasks / 163 Boxes
        C2_Outcomes: Cycle 2 Decisions Recorded
    }

    state Adjudication_Phase {
        Adj_Compare: Compare Cycle 1 & Cycle 2 Determinations
        Adj_Review: Tripartite Adjudication of Non-PASS Boxes
        Adj_Resolution: BOUNDARY_CORRECTION / FALSE_POSITIVE_DELETION
    }

    state Final_QA_Closure {
        Closure_Gate: 100% Tasks Approved / Adjudicated
        Dual_Signoff: Project Owner & Reviewer Cryptographic Seal
        Closure_Status: C6_COMPLETE
    }

    Cycle1_Archived --> Cycle2_Independent: Initialize Cycle 2
    Cycle2_Independent --> Adjudication_Phase: 163 Boxes Evaluated in Cycle 2
    Adjudication_Phase --> Final_QA_Closure: All Discrepancies Resolved
    Final_QA_Closure --> [*]: Unlocks EXP11-03 Real Dataset Build
```

---

## 3. Database Schema Architecture

The multi-cycle architecture introduces versioned tables while preserving zero data loss:

### 3.1 Cycle Registry (`c6_review_cycles`)
Tracks lifecycle states for each evaluation cycle:
```sql
CREATE TABLE IF NOT EXISTS c6_review_cycles (
    cycle_id INTEGER PRIMARY KEY,
    cycle_name TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ARCHIVED_UNVERIFIED', 'ACTIVE_INDEPENDENT', 'COMPLETED', 'BLOCKED')),
    reviewer_id INTEGER,
    description TEXT,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers_v2(id)
);
```

### 3.2 Cycle-Partitioned Box Reviews (`c6_box_reviews_v2`)
Keys decisions on `(cycle_id, task_id, box_id)`:
```sql
CREATE TABLE IF NOT EXISTS c6_box_reviews_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    box_id TEXT NOT NULL,
    box_index INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL,
    qa_decision TEXT NOT NULL CHECK(qa_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    non_pass_reason TEXT,
    required_correction TEXT,
    reviewer_signoff TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(cycle_id, task_id, box_id),
    FOREIGN KEY (cycle_id) REFERENCES c6_review_cycles(cycle_id),
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers_v2(id)
);
```

### 3.3 Cycle-Partitioned Task Reviews (`c6_task_reviews_v2`)
```sql
CREATE TABLE IF NOT EXISTS c6_task_reviews_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    reviewer_id INTEGER NOT NULL,
    overall_decision TEXT NOT NULL CHECK(overall_decision IN ('PASS', 'FAIL', 'NEEDS_REVIEW')),
    review_notes TEXT,
    reviewer_signoff TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(cycle_id, task_id),
    FOREIGN KEY (cycle_id) REFERENCES c6_review_cycles(cycle_id),
    FOREIGN KEY (reviewer_id) REFERENCES c6_reviewers_v2(id)
);
```

---

## 4. Zero-Data-Loss Migration Strategy

To transition the live database to the recovery architecture without mutating historical facts:

1. **Database Snapshot:** Prior to applying migrations, create a verified read-only snapshot:
   `c6_qa_pre_recovery_snapshot.sqlite3`.
2. **Execute DDL:** Apply `c6_recovery_schema.sql` to instantiate `c6_review_cycles`, `c6_reviewers_v2`, `c6_task_reviews_v2`, `c6_box_reviews_v2`, and `c6_box_adjudications`.
3. **Migrate Historical Cycle 1:**
   ```sql
   -- Register Cycle 1
   INSERT INTO c6_review_cycles (cycle_id, cycle_name, status, description)
   VALUES (1, 'CYCLE_1_HISTORICAL', 'ARCHIVED_UNVERIFIED', 'Original unverified review cycle authored by sohel_cv_reviewer (superseded)');

   -- Copy Box Reviews into Cycle 1 partition
   INSERT INTO c6_box_reviews_v2 (cycle_id, task_id, candidate_id, box_id, box_index, reviewer_id, qa_decision, non_pass_reason, required_correction, reviewer_signoff, created_at)
   SELECT 1, task_id, candidate_id, box_id, box_index, reviewer_id, qa_decision, non_pass_reason, required_correction, reviewer_signoff, updated_at
   FROM c6_box_reviews;

   -- Copy Task Reviews into Cycle 1 partition
   INSERT INTO c6_task_reviews_v2 (cycle_id, task_id, candidate_id, reviewer_id, overall_decision, review_notes, reviewer_signoff, created_at)
   SELECT 1, task_id, candidate_id, reviewer_id, overall_decision, review_notes, reviewer_signoff, updated_at
   FROM c6_task_reviews;
   ```
4. **Initialize Cycle 2:**
   ```sql
   INSERT INTO c6_review_cycles (cycle_id, cycle_name, status, description)
   VALUES (2, 'CYCLE_2_INDEPENDENT', 'ACTIVE_INDEPENDENT', 'Second-party independent verification campaign');
   ```
5. **Verify Row Counts:**
   - Assert `SELECT count(*) FROM c6_box_reviews_v2 WHERE cycle_id = 1` equals exactly 163.
   - Assert `SELECT count(*) FROM c6_task_reviews_v2 WHERE cycle_id = 1` equals exactly 85.
   - Assert `SELECT count(*) FROM c6_box_reviews_v2 WHERE cycle_id = 2` equals strictly 0.

---

## 5. Reviewer User Interface (Cycle 2 Execution)

When the external reviewer logs in to Cycle 2:
1. **Clean Viewport:** The user interface does **NOT** display Cycle 1 decisions, notes, or non-pass tags. The reviewer evaluates the original C5 annotations blind to prior disputes to ensure independent appraisal.
2. **Review Scope:**
   - **Queue A:** 23 High-Confidence Candidate Tasks.
   - **Queue B:** 62 Wide / Complex Geometry Tasks.
   - Total: 85 tasks containing 163 bounding boxes.
3. **Interactive Controls:**
   - Key `1` = `PASS`
   - Key `2` = `NEEDS_REVIEW` (Mandatory reason code + correction notes)
   - Key `3` = `FAIL` (Mandatory reason code)
   - Key `M` = Draw Missed Pothole
   - Submit Task Review button to record overall disposition.

---

## 6. Campaign Reconciliation & Acceptance Matrix

Once Cycle 2 is complete (163 box decisions recorded):

| Scenario | Cycle 1 Finding | Cycle 2 Finding | Required Action |
|:---:|:---:|:---:|---|
| **A** | `PASS` | `PASS` | **Automated Acceptance:** Box verified by two independent review passes. |
| **B** | `PASS` | `NEEDS_REVIEW` / `FAIL` | **Discrepancy Raised:** New defect flagged by external reviewer; routes to Adjudication. |
| **C** | `NEEDS_REVIEW` / `FAIL` | `PASS` | **Discrepancy Raised:** Disagreement between passes; routes to Adjudication. |
| **D** | `NEEDS_REVIEW` / `FAIL` | `NEEDS_REVIEW` / `FAIL` | **Confirmed Exception:** Defect confirmed across both passes; routes to correction/deletion. |

Every box falling into Scenarios B, C, or D must undergo formal tripartite resolution per `C6_14_BOX_ADJUDICATION_WORKFLOW.md`.

*(Recovery cycle design complete. Ready for implementation.)*

