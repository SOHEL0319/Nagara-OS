# CIVICFIX AI — EXP11 FAILURE ANALYSIS & DIAGNOSTIC TEMPLATE

**Image Identifier:** `EXP11_IMG_XXXX`  
**Ground-Truth Class:** `[pothole | garbage_overflow | clean_negative]`  
**Model Predictions:** `[Class, Confidence, Bounding Box]`  
**IoU with GT:** `[Measured Float]`  

---

## 1. Categorical Error Classification

- [ ] **Type I: False Positive on Clean Negative Surface**
  - Trigger: `[Asphalt patch seam | Manhole cover | Shadow | Drain grate | Utility trench]`
- [ ] **Type II: Missed Defect (False Negative) — Viewpoint Shift**
  - Trigger: `[Oblique pedestrian angle (30°-60°) | Low camera height (<1.2m) | Extreme perspective]`
- [ ] **Type III: Missed Defect (False Negative) — Specular / Fluid Cavity**
  - Trigger: `[Standing murky water | Sky reflection | Puddle edge ambiguity]`
- [ ] **Type IV: Missed Defect (False Negative) — Scale / Low Contrast**
  - Trigger: `[Small distant defect (<20px) | Weathered asphalt without aggregate contrast]`
- [ ] **Type V: Class Confusion**
  - Trigger: `[Garbage misclassified as pothole | Pothole misclassified as garbage]`

---

## 2. Forensic Pixel Observations
- Resolution & Aspect Ratio:
- Contrast ratio between cavity interior and surrounding asphalt:
- Bounding-box IoU delta:

## 3. Engineering Remediation Action
- Data adjustment:
- Training intervention:

