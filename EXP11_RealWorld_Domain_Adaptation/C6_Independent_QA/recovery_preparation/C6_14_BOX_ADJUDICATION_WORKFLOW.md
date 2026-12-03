# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# 14-BOX ADJUDICATION WORKFLOW & EXCEPTION RESOLUTION PROTOCOL

**Document Reference:** `C6-RECOVERY-ADJUD-001`  
**Governing Standard:** CivicFix AI Quality Assurance Charter & Defect Resolution Protocol  
**Scope:** Formal Resolution of the 14 Non-PASS Bounding Boxes Flagged in C6 Review  
**Publication Date:** 2026-11-12  

---

## 1. Executive Summary & Adjudication Governance

During the first-pass inspection of the 85 candidate images (163 bounding boxes), **14 bounding boxes across 11 tasks** were flagged with non-PASS determinations:
- **8 Boxes Marked `NEEDS_REVIEW`** (Geometry or duplicate overlap concerns)
- **6 Boxes Marked `FAIL`** (False positive non-defects or incorrect classification labels)

Under CivicFix Governance Rules:
1. **No Silent Passing:** A flagged defect cannot be silently re-labeled as `PASS` without documented technical justification and consensus.
2. **Tripartite Consensus:** Adjudication requires three distinct perspectives:
   - **Annotator Representative:** Defends or clarifies the original C5 annotation intent.
   - **Independent Reviewer:** Evaluates defect validity against civil engineering/PCI criteria.
   - **Project Owner:** Ensures consistency with downstream YOLO model inference requirements.
3. **Prohibition of Self-Adjudication:** The adjudicator cannot unilaterally adjudicate their own dispute without peer sign-off.
4. **Permanent Traceability:** Every resolution is permanently recorded in `c6_box_adjudications` with dual sign-offs.

---

## 2. Complete Inventory of the 14 Flagged Bounding Boxes

The 14 non-PASS bounding boxes require structured adjudication according to the following baseline findings:

