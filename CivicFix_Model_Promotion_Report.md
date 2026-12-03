# CivicFix AI — Model Promotion Recommendation & Regression Report
**Document ID:** `PROMOTION-REPORT-2026-10-04`  
**Evaluation Target:** Dual Benchmark & Clean Validation Distribution (`CivicFix_EXP03_Clean`, 249 images, 308 objects)  
**Hardware Environment:** NVIDIA GeForce RTX 4050 Laptop GPU (CUDA 12.8, PyTorch 2.11)  
**Author:** Antigravity AI Systems & Vision Engineering Team  
**Status:** **OFFICIAL VERDICT: EXP05 REJECTED — EXP04 RETAINED AS PRODUCTION MODEL**  

---

## 1. Executive Summary & Verdict

In accordance with the **Strict Model Promotion Safety Policy**, candidate model **CivicFix_Enhanced_EXP05** was subjected to controlled post-training validation and head-to-head empirical regression testing against the active production baseline **CivicFix_Enhanced_EXP04_Transfer**.

### Official Verdict:
- **Current Production Model:** `CivicFix_Enhanced_EXP04_Transfer/weights/best.pt`
- **Candidate Tested:** `CivicFix_Enhanced_EXP05/weights/best.pt`
- **Promotion Decision:** **REJECTED**
- **Action Taken:** `CivicFix_Enhanced_EXP04_Transfer` is **strictly retained as the active production model**. EXP04 was not overwritten, deleted, or modified. Zero unauthorized model replacements were executed.

---

## 2. Quantitative Metric Comparison (3-Way Controlled Benchmark)

Evaluated under identical validation data (`C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\val`, 249 images, 308 ground truth objects):

| Metric | EXP03 (Scratch) | EXP04 (V1 Transfer - Production) | EXP05 (Error-Tuned Candidate) | Net Delta (EXP05 vs EXP04) | Promotion Target Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Overall mAP50** | 0.5474 | **0.5507** | 0.5155 | **-0.0352** (-3.52%) | ❌ FAILED (Regressed) |
| **Overall Recall** | 0.5485 | **0.5223** | 0.4643 | **-0.0580** (-5.80%) | ❌ FAILED (Regressed) |
| **Overall Precision** | 0.5801 | 0.6158 | **0.6615** | **+0.0457** (+4.57%) | ✅ PASSED (Improved) |
| **Overall F1-Score** | 0.5638 | **0.5652** | 0.5456 | **-0.0196** (-1.96%) | ❌ FAILED (Regressed) |
| **Overall mAP50-95** | 0.2855 | **0.2871** | 0.2699 | **-0.0172** (-1.72%) | ❌ FAILED (Regressed) |
| **Pothole Recall** | 0.4184 | **0.4464** | 0.3571 | **-0.0893** (-8.93%) | ❌ FAILED (Severe Regression) |
| **Pothole mAP50** | 0.4480 | **0.4745** | 0.4353 | **-0.0392** (-3.92%) | ❌ FAILED (Regressed) |
| **Pothole Precision** | 0.5716 | 0.6317 | **0.7046** | **+0.0729** (+7.29%) | ✅ PASSED (Improved) |
| **Garbage Recall** | 0.6786 | **0.5982** | 0.5714 | **-0.0268** (-2.68%) | ❌ FAILED (Regressed) |
| **Garbage mAP50** | 0.6467 | **0.6270** | 0.5956 | **-0.0314** (-3.14%) | ❌ FAILED (Regressed) |
| **Garbage Precision** | 0.5886 | 0.5999 | **0.6184** | **+0.0185** (+1.85%) | ✅ PASSED (Improved) |
| **Inference Latency** | 8.4 ms | **16.9 ms** | 15.7 ms | -1.2 ms | ✅ PASSED |
| **Peak VRAM (MB)** | 264.0 MB | **282.2 MB** | 264.0 MB | -18.2 MB | ✅ PASSED |

---

## 3. Head-to-Head Empirical Regression Test Results

Direct evaluation across all 249 validation images at operational threshold $\text{conf} = 0.25$ (`reports/CivicFix_regression_test_results.json`):

| Evaluation Dimension | Production (EXP04) | Candidate (EXP05) | Impact on Municipal Safety |
| :--- | :---: | :---: | :--- |
| **Pothole True Positives** | **81** | 72 | **Regression:** EXP05 missed 9 confirmed road cavities |
| **Pothole False Negatives (Missed)** | **115** | 124 | **Regression:** Miss rate increased by +7.8% |
| **Small Pothole Recall ($A < 0.02$)** | **45/100 (45.0%)** | 35/100 (35.0%) | **Severe Regression:** Missed 10 additional small road defects |
| **Wide Pothole Recall ($w/h \ge 2.0$)** | **9/40 (22.5%)** | 5/40 (12.5%) | **Severe Regression:** Missed nearly half of elongated craters |
| **Garbage Overflow True Positives** | **68** | 62 | **Regression:** Missed 6 additional municipal refuse piles |
| **False Positives (Total)** | 115 | **94** | **Improvement:** Reduced false alarms on background textures |
| **Duplicate Predictions** | 46 | **28** | **Improvement:** Tighter multi-box suppression |

---

## 4. Root-Cause Analysis: Why EXP05 Regressed on Recall

1. **Over-Penalization of Marginal Coordinates:**
   In EXP05, loss weights were adjusted to `box=8.0` and `cls=0.65` to force tighter localization and overcome under-confident detections. While this successfully purged background noise (raising precision to $70.46\%$ on potholes and reducing total false alarms from 115 to 94), it inadvertently caused the network to penalize ambiguous, low-contrast pavement depressions.
2. **Impact on Small and Wide Potholes:**
   - Small cavities ($A < 0.02$) lost sufficient gradient signal, dropping recall from $45.0\%$ down to $35.0\%$.
   - Wide, irregular road breaches ($w/h \ge 2.0$) dropped recall from $22.5\%$ down to $12.5\%$.
3. **Municipal Priority Alignment:**
   In municipal infrastructure maintenance:
   $$\text{Cost of False Positive (Unnecessary Inspection)} \ll \text{Cost of False Negative (Unrepaired Road Hazard)}$$
   A missed crater causes vehicle rim punctures, cyclist accidents, and structural asphalt deterioration. Our two-tier software architecture already possesses a dedicated **Reliability Engine** (`HIGH_CONFIDENCE`, `MEDIUM_CONFIDENCE`, `LOW_CONFIDENCE`, `UNCERTAIN`) that safely flags marginal detections to inspectors without dropping them. Sacrificing 9% of pothole recall for marginal precision gains is unacceptable for public safety.

---

## 5. Deployment Decision & Operational Posture

1. **EXP04 Retained in Production:**
   `C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt` remains the active production model loaded by `core/detector.py` and served by `civicfix_service/api.py`.
2. **EXP05 Preserved as Research Artifact:**
   `C:\CivicFix_AI\models\CivicFix_Enhanced_EXP05` is preserved intact with full logs, weights (`best.pt`, `last.pt`), and curves for future multi-resolution ($imgsz=800$) or architectural ($YOLO26s$) iterations.
3. **Production Stability Confirmed:**
   All 12 automated regression and system tests continue to pass (100% OK) under EXP04.
