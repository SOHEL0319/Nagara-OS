# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENT REVIEWER ONBOARDING GUIDE

**Target Role:** Independent QA Reviewer  
**Taxonomy Scope:** Single-class `pothole`  
**Dataset Scale:** 85 Tasks | 163 Bounding Boxes  

---

## 1. Independence Qualification Criteria

Per CivicFix AI Governance Rule G-04, an appointed Independent QA Reviewer must satisfy the following criteria:

1. **Strict Provenance Separation:**  
   The reviewer cannot be either first-pass human annotator who submitted annotations during Phase 9.2.1-C5:
   - Disallowed User ID 2 (`annotator_user_2`)
   - Disallowed User ID 3 (`annotator_user_3`)
2. **Domain Competence:**  
   Reviewers must be trained in civil engineering pavement condition index (PCI) guidelines, ASTM D6433 defect definitions, and computer vision object detection boundary standards.
3. **Traceability:**  
   All decisions must be linked to a verified reviewer identity and timestamped in the audit log.

---

## 2. Onboarding Steps for the Project Owner

When appointing a qualified reviewer:

1. **Launch the C6 Independent QA System:**  
   Ensure the server is running on `http://127.0.0.1:8095`.
2. **Open the Reviewer Management Modal:**  
   Click the yellow `REVIEWER NOT ASSIGNED` badge in the header.
3. **Enter Reviewer Details:**  
   - Full Name (e.g. `Dr. Marcus Aurelius`)
   - Email (e.g. `marcus.qa@civicfix.org`)
   - Username (e.g. `marcus_qa`)
   - Qualification Notes (e.g. `External Pavement Specialist — Certified Reviewer`)
   - Check `Set as Active Reviewer upon registration`
4. **Submit Registration:**  
   Click `Register & Appoint`.
5. **Verify Badge Change:**  
   The header badge will transition from amber `REVIEWER NOT ASSIGNED` to emerald `Reviewer: Dr. Marcus Aurelius`.
6. **Hand Over to Reviewer:**  
   Reviewer can now begin reviewing Task 1.