| Task ID | Candidate Image ID | Box Identifier | Box Index | Cycle 1 Decision | Non-Pass Reason Code | Reviewer Finding & Correction Required | Target Adjudication Category |
|:---:|---|---|:---:|:---:|---|---|:---:|
| **2** | `EXP11_PUB_RAD_POT_0005` | `iKHPjKVe9D` | 1 | **NEEDS_REVIEW** | `IMPRECISE_GEOMETRY` | Cavity boundary loose; background pavement included. Needs tighter bounds. | `BOUNDARY_CORRECTION` |
| **4** | `EXP11_PUB_RAD_POT_0010` | `lzXa2fsQzy` | 0 | **NEEDS_REVIEW** | `DUPLICATE_DETECTION` | Redundant box overlapping secondary bounding box on same pothole depression. | `DUPLICATE_PRUNING` |
| **10** | `EXP11_PUB_RAD_POT_0066` | `KRQO2L7n8i` | 0 | **NEEDS_REVIEW** | `DUPLICATE_DETECTION` | Overlapping duplicate boundary box. | `DUPLICATE_PRUNING` |
| **11** | `EXP11_PUB_RAD_POT_0067` | `dUMcSw26Xv` | 0 | **NEEDS_REVIEW** | `DUPLICATE_DETECTION` | Redundant overlap on primary cavity. | `DUPLICATE_PRUNING` |
| **15** | `EXP11_PUB_RAD_POT_0075` | `-xCfN91ifO` | 0 | **NEEDS_REVIEW** | `DUPLICATE_DETECTION` | Overlapping duplicate boundary box on deep asphalt cavity. | `DUPLICATE_PRUNING` |
| **18** | `EXP11_PUB_RAD_POT_0104` | `pxqPoo5zF9` | 0 | **NEEDS_REVIEW** | `DUPLICATE_DETECTION` | Redundant box on single cavity. | `DUPLICATE_PRUNING` |
| **31** | `EXP11_PUB_RAD_POT_0137` | `zqhWDIPmjX` | 0 | **NEEDS_REVIEW** | `OTHER` | Complex multi-cavity cluster; boundary edge encompasses disconnected patches. | `BOUNDARY_CORRECTION` |
| **34** | `EXP11_PUB_RAD_POT_0142` | `..._S05` | 4 | **FAIL** | `INCORRECT_LABEL` | Target does not represent a pothole; invalid structural classification. | `FALSE_POSITIVE_DELETION` |
| **34** | `EXP11_PUB_RAD_POT_0142` | `..._S06` | 5 | **FAIL** | `INCORRECT_LABEL` | Target does not represent a pothole; invalid structural classification. | `FALSE_POSITIVE_DELETION` |
| **49** | `EXP11_PUB_RAD_POT_0169` | `riR9eIqYUW` | 0 | **NEEDS_REVIEW** | `FALSE_POSITIVE_NON_DEFECT` | Surface discoloration / stained asphalt without cavity depth. | `FALSE_POSITIVE_DELETION` |
| **64** | `EXP11_PUB_RAD_POT_0205` | `..._S01` | 0 | **FAIL** | `FALSE_POSITIVE_NON_DEFECT` | Shadow occlusion / surface weathering; lacks structural edge drop. | `FALSE_POSITIVE_DELETION` |
| **83** | `EXP11_PUB_RAD_POT_0287` | `..._S01` | 0 | **FAIL** | `FALSE_POSITIVE_NON_DEFECT` | Bounding box overlaps vehicle bumper / tire; non-road feature. | `FALSE_POSITIVE_DELETION` |
| **83** | `EXP11_PUB_RAD_POT_0287` | `..._S02` | 1 | **FAIL** | `FALSE_POSITIVE_NON_DEFECT` | Bounding box overlaps vehicle wheel assembly. | `FALSE_POSITIVE_DELETION` |
| **83** | `EXP11_PUB_RAD_POT_0287` | `..._S03` | 2 | **FAIL** | `FALSE_POSITIVE_NON_DEFECT` | Bounding box overlaps vehicle bodywork. | `FALSE_POSITIVE_DELETION` |

---

## 3. Four Standard Adjudication Outcomes

When the tripartite committee reviews a disputed bounding box, they must assign one of four structured dispositions:

### Outcome A: `BOUNDARY_CORRECTION` (Adjust Coordinates)
- **Applicable Cases:** Genuine potholes with suboptimal geometry (Tasks 2, 31).
- **Execution Protocol:**
  1. The annotator logs into Label Studio (`http://127.0.0.1:8090`).
  2. The boundary vertices are manually adjusted to tightly enclose the cavity perimeter ($<10\%$ clipping, $<15\%$ background).
  3. The updated task is submitted in Label Studio.
  4. Adjudication records `final_resolution = 'RESOLVED_PASS'` with adjusted coordinates snapshot.

### Outcome B: `FALSE_POSITIVE_DELETION` (Prune Defect)
- **Applicable Cases:** Annotations that target non-potholes (Task 34 boxes 4 & 5, Task 49 box 0, Task 64 box 0, Task 83 boxes 0, 1, 2).
- **Execution Protocol:**
  1. In Label Studio, the invalid bounding box is selected and permanently deleted from the task completion.
  2. The updated completion is saved.
  3. In C6, adjudication records `final_resolution = 'RESOLVED_DELETED'`.
  4. Downstream dataset build filters out the deleted box completely.

### Outcome C: `DUPLICATE_PRUNING` (Merge Overlaps)
- **Applicable Cases:** Redundant bounding boxes enclosing the identical physical cavity (Tasks 4, 10, 11, 15, 18).
- **Execution Protocol:**
  1. The committee selects the single bounding box with the tighter, more accurate boundary.
  2. The redundant overlapping box is deleted in Label Studio.
  3. Adjudication records `final_resolution = 'RESOLVED_DELETED'` for the pruned duplicate, and `RESOLVED_PASS` for the preserved box.

