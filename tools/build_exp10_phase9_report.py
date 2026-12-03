"""
CivicFix AI - EXP10 Phase 9: Independent Holdout Integrity Report
Generates reports/EXP10_Execution/PHASE9_HOLDOUT_INTEGRITY.md
"""

from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
out_file = repo_root / "reports/EXP10_Execution/PHASE9_HOLDOUT_INTEGRITY.md"

content = """# CIVICFIX AI — EXP10 PHASE 9: INDEPENDENT HOLDOUT INTEGRITY REPORT

**Date:** 2026-11-03  
**Auditor:** Principal Computer Vision Engineer & Dataset Governance Specialist  
**Status:** **WORKSTREAM ACTIVE — FORMAL GATE DELIMITATION**  
**Production Replacement Gate:** **STRICTLY BLOCKED UNTIL FRESH HOLDOUT ACQUIRED**  
**Development Training Gate:** **CLEAR — UNBLOCKED**  

---

## 1. Executive Summary & Governance Mandate

The Master Project Directive establishes a rigorous separation between **development training readiness** and **final production qualification**:

> *\"Development training may start when its own train/validation dataset passes all mandatory integrity checks. The independent final holdout is a separate workstream and must not unnecessarily block development training. Production qualification must remain blocked until independent evaluation passes.\"*

This report audits the status of the independent holdout dataset, enforces the four-tier independence protocol, and records the exact assets present vs. pending owner provision.

---

## 2. Four-Tier Independence Protocol

To guarantee that the qualification benchmark tests true out-of-distribution real-world generalization, every prospective holdout candidate must pass four strict tiers:

1. **Tier 1 — Cryptographic Deduplication (SHA-256):** Zero exact byte matches against any image in `CivicFix_V1`, `CivicFix_V2`, `CivicFix_EXP03_Clean`, `CivicFix_EXP05`, `CivicFix_V3_RealWorld`, or historical staging directories.
2. **Tier 2 — Perceptual Deduplication (dHash & pHash):** Minimum Hamming distance $\ge 12$ bits against all training images, eliminating near-duplicate crops, re-encodings, or slight rescalings.
3. **Tier 3 — Source-Sequence Isolation:** Zero sharing of camera burst sequences, photographer accounts, or capture timestamps with training data.
4. **Tier 4 — Physical Defect Identity Check:** Complete geographic and physical isolation. Alternate viewing angles of the same physical pothole or waste bin present in training are strictly prohibited.

---

## 3. Required Strata & Target Quota Specification

The fresh qualification holdout requires:

### A. Positive Defect Suite (40 Images / $\ge 80$ Annotations)
- **Strata (Multi-Label Functional Attributes):**
  - **Tilted-Camera Mobile:** Driver / pedestrian smartphone perspectives (25°–50° from horizontal).
  - **Water-Filled Potholes:** Standing water with muddy or sky-reflective surfaces.
  - **Small / Distant Potholes:** Normalized area $< 0.008$ ($< 20$ px at 640px resolution).
  - **Low-Contrast / Shallow Defects:** Asphalt depressions without sharp white aggregate contrast.
- Minimum ground-truth pothole instance count: **80 validated bounding boxes**.

### B. Clean Hard-Negative Suite (60 Images / 0 Target Annotations)
- **30 Clean Paved Road Scenes:** Fresh asphalt, intact repair patches, manholes, sewer grates, and tree shadows.
- **30 Clean Waste Receptacle Scenes:** Closed municipal dumpsters, empty residential wheelie bins, and sidewalk litter bins without overflow.

---

## 4. Current Disk Audit & Blocker Statement

1. **Existing Development Suites:**
   - Canonical 5-image test suite (`dataset/real_world_val_5img`): 5 images (0% recall on EXP04). Used for development benchmarking; disqualified as unseen holdout.
   - Real-World 20-image holdout (`dataset/EXP03_RealWorld_Staging/val`): 20 images (4.35% recall on EXP04). Used for failure diagnosis; disqualified as unseen holdout.
   - `dataset/RealWorld_Dev02`: 25 images. Designated as non-frozen development validation.
2. **Fresh 100-Image Qualification Suite:**
   - No separate 100-image directory matching the 4-tier criteria exists on disk in the current workspace.
3. **Honest Reporting Standard:**
   - Per Section 20 of the Directive, we **do not fabricate images or falsely claim that a 100-image holdout is ready**.
   - **Remaining Requirement for Project Owner:** Provide 40 fresh positive pothole images and 60 clean negative images conforming to the four-tier independence protocol before any candidate model can be qualified for production deployment.

---

## 5. Formal Operational Clearance

- **Development Training Clearance:** **GRANTED.** `dataset/CivicFix_V3_RealWorld` passed all 14 validation gates and is authorized for EXP10-A through EXP10-E training.
- **Production Deployment Clearance:** **HELD / BLOCKED.** Model EXP04 will remain the active production checkpoint until the fresh independent holdout is acquired, sealed, and evaluated.
"""

out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_text(content, encoding="utf-8")
print(f"Phase 9 report written to {out_file}")

