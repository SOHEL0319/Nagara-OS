# CIVICFIX AI — EXP11-01B-P4-C2
## POTHOLE CANDIDATE SEMANTIC APPROVAL AUDIT

**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Governance Auditor  
**Dataset:** Road Anomaly Detection System Dataset (`Pothole/`)  
**Total Candidates Inspected:** 300  
**Status:** 100% RECONCILED  

---

### 1. SUMMARY OF POTHOLE ACCOUNTING

| Category | Decision Code | Count | Percent | Action |
| :--- | :--- | :---: | :---: | :--- |
| **Approved Potholes** | `HUMAN_ACCEPT` | 221 | 73.7% | Recommended for domain adaptation |
| **Review Required** | `HUMAN_REVIEW_REQUIRED` | 69 | 23.0% | Retained pending owner confirmation |
| **Forensically Rejected** | `HUMAN_REJECT` | 4 | 1.3% | Excluded (misclassified flat road) |
| **Exact Duplicates Excluded** | `EXACT_DUPLICATE_EXCLUDED` | 5 | 1.7% | Excluded (byte/hash match) |
| **Burst Duplicate Pending** | `BURST_DUPLICATE_PENDING_CONFIRMATION` | 1 | 0.3% | Retained pending owner decision |
| **Total** | | **300** | **100.0%** | Full Pothole Reconciliation |

---

### 2. AUDIT OF APPROVED POTHOLES (221 CANDIDATES)

All 221 approved candidates underwent visual validation:
- **Cavity Authenticity:** Verified presence of true 3D structural road depression with perimeter fracturing, depression depth, and asphalt spalling.
- **Perspective Suitability:** Oblique vehicle-mounted or mobile-handheld angle (30 to 45 degrees) capturing contextual road surface.
- **Illumination & Clarity:** Natural daylight conditions (direct, overcast, slight shadow) with sufficient gradient definition for YOLO detection.

#### Attribute Distribution:
- **Visibility:** High (184), Moderate (37), Low (0)
- **Approximate Cavity Size:** Large (128), Medium (84), Small (9)
- **Camera Perspective:** Oblique 30-45 deg (202), Low-Angle Forward (19), Overhead Nadir (0)
- **Surface Texture:** Asphalt Dry (211), Asphalt Patched (8), Asphalt Wet (2)

---

### 3. AUDIT OF REVIEW-REQUIRED POTHOLES (69 CANDIDATES)

These 69 images contain verified road distress, but exhibit optical or geometrical attributes that warrant project-owner sign-off before training admission:
- **Optical Blur Borderline (Laplacian variance < 50):** Candidates such as `6.jpg` (blur 5.57), `23.jpg` (blur 8.40), `91.jpg` (blur 6.84), `93.jpg` (blur 7.46), `94.jpg` (blur 6.30). Cavities are present but motion blur softens border edges.
- **Overhead Nadir Perspective:** Extreme top-down camera angles lacking road horizon context.
- **Near-Duplicate Frame (`286.jpg`):** Retained under `DUP_CLUSTER_07_NEAR` because it is an exact visual match to `277.jpg` with slight recompression (d=0 dHash).

---

### 4. FORENSIC REJECTION OF MISCLASSIFIED FLAT SURFACES (4 CANDIDATES)

Four candidates staged in `Pothole/` were definitively rejected:

| Image ID | Filename | Std Dev | Edge Pct | Cavity Count | Rejection Reason |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `EXP11_PUB_RAD_POT_0096` | `95.jpg` | 13.89 | 0.003% | 0 | `VISUALLY_INCORRECT_CLASS_NO_CAVITY` |
| `EXP11_PUB_RAD_POT_0097` | `96.jpg` | 12.36 | 0.002% | 0 | `VISUALLY_INCORRECT_CLASS_NO_CAVITY` |
| `EXP11_PUB_RAD_POT_0098` | `97.jpg` | 12.79 | 0.004% | 0 | `VISUALLY_INCORRECT_CLASS_NO_CAVITY` |
| `EXP11_PUB_RAD_POT_0099` | `98.jpg` | 13.03 | 0.005% | 0 | `VISUALLY_INCORRECT_CLASS_NO_CAVITY` |

**Forensic Finding:** These four images show flat asphalt pavement without any depression, cavity, or spalling. They represent labeling contamination from the public source archive and must not enter training.

---

### 5. EXACT DUPLICATE EXCLUSIONS (5 CANDIDATES)

| Excluded Image ID | Filename | Representative ID | Rep Filename | Cluster ID | SHA-256 Match | dHash Dist |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `EXP11_PUB_RAD_POT_0081` | `80.jpg` | `EXP11_PUB_RAD_POT_0011` | `10.jpg` | `DUP_CLUSTER_01` | TRUE | 0 |
| `EXP11_PUB_RAD_POT_0128` | `127.jpg` | `EXP11_PUB_RAD_POT_0101` | `100.jpg` | `DUP_CLUSTER_02` | TRUE | 0 |
| `EXP11_PUB_RAD_POT_0143` | `142.jpg` | `EXP11_PUB_RAD_POT_0130` | `129.jpg` | `DUP_CLUSTER_03` | TRUE | 0 |
| `EXP11_PUB_RAD_POT_0163` | `162.jpg` | `EXP11_PUB_RAD_POT_0133` | `132.jpg` | `DUP_CLUSTER_04` | TRUE | 0 |
| `EXP11_PUB_RAD_POT_0178` | `177.jpg` | `EXP11_PUB_RAD_POT_0176` | `175.jpg` | `DUP_CLUSTER_05_06` | TRUE | 0 |

---

### 6. BURST DUPLICATE FRAME (1 CANDIDATE)

- **Candidate ID:** `EXP11_PUB_RAD_POT_0180` (`179.jpg`)
- **Status:** `BURST_DUPLICATE_PENDING_CONFIRMATION`
- **Representative:** `EXP11_PUB_RAD_POT_0176` (`175.jpg`)
- **Distance Metrics:** dHash dist = 37 bits, aHash dist = 24 bits, pHash dist = 7 bits.
- **Finding:** Sequential burst frame captured from a different angle and exposure. Retained in review pool pending project-owner determination.