### Outcome D: `ANNOTATION_UPHELD` (Overrule Non-Pass Determination)
- **Applicable Cases:** The committee determines the original box was structurally accurate and the non-pass flag was unwarranted.
- **Execution Protocol:**
  1. Requires detailed technical engineering justification signed by both Project Owner and Independent Reviewer.
  2. Original coordinates are retained without modification.
  3. Adjudication records `final_resolution = 'RESOLVED_PASS'`.

---

## 4. Step-by-Step Adjudication Operating Protocol

```mermaid
flowchart TD
    S1["1. Convene Adjudication Committee (PO + Annotator Rep + External Reviewer)"] --> S2["2. Open Disputed Task at 3000x4000 Full Resolution"]
    S2 --> S3["3. Inspect Disputed Bounding Box & Reviewer Notes"]
    S3 --> S4{"Determine Technical Disposition"}
    S4 -- "Valid Pothole, Loose Bounds" --> O1["Outcome A: Adjust Bounds in Label Studio"]
    S4 -- "Non-Pothole / Vehicle / Stain" --> O2["Outcome B: Delete Box in Label Studio"]
    S4 -- "Redundant Overlap" --> O3["Outcome C: Delete Duplicate in Label Studio"]
    S4 -- "Original Box Valid" --> O4["Outcome D: Upheld with Engineering Justification"]
    O1 --> S5["4. Execute Dual Sign-Off & Record in c6_box_adjudications"]
    O2 --> S5
    O3 --> S5
    O4 --> S5
    S5 --> S6["5. Advance to Next Disputed Box (1 to 14)"]
    S6 --> S7["6. All 14 Resolved -> Final QAG-3 Acceptance Check"]
```

---

## 5. Structured Database Schema & Enforcement

All adjudications must be committed to the `c6_box_adjudications` table:

```sql
INSERT INTO c6_box_adjudications (
    task_id,
    box_id,
    cycle_id,
    original_decision,
    original_reason,
    adjudication_type,
    adjudicator_id,
    annotator_rep_id,
    project_owner_signoff,
    reviewer_signoff,
    adjudication_reason,
    final_resolution
) VALUES (
    2,
    'iKHPjKVe9D',
    2,
    'NEEDS_REVIEW',
    'IMPRECISE_GEOMETRY',
    'BOUNDARY_CORRECTION',
    1002, -- External Independent Reviewer ID
    1001, -- Annotator Representative ID
    'PROJECT_OWNER_SOHEL',
    'DR_MARCUS_VANCE',
    'Cavity boundary adjusted in Label Studio to remove 20% peripheral asphalt inclusion. Coordinates verified tight.',
    'RESOLVED_PASS'
);
```

### Integrity Invariants:
1. `adjudicator_id != annotator_rep_id`: Prevents self-adjudication.
2. `project_owner_signoff` and `reviewer_signoff` must both be non-null and non-empty.
3. `adjudication_reason` must exceed 10 characters of technical justification.
4. `final_resolution` must be strictly `RESOLVED_PASS` or `RESOLVED_DELETED`.

---

## 6. Verification and Final Sign-Off Gate

The final quality gate (`QAG-3`) will automatically compute:
```sql
SELECT count(*) 
FROM c6_box_reviews_v2 b
LEFT JOIN c6_box_adjudications a ON a.task_id = b.task_id AND a.box_id = b.box_id
WHERE b.cycle_id = 2 
  AND b.qa_decision IN ('FAIL', 'NEEDS_REVIEW')
  AND a.final_resolution IS NULL;
```

If the count is $>0$, the campaign remains **`C6_INCOMPLETE`**. Only when every single non-PASS box across both cycles is paired with an authorized adjudication record can the campaign achieve **`C6_COMPLETE`**.

*(Adjudication workflow complete. Ready for implementation.)*

