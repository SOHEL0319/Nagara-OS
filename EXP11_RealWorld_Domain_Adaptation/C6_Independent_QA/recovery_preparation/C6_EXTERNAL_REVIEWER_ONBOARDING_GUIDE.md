# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# EXTERNAL INDEPENDENT REVIEWER ONBOARDING GUIDE

**Document Reference:** `C6-RECOVERY-ONBOARD-001`  
**Target Audience:** Project Owner, Quality Assurance Lead, Appointed External Reviewers  
**Role Scope:** Second-Party Quality Assurance Reviewer (Phase 9.2.1-C6)  
**Governing Standard:** CivicFix AI Quality Assurance Charter & Rule G-04 (Separation of Duties)  
**Publication Date:** 2026-11-12  

---

## 1. Governance Objectives & Scope

The purpose of this guide is to establish a rigorous, transparent, and privacy-respecting standard operating procedure (SOP) for identifying, qualifying, onboarding, and managing an **authentic, external, independent human reviewer** for the CivicFix AI Phase C6 dataset verification campaign.

### Core Non-Negotiable Tenets:
1. **The Two-Person Rule (Rule G-04):** No individual who participated in creating, modifying, or supervising Phase C5 first-pass annotations may act as the independent reviewer for those annotations.
2. **Substance Over Syntax:** Independence is an attribute of the physical human being, not of a username, email string, or database primary key. An alternative account used by the same person remains disqualified.
3. **Proportionate Verification:** The project does not collect intrusive personal documents (such as government national ID numbers, passports, or banking info). Verification relies on professional/academic identity, verifiable communication channels, and legally binding written attestations.
4. **No Automated Approval:** An applicant is never approved automatically solely because their email address ends with `.edu`, `.ac.uk`, or `.org`. Explicit Project Owner review and authorization are mandatory.

---

## 2. Reviewer Eligibility & Disqualification Criteria

### 2.1 Disqualification Criteria (Mandatory Exclusions)
A candidate is **strictly disqualified** if they:
- Created or submitted annotations during Phase 9.2.1-C5 (specifically Label Studio User ID 2 `sohelns1786` and User ID 3 `sohel1786`).
- Created or submitted reviews under the superseded Cycle 1 account (`sohel_cv_reviewer`).
- Have shared a workstation login or physical operating environment with the primary annotator during active annotation sessions.
- Possess a direct financial or academic conflict of interest in rubber-stamping dataset approval without rigorous review.

### 2.2 Qualification Requirements (Desired Competencies)
To ensure high-quality reviews, the candidate must demonstrate:
- Basic proficiency with computer vision annotation standards (bounding box tightness, class semantics, object containment).
- Familiarity with pavement distress criteria (ASTM D6433 or general road surface maintenance concepts).
- Ability to distinguish authentic structural asphalt cavity collapse from non-structural anomalies (surface oil stains, utility trench seals, manholes, shadows, water accumulation).
- Willingness to personally inspect all 85 candidate images and evaluate each bounding box independently.

---

## 3. Four-Step Onboarding Workflow

```mermaid
flowchart TD
    A["1. Candidate Sourcing & Pre-Screening"] --> B["2. Identity Verification & Attestation"]
    B --> C["3. Account Provisioning (Status: UNVERIFIED)"]
    C --> D["4. Formal Authorization & Activation by Project Owner"]
    D --> E["5. Commencing Cycle 2 Independent Review"]
```

### Step 1: Candidate Sourcing & Pre-Screening
1. The Project Owner identifies an eligible external candidate:
   - Example sources: University computer vision / civil engineering student peer, external academic researcher, professional GIS/data quality auditor, or independent engineering colleague.
2. Initial suitability interview: Ensure the candidate has access to a modern browser and can dedicate approximately 1 to 2 hours for inspecting 85 frames.

### Step 2: Identity Verification & Independence Attestation
1. **Verifiable Communication:** Contact the candidate via an established, verifiable communication channel (e.g., verified university email, institutional directory listing, professional LinkedIn/GitHub profile).
2. **Independence Attestation Submission:**
   The candidate must complete and sign the **CivicFix AI Independence Declaration** (template provided in `C6_INDEPENDENCE_VERIFICATION_PROTOCOL.md`).
   - The declaration certifies:
     - Full legal name and institutional/professional affiliation.
     - Confirmation of zero prior involvement in C5 annotation authoring.
     - Commitment to personal, manual visual inspection (no automated tools or AI assistance).
     - Absence of conflicts of interest.
3. **Archiving:** The signed declaration is cryptographically hashed (SHA-256) and archived in `evidence/reviewer_attestations/`.

