"""
CivicFix AI — Groq Intelligence Service Integration Tests
Tests:
1. Environment configuration loading and secret shielding (zero key leakage).
2. Safe unconfigured error handling when key is missing.
3. REST API endpoints (/api/ai/status, /api/ai/chat, /api/ai/explain-detection, /api/ai/summarize-report, /api/ai/guidance).
4. Health endpoint enrichment with Groq status.
5. Prompt safety, grounding rules, and input size validation.
6. Error handling for timeouts, rate limits, and network errors.
7. Preservation of existing YOLO, SQLite, and Firebase integration.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Ensure sandbox test isolation & offline mock mode before importing application modules
os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

# Use socket-free InProcessTestClient for fast, deterministic sandbox execution
from tests.test_r05_resident_reporting_workflow import InProcessTestClient as TestClient
from civicfix_service.api import app, get_db, set_api_storage_dirs, reset_api_storage_dirs
from core.groq_service import GroqService, get_groq_service, DEFAULT_GROQ_MODEL
from core.database import DatabaseManager


class TestGroqIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.test_storage = BASE_DIR / "storage" / "test_groq_temp"
        cls.test_storage.mkdir(parents=True, exist_ok=True)
        set_api_storage_dirs(uploads=cls.test_storage / "uploads", annotated=cls.test_storage / "annotated")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.close()
        except Exception:
            pass
        reset_api_storage_dirs()
        DatabaseManager.restore_production_instance()
        import shutil
        if cls.test_storage.exists():
            shutil.rmtree(cls.test_storage, ignore_errors=True)

    def tearDown(self):
        GroqService.reset_instance_for_testing(mock_mode=False)

    # 1. Environment Loading & Secret Shielding
    def test_01_environment_configuration_loading(self):
        """Verifies environment variables load properly and secret key is NEVER exposed."""
        svc = GroqService.get_instance()
        status = svc.get_status()
        self.assertIn("service", status)
        self.assertIn("provider", status)
        self.assertEqual(status["provider"], "Groq")
        self.assertIn("model", status)
        self.assertIn("supported_models", status)

        # Ensure no key value is ever exposed in status dict
        status_str = json.dumps(status)
        self.assertNotIn("gsk_", status_str)
        self.assertNotIn("api_key", status)

    # 2. Safe Unconfigured Error Handling
    def test_02_unconfigured_service_behavior(self):
        """When GROQ_API_KEY is empty/missing, endpoints return a safe 503 without crashing."""
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}, clear=False):
            svc = GroqService.reset_instance_for_testing(mock_mode=False)
            res = svc.chat_citizen("Hello CivicFix")
            self.assertFalse(res["success"])
            self.assertEqual(res["code"], "SERVICE_UNCONFIGURED")

            # Test through API endpoint
            resp = self.client.post("/api/ai/chat", json={"message": "Hello"})
            self.assertEqual(resp.status_code, 503)
            data = resp.json()
            self.assertIn("detail", data)
            self.assertIn("unconfigured", data["detail"].lower())

    # 3. Status Endpoint
    def test_03_ai_status_endpoint(self):
        """GET /api/ai/status returns public telemetry and supported models."""
        resp = self.client.get("/api/ai/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["provider"], "Groq")
        self.assertIn("llama-3.3-70b-versatile", data["supported_models"])
        self.assertNotIn("api_key", data)

    # 4. Health Endpoint Includes AI Status
    def test_04_health_endpoint_includes_ai(self):
        """GET /api/health includes groq_service metadata while preserving overall health."""
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("groq_service", data)
        self.assertIn("status", data["groq_service"])
        self.assertIn("model", data["groq_service"])
        self.assertIn("database", data)
        self.assertIn("firestore", data)
        self.assertIn("model", data)

    # 5. Mocked Chat Citizen
    def test_05_mocked_chat_citizen(self):
        """POST /api/ai/chat provides citizen assistance in mock mode."""
        GroqService.reset_instance_for_testing(
            mock_mode=True,
            mock_response="You can report a pothole by uploading a clear daytime photo from 2 meters away."
        )
        payload = {
            "message": "How do I take a picture of a pothole?",
            "history": [
                {"role": "user", "content": "Hi"},
                {"role": "assistant", "content": "Hello! How can I assist you?"}
            ]
        }
        resp = self.client.post("/api/ai/chat", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertIn("pothole", data["content"])
        self.assertIn("disclaimer", data)

    # 6. Chat Input Validation
    def test_06_chat_input_validation(self):
        """Rejects empty messages and restricts input length."""
        # Empty message
        resp = self.client.post("/api/ai/chat", json={"message": ""})
        self.assertEqual(resp.status_code, 422)

        # Message exceeding 1000 characters
        long_msg = "x" * 1005
        resp = self.client.post("/api/ai/chat", json={"message": long_msg})
        self.assertEqual(resp.status_code, 422)

    # 7. Mocked Explain Detection
    def test_07_mocked_explain_detection(self):
        """POST /api/ai/explain-detection translates YOLO findings into plain language."""
        GroqService.reset_instance_for_testing(
            mock_mode=True,
            mock_response="One confirmed pothole was detected with high confidence (85%). Road repair is advised."
        )
        payload = {
            "quality_gate_passed": True,
            "quality_gate_reason": "",
            "detections": [
                {"class_id": 0, "class_name": "pothole", "confidence": 0.852, "bbox": [100, 150, 250, 300]}
            ],
            "decision_tier": "CONFIRMED_ISSUE"
        }
        resp = self.client.post("/api/ai/explain-detection", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertIn("pothole", data["content"].lower())

    # 8. Grounding: Zero Detections Handled Without Hallucinations
    def test_08_grounding_zero_detections(self):
        """Verifies explanation correctly reflects 0 detections when model detects no defects."""
        svc = GroqService.reset_instance_for_testing(mock_mode=True, mock_response="No road damage was identified in this photo.")
        result = svc.explain_detection({
            "quality_gate_passed": True,
            "detections": [],
            "decision_tier": "NO_CIVIC_ISSUE_DETECTED"
        })
        self.assertTrue(result["success"])
        self.assertEqual(result["grounded_facts"]["potholes"], 0)
        self.assertEqual(result["grounded_facts"]["garbage"], 0)

    # 9. Quality Gate Failure Explanation
    def test_09_quality_gate_failure_explanation(self):
        """Verifies explanation correctly handles quality gate rejection."""
        svc = GroqService.reset_instance_for_testing(mock_mode=True, mock_response="The photo is too blurry for AI inspection. Please retake.")
        result = svc.explain_detection({
            "quality_gate_passed": False,
            "quality_gate_reason": "Image blur detected (Laplacian variance < 100)",
            "detections": [],
            "decision_tier": "UNSUPPORTED_ROAD_INSPECTION_IMAGE"
        })
        self.assertTrue(result["success"])
        self.assertFalse(result["grounded_facts"]["quality_passed"])

    # 10. Mocked Summarize Report
    def test_10_mocked_summarize_report(self):
        """POST /api/ai/summarize-report generates structured incident analysis."""
        GroqService.reset_instance_for_testing(
            mock_mode=True,
            mock_response="Priority: HIGH. Location: MG Road. One severe road cavity requiring asphalt patch crew."
        )
        payload = {
            "report_id": "CF-2026-TEST01",
            "issue_type": "pothole",
            "status": "NEW",
            "city": "Bengaluru",
            "detection_count": 1,
            "max_confidence": 0.89,
            "priority": "HIGH"
        }
        resp = self.client.post("/api/ai/summarize-report", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertIn("Priority", data["content"])

    # 11. Guidance Endpoint
    def test_11_guidance_endpoint(self):
        """POST /api/ai/guidance provides safety-first photography tips."""
        GroqService.reset_instance_for_testing(
            mock_mode=True,
            mock_response="1. Stand in a safe area off the roadway. 2. Capture the pothole in daylight from 2-3 meters."
        )
        resp = self.client.post("/api/ai/guidance", json={"issue_type": "pothole", "query": "photo angle"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])

    # 12. Provider Error Mapping
    def test_12_provider_error_mapping(self):
        """Verifies rate limits, timeouts, and auth errors map to safe sanitized error codes."""
        svc = GroqService.get_instance()
        svc._override_key = "fake_key_for_testing"

        mock_client = MagicMock()
        from groq import RateLimitError, APITimeoutError, AuthenticationError
        
        # Test Rate Limit
        mock_client.chat.completions.create.side_effect = RateLimitError(
            message="Rate limit reached",
            response=MagicMock(status_code=429),
            body={"error": {"message": "Rate limit"}}
        )
        with patch.object(svc, "_get_client", return_value=mock_client):
            res = svc.chat_citizen("Test rate limit")
            self.assertFalse(res["success"])
            self.assertEqual(res["code"], "RATE_LIMIT_EXCEEDED")

        # Test Timeout
        mock_client.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())
        with patch.object(svc, "_get_client", return_value=mock_client):
            res = svc.chat_citizen("Test timeout")
            self.assertFalse(res["success"])
            self.assertEqual(res["code"], "TIMEOUT")

        # Test Authentication Error
        mock_client.chat.completions.create.side_effect = AuthenticationError(
            message="Invalid API Key",
            response=MagicMock(status_code=401),
            body={"error": {"message": "Invalid Key"}}
        )
        with patch.object(svc, "_get_client", return_value=mock_client):
            res = svc.chat_citizen("Test auth error")
            self.assertFalse(res["success"])
            self.assertEqual(res["code"], "AUTHENTICATION_FAILED")
            # Verify raw fake key is NOT present in error message
            self.assertNotIn("fake_key_for_testing", res["error"])


if __name__ == "__main__":
    unittest.main()

