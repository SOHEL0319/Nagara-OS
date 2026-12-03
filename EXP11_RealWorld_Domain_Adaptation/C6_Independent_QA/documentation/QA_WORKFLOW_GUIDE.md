# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# QA REVIEW & VERIFICATION WORKFLOW GUIDE

---

## 1. Step-by-Step Task Inspection Protocol

For each of the 85 candidate images:

```mermaid
flowchart TD
    Step1["1. Open Task (Navigate via [ or ])"] --> Step2["2. Inspect Image at Full Resolution"]
    Step2 --> Step3["3. Evaluate Bounding Box Geometry & Class"]
    Step3 --> Step4{"Decision?"}
    Step4 -- "Pass" --> Pass["Press '1' (PASS)"]
    Step4 -- "Needs Revision" --> Rev["Press '2' (NEEDS_REVIEW) + Select Reason"]
    Step4 -- "False Positive / Duplicate" --> Fail["Press '3' (FAIL) + Select Reason"]
    Pass --> Step5["4. Screen Entire Pavement for Missed Defects"]
    Rev --> Step5
    Fail --> Step5
    Step5 --> Step6{"Missed Defects Found?"}
    Step6 -- "Yes" --> Draw["Press 'M' -> Draw Box -> Specify Rationale"]
    Step6 -- "No" --> Signoff["5. Select Overall Task Decision & Signoff"]
    Draw --> Signoff
    Signoff --> Next["6. Advance to Next Task (])"]
```

---

## 2. Decision Codes & Reason Taxonomy

| Decision | Meaning | Required Fields | Rationale Examples |
| :---: | :--- | :--- | :--- |
| **`PASS`** | Approved | None | Box accurately and tightly bounds an authentic pavement pothole. |
| **`NEEDS_REVIEW`** | Revision Required | Reason + Required Correction | Box clips $>10\%$ of cavity or includes $>25\%$ asphalt background. |
| **`FAIL`** | Rejected | Reason | Region is a manhole, oil stain, shadow, or exact duplicate box. |

### Valid Non-Pass Reason Codes:
- `FALSE_POSITIVE_NON_DEFECT`: Non-structural blemish (drain grate, stain, sealant).
- `IMPRECISE_GEOMETRY`: Loose box or cavity truncation.
- `DUPLICATE_DETECTION`: Redundant overlapping box on same depression.
- `OMITTED_DEFECT_DETECTED`: Clear unannotated pothole present.
- `AMBIGUOUS_VISUAL_EVIDENCE`: Visual interference prevents certainty.
- `INCORRECT_LABEL`: Label is not `pothole`.

---

## 3. Keyboard Shortcuts Reference

| Shortcut | Action |
| :---: | :--- |
| `1` | Mark selected bounding box as **`PASS`** |
| `2` | Mark selected bounding box as **`NEEDS_REVIEW`** |
| `3` | Mark selected bounding box as **`FAIL`** |
| `Tab` / `Shift+Tab` | Select next / previous bounding box |
| `[` / `]` | Previous / next task |
| `F` / `0` | Fit image to viewport screen |
| `Z` | Zoom to selected box (200% pothole texture view) |
| `B` | Toggle box overlays on/off |
| `M` | Toggle Draw Mode for missed potholes |
| `?` | Open keyboard shortcuts help modal |

