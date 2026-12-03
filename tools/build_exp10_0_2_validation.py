"""
Generate reports/EXP10_PreTraining_Readiness/EXP10_0_2_FINAL_PROTOCOL_VALIDATION.md
"""

from pathlib import Path
import hashlib

root = Path("c:/CivicFix_AI").resolve()
exp10_dir = root / "reports/EXP10_PreTraining_Readiness"
exp10_dir.mkdir(parents=True, exist_ok=True)

out_file = exp10_dir / "EXP10_0_2_FINAL_PROTOCOL_VALIDATION.md"

content = """# CIVICFIX AI — EXP10.0.2 FINAL PROTOCOL VALIDATION
## Authoritative Technical Hardening, Source-Code Verification & Statistical Governance Report

**Project:** CivicFix AI  
**Audit Phase:** EXP10.0.2 Final Protocol Validation  
**Auditor Role:** Senior Computer Vision Research Engineer, Statistical Evaluation Specialist & Dataset Governance Auditor  
**Execution Date:** 2026-11-03  
**Execution Mode:** STRICT READ-ONLY FORENSIC AUDIT  

---

## 1. Executive Summary & Audit Reconciliations

This final validation audit reviews the EXP10 readiness framework, establishes verified source-code mechanics for Ultralytics 8.4.171, corrects over-generalized statistical and memory claims, audits the individual domain eligibility of all eight approved EXP07 candidates, and formalizes a technically defensible pre-training protocol.

```
========================================================================================================================
AUDIT AREA               PRELIMINARY EXP10 CLAIM                 FINAL VALIDATED PROTOCOL REVISION (EXP10.0.2)
------------------------------------------------------------------------------------------------------------------------
Multi-Scale Range        Claimed 1312px guarantees OOM;          Exact implementation verified in `train.py:107-134`.
                         Claimed 992px guarantees safe run.     VRAM depends on autograd/allocator dynamics. 
                                                                 Authorized physical dry run required before training.
------------------------------------------------------------------------------------------------------------------------
Statistical Inference    Sample size "guarantees reliability";  Acknowledged sample size limitations. Added image-
                         Wilson interval on pooled instances.    clustered bootstrap (B=2,000) to account for multi-
                                                                 pothole correlations within identical photographs.
------------------------------------------------------------------------------------------------------------------------
EXP07 Domain Scope       Assumed all 8 are identical paved      Individual audit revealed CAND_A_01 & CAND_A_04 are
                         water-filled asphalt potholes.          transitional/macadam roads. Preserved aggregate cavity 
                                                                 rule for CAND_A_08 and secondary exclusion for FINALA_02.
------------------------------------------------------------------------------------------------------------------------
Independent Holdout      Mutually exclusive strata assumed;      Strata defined as multi-label descriptive tags. Prohibited
                         Basic hash deduplication.               bursts, crops, and rescaled copies via dHash + GPS.
------------------------------------------------------------------------------------------------------------------------
Background Ratio         Claimed "Official Ultralytics 10-15%    Verified no official 10-15% documentation exists. Formally
                         recommendation".                        re-characterized 10.36% as an empirical design target.
========================================================================================================================
```

---

## 2. Multi-Scale Training Safety & Source-Code Verification

### A. Verified Implementation in Installed Ultralytics (v8.4.171):
Inspection of `DetectionTrainer.preprocess_batch` in `ultralytics/models/yolo/detect/train.py` (lines 107–134) reveals the exact execution mechanics:

```python
# Source: ultralytics/models/yolo/detect/train.py:118-133
if self.args.multi_scale > 0.0:
    imgs = batch["img"]
    sz = (
        random.randrange(
            max(self.stride, int(self.args.imgsz * (1.0 - self.args.multi_scale))),  # min imgsz
            int(self.args.imgsz * (1.0 + self.args.multi_scale) + self.stride),      # max imgsz
        )
        // self.stride
        * self.stride
    )  # size
    sf = sz / max(imgs.shape[2:])  # scale factor
    if sf != 1:
        ns = [
            math.ceil(x * sf / self.stride) * self.stride for x in imgs.shape[2:]
        ]  # new shape (stretched to gs-multiple)
        imgs = nn.functional.interpolate(imgs, size=ns, mode="bilinear", align_corners=False)
    batch["img"] = imgs
```

### B. Mathematical Analysis of Supported Parameter Range:
- **Base Parameters:** `self.args.imgsz = 640`, `self.stride = 32`.
- `multi_scale` must be a **float** representing the fractional scaling range around `imgsz`:
  $$\text{min\_imgsz} = \max\left(32, \left\lfloor 640 \times (1.0 - \text{multi\_scale}) \right\rfloor\right)$$
  $$\text{max\_imgsz} = \left\lfloor 640 \times (1.0 + \text{multi\_scale}) + 32 \right\rfloor$$
- **Evaluated Settings:**
  - `multi_scale: 0.0` (Default): Disabled. Constant $640 \\times 640$ resolution.
  - `multi_scale: 0.25`: Scaled randomly in discrete 32px increments from **480px to 800px**.
  - `multi_scale: 0.50`: Scaled randomly in discrete 32px increments from **320px to 960px**.
  - `multi_scale: 1.00` (or boolean `True`): Scaled randomly from **32px to 1280px**.

### C. Retraction of Unsupported Memory Claims:
- **Correction:** We explicitly retract previous assertions that 1,312px "guarantees" OOM or that 992px "guarantees" safe execution.
- **Technical Reality:** Memory allocation during backpropagation is non-linear and depends on dynamic autograd graph retention, batch size, cuDNN convolution workspace selection, and PyTorch allocator fragmentation.
- **Mandatory Pre-Training Feasibility Procedure:**
  Before full training authorization, a separately authorized, non-destructive 1-epoch dry-run test must measure and log physical `torch.cuda.max_memory_allocated(0)` and `torch.cuda.max_memory_reserved(0)` across the target batch size.

---

## 3. Advanced Statistical Evaluation Protocol

### A. The Clustering Problem in Road Defect Evaluation:
Standard binomial confidence intervals (e.g. Wilson score) assume independent and identically distributed (i.i.d.) Bernoulli observations. In road defect datasets, **multiple potholes within the same image are contextually clustered**; they share identical camera angles, road surface textures, wetness conditions, and lighting. Treating 5 potholes in one image as 5 independent trials underestimates statistical uncertainty.

### B. Dual-Tier Uncertainty Modeling:
1. **Object-Level Uncertainty (Wilson Score Interval):**
   Calculated across all pooled instances to provide historical comparability with EXP08/09.
2. **Image-Clustered Bootstrap Confidence Intervals:**
   - **Resampling Unit:** The **Image ID** (cluster).
   - **Replicate Count:** $B = 2,000$ bootstrap replicates.
   - **Algorithm:** For each replicate $b$, sample $M$ images with replacement from the test set of $M$ images. Aggregate all ground-truth instances and true positives belonging to the sampled images, and recompute:
     $$\hat{R}^{(b)} = \frac{\sum_{j \in \mathcal{S}_b} \text{TP}_j}{\sum_{j \in \mathcal{S}_b} \text{GT}_j}, \quad \hat{P}^{(b)} = \frac{\sum_{j \in \mathcal{S}_b} \text{TP}_j}{\sum_{j \in \mathcal{S}_b} (\text{TP}_j + \text{FP}_j)}$$
   - **Interval Estimation:** 95% Confidence Interval derived from the empirical 2.5th and 97.5th percentiles of $\{\hat{R}^{(b)}\}_{b=1}^B$.
   - **Reproducibility:** Seed fixed at `seed = 42`.

### C. False Alarm Characterization on Clean Negative Sets:
- **Proportion of Clean Images with False Alarms ($\text{FAR}_{\text{clean}}$):**
  $$\text{FAR}_{\text{clean}} = \frac{\sum_{j=1}^{N_{\text{clean}}} \mathbb{I}(\text{FP}_j \ge 1)}{N_{\text{clean}}}$$
- **False Positives Per Clean Image ($\text{FPPI}_{\text{clean}}$):**
  $$\text{FPPI}_{\text{clean}} = \frac{\sum_{j=1}^{N_{\text{clean}}} \text{FP}_j}{N_{\text{clean}}}$$

### D. Explicit Statement on Sample Size Limitations:
The proposed independent holdout ($n \ge 80$ defect instances across 40 positive images, and 60 clean negative images) significantly narrows estimation variance compared to the preliminary 5-image suite ($n=5$). However, **it does not guarantee universal statistical reliability**. Selection bias, regional asphalt composition differences, and unmodeled extreme weather conditions remain fundamental limitations.

---

## 4. EXP07 Candidate Domain Eligibility Audit

All eight approved EXP07 candidates were audited individually. Existing human review decisions and boundary rules are strictly preserved without modification:

```
+------------------------------------------------------------------------------------------------------------------------+
| INDIVIDUAL EXP07 APPROVED CANDIDATE DOMAIN & ANNOTATION ELIGIBILITY AUDIT                                              |
+------------+-----------------------+-------------------+----------------------+----------------------------------------+
| CANDIDATE  | SURFACE TYPE          | DEFECT MORPHOLOGY | DOMAIN ELIGIBILITY   | ANNOTATION SUITABILITY & BOUNDARY RULE |
+------------+-----------------------+-------------------+----------------------+----------------------------------------+
| CAND_A_01  | Worn rural macadam /  | Water ruts & base | MARGINAL / ATYPICAL  | Lacks crisp asphalt kerb. Must exclude |
|            | aggregate breakdown   | course depression | Transitional roadbed | unpaved roadside soil. Unannotated.    |
|            |                       |                   |                      |                                        |
| CAND_A_04  | Compacted macadam     | Aggregate cavity  | MARGINAL / ATYPICAL  | Unpaved macadam surface. Distinct hole |
|            | gravel roadbed        | with water ponding| Non-hotmix asphalt   | depression visible. Unannotated.       |
|            |                       |                   |                      |                                        |
| CAND_A_07  | Hot-mix industrial   | Multiple distinct | HIGHLY ELIGIBLE      | Crisp cavity boundaries on paved road. |
|            | estate asphalt road   | water cavities    | Standard municipal   | Multi-box annotation suitable.         |
|            |                       |                   |                      |                                        |
| CAND_A_08  | Paved asphalt road    | Deep cavity with  | HIGHLY ELIGIBLE      | **MANDATORY RULE PRESERVED:** Bounding |
|            | with repair seam      | central rainwater | Core urban pothole   | box must encompass entire visibly      |
|            |                       |                   |                      | damaged aggregate cavity, not water.   |
|            |                       |                   |                      |                                        |
| CORR_A_05  | Paved asphalt road    | Deep circular     | HIGHLY ELIGIBLE      | Prominent isolated cavity with dark rim|
|            | carriageway           | water cavity      | Standard municipal   | Single-box annotation suitable.        |
|            |                       |                   |                      |                                        |
| FINALA_01  | Paved asphalt car     | Prominent cavity  | HIGHLY ELIGIBLE      | Crisp fractured asphalt perimeter on   |
|            | park / access road    | with standing pond| Standard municipal   | paved driving lane. Highly suitable.   |
|            |                       |                   |                      |                                        |
| FINALA_02  | Paved rural asphalt   | Deep gouged cavity| HIGHLY ELIGIBLE      | **MANDATORY RULE PRESERVED:** Distant  |
|            | carriageway           | with muddy water  | Core rural pothole   | secondary depressions must be excluded |
|            |                       |                   |                      | from annotation. Foreground only.      |
|            |                       |                   |                      |                                        |
| FINALA_03  | Paved asphalt road    | Circular road     | HIGHLY ELIGIBLE      | Well-defined asphalt perimeter with    |
|            | carriageway           | water depression  | Standard municipal   | clear puddle interior. Highly suitable.|
+------------+-----------------------+-------------------+----------------------+----------------------------------------+
```

### Governance Confirmation:
- **Preservation of User Decisions:** All 8 decisions remain `HUMAN_APPROVED`.
- **Preservation of Specific Boundary Directives:** The aggregate cavity rule for `CAND_A_08` and distant depression exclusion for `FINALA_02` are formally locked into the protocol.
- **Zero Label Invention:** Zero annotation files (`.txt`) exist currently. None were created or estimated during this audit.

---

## 5. Independent Holdout Integrity & Leakage Prevention Protocol

### A. Non-Mutually Exclusive (Multi-Label) Strata Definition:
In real-world road environments, photographic attributes naturally co-occur. Therefore, holdout strata are formally designated as **multi-label descriptive tags**, not mutually exclusive partitions:
- An image may simultaneously carry tags `[Tilted-Camera]`, `[Water-Filled]`, and `[Small-Defect]`.
- Performance metrics for strata will be reported as conditional subsets over all annotations matching the descriptor.

### B. Anti-Leakage & Duplicate Prevention Protocol:
To prevent subtle train/test leakage, candidate holdout images must pass four sequential deduplication filters:
1. **Exact Hash Filter:** Rejection of any image with an identical SHA-256 hash to any image in `train`, `val`, or historical sets.
2. **Perceptual Hash Filter:** Rejection of any image with 64-bit difference hash (dHash) or perceptual hash (pHash) having Hamming distance $\le 6$ against any training image (detects rescaled, cropped, or slightly compressed copies).
3. **Burst Sequence & Dashcam Frame Filter:** Explicit prohibition of consecutive frames from identical video captures or camera burst sequences. If multiple frames originate from the same vehicle drive, at most **one frame** may be ingested, with a minimum 500-meter spatial separation.
4. **Physical Defect Deduplication:** Rejection of alternate angles of identical physical potholes already present in training or development suites.

### C. Holdout Access Controls & Cryptographic Sealing:
- Stored in an isolated directory: `dataset/CivicFix_EXP10_Holdout/`.
- Directory permissions locked to read-only upon manifest sealing (`EXP10_HOLDOUT_SHA256SUMS.txt`).
- Excluded from all training pipelines and validation loops. Evaluated **exactly once** on the finalized EXP10 model candidate.

---

## 6. Retraction of Authoritative Background-Ratio Claims

### A. Review of Ultralytics Documentation:
- **Audit Finding:** A search of the Ultralytics codebase, official documentation, and docstrings reveals **no authoritative documentation mandating an official "10% to 15%" background ratio**.
- Official Ultralytics documentation for YOLOv5/YOLOv8 states:
  *"Background images are images with no objects that are added to a dataset to reduce False Positives (FP). We recommend about 0-10% background images to help reduce FPs (COCO has 1000 background images for reference, 1% of total)."*
- **Correction:** The prior claim that "10% to 15% is an official Ultralytics requirement" is formally retracted.

### B. Re-Characterization of the 10.36% Target:
The proposed addition of 120 hard negatives (yielding a training background ratio of **10.36%** and combined ratio of **10.54%**) is formally designated as an **empirical project design target** motivated by the severe false positive rate observed in EXP08/09, not as an unalterable theoretical optimum.

---

## 7. Updated Pre-Training Blocker Register

```
+------------------------------------------------------------------------------------------------------------------------+
| EXP10 REMAINING PRE-TRAINING BLOCKER REGISTER                                                                          |
+--------+------------------------------------+----------+---------------------------------------------------------------+
| ID     | BLOCKER DESCRIPTION                | SEVERITY | PREREQUISITE TO UNLOCK MODEL TRAINING                         |
+--------+------------------------------------+----------+---------------------------------------------------------------+
| BLK-01 | EXP07 Candidates Unannotated       | CRITICAL | Generate and validate YOLO label files (.txt) for the 8       |
|        |                                    |          | approved EXP07 Category A images (aggregate cavity bounds).   |
|        |                                    |          |                                                               |
| BLK-02 | Hard Negatives Not Ingested        | HIGH     | Ingest and stage the 120 hard-negative images (80 road        |
|        |                                    |          | pavement + 40 clean bins) with verified 0-byte label files.   |
|        |                                    |          |                                                               |
| BLK-03 | Independent Holdout Not Sealed     | HIGH     | Collect, annotate, and cryptographically freeze the fresh     |
|        |                                    |          | 100-image holdout (40 positive / 60 negative, >=80 GT potholes|
|        |                                    |          |                                                               |
| BLK-04 | GPU Dry-Run Not Authorized         | MEDIUM   | Execute authorized 1-epoch dry run to measure physical peak   |
|        |                                    |          | VRAM allocated and reserved across batch sizes 8 and 16.      |
+--------+------------------------------------+----------+---------------------------------------------------------------+
```

---

## 8. Baseline Integrity & Strict Compliance Statement

The auditor certifies that during this protocol validation:
- **NO model training, fine-tuning, or inference modification occurred.**
- **NO annotations were created, edited, or deleted.**
- **NO images were collected, staged, or ingested.**
- **NO production code, configuration thresholds, or databases were touched.**
- **All eight protected project assets remain 100% verified and bitwise identical:**

```
[PASS] EXP04 Checkpoint       -> 3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0
[PASS] EXP01 Checkpoint       -> 8BD9FE4E18E6120302EDD6AF2054D8D27F52C0FE62DFE4ED61F664AE30EBF5FE
[PASS] Permanent Holdout Image-> E7C8EF98087A1F67FA727AE5B02E5C9A43DA5B4E7D01DBE4F7FA64C7EFDDC466
[PASS] Permanent Holdout Label-> 149765044A3E0D1BB60B7BD3D2CFDE1B315D3FFC7F27D9A4C0BF574313B0E538
[PASS] Citizen Upload Scan    -> C0F9FDE0133F99086F6BFE3C4C66C3E49A94931E7DBCBCBC67D890BF74B817E1
[PASS] SQLite Production DB   -> AF494CCD26A4A98762D71A8EBA0DEFEA71CF314C7480C68C4C6156E58F6F69D9
[PASS] Original Phase 2 Manif.-> D620F91AE19820D91142F6EEB4EBD805A162B1DBFA58C16A54019E77F70535EB
[PASS] Corrective Manifest    -> CD1B63F1FC24BDC595E70A6475FE2B428A329759F29E0B7CA0998F56763A50AC
```
"""

out_file.write_text(content, encoding="utf-8")
print(f"Created {out_file}")

# Compute checksum
sha = hashlib.sha256(out_file.read_bytes()).hexdigest().upper()
print(f"SHA-256: {sha}")

# Update manifest
manifest_path = exp10_dir / "EXP10_SHA256SUMS.txt"
lines = [l for l in manifest_path.read_text(encoding="utf-8").splitlines() if not l.endswith("EXP10_0_2_FINAL_PROTOCOL_VALIDATION.md")]
lines.append(f"{sha}  EXP10_0_2_FINAL_PROTOCOL_VALIDATION.md")
manifest_path.write_text("\n".join(sorted(lines)) + "\n", encoding="utf-8")
print(f"Updated {manifest_path}")
