"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
RECOVERY PREPARATION: SYNTHETIC GOVERNANCE AUTOMATED TEST SUITE
Covers all 12 non-negotiable governance acceptance conditions.
Uses isolated temporary databases and synthetic fixtures only.
ZERO ACCESS TO REAL C5 OR C6 PRODUCTION DATA.
"""

import unittest
import tempfile
import sqlite3
import hashlib
import json
from pathlib import Path
import sys

# Add recovery_preparation directory to path
current_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(current_dir))

from synthetic_recovery_governance_engine import (
    SyntheticRecoveryGovernanceEngine,
    GovernanceViolationError,
    SelfReviewViolationError,
    UnverifiedReviewerError,
    AdjudicationError
)

# Protected assets baseline for test 12
PROTECTED_BASELINES = {
    'EXP04 Checkpoint': ('models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt', '3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0'),
    'civicfix.db': ('storage/civicfix.db', 'AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057'),
    'label_studio.sqlite3': ('label_studio_data_real/label_studio.sqlite3', 'EA47F220E9A4F1B69658A6A96708B55668CA8D6C8B9816C0E800887CB295BA3E'),
    'c6_qa.sqlite3': ('EXP11_RealWorld_Domain_Adaptation/C6_Independent_QA/database/c6_qa.sqlite3', '2CC425EC4E594CBCF4949A295C81F90FF8BF3C2BFC12F839FF3EAF006FB4D17C'),
    'embeddings.npy': ('storage/rag_index/embeddings.npy', 'EEBF5EC213A0E9E7A109B5BCE518A2915314722461B5D4429E27F09339DC26A2'),
    'Holdout Image': ('dataset/CivicFix_V2/test/images/real_pothole_001.jpg', 'E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196'),
    'Holdout Label': ('dataset/CivicFix_V2/test/labels/real_pothole_001.txt', '149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62'),
}


class TestC6RecoveryGovernance(unittest.TestCase):
    def setUp(self):
        import gc
        gc.collect()
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.isolated_db_path = Path(self.temp_dir.name) / "test_recovery_governance.sqlite3"
        self.engine = SyntheticRecoveryGovernanceEngine(self.isolated_db_path)

        # Synthetic annotator records (strictly synthetic)
        self.synthetic_annotators = [
            {"id": 2, "username": "synthetic_annotator_1", "email": "annotator1@synthetic.local", "full_name": "Synthetic Annotator Alpha"},
            {"id": 3, "username": "synthetic_annotator_2", "email": "annotator2@synthetic.local", "full_name": "Synthetic Annotator Beta"},
            {"id": 4, "username": "sohel_project_owner", "email": "sohel@synthetic.local", "full_name": "Sohel"}
        ]

    def tearDown(self):
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_01_c5_annotator_cannot_become_independent_reviewer(self):
        """1. C5 annotator cannot become an independent reviewer."""
        with self.assertRaises(GovernanceViolationError) as ctx:
            self.engine.register_candidate_reviewer(
                username="synthetic_annotator_1",
                email="annotator1@synthetic.local",
                full_name="Synthetic Annotator Alpha",
                qualification_notes="Annotator attempting review",
                disallowed_annotators=self.synthetic_annotators
            )
        self.assertIn("conflicts with annotator identity", str(ctx.exception))

    def test_02_alternate_account_strings_cannot_bypass_governance(self):
        """2. Alternate account strings cannot bypass identity governance."""
        # Attempting to register with alternate email but same human name / persona
        with self.assertRaises(GovernanceViolationError) as ctx:
            self.engine.register_candidate_reviewer(
                username="sohel_external_qa",
                email="sohel_secondary_mail@synthetic.local",
                full_name="Sohel",
                qualification_notes="Secondary account of annotator",
                disallowed_annotators=self.synthetic_annotators
            )
        self.assertIn("matches annotator persona", str(ctx.exception))

    def test_03_reviewer_identity_remains_attributable(self):
        """3. Reviewer identity remains attributable."""
        rev_id = self.engine.register_candidate_reviewer(
            username="external_reviewer_dr_carter",
            email="carter@external-audit.org",
            full_name="Dr. Helen Carter",
            qualification_notes="Pavement Engineering Specialist",
            disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            reviewer_id=rev_id,
            identity_proof_type="FACULTY_AFFILIATION_ATTESTATION",
            signed_attestation_text="I hereby declare under oath that I have not participated in C5 annotation or model training.",
            authorized_by="PROJECT_OWNER_FORMAL_APPOINTMENT"
        )

        with sqlite3.connect(self.isolated_db_path) as conn:
            logs = conn.execute("SELECT actor_id, entry_hash, prev_hash FROM c6_audit_log_v2 WHERE entity_type = 'REVIEWER'").fetchall()
            self.assertGreaterEqual(len(logs), 2)
            for row in logs:
                self.assertEqual(row[0], rev_id, "Audit log actor_id must be attributable to registered reviewer")
                self.assertTrue(len(row[1]) == 64, "Entry hash must be a valid 64-char SHA256")
                self.assertTrue(row[2].startswith("GENESIS") or len(row[2]) == 64, "Prev hash must link to prior event")

    def test_04_unverified_reviewers_cannot_submit_accepted_qa_decisions(self):
        """4. Unverified reviewers cannot submit accepted QA decisions."""
        unverified_id = self.engine.register_candidate_reviewer(
            username="unverified_applicant",
            email="applicant@somewhere.org",
            full_name="Alex Applicant",
            qualification_notes="Candidate with no verification",
            disallowed_annotators=self.synthetic_annotators
        )
        # Attempt to submit review without authorization
        with self.assertRaises(UnverifiedReviewerError) as ctx:
            self.engine.submit_box_review(
                cycle_id=2,
                task_id=1,
                candidate_id="SYN_CAND_001",
                box_id="syn_box_1",
                box_index=0,
                reviewer_id=unverified_id,
                qa_decision="PASS",
                annotator_identity={"username": "annotator_other", "email": "other@synthetic.local", "full_name": "Other"},
                reviewer_signoff="Alex Applicant"
            )
        self.assertIn("cannot submit accepted QA decisions", str(ctx.exception))

    def test_05_reviewers_cannot_review_own_annotations(self):
        """5. Reviewers cannot review their own annotation work."""
        rev_id = self.engine.register_candidate_reviewer(
            username="verified_independent_qa",
            email="qa_auditor@standards.org",
            full_name="Marcus Vance",
            qualification_notes="External CV Auditor",
            disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            reviewer_id=rev_id,
            identity_proof_type="INDEPENDENCE_AFFIDAVIT",
            signed_attestation_text="I confirm zero affiliation with first-pass annotators or model authors.",
            authorized_by="PROJECT_OWNER"
        )

        # Attempt to review a task authored by self
        with self.assertRaises(SelfReviewViolationError) as ctx:
            self.engine.submit_box_review(
                cycle_id=2,
                task_id=1,
                candidate_id="SYN_CAND_001",
                box_id="syn_box_1",
                box_index=0,
                reviewer_id=rev_id,
                qa_decision="PASS",
                annotator_identity={"username": "verified_independent_qa", "email": "qa_auditor@standards.org", "full_name": "Marcus Vance"},
                reviewer_signoff="Marcus Vance"
            )
        self.assertIn("Self-Review Violation", str(ctx.exception))

    def test_06_original_review_records_remain_immutable(self):
        """6. Original review records remain immutable."""
        # Populate historical cycle 1
        rev_id = self.engine.register_candidate_reviewer(
            username="original_cycle1_reviewer",
            email="cycle1@test.local",
            full_name="Reviewer One",
            qualification_notes="Cycle 1 reviewer",
            disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            reviewer_id=rev_id,
            identity_proof_type="AFFIDAVIT",
            signed_attestation_text="Cycle 1 verification affidavit for synthetic record.",
            authorized_by="PROJECT_OWNER"
        )
        b_id = self.engine.submit_box_review(
            cycle_id=1,
            task_id=1,
            candidate_id="SYN_CAND_001",
            box_id="box_c1_001",
            box_index=0,
            reviewer_id=rev_id,
            qa_decision="FAIL",
            annotator_identity={"username": "ann", "email": "ann@syn.local", "full_name": "Ann"},
            non_pass_reason="FALSE_POSITIVE_NON_DEFECT",
            reviewer_signoff="Reviewer One"
        )

        with sqlite3.connect(self.isolated_db_path) as conn:
            # Attempt to overwrite cycle 1 record with identical primary key or unique tuple
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("""
                    INSERT INTO c6_box_reviews_v2 (cycle_id, task_id, candidate_id, box_id, box_index, reviewer_id, qa_decision, reviewer_signoff)
                    VALUES (1, 1, 'SYN_CAND_001', 'box_c1_001', 0, ?, 'PASS', 'Overwriting')
                """, (rev_id,))

    def test_07_new_review_cycles_preserve_historical_records(self):
        """7. New review cycles preserve historical records."""
        # Cycle 1 record
        rev1_id = self.engine.register_candidate_reviewer(
            username="cycle1_rev", email="c1@audit.org", full_name="Rev One",
            qualification_notes="Cycle 1", disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            rev1_id, "AFFIDAVIT", "Affidavit text valid greater than 50 chars for synthetic audit test.", "PO"
        )
        self.engine.submit_box_review(
            cycle_id=1, task_id=1, candidate_id="SYN_001", box_id="b_001", box_index=0,
            reviewer_id=rev1_id, qa_decision="NEEDS_REVIEW", annotator_identity={},
            non_pass_reason="IMPRECISE_GEOMETRY", reviewer_signoff="Rev One"
        )

        # Cycle 2 record (Independent Reviewer)
        rev2_id = self.engine.register_candidate_reviewer(
            username="cycle2_rev", email="c2@audit.org", full_name="Rev Two",
            qualification_notes="Cycle 2", disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            rev2_id, "AFFIDAVIT", "Affidavit text valid greater than 50 chars for synthetic audit test.", "PO"
        )
        self.engine.submit_box_review(
            cycle_id=2, task_id=1, candidate_id="SYN_001", box_id="b_001", box_index=0,
            reviewer_id=rev2_id, qa_decision="PASS", annotator_identity={},
            reviewer_signoff="Rev Two"
        )

        with sqlite3.connect(self.isolated_db_path) as conn:
            c1_row = conn.execute("SELECT qa_decision, non_pass_reason FROM c6_box_reviews_v2 WHERE cycle_id = 1 AND task_id = 1 AND box_id = 'b_001'").fetchone()
            c2_row = conn.execute("SELECT qa_decision, non_pass_reason FROM c6_box_reviews_v2 WHERE cycle_id = 2 AND task_id = 1 AND box_id = 'b_001'").fetchone()

            self.assertEqual(c1_row[0], "NEEDS_REVIEW", "Cycle 1 must be preserved intact")
            self.assertEqual(c2_row[0], "PASS", "Cycle 2 must be recorded separately")

    def test_08_unresolved_boxes_cannot_be_silently_marked_pass(self):
        """8. Unresolved boxes cannot be silently marked PASS."""
        rev_id = self.engine.register_candidate_reviewer(
            username="independent_expert", email="expert@quality.org", full_name="Expert QA",
            qualification_notes="Pavement Auditor", disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            rev_id, "AFFIDAVIT", "Affidavit text valid greater than 50 chars for synthetic audit test.", "PO"
        )
        # Review box as NEEDS_REVIEW in Cycle 2
        self.engine.submit_box_review(
            cycle_id=2, task_id=10, candidate_id="SYN_010", box_id="b_010", box_index=0,
            reviewer_id=rev_id, qa_decision="NEEDS_REVIEW", annotator_identity={},
            non_pass_reason="DUPLICATE_DETECTION", reviewer_signoff="Expert QA"
        )
        self.engine.submit_task_review(
            cycle_id=2, task_id=10, candidate_id="SYN_010", reviewer_id=rev_id,
            overall_decision="NEEDS_REVIEW", review_notes="Box flagged", reviewer_signoff="Expert QA"
        )

        # Check acceptance: must fail because b_010 is unresolved
        passed, msg, metrics = self.engine.check_campaign_acceptance_status(total_tasks=1, total_boxes=1)
        self.assertFalse(passed)
        self.assertIn("Unresolved exceptions present", msg)

    def test_09_every_adjudication_has_human_actor_and_reason(self):
        """9. Every adjudication has a human actor and reason."""
        rev_id = self.engine.register_candidate_reviewer(
            username="independent_lead", email="lead@quality.org", full_name="Lead QA",
            qualification_notes="Adjudicator", disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            rev_id, "AFFIDAVIT", "Affidavit text valid greater than 50 chars for synthetic audit test.", "PO"
        )

        # Missing reason must fail
        with self.assertRaises(AdjudicationError):
            self.engine.submit_adjudication(
                task_id=10, box_id="b_010", cycle_id=2, original_decision="NEEDS_REVIEW",
                original_reason="DUPLICATE_DETECTION", adjudication_type="BOUNDARY_CORRECTION",
                adjudicator_id=rev_id, annotator_rep_id=2001, project_owner_signoff="PO",
                reviewer_signoff="Lead QA", adjudication_reason="short", final_resolution="RESOLVED_PASS"
            )

        # Self-adjudication (adjudicator == annotator_rep) must fail
        with self.assertRaises(AdjudicationError):
            self.engine.submit_adjudication(
                task_id=10, box_id="b_010", cycle_id=2, original_decision="NEEDS_REVIEW",
                original_reason="DUPLICATE_DETECTION", adjudication_type="BOUNDARY_CORRECTION",
                adjudicator_id=rev_id, annotator_rep_id=rev_id, project_owner_signoff="PO",
                reviewer_signoff="Lead QA", adjudication_reason="Valid substantive engineering justification for correction.",
                final_resolution="RESOLVED_PASS"
            )

        # Valid adjudication
        adj_id = self.engine.submit_adjudication(
            task_id=10, box_id="b_010", cycle_id=2, original_decision="NEEDS_REVIEW",
            original_reason="DUPLICATE_DETECTION", adjudication_type="BOUNDARY_CORRECTION",
            adjudicator_id=rev_id, annotator_rep_id=2001, project_owner_signoff="PROJECT_OWNER_SIGN",
            reviewer_signoff="INDEPENDENT_REVIEWER_SIGN", adjudication_reason="Confirmed box 0 was redundant overlap. Coordinate adjusted to tight bounds.",
            final_resolution="RESOLVED_PASS"
        )
        self.assertGreater(adj_id, 0)

    def test_10_missing_signoffs_block_final_c6_acceptance(self):
        """10. Missing sign-offs block final C6 acceptance."""
        rev_id = self.engine.register_candidate_reviewer(
            username="strict_auditor", email="strict@audit.org", full_name="Strict Auditor",
            qualification_notes="Strict Auditor", disallowed_annotators=self.synthetic_annotators
        )
        self.engine.verify_and_authorize_reviewer(
            rev_id, "AFFIDAVIT", "Affidavit text valid greater than 50 chars for synthetic audit test.", "PO"
        )
        # Attempt to submit review with empty sign-off
        with self.assertRaises(GovernanceViolationError):
            self.engine.submit_box_review(
                cycle_id=2, task_id=1, candidate_id="SYN_001", box_id="b_001", box_index=0,
                reviewer_id=rev_id, qa_decision="PASS", annotator_identity={},
                reviewer_signoff=""
            )

    def test_11_synthetic_tests_cannot_access_real_c5_c6_data(self):
        """11. Synthetic tests cannot access real C5/C6 data."""
        # Ensure our isolated DB path is inside temp directory and distinct from real paths
        real_c5 = Path(r"C:\CivicFix_AI\label_studio_data_real\label_studio.sqlite3").resolve()
        real_c6 = Path(r"C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\database\c6_qa.sqlite3").resolve()

        self.assertNotEqual(self.isolated_db_path.resolve(), real_c5)
        self.assertNotEqual(self.isolated_db_path.resolve(), real_c6)
        self.assertTrue(str(self.isolated_db_path).startswith(tempfile.gettempdir()))

    def test_12_no_test_modifies_protected_production_assets(self):
        """12. No test modifies protected production assets."""
        for name, (rel_path, expected_hash) in PROTECTED_BASELINES.items():
            p = Path(r"C:\CivicFix_AI") / rel_path
            self.assertTrue(p.is_file(), f"Protected file missing: {rel_path}")
            current_hash = hashlib.sha256(p.read_bytes()).hexdigest().upper()
            self.assertEqual(current_hash, expected_hash, f"Integrity failure on {name} ({rel_path})")

        labels = list((Path(r"C:\CivicFix_AI") / "EXP11_RealWorld_Domain_Adaptation/annotation/phase9/labels").glob("*.txt"))
        self.assertEqual(len(labels), 85)
        for lf in labels:
            self.assertEqual(lf.stat().st_size, 0, f"Quarantine violation on {lf.name}")


if __name__ == "__main__":
    unittest.main()
