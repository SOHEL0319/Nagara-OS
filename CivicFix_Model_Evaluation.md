# CivicFix AI — Model Evaluation Protocols & Historical Benchmarks
**Document ID:** `EVAL-CIVICFIX-2026-10-04`  
**Dataset Architecture:** Dual-Generation Benchmark Distribution  
**Primary Hardware:** NVIDIA GeForce RTX 4050 Laptop GPU (CUDA 12.8, PyTorch 2.11)  

---

## 1. Controlled Evaluation Protocols

To avoid data leakage, overfitting, and synthetic evaluation bias, CivicFix AI enforces strict benchmark isolation:
1. **Isolated Benchmark Datasets:** Test benchmarks are frozen and read-only.
2. **Permanent Challenge Holdout:** `real_pothole_001.jpg` is permanently isolated as the zero-shot validation test image; it is never included in any training set, hyperparameter sweep, or validation checkpoint selection.
3. **No Direct Metric Mixing:** Metrics evaluated on `CivicFix_V1` test (224 images) are never directly conflated with metrics evaluated on `CivicFix_EXP03_Clean` validation (249 images).

---

## 2. Benchmark Datasets

### 2.1 Frozen Historical V1 Test Set (`CivicFix_V1/data.yaml`, split=test)
- **Image Count:** 224 images
- **Object Count:** 243 ground-truth objects (217 potholes, 26 garbage overflow instances)
- **Purpose:** Gauges backward compatibility and ensures newly trained models do not suffer from catastrophic forgetting of classic road damage patterns.

### 2.2 Frozen Real-World 5-Image Validation Set (`real_world_val_5img`)
- **Image Count:** 5 authentic street scene captures
- **Characteristics:** Complex road geometry, shadows, wet asphalt, varied mobile camera angles.
- **Purpose:** Qualitative visual verification and threshold sensitivity testing.

### 2.3 EXP03 Clean Validation Partition (`CivicFix_EXP03_Clean/data.yaml`, split=val)
- **Image Count:** 249 images
- **Object Count:** 308 ground-truth objects (196 potholes, 112 garbage overflow)
- **Data Hygiene:** Purged of all 37 legacy near-duplicate pairs; zero train-val leakage verified with perceptual hashing.

---

## 3. Historical Benchmark Results (Frozen V1 Test Split)

| Metric | CivicFix V1 (Baseline) | EXP01 (Scratch Enhanced) | EXP02 (Augmented) | EXP03 (Deduplicated Clean) |
| :--- | :---: | :---: | :---: | :---: |
| **Overall mAP50** | **0.6461** | 0.6375 | 0.6310 | 0.6300 |
| **Overall Precision** | 0.6269 | 0.6124 | 0.5836 | **0.6438** |
| **Overall Recall** | 0.6008 | **0.6214** | 0.6173 | 0.5926 |
| **Small Pothole Recall ($A < 0.02$)** | 59.8% | 61.2% | 62.4% | **64.7%** (55/85) |
| **Duplicate Predictions (V1 Test)** | 14 | 15 | 17 | **6** (-65%) |
| **Wide Potholes ($w \ge 0.50$)** | 0/3 (0%) | 0/3 (0%) | 0/3 (0%) | 0/3 (0%) |

---

## 4. Current Baseline: CivicFix EXP04 Transfer Learning

EXP04 initialized from `CivicFix_V1_best.pt` with conservative learning rate fine-tuning (`lr0 = 0.002`) on `CivicFix_EXP03_Clean`.

### Canonical Validation Metrics (CivicFix_EXP03_Clean / val):
```text
OVERALL:
  Precision: 0.6194
  Recall:    0.5236
  mAP50:     0.5512
  mAP50-95:  0.2871

POTHOLE (Class 0):
  Precision: 0.6283
  Recall:    0.4490
  mAP50:     0.4750
  mAP50-95:  0.2214

GARBAGE OVERFLOW (Class 1):
  Precision: 0.6105
  Recall:    0.5982
  mAP50:     0.6275
  mAP50-95:  0.3529
```

### Measured Gains of EXP04 vs EXP03:
- **Pothole Precision:** $0.5776 \longrightarrow 0.6283$ (**+5.07%**)
- **Pothole Recall:** $0.4184 \longrightarrow 0.4490$ (**+3.06%**)
- **Pothole mAP50:** $0.4508 \longrightarrow 0.4750$ (**+2.42%**)
- **Overall Precision:** $0.5863 \longrightarrow 0.6194$ (**+3.31%**)
- **Overall mAP50:** $0.5492 \longrightarrow 0.5512$ (**+0.20%**)

---

## 5. Ongoing Iteration: CivicFix EXP05
EXP05 builds upon EXP04 by introducing targeted loss weighting (`box=8.0`, `cls=0.65`) and scale-adaptive augmentation (`scale=0.6`) to address the 79 low-confidence misses and 64 small-scale cavity misses cataloged in the Phase 3 Error Analysis.
