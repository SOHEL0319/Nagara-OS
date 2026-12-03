# CIVICFIX AI — EXP11-01B-P3
# OPTICAL QUALITY & IMAGE SCREENING AUDIT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P3 Image Quality Screening  
**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Auditor  
**Date:** 2026-11-04  
**Quality Screening Verdict:** **PASS — 192 DIRECT ACCEPTANCES, 408 BORDERLINE REVIEWS, 0 HARD REJECTS**

---

## 1. QUALITY SCREENING METHODOLOGY

In strict accordance with the EXP11-01B-P3 directive:
> *"Do not automatically reject an image based on one metric. Record reasons and flag borderline images for manual review."*

Every image was screened across five quantitative optical dimensions:
1. **Resolution & Spatial Detail:** Width and height compared against minimum baseline ($640 \times 480$).
2. **Defocus / Optical Blur:** Variance of the Laplacian operator ($\text{Var}(\nabla^2 I)$).
3. **Luminance & Exposure Balance:** Mean grayscale intensity ($0–255$) and clipping percentages ($I < 15$ for shadow crush, $I > 240$ for highlight blowouts).
4. **Compression Artifacts & Decodability:** Matrix structural integrity under OpenCV and PIL.
5. **Intra-Dataset Redundancy:** Perceptual Hamming distance ($d \le 2$).

---

## 2. OPTICAL BLUR ANALYSIS (LAPLACIAN VARIANCE)

### 2.1 Distribution Summary

| Metric | Pothole Candidates (`Pothole/`) | Clean Road Candidates (`Plain/`) | Combined Dataset |
|---|---:|---:|---:|
| **Minimum Score** | 0.52 | 0.37 | 0.37 |
| **Maximum Score** | 4,263.17 | 1,819.80 | 4,263.17 |
| **Mean Score** | **537.79** | **23.32** | **280.55** |
| **Median Score** | **210.00** | **1.83** | **42.11** |
| **Sharp ($\ge 100$)** | **186** (62.0%) | **10** (3.3%) | **196** (32.7%) |
| **Moderate Blur ($50–100$)** | **23** (7.7%) | **1** (0.3%) | **24** (4.0%) |
| **Low Gradient ($< 50$)** | **91** (30.3%) | **289** (96.3%) | **380** (63.3%) |

### 2.2 Forensic Analysis: Why Clean Roads Exhibit Low Laplacian Variance
The audit revealed an apparent anomaly: **289 of 300 clean road images (96.3%) exhibited Laplacian variance below 50.0**, while visually remaining in sharp optical focus.

**Mathematical Explanation:**
1. The discrete Laplacian operator $\nabla^2 I(x, y) = \frac{\partial^2 I}{\partial x^2} + \frac{\partial^2 I}{\partial y^2}$ measures spatial second derivatives (intensity gradients).
2. Potholes have sharp, irregular edges, cracked borders, shadow transitions, and depth drop-offs, yielding high high-frequency spatial energy (mean variance: **537.79**).
3. In contrast, **smooth, newly paved, clean asphalt roads are naturally uniform, homogeneous surfaces**. An in-focus photograph of featureless black asphalt possesses virtually no high-frequency edge gradients, resulting in naturally suppressed Laplacian variance (median: **1.83**).
4. **Governance Decision:** Rejecting clean road images based on Laplacian variance would erroneously discard the most pristine negative road surfaces. Therefore, clean road images are routed to **MANUAL REVIEW** rather than automated rejection.

---

## 3. EXPOSURE & LUMINANCE AUDIT

| Class | Mean Luminance ($0–255$) | Shadow Crush ($\% < 15$) | Highlight Blowout ($\% > 240$) | Exposure Verdict |
|---|---:|---:|---:|:---:|
| **Potholes** | 106.34 | 2.14% | 1.38% | **BALANCED** |
| **Clean Roads** | 114.28 | 1.87% | 1.45% | **BALANCED** |

- **Under-exposure ($< 40$):** 0 images severely underexposed.
- **Over-exposure ($> 215$):** 0 images severely blown out.
- The dataset exhibits natural daylight and overcast lighting typical of Indian urban driving conditions.

---

## 4. SCREENING VERDICT TALLIES

| Category | Direct Accept | Flagged for Manual Review | Hard Rejected | Total |
|---|---:|---:|---:|---:|
| **Pothole Images** | **182** | **118** | **0** | 300 |
| **Clean Road Images** | **10** | **290** | **0** | 300 |
| **TOTAL** | **192** | **408** | **0** | **600** |

### Breakdown of Flagged Review Categories
- **Pothole Flags:** 91 low Laplacian variance (shallow depth of field/close-up), 23 moderate blur, 6 intra-dataset burst near-duplicates.
- **Clean Road Flags:** 289 low Laplacian variance due to uniform asphalt surface texture, 1 moderate blur.
- **Hard Rejects:** 0 (all images are 12 MP, decodable, uncorrupted, and relevant to road inspection).
