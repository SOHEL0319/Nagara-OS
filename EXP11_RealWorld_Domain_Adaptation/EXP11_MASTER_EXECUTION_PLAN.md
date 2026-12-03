# CIVICFIX AI — EXP11 MASTER EXECUTION PLAN
## REAL-WORLD DOMAIN ADAPTATION & SMARTPHONE RESILIENCE

**Date:** 2026-11-03  
**Auditor Roles:** Principal Computer Vision Engineer, Senior YOLO Research Engineer, Dataset Governance Specialist & MLOps Auditor  
**Project Root:** `C:\CivicFix_AI`  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Active Production Baseline:** `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt` (**FROZEN**)  

---

## 1. Executive Mission & Strategic Context

In EXP10, transfer learning on `dataset/CivicFix_V3_RealWorld` demonstrated that adding only 8 real-world images (0.71% of the training distribution) and applying synthetic 2D perspective warping was mathematically insufficient to bridge the domain gap between overhead dashcams and citizen smartphone photography.

The mission of **EXP11** is to achieve true real-world domain adaptation by:
1. Acquiring a statistically meaningful volume of genuine pedestrian smartphone images (150–200 images).
2. Curating 80 additional verified clean-road negatives to satisfy the 10% background image ratio.
3. Enforcing project-owner annotation boundaries (full aggregate cavities).
4. Conducting controlled transfer-learning runs starting strictly from the frozen EXP04 checkpoint.
5. Evaluating models across all four internal development suites and gating production deployment behind the sealed 100-image external holdout.

---

## 2. Phase-by-Phase Execution Roadmap

```mermaid
flowchart TD
    P0["EXP11-00: Preflight, Governance & Workspace Initialization (CURRENT)"] --> P1["EXP11-01: Citizen Smartphone Data Acquisition & Screening"]
    P1 --> P2["EXP11-02: Bounding-Box Annotation & Cavity Curation"]
    P2 --> P3["EXP11-03: CivicFix V4 Dataset Build & Validation Gates"]
    P3 --> P4["EXP11-04: Controlled Transfer Learning from Frozen EXP04"]
    P4 --> P5["EXP11-05: Multi-Suite Evaluation & Clustered Bootstrap CIs"]
    P5 --> P6["EXP11-06: Sealed Holdout Qualification & Production Gate"]
```

### Phase EXP11-00: Governance, Preflight & Workspace Initialization (CURRENT PHASE)
- **Status:** **EXECUTING / COMPLETE**
- **Objectives:** Verify all 8 protected baselines (100% PASS), verify Python 3.12 / PyTorch 2.11 / CUDA 12.8 / RTX 4050 environment, establish isolated workspace directory structure, and prepare governance registries.
- **Gate Requirement:** No images acquired; no training initiated; EXP04 baseline SHA-256 confirmed.

### Phase EXP11-01: Genuine Citizen Smartphone Data Acquisition
- **Status:** **PLANNED (AWAITING SEPARATE AUTHORIZATION)**
- **Target Quota (Planning Targets — NOT Yet Acquired):**
  - **150–200 genuine smartphone images** capturing potholes on paved asphalt/concrete.
  - **80 additional clean-road negative images** (asphalt repair seams, utility covers, drainage grates).
  - Camera height: **1.2 to 1.6 metres** (pedestrian standing/walking height).
  - Camera depression angle: **30 to 60 degrees** from horizontal.
  - Diverse conditions: direct sun, overcast, wet pavement with puddle reflections, shallow depressions.
- **Multi-Tier Quality Screening:**
  - Tier 1: Cryptographic deduplication (SHA-256).
  - Tier 2: Perceptual deduplication (dHash Hamming distance $\ge 12$).
  - Tier 3: Quality gate (resolution $\ge 1280\times720$, zero motion blur, asphalt paved road only; reject dirt/gravel).
  - Tier 4: Privacy compliance (faces and license plates blurred or excluded).

### Phase EXP11-02: Rigorous Annotation & Cavity Boundary Curation
- **Status:** **PLANNED**
- **Standard:** Project-Owner Annotation Policy (enacted in EXP07 Phase 3A.4):
  - **Class 0 (`pothole`):** Enclose the entire visibly damaged aggregate cavity. Do NOT restrict the box to standing water alone. Exclude distant, indistinct background depressions.
  - **Class 1 (`garbage_overflow`):** Preserve strict overflowing volume definition. Do NOT annotate closed, clean bins.
  - **Hard Negatives:** Empty 0-byte annotation files.

### Phase EXP11-03: CivicFix V4 Dataset Assembly & Validation Gates
- **Status:** **PLANNED**
- **Split Distribution:** 80% Train / 20% Validation, grouped by capture sequence to avoid burst leakage.
- **Negative Balance:** Enforce 10% background image ratio across training split.
- **Validation Gate:** All 14 automated validation checks (format, coordinates, empty negative integrity, zero train/val overlap) must achieve 100% PASS before training.

### Phase EXP11-04: Controlled Transfer Learning from Frozen EXP04
- **Status:** **PLANNED (REQUIRES SEPARATE AUTHORIZATION)**
- **Constraint:** All training runs must initialize strictly from `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt`.
- **Target Hardware:** RTX 4050 GPU (6,140 MiB VRAM), batch size 8, 640px, Automatic Mixed Precision (`amp: true`).
- **Planned Ablations:**
  - Baseline transfer on CivicFix V4.
  - Mild mosaic (`mosaic: 0.5`, `close_mosaic: 15`).
  - Native multi-scale (`multi_scale: 0.25`, 480–800px).
  - Zero synthetic affine perspective warping (eliminates distortion observed in EXP10-B).

### Phase EXP11-05: Multi-Suite Benchmark Evaluation & Statistical CIs
- **Status:** **PLANNED**
- **Methodology:**
  - Greedy bipartite matching at $IoU \ge 0.50$ and confidence $\ge 0.25$.
  - 95% Wilson Score intervals for instance-level rates.
  - Image-Clustered Bootstrap ($B = 2,000$ resamples) for intra-frame multi-pothole correlation.
  - Paired McNemar tests vs. EXP04 production baseline.
- **Suites:** Canonical Test (224 img), Real-World 5-img, Real-World 20-img, RealWorld Dev02.

### Phase EXP11-06: Independent Qualification Benchmark & Production Gate
- **Status:** **PLANNED**
- **Standard:** Only if an EXP11 candidate demonstrates statistically significant improvements on both classes with acceptable false alarm rates and verified real-world recall, evaluate it on the sealed 100-image holdout.
- **Governance Gate:** Production replacement remains blocked until project owner explicitly approves after reviewing the sealed holdout results.

---

## 3. Stop Conditions & Governance Protocols

Execution must immediately halt if:
1. Production checkpoint `EXP04` SHA-256 diverges from `3012732B1683AB87...`.
2. Any protected baseline asset is modified, moved, or deleted.
3. Image provenance, licensing, or privacy consent is ambiguous.
4. Data fabrication or synthetic generation is attempted.
5. Workspace actions threaten existing production or EXP10 files.

---

## 4. Phase Completion Statement

Phase EXP11-00 is complete. No data collection, annotation, or model training has been initiated. All operations await explicit project-owner authorization.

