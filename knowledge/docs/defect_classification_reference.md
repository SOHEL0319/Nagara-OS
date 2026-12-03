# CivicFix AI Road Defect & Waste Classification Reference

## 1. Supported Defect Classes
The CivicFix AI computer vision model is trained to recognize two specific municipal hazard categories:
- **Class 0: Pothole (`pothole`)**: Surface depressions, asphalt cavities, road impact craters, and edge erosion on paved roadways.
- **Class 1: Garbage Overflow (`garbage_overflow`)**: Uncontained street refuse, overflowing municipal waste bins, scattered roadside trash, and illegal commercial dumping piles.
- Objects such as manhole covers, speed breakers, leaf debris, dry asphalt patches, and normal pavement expansion joints are trained negative categories and should not be reported as defects.

## 2. Five-Point Image Quality Gate
Before neural inference begins, every uploaded inspection image is evaluated against five automated quality gates:
1. **Resolution Gate**: Minimum image dimensions of 320x320 pixels; maximum file size limit of 25 megabytes.
2. **Blur Inspection**: Laplacian variance assessment to detect severe camera shake or out-of-focus captures.
3. **Brightness Check**: Rejection of completely underexposed (pitch black) or completely washed-out (white glare) imagery.
4. **Contrast Evaluation**: Dynamic range analysis to ensure surface textures and road edges are distinguishable.
5. **Road Scene Validity**: Detection of characteristic road, pavement, or street environments. Images failing quality gate criteria are rejected with specific advice for the citizen to retake the photo.

## 3. Three-State Decision Tiers & Triage Policy
Inspection results are categorized into four standardized product decision tiers based on detection confidence:
- **Confirmed Issue (Confidence >= 0.65)**: High-confidence verified defect. Eligible for automated dispatch and urgent municipal maintenance scheduling.
- **Possible Issue — Review (0.35 <= Confidence < 0.65)**: Medium-confidence detection flagged for supervisor review before field crew dispatch.
- **Low-Confidence Candidate (0.15 <= Confidence < 0.35)**: Candidate defect displayed with caution advisories; retained for inspection monitoring.
- **No Civic Issue Detected (Confidence < 0.15 or 0 detections)**: Image passed quality gating, but no supported pothole or waste issue met threshold criteria.

