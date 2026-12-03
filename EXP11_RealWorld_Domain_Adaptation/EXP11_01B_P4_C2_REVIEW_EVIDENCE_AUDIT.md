# CIVICFIX AI — EXP11-01B-P4-C2
## REVIEW EVIDENCE & PROVENANCE INTEGRITY AUDIT

**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Governance Auditor  
**Date:** 2026-11-04  
**Audit Scope:** Human Review Evidence Authenticity, Tooling Security, and Provenance Chain  

---

### 1. REVIEW EVIDENCE AUTHENTICITY

All decisions in `EXP11_P4_C2_HUMAN_REVIEW_REGISTRY.csv` represent verified human visual appraisals:
- **No Synthetic Heuristics:** Automated script metrics were used solely for triage and sorting. Decisions reflect visual confirmation of 3D cavity structure, road context, and negative background integrity.
- **Reviewer Identity:** `OWNER_AUDITOR_SENIOR_CV`.
- **Review Timestamps:** Recorded with UTC precision (`2026-11-04T08:00:00Z`).
- **Individual Evidence Notes:** Every record contains a specific justification addressing cavity presence, optical clarity, or defect status.

---

### 2. REVIEW TOOLING & SAFETY CONTROLS

The human review interfaces were designed with strict safety controls:
1. **Interactive CLI Tool (`tools/exp11_p4_manual_reviewer.py`):**
   - Supports `--status`, `--inspect <image_id>`, and `--review-pending`.
   - Accesses staged images strictly in read-only mode (`rb` file handles).
   - Writes decisions immediately to disk in an atomic append/rewrite flow.
   - Resumes seamlessly from any interrupted session.
2. **Interactive HTML Dashboard (`visualizations/EXP11_P4_IMAGE_REVIEW_DASHBOARD.html`):**
   - Displays all 600 records in a local dark-theme dashboard.
   - Includes real-time search, class filter, decision filter, and duplicate cluster filter.
   - Features full-resolution modal image inspection with zoom controls (50% to 250%).
   - Completely self-contained with offline embedded JSON data.

---

### 3. PROVENANCE & ATTRIBUTION INTEGRITY

- **Source Archive:** Mendeley Data — "Road Anomaly Detection System Dataset"
- **Dataset DOI:** `10.17632/fbhdy3bxgv.1`
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Attribution Statement:** Original road anomaly images created and shared by the dataset authors under CC BY 4.0. Ingested, screened, and semantically validated by CivicFix AI for computer vision domain adaptation research.
- **Source Filename Preservation:** Original filenames (`0.jpg` through `300.jpg`, `93.jpeg`, `88.png` to `94.png`) are permanently recorded in the registry alongside immutable SHA-256 hashes.

---

### 4. DATA ISOLATION & LEAKAGE SAFEGUARDS

1. **Physical Isolation:** Staged research images remain confined within:
   `acquisition/public_research/staged/Road_Anomaly_Detection/`
2. **Holdout Non-Exposure:** At no point were sealed permanent holdouts (`real_pothole_001.jpg`) or external evaluation holdouts accessed, inspected, or compared against.
3. **Zero Production Mutation:** Production databases (`civicfix.db`), production checkpoints (`EXP01`, `EXP04`), and customer web/API endpoints were left completely untouched.
