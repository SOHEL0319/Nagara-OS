"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
TEST SUITE: FASTAPI ROUTE CONTRACTS & ENDPOINTS (ISOLATED TEST DATABASE)
"""

import unittest
import json
import os
import sys
from pathlib import Path
from fastapi import HTTPException

# Add C6 root to sys.path
C6_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(C6_ROOT))

from configs.c6_config import TEST_DATABASE_PATH
# Enforce isolated test database
os.environ["C6_DATABASE_PATH"] = str(TEST_DATABASE_PATH)

from database.c6_qa_database import init_database
from backend.routes.dashboard import get_dashboard
from backend.routes.tasks import list_tasks, get_task_detail, get_task_navigation
from backend.routes.reviews import (
    save_box_review,
    save_task_review,
    save_missed_finding,
    BoxReviewRequest,
    TaskReviewRequest,
    MissedFindingRequest
)
from backend.routes.reviewers import (
    get_all_reviewers,
    get_current_active_reviewer,
    create_reviewer,
    set_active_reviewer,
    clear_active_reviewer,
    ReviewerCreateRequest
)
from backend.routes.reports import download_csv_ledger, get_json_ledger, get_summary_report
from backend.routes.system import get_health, get_governance_status
from backend.services.reviewer_service import deactivate_all_reviewers


class TestC6ApiEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_database(TEST_DATABASE_PATH)

    def setUp(self):
        deactivate_all_reviewers(TEST_DATABASE_PATH)

    def tearDown(self):
        deactivate_all_reviewers(TEST_DATABASE_PATH)

    def test_dashboard_endpoint(self):
        data = get_dashboard()
        self.assertEqual(data["reviewer_status"], "REVIEWER NOT ASSIGNED")
        self.assertFalse(data["is_reviewer_assigned"])
        self.assertEqual(data["baseline_tasks"], 85)
        self.assertEqual(data["baseline_boxes"], 163)
        self.assertEqual(data["reviewed_boxes"], 0)
        self.assertEqual(data["reviewed_tasks"], 0)
        self.assertEqual(data["task_progress_pct"], 0.0)

    def test_tasks_list_endpoint(self):
        tasks = list_tasks()
        self.assertEqual(len(tasks), 85)

        # Queue filter tests
        tasks_a = list_tasks(queue="Queue A")
        self.assertEqual(len(tasks_a), 23)

        tasks_b = list_tasks(queue="Queue B")
        self.assertEqual(len(tasks_b), 62)

    def test_single_task_detail_and_nav(self):
        task = get_task_detail(1)
        self.assertEqual(task["task_id"], 1)
        self.assertEqual(len(task["boxes"]), 2)
        # Verify C5 annotator attribution is present
        self.assertIn("c5_completed_by_id", task)
        self.assertIn("c5_annotator_email", task)

        nav = get_task_navigation(1)
        self.assertIsNone(nav["prev_task_id"])
        self.assertEqual(nav["next_task_id"], 2)
        self.assertEqual(nav["total_tasks"], 85)

    def test_system_health(self):
        health = get_health()
        self.assertEqual(health["status"], "HEALTHY")
        self.assertEqual(health["c6_database"], "CONNECTED")
        self.assertEqual(health["c5_database"], "CONNECTED_READONLY")
        self.assertEqual(health["images_available"], 85)

    def test_system_governance(self):
        gov = get_governance_status()
        self.assertTrue(gov["overall_compliant"])
        self.assertEqual(gov["governance_status"], "COMPLIANT_LOCKED")
        self.assertTrue(gov["export_quarantine"]["compliant"])
        self.assertEqual(gov["export_quarantine"]["total_quarantine_files"], 85)
        self.assertEqual(len(gov["export_quarantine"]["violating_non_zero_files"]), 0)
        self.assertTrue(gov["c5_database_integrity"]["compliant"])

    def test_report_ledger_exports(self):
        csv_resp = download_csv_ledger()
        csv_text = csv_resp.body.decode("utf-8")
        lines = csv_text.strip().split("\n")
        self.assertEqual(len(lines), 164) # 1 header + 163 boxes

        json_resp = get_json_ledger()
        json_data = json.loads(json_resp.body.decode("utf-8"))
        self.assertIn("tasks", json_data)
        self.assertEqual(len(json_data["tasks"]), 85)

    def test_unassigned_reviewer_blocks_box_post(self):
        """Must return 403 Forbidden when reviewer is not assigned."""
        req = BoxReviewRequest(
            task_id=1,
            candidate_id="EXP11_PUB_RAD_POT_0003",
            box_id="_B7ukeMfke",
            box_index=0,
            qa_decision="PASS"
        )
        with self.assertRaises(HTTPException) as ctx:
            save_box_review(req)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("REVIEWER NOT ASSIGNED", ctx.exception.detail)

    def test_unassigned_reviewer_blocks_task_post(self):
        req = TaskReviewRequest(
            task_id=1,
            candidate_id="EXP11_PUB_RAD_POT_0003",
            overall_decision="PASS"
        )
        with self.assertRaises(HTTPException) as ctx:
            save_task_review(req)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("REVIEWER NOT ASSIGNED", ctx.exception.detail)

    def test_reviewer_eligibility_enforcement(self):
        """Registering User 2/3 must be blocked with 403 Forbidden."""
        req = ReviewerCreateRequest(
            username="annotator_user_2",
            email="annotator2@test.com",
            full_name="Annotator Two",
            activate=True
        )
        with self.assertRaises(HTTPException) as ctx:
            create_reviewer(req)
        self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
