"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TEST SUITE: REVIEWER ELIGIBILITY & WORKFLOW GATING (ISOLATED TEST DATABASE)
"""

import unittest
import os
import sys
from pathlib import Path

# Add C6 root to sys.path
C6_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(C6_ROOT))

from configs.c6_config import TEST_DATABASE_PATH
# Enforce isolated test database
os.environ["C6_DATABASE_PATH"] = str(TEST_DATABASE_PATH)

from database.c6_qa_database import init_database
from backend.services.reviewer_service import (
    validate_reviewer_eligibility,
    register_reviewer,
    get_active_reviewer,
    deactivate_all_reviewers,
    ReviewerEligibilityError
)
from backend.services.qa_ledger_service import (
    record_box_review,
    record_task_review,
    add_missed_finding,
    NoActiveReviewerError,
    SelfReviewViolationError
)


class TestReviewerEligibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_database(TEST_DATABASE_PATH)

    def setUp(self):
        deactivate_all_reviewers(TEST_DATABASE_PATH)

    def tearDown(self):
        deactivate_all_reviewers(TEST_DATABASE_PATH)

    def test_c5_annotator_user_ids_rejected(self):
        """C5 User IDs 2 and 3 must raise ReviewerEligibilityError."""
        with self.assertRaises(ReviewerEligibilityError):
            validate_reviewer_eligibility("test_user", "test@test.com", "Test User", c5_user_id=2)

        with self.assertRaises(ReviewerEligibilityError):
            validate_reviewer_eligibility("test_user", "test@test.com", "Test User", c5_user_id=3)

    def test_c5_annotator_usernames_rejected(self):
        """Disallowed usernames must be rejected."""
        for user in ["annotator_user_2", "annotator_user_3", "sohelns1786", "sohel1786"]:
            with self.assertRaises(ReviewerEligibilityError):
                validate_reviewer_eligibility(user, "valid@test.com", "Candidate")

    def test_c5_annotator_emails_rejected(self):
        """Disallowed emails must be rejected."""
        for email in ["sohelns1786@gmail.com", "sohel1786@gmail.com"]:
            with self.assertRaises(ReviewerEligibilityError):
                validate_reviewer_eligibility("valid_user", email, "Candidate")

    def test_unassigned_reviewer_blocks_review_submissions(self):
        """No decisions can be written when active reviewer is None."""
        self.assertIsNone(get_active_reviewer(TEST_DATABASE_PATH))

        with self.assertRaises(NoActiveReviewerError):
            record_box_review(
                task_id=1,
                candidate_id="EXP11_PUB_RAD_POT_0003",
                box_id="_B7ukeMfke",
                box_index=0,
                qa_decision="PASS",
                db_path=TEST_DATABASE_PATH
            )

        with self.assertRaises(NoActiveReviewerError):
            record_task_review(
                task_id=1,
                candidate_id="EXP11_PUB_RAD_POT_0003",
                overall_decision="PASS",
                db_path=TEST_DATABASE_PATH
            )

        with self.assertRaises(NoActiveReviewerError):
            add_missed_finding(
                task_id=1,
                candidate_id="EXP11_PUB_RAD_POT_0003",
                x_percent=10.0,
                y_percent=10.0,
                width_percent=20.0,
                height_percent=20.0,
                reason="Missed pothole",
                db_path=TEST_DATABASE_PATH
            )

    def test_reviewer_cannot_approve_own_c5_annotations(self):
        """
        Verify that a reviewer cannot evaluate or approve their own C5 annotations.
        In C5:
        - Task 1 was completed by User ID 2 (sohelns1786@gmail.com)
        - Task 38 was completed by User ID 3 (sohel1786@gmail.com)
        """
        # Register a reviewer who claims C5 user ID 2 (if registered by bypassing check, or simulating)
        # Register an independent reviewer with C5 user ID 4 (external/other)
        rev = register_reviewer(
            username="external_qa_specialist",
            email="qa_specialist@independent-audit.org",
            full_name="External QA Auditor",
            c5_user_id=10, # Not 2 or 3
            activate=True,
            db_path=TEST_DATABASE_PATH
        )
        self.assertGreaterEqual(rev["id"], 1001, "Reviewer ID must not collide with C5 user IDs")

        # Now simulate a reviewer attempting to review their own work by changing reviewer email to match annotator
        rev_self = {
            "id": 1002,
            "username": "mock_annotator_2",
            "email": "sohelns1786@gmail.com",
            "c5_user_id": 2
        }
        from backend.services.qa_ledger_service import _verify_reviewer_and_task_independence
        with self.assertRaises((SelfReviewViolationError, ReviewerEligibilityError)):
            _verify_reviewer_and_task_independence(task_id=1, reviewer=rev_self)

        rev_self_3 = {
            "id": 1003,
            "username": "mock_annotator_3",
            "email": "sohel1786@gmail.com",
            "c5_user_id": 3
        }
        with self.assertRaises((SelfReviewViolationError, ReviewerEligibilityError)):
            _verify_reviewer_and_task_independence(task_id=38, reviewer=rev_self_3)


if __name__ == "__main__":
    unittest.main()
