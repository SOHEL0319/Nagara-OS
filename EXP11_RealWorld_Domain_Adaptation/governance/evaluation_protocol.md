# CIVICFIX AI — EXP11 EVALUATION PROTOCOL

**Standard:** Strict Multi-Suite Greedy Bipartite Matching with Statistical Confidence Intervals  
**Auditor Role:** Senior Computer Vision Engineer & MLOps Specialist  

---

## 1. Matching & Metric Definitions

1. **Greedy Bipartite Matching:**
   - IoU threshold $\ge 0.50$.
   - Confidence threshold $\ge 0.25$.
   - Predictions sorted in descending order of confidence score.
   - Each ground-truth defect box matched to at most one prediction box of the identical class ID.
2. **Metrics:**
   - Precision: $P = \frac{TP}{TP + FP}$
   - Recall: $R = \frac{TP}{TP + FN}$
   - F1-Score: $F_1 = \frac{2 P R}{P + R}$
   - False Alarm Rate on Clean Negative Images: $FAR = \frac{\text{Clean images with } \ge 1 \text{ FP}}{\text{Total clean images}}$
   - False Positives Per Image: $FPPI = \frac{\text{Total FPs on clean images}}{\text{Total clean images}}$

---

## 2. Statistical Uncertainty Framework

1. **Wilson Score Intervals (95% Level):**
   - Computed for instance-level binomial rates across all classes.
2. **Image-Clustered Bootstrap Resampling:**
   - $B = 2,000$ bootstrap replicates with a fixed random seed (`seed = 42`).
   - Resampling unit is the complete image (cluster), preserving intra-frame correlation for multi-pothole photographs.
3. **Paired McNemar's Significance Test:**
   - Evaluated against production baseline EXP04 with continuity correction for $\chi^2$ (df = 1).

---

## 3. Mandatory Evaluation Suites

1. **Canonical Test Suite (`dataset/CivicFix_V1/test`):** 224 images (131 potholes, 112 garbage instances).
2. **Real-World 5-Image Suite (`dataset/real_world_val_5img`):** 5 citizen phone images (5 potholes).
3. **Real-World 20-Image Suite (`dataset/EXP03_RealWorld_Staging/val`):** 20 images (46 potholes).
4. **RealWorld Dev02 Suite (`dataset/RealWorld_Dev02`):** 25 images (20 potholes, 11 clean negatives).
5. **Independent External Holdout (Sealed 100-Image Suite):** To be evaluated exclusively during final qualification without hyperparameter retuning.

