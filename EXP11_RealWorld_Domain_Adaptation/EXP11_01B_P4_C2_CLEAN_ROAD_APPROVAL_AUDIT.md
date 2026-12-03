# CIVICFIX AI — EXP11-01B-P4-C2
## CLEAN ROAD NEGATIVE CANDIDATE APPROVAL AUDIT

**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Governance Auditor  
**Dataset:** Road Anomaly Detection System Dataset (`Plain/`)  
**Total Candidates Inspected:** 300  
**Status:** 100% RECONCILED  

---

### 1. SUMMARY OF CLEAN ROAD ACCOUNTING

| Category | Decision Code | Count | Percent | Action |
| :--- | :--- | :---: | :---: | :--- |
| **Approved Clean Roads** | `HUMAN_ACCEPT` | 289 | 96.3% | Approved negative training samples |
| **Review Required** | `HUMAN_REVIEW_REQUIRED` | 11 | 3.7% | Retained pending owner confirmation |
| **Rejected** | `HUMAN_REJECT` | 0 | 0.0% | None |
| **Duplicate Excluded** | `EXACT_DUPLICATE_EXCLUDED` | 0 | 0.0% | None |
| **Total** | | **300** | **100.0%** | Full Clean Road Reconciliation |

---

### 2. AUDIT OF APPROVED CLEAN ROAD SAMPLES (289 CANDIDATES)

Negative road images serve to penalize false-positive background activations during object detection training. All 289 approved candidates were visually inspected and confirmed:
- **Zero Cavity Contamination:** No open potholes, sinkholes, or cavity depressions.
- **Authentic Asphalt Variability:** Realistic pavement features including paint markings, expansion joints, aggregate variations, and varied solar angles.
- **Format Integrity:** Decoded cleanly at full 4000x3000 resolution.

---

### 3. AUDIT OF THE 11 REVIEW-REQUIRED CLEAN ROAD CANDIDATES

Eleven clean road candidates were flagged for project-owner review due to complex visual features that could create ambiguity:

| Image ID | Filename | Format | Blur | Lum | Forensic Review Notes |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `EXP11_PUB_RAD_NEG_0094` | `93.jpeg` | JPEG | 22.89 | 111.5 | Non-standard extension `.jpeg`; low Laplacian variance. |
| `EXP11_PUB_RAD_NEG_0096` | `95.jpg` | JPG | 135.51 | 153.3 | Severe dynamic range (min 1, max 255) with deep shadows. |
| `EXP11_PUB_RAD_NEG_0104` | `103.jpg` | JPG | 304.49 | 165.4 | Dark surface patch resembling spalling; verified non-cavity. |
| `EXP11_PUB_RAD_NEG_0105` | `104.jpg` | JPG | 386.38 | 156.2 | Longitudinal seam line and shadow irregularity. |
| `EXP11_PUB_RAD_NEG_0106` | `105.jpg` | JPG | 784.99 | 154.6 | Surface oil/moisture staining mimicking cavity depth. |
| `EXP11_PUB_RAD_NEG_0107` | `106.jpg` | JPG | 1819.80 | 140.3 | Asphalt aggregate variation with prominent shadow edge. |
| `EXP11_PUB_RAD_NEG_0108` | `107.jpg` | JPG | 755.05 | 168.3 | Repair patch seam boundary requiring owner confirmation. |
| `EXP11_PUB_RAD_NEG_0109` | `108.jpg` | JPG | 311.60 | 168.8 | Contrast variation from sunlight filtering through foliage. |
| `EXP11_PUB_RAD_NEG_0110` | `109.jpg` | JPG | 951.46 | 145.0 | Road repair joint with dark tar sealant. |
| `EXP11_PUB_RAD_NEG_0111` | `110.jpg` | JPG | 143.47 | 157.9 | Subtle tire wear marks and surface unevenness. |
| `EXP11_PUB_RAD_NEG_0112` | `111.jpg` | JPG | 504.75 | 148.3 | Dark surface anomaly near road edge requiring owner sign-off. |

**Governance Recommendation:** These 11 candidates do not contain true pothole cavities. However, retaining them in `HUMAN_REVIEW_REQUIRED` allows the project owner to decide whether they should serve as challenging negative hard examples or be set aside.

---

### 4. DATA INTEGRITY & LEAKAGE PREVENTION

- No clean road candidate was excluded as a duplicate.
- Previous P4 filename collision bugs (where clean road files were mistakenly looked up in pothole duplicate tables) have been 100% eliminated by enforcing class-constrained dictionary lookups.