### Step 3: Account Provisioning (Staging State)
1. Account creation is executed via the C6 Management Console or API:
   ```json
   POST /api/reviewers
   {
     "username": "dr_marcus_vance",
     "email": "m.vance@university-institute.edu",
     "full_name": "Dr. Marcus Vance",
     "qualification_notes": "Adjunct Professor of Civil Engineering; 5+ years asphalt pavement inspection",
     "activate": false
   }
   ```
2. **Initial State:** The account is created with `verification_status = 'UNVERIFIED'` and `is_active = 0`.
3. In this state, the reviewer cannot log in or submit any accepted QA decisions.

### Step 4: Formal Authorization & Activation by Project Owner
1. The Project Owner reviews the candidate's documentation, confirms identity, and inspects the signed attestation hash.
2. The Project Owner executes the formal appointment:
   ```json
   POST /api/reviewers/{reviewer_id}/authorize
   {
     "authorized_by": "PROJECT_OWNER_SOHEL",
     "identity_proof_type": "FACULTY_DIRECTORY_AND_SIGNED_AFFIDAVIT",
     "attestation_hash": "a4f89d...3c2",
     "authorization_notes": "Verified faculty listing; signed declaration archived."
   }
   ```
3. The system transitions the account to `verification_status = 'VERIFIED_INDEPENDENT'`, records the authorization event in the hash-chained audit log, and sets `is_active = 1`.

---

## 4. Secure Remote Access Architecture

To prevent physical workstation sharing and ensure geographic/machine separation:

### Recommended Option: Loopback Forwarding over Secure SSH
1. The C6 backend server runs on the host workstation at `127.0.0.1:8095`.
2. A secure SSH reverse tunnel or VPN port forward is established:
   ```powershell
   # Host workstation opens secure forwarding
   ssh -R 8095:127.0.0.1:8095 user@secure-jumpbox.org
   ```
3. The external reviewer accesses the application from their own personal computer:
   ```powershell
   ssh -L 8095:127.0.0.1:8095 user@secure-jumpbox.org
   # Opens in reviewer's browser: http://localhost:8095
   ```
4. This architecture guarantees:
   - Full data isolation.
   - Independent client IP / user-agent attribution.
   - Zero physical co-location on the developer machine.

---

## 5. Reviewer Conduct & Operational Rules

1. **Sole Personal Inspection:** The reviewer must personally evaluate each candidate frame. Delegating tasks to research assistants, third parties, or scripts is prohibited.
2. **Standard Non-Pass Reason Taxonomy:** When marking a box as `NEEDS_REVIEW` or `FAIL`, the reviewer must select an authentic technical reason (`IMPRECISE_GEOMETRY`, `FALSE_POSITIVE_NON_DEFECT`, `DUPLICATE_DETECTION`, `INCORRECT_LABEL`).
3. **Mandatory Sign-Off:** Every task review and box decision requires the reviewer's authenticated handle in the sign-off field.

---

## 6. Reviewer Suspension & Removal Protocol

To protect data integrity, the system provides documented procedures for deactivating or disqualifying a reviewer:

### Suspension Conditions:
- Evidence of automated/bot script execution.
- Discrepancy identified in reviewer identity documentation.
- Conflict of interest discovered post-appointment.
- Request by the reviewer to withdraw from the campaign.

### Removal Procedure:
1. **Immediate Deactivation:**
   ```json
   POST /api/reviewers/{reviewer_id}/deactivate
   ```
   Transitions `is_active = 0`, instantly terminating review submission rights.
2. **Audit Attribution:**
   `log_audit` records action `REVIEWER_SUSPENDED` with reason code.
3. **Decision Disposition:**
   If a reviewer is removed for integrity violations, all decisions authored by that reviewer within Cycle 2 are marked `SUSPENDED_VOID`, and a replacement independent reviewer is appointed.

---

## 7. Onboarding Checklist for Project Owner

- [ ] External candidate identified with zero C5 annotation involvement.
- [ ] Identity verified through institutional or professional directory.
- [ ] Independence Declaration signed, dated, and SHA-256 hashed.
- [ ] Candidate account created in `UNVERIFIED` state (`is_active = 0`).
- [ ] Project Owner executed formal authorization endpoint with attestation hash.
- [ ] Secure remote access verified from external reviewer's separate workstation.
- [ ] Reviewer verified able to view Task 1 on `http://localhost:8095`.
- [ ] Kick-off briefing completed covering ASTM D6433 defect criteria.

*(Onboarding guide complete. Ready for implementation.)*

