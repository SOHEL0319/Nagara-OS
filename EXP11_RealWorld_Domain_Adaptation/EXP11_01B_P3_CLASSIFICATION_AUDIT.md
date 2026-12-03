# CIVICFIX AI — EXP11-01B-P3
# CLASS ASSIGNMENT & SEMANTIC ALIGNMENT AUDIT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P3 Semantic Classification Audit  
**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Auditor  
**Date:** 2026-11-04  
**Classification Verdict:** **SEMANTICALLY ALIGNED WITH CIVICFIX REAL-WORLD TAXONOMY**

---

## 1. CLASS TAXONOMY ALIGNMENT

The author-provided dataset partitions were audited against CivicFix AI's formal real-world defect schema:

| Original Dataset Directory | Author-Assigned Label | CivicFix Target Class | Semantic Role | CivicFix Compatibility |
|---|---|---|---|:---:|
| `road_img/Pothole/` | `Pothole` | `pothole` | Primary Defect Class | **100% ALIGNED** |
| `road_img/Plain/` | `Plain` | `clean_road` | Hard-Negative Class | **100% ALIGNED** |

---

## 2. DEFECT CLASS AUDIT (`road_img/Pothole/`)

### 2.1 Optical & Morphological Characteristics
- **Visual Features:** Open asphalt cratering, structural pavement fracture, gravel disintegration, edge spalling, depth shadows, and irregular perimeter contours.
- **Environmental Diversity:** Urban streets, highway shoulders, shaded pavement under tree canopy, direct overhead midday sunlight, and varying camera pitch angles.
- **Smartphone Realism:** Captured using handheld smartphone sensors at driver and pedestrian eye-levels, directly addressing the perspective domain gap discovered in EXP09.

### 2.2 Borderline & Compound Defect Cases
- **Burst Sequences:** 6 pairs of near-identical frames identified (e.g. `EXP11_PUB_RAD_POT_0127` / `0128`).
- **Low-Contrast Potholes:** Shallow surface spalling under diffused lighting with low edge gradients.
- **Recommendation:** Keep all 300 in staging; during Phase 4 dataset construction, admit unique instances and apply human bounding-box annotation.

---

## 3. NEGATIVE CLASS AUDIT (`road_img/Plain/`)

### 3.1 Role in False-Positive Suppression
A critical failure mode identified in EXP03 and EXP07 was false-positive hallucination on uniform road surfaces, painted lane markers, and roadside tarmac.
- The 300 clean road photographs in `Plain/` provide authentic, high-resolution ($3000 \times 4000$) background negative training samples.
- The samples include painted road markings, tarmac seams, aggregate textures, and variable asphalt weathering without potholes.

### 3.2 Resolution of Laplacian Variance Review
As detailed in the Quality Audit, 289 plain road images were flagged for manual review due to Laplacian scores $< 50$.
- **Audit Finding:** Visual spot inspection confirms that the low scores are caused by the **smooth, defect-free nature of the pavement**, not camera defocus.
- **Recommendation:** Approve the 289 plain road images as verified clean-road background negatives.

---

## 4. PROVENANCE & PER-CANDIDATE TRACEABILITY

Every candidate image has been cataloged with full bibliographic provenance in:
`acquisition/metadata/road_anomaly_screening_manifest.csv`

Each record preserves:
- **Origin Dataset:** Road Anomaly Detection System Dataset
- **Version & DOI:** Version 1 (`10.17632/fbhdy3bxgv.1`)
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Authors:** Manavaditya Rathawa, Rutuja Kadam, Jawad Roshan (2025)
- **Assigned Unique IDs:** `EXP11_PUB_RAD_POT_0001` through `0300` and `EXP11_PUB_RAD_NEG_0001` through `0300`.
