# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENCE VERIFICATION PROTOCOL & ATTESTATION STANDARD

**Document Reference:** `C6-RECOVERY-VERIF-001`  
**Governing Standard:** CivicFix AI Quality Assurance Charter & Rule G-04  
**Audit Purpose:** Standardized Identity Verification, Conflict-of-Interest Screening & Independence Attestation  
**Publication Date:** 2026-11-12  

---

## 1. The Independence Mandate & Core Rationale

In high-stakes computer vision applications—such as civic infrastructure hazard detection—annotation quality directly dictates real-world model safety. The fundamental rationale behind **Separation of Duties (Rule G-04)** is the psychological and technical prevention of **confirmation bias**.

When an annotator reviews their own work:
1. They naturally overlook systemic boundary clipping errors that they themselves introduced.
2. They are biased toward confirming marginal visual artifacts (e.g., oil stains, shadows) as potholes to validate earlier decisions.
3. They lack the adversarial scrutiny necessary to identify omitted cavities.

Therefore, an independent reviewer must be **genuinely distinct** in person, cognition, and operating environment from the first-pass annotator.

---

## 2. Why Institutional Email Alone Is Insufficient

A common fallacy in automated governance systems is relying on email domain heuristics (e.g., verifying an `@mit.edu`, `@stanford.edu`, or `@civicfix.org` address):

| Fallacy | Reality & Vulnerability |
|---|---|
| "The reviewer has an institutional email, so they must be independent." | The first-pass annotator may themselves possess an institutional email from their university or company and register using it. |
| "Different email providers mean different people." | A single individual can hold multiple active accounts across Gmail, Outlook, ProtonMail, and university domains. |
| "A corporate address proves professional qualification." | An address confirms access to an email inbox; it does not verify that the human at the keyboard did not author the C5 dataset. |

**Governance Standard:**  
An institutional email is an acceptable communication channel, but **never a substitute for identity verification and signed independence attestation**.

---

## 3. Proportionate Identity Verification Framework

To balance strict auditability with privacy preservation (GDPR/privacy-by-design), CivicFix AI adopts a **Proportionate Proofing Standard**:

```
[Level 1: Communication Channel Verification]
  - Contact via active institutional / corporate email or established developer profile.
  - Interactive video/audio onboarding kick-off call with Project Owner.
       ↓
[Level 2: Professional / Academic Identity Confirmation]
  - Public directory listing (faculty page, student directory, company bio, or LinkedIn/GitHub).
  - Verification of civil engineering, computer science, or data quality credentials.
       ↓
[Level 3: Signed Independence Declaration]
  - Formal submission of the CivicFix AI Independence Declaration.
  - Legally binding personal representation under penalty of project exclusion.
       ↓
[Level 4: Cryptographic Hashing & Attribution]
  - Digital document hashed with SHA-256 and stored in project audit trail.
  - Linked directly to C6 Reviewer ID in the tamper-evident database.
```

### Prohibited Data Collection:
Under no circumstances may the project request:
- National identity numbers (Social Security, Aadhaar, National Insurance).
- Passport copies or government identity card scans.
- Financial or credit card information.
- Home physical addresses.

---

## 4. Formal Independence Declaration Template

All external reviewer candidates must execute the following declaration prior to account activation:

```markdown
================================================================================
CIVICFIX AI — INDEPENDENT QUALITY ASSURANCE DECLARATION
Phase 9.2.1-C6 Campaign Attestation
================================================================================

1. REVIEWER DETAILS
Full Legal Name: ______________________________________________________________
Institutional / Organization Affiliation: _____________________________________
Official Professional / Academic Email: _______________________________________
Current Position / Title: _____________________________________________________
Candidate Reviewer Username Handle: ___________________________________________

2. PROFESSIONAL QUALIFICATIONS
Briefly summarize your experience with computer vision annotation, civil engineering 
pavement distress analysis, or quality auditing:
________________________________________________________________________________
________________________________________________________________________________

3. FORMAL INDEPENDENCE ATTESTATIONS (Check each box to confirm):
[ ] A. NON-PARTICIPATION IN C5 ANNOTATIONS:
       I hereby certify under penalty of immediate disqualification that I did NOT
       author, modify, submit, or supervise any of the 85 candidate images or 163 
       bounding box annotations generated during CivicFix Phase 9.2.1-C5.
       
[ ] B. PROVENANCE SEPARATION:
       I certify that I am NOT the individual known as "Sohel", Label Studio User ID 2 
       (sohelns1786), Label Studio User ID 3 (sohel1786), or C6 Reviewer ID 1001 
       (sohel_cv_reviewer), and that I have never used those accounts or pseudonyms.

[ ] C. WORKSTATION SEPARATION:
       I certify that I am conducting this review on my own separate computer/workstation 
       and that I do not share local operating system login credentials with the 
       project annotators.

[ ] D. CONFLICT OF INTEREST DISCLOSURE:
       I certify that I have no personal, academic, or financial conflict of interest 
       that would incentivize approving low-quality or inaccurate annotations.

[ ] E. SOLE MANUAL INSPECTION COMMITMENT:
       I certify that I will personally inspect every candidate frame at full resolution 
       and submit my own independent evaluation for every bounding box. I will NOT use 
       automated scripts, heuristics, or AI agents to complete these reviews.

4. SIGNATURE AND CERTIFICATION
I declare that the information provided above is true, complete, and accurate.

Digital Signature / Full Name: _________________________________________________
Date (YYYY-MM-DD): _____________________________________________________________
Location / Timezone: ___________________________________________________________
================================================================================
```

---

## 5. Verification Review & Authorization Protocol

Once the candidate submits the signed declaration:

1. **Document Verification:**
   The Project Owner inspects the completed declaration:
   - Verifies the signature matches the applicant.
   - Verifies all 5 attestation checkboxes are marked.
   - Verifies the professional email domain matches the stated affiliation.
2. **Cryptographic Sealing:**
   The Project Owner computes the SHA-256 hash of the plain-text document:
   ```bash
   sha256sum signed_declaration_marcus_vance.md
   # Example: a4f89d3c2e1b4a789...
   ```
3. **Audit Trail Recording:**
   The document is placed in `evidence/reviewer_attestations/{reviewer_id}_declaration.md`.
   The SHA-256 digest is permanently bound to the reviewer's record in `c6_reviewers_v2.attestation_hash`.
4. **Counter-Authorization:**
   The Project Owner signs off via the authorization endpoint:
   `POST /api/reviewers/{reviewer_id}/authorize`
   Recording the timestamp and authorizing identity in the immutable audit log.

---

## 6. Audit Re-verification Gate

During the final C6 campaign completion audit, the auditor must:
- Retrieve `attestation_hash` from `c6_reviewers_v2`.
- Verify that the physical declaration file exists in `evidence/`.
- Recompute the SHA-256 digest of the declaration file and assert an exact match.
- Confirm that the verified reviewer handle is attributable to all Cycle 2 review actions.

*(Independence Verification Protocol complete. Ready for implementation.)*

