# Phase 2B Isolated Test Configuration
import os
from pathlib import Path

# Enforce strict offline and testing mode flags
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

# Safe test paths (NO production database or secrets)
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SYNTHETIC_DATA_DIR = WORKSPACE_ROOT / "synthetic_data"
SYNTHETIC_DB_DIR = SYNTHETIC_DATA_DIR / "databases"
SYNTHETIC_FIXTURES_DIR = SYNTHETIC_DATA_DIR / "fixtures"

os.environ["CIVICFIX_STORAGE_DIR"] = str(SYNTHETIC_DATA_DIR)
os.environ["CIVICFIX_SECRET_KEY"] = "test_secret_key_for_phase2b_isolated_testing_only_32bytes"
os.environ["FIREBASE_SERVICE_ACCOUNT_KEY"] = "mock_service_account_for_test.json"
os.environ["FIREBASE_PROJECT_ID"] = "civicfix-ai-f43bc"
