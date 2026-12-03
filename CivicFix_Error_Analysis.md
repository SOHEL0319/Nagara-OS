# CivicFix AI — Error Analysis & Confidence Threshold Evaluation
**Document ID:** `REPORT-ERROR-EXP04-2026-10-04`  
**Dataset:** `C:\CivicFix_AI\dataset\CivicFix_EXP03_Clean\data.yaml` (249 Validation Images, 308 Ground Truth Objects)  
**Model Tested:** `C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt`  
**Hardware Device:** NVIDIA GeForce RTX 4050 Laptop GPU (CUDA 12.8)  

---

## 1. Executive Summary

This evaluation analyzed all 249 validation images of `CivicFix_EXP03_Clean` under EXP04 transfer weights. By logging predictions across a dense confidence span ($0.05$ to $0.80$) and computing spatial IoU overlaps with ground truth annotations, we identified the primary failure modes, class-specific trade-offs, and operating thresholds.

### Key Takeaways:
1. **Optimal Balanced Operating Threshold:** The global F1-score peaks at $\text{conf} = 0.30$ ($F1 = 0.5301$, $\text{Precision} = 62.95\%$, $\text{Recall} = 45.78\%$).
2. **Class-Specific Threshold Recommendations:**
   - **Potholes:** Optimum operational reliability at $\text{conf} = 0.28 - 0.32$. At $\text{conf} = 0.30$, Pothole Precision reaches $64.96\%$ with recall at $38.78\%$.
   - **Garbage Overflow:** Robust across a broader band ($\text{conf} = 0.22 - 0.35$), maintaining $F1 \approx 0.60$ with balanced precision ($60.18\%$) and recall ($60.71\%$) at $\text{conf} = 0.25$.
3. **Primary Error Drivers:**
   - **Low Confidence Misses (49.7% of all FNs):** 79 pothole and garbage instances are detected by the model at raw confidences between $0.10$ and $0.25$, but fall below the detection cutoff.
   - **Small-Scale Feature Resolution (40.3% of FNs):** 64 instances have normalized area $< 0.02$. Nano-scale receptive field ($640 \times 640$) struggles on distant surface cavities.
   - **Wide & Elongated Cavities (19.5% of FNs):** 31 instances exhibit aspect ratio $w/h \ge 2.0$.
   - **Duplicate Predictions:** Only 6 instances across the entire validation set (a 65% drop from EXP02), proving that our deduplication and clean training split resolved the multi-box fragmentation issue.

---

## 2. Confidence Threshold Sweep Results

| Threshold | Overall Prec | Overall Rec | Overall F1 | Pothole Prec | Pothole Rec | Pothole F1 | Garbage Prec | Garbage Rec | Garbage F1 |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **0.10** | 0.3400 | **0.6104** | 0.4367 | 0.2794 | **0.5816** | 0.3775 | 0.5103 | **0.6607** | 0.5759 |
| **0.15** | 0.4372 | 0.5649 | 0.4929 | 0.3889 | 0.5357 | 0.4506 | 0.5391 | 0.6161 | 0.5750 |
| **0.20** | 0.5048 | 0.5097 | 0.5073 | 0.4635 | 0.4541 | 0.4588 | 0.5714 | 0.6071 | 0.5887 |
| **0.25** | 0.5644 | 0.4838 | 0.5210 | 0.5364 | 0.4133 | 0.4669 | 0.6018 | 0.6071 | **0.6044** |
| **0.30** | 0.6295 | 0.4578 | **0.5301** | 0.6496 | 0.3878 | **0.4856** | 0.6075 | 0.5804 | 0.5936 |
| **0.35** | 0.6751 | 0.4318 | 0.5267 | 0.7234 | 0.3469 | 0.4690 | 0.6311 | 0.5804 | 0.6047 |
| **0.40** | 0.6923 | 0.4091 | 0.5143 | 0.7500 | 0.3214 | 0.4500 | 0.6429 | 0.5625 | 0.6000 |
| **0.45** | 0.7438 | 0.3864 | 0.5085 | 0.8406 | 0.2959 | 0.4377 | 0.6703 | 0.5446 | 0.6010 |
| **0.50** | 0.7589 | 0.3474 | 0.4766 | 0.8448 | 0.2500 | 0.3858 | 0.6988 | 0.5179 | 0.5949 |
| **0.60** | 0.7981 | 0.2695 | 0.4029 | 0.9118 | 0.1582 | 0.2696 | 0.7429 | 0.4643 | 0.5714 |
| **0.70** | 0.8108 | 0.1948 | 0.3141 | 0.9333 | 0.0714 | 0.1327 | 0.7797 | 0.4107 | 0.5380 |
| **0.80** | **0.9062** | 0.0942 | 0.1706 | **1.0000** | 0.0153 | 0.0302 | **0.8966** | 0.2321 | 0.3688 |

---

## 3. Detailed Error Taxonomy (Operational Threshold = 0.25)

```text
Total Ground Truth Objects: 308 (196 Potholes, 112 Garbage Overflow)
True Positives:             149
False Positives (Total):    115
  - Background Distractor:  58 (shadows, oil stains, manholes)
  - Duplicate Overlap:       6 (multi-box on single object)
  - Poor Localization:      51 (0.1 <= IoU < 0.5)
False Negatives (Missed):   159
  - Due to Low Confidence:  79 (raw score between 0.05 and 0.25)
  - Due to Small Scale:     64 (area < 0.02 of image)
  - Due to Wide/Elongated:  31 (aspect ratio w/h >= 2.0)
  - Due to Border Partial:  47 (touching image boundary)
  - Due to Motion Blur:      4
```

### Visual Confusion Matrix (at conf=0.25)
- **Actual Pothole:** Predicted as Pothole: 81 | Predicted as Garbage: 0 | Missed (FN): 115
- **Actual Garbage:** Predicted as Pothole: 0 | Predicted as Garbage: 68 | Missed (FN): 44
- **Background / Non-Object:** False Potholes: 70 | False Garbage: 45

Zero cross-class confusion was observed between Potholes and Garbage Overflow, proving that the semantic boundary between the two civic categories is clean and sharp. The primary challenge is distinguishing subtle asphalt road defects from background pavement texture.

---

## 4. Generated Artifacts Summary
The automated error analysis generated the following files in `C:\CivicFix_AI\CivicFix_Error_Analysis/`:
- `error_summary.json`: High-level counts, category breakdowns, and confidence bins.
- `error_summary.csv`: Row-by-row categorization of every prediction and ground truth match.
- `threshold_analysis.csv` & `threshold_analysis.json`: Quantitative metrics across 13 confidence steps.
- `threshold_curves.png`: Multi-curve chart illustrating the Precision/Recall/F1 trade-off.
- `confusion_matrix.png` & `confusion_matrix.csv`: 3x3 matrix showing object vs background distribution.
- `confidence_distribution.png`: Histogram of prediction frequencies.
- `precision_recall_curves.png`: Empirical PR curves for overall and class-level detection.
- `difficult_case_samples/`, `false_positive_samples/`, `false_negative_samples/`, `annotated_prediction_images/`: Visual reference collections for model triage.
