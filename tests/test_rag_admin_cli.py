"""
CivicFix AI — Phase 4: Safe Knowledge Ingestion CLI & Operational Health Tests
Tests:
1. CLI status subcommand outputs safe operational telemetry without secrets.
2. CLI list subcommand enumerates sources with approval status and integrity.
3. CLI validate subcommand rigorously tests SHA-256 and path containment.
4. CLI build with --dry-run simulates ingestion non-destructively.
5. CLI build atomic rebuild creates intact index files without data loss.
6. CLI query subcommand returns MATCH on answerable and INSUFFICIENT_EVIDENCE on OOD.
7. Strict approval enforcement: unapproved samples cannot enter the index.
8. Interrupted build resilience: partial/tmp files do not corrupt active index.
9. Security boundaries: illegal file types (.json, .db, .py) and path traversals are blocked.
10. Operational health: GET /api/health exposes safe rag_service metadata.
11. Operational telemetry: GET /api/ai/status includes rag_index_available.
"""

from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from starlette.testclient import TestClient
from civicfix_service.api import app, set_api_storage_dirs, reset_api_storage_dirs
from core.groq_service import GroqService
from core.rag_registry import (
    KnowledgeRegistry,
    KnowledgeSecurityError,
    SourceMetadata,
    get_knowledge_registry,
    DOCS_DIR,
)
from core.rag_retriever import (
    RAGRetriever,
    RetrievalResponse,
    get_rag_retriever,
    DEFAULT_SIMILARITY_THRESHOLD,
)
from core.config import RAG_ENABLED, RAG_SIMILARITY_THRESHOLD, RAG_TOP_K
from core.database import DatabaseManager
from tools.rag_admin import build_parser, main as cli_main


class TestRAGAdminCLIAndOperations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.test_storage = BASE_DIR / "storage" / "test_rag_admin_temp"
        cls.test_storage.mkdir(parents=True, exist_ok=True)
        set_api_storage_dirs(uploads=cls.test_storage / "uploads", annotated=cls.test_storage / "annotated")
        cls.test_index_dir = cls.test_storage / "rag_index"
        cls.test_retriever = RAGRetriever(index_dir=cls.test_index_dir)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.close()
        except Exception:
            pass
        reset_api_storage_dirs()
        DatabaseManager.restore_production_instance()
        RAGRetriever.restore_production_instance()
        if cls.test_storage.exists():
            shutil.rmtree(cls.test_storage, ignore_errors=True)

    # 1. CLI Status Command
    def test_01_cli_status_command(self):
        """CLI status reports index availability, version, model, and source counts."""
        parser = build_parser()
        args = parser.parse_args(["status"])
        buf = StringIO()
        with patch("sys.stdout", buf):
            code = args.func(args)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("CivicFix AI", out)
        self.assertIn("Index Readiness", out)
        self.assertIn("Embedding Model", out)
        self.assertIn("BAAI/bge-small-en-v1.5", out)
        # Ensure no secrets or file system paths are leaked
        self.assertNotIn("gsk_", out)
        self.assertNotIn("serviceAccountKey", out)

    # 2. CLI List Command
    def test_02_cli_list_command(self):
        """CLI list displays registered sources and their approval status."""
        parser = build_parser()
        args = parser.parse_args(["list"])
        buf = StringIO()
        with patch("sys.stdout", buf):
            code = args.func(args)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("civicfix-citizen-reporting-guide-v1", out)
        self.assertIn("APPROVED", out)
        self.assertIn("UNAPPROVED_SAMPLE", out)

    # 3. CLI Validate Command
    def test_03_cli_validate_command(self):
        """CLI validate checks SHA-256 binary hash and path safety for all sources."""
        parser = build_parser()
        args = parser.parse_args(["validate"])
        buf = StringIO()
        with patch("sys.stdout", buf):
            code = args.func(args)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("[PASS]", out)
        self.assertIn("ALL 3 SOURCES VALIDATED SUCCESSFULLY", out)

    # 4. CLI Build Dry-Run
    def test_04_cli_build_dry_run(self):
        """CLI build --dry-run simulates chunking without writing to disk."""
        parser = build_parser()
        args = parser.parse_args(["build", "--dry-run"])
        buf = StringIO()
        with patch("tools.rag_admin.get_rag_retriever", return_value=self.test_retriever), patch("sys.stdout", buf):
            code = args.func(args)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("DRY-RUN (Simulation Only)", out)
        self.assertIn("Would index", out)
        self.assertIn("No disk files were modified", out)

    # 5. CLI Build Force (Live Rebuild)
    def test_05_cli_build_live_force(self):
        """CLI build --force atomically rebuilds index and returns 0."""
        parser = build_parser()
        args = parser.parse_args(["build", "--force"])
        buf = StringIO()
        with patch("tools.rag_admin.get_rag_retriever", return_value=self.test_retriever), patch("sys.stdout", buf):
            code = args.func(args)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Successfully indexed", out)
        self.assertIn("storage/rag_index", out)
        # Verify index was written strictly to isolated test directory, not production storage
        self.assertTrue((self.test_index_dir / "embeddings.npy").is_file())
        self.assertTrue((self.test_index_dir / "index_metadata.json").is_file())

    # 6. CLI Query Subcommand (Answerable & Unsupported)
    def test_06_cli_query_subcommand(self):
        """CLI query tests retrieval, evaluating threshold and provenance."""
        parser = build_parser()

        # Answerable query against isolated test index
        args_match = parser.parse_args(["query", "How far away should I stand from a road pothole?"])
        buf_match = StringIO()
        with patch("tools.rag_admin.get_rag_retriever", return_value=self.test_retriever), patch("sys.stdout", buf_match):
            code_m = args_match.func(args_match)
        out_m = buf_match.getvalue()
        self.assertEqual(code_m, 0)
        self.assertIn("Retrieval Status:       MATCH", out_m)
        self.assertIn("Threshold Met:          True", out_m)
        self.assertIn("civicfix-citizen-reporting-guide-v1", out_m)

        # Unsupported query against isolated test index
        args_ood = parser.parse_args(["query", "How do I renew my commercial transport driving license?"])
        buf_ood = StringIO()
        with patch("tools.rag_admin.get_rag_retriever", return_value=self.test_retriever), patch("sys.stdout", buf_ood):
            code_ood = args_ood.func(args_ood)
        out_ood = buf_ood.getvalue()
        self.assertEqual(code_ood, 0)
        self.assertIn("Retrieval Status:       INSUFFICIENT_EVIDENCE", out_ood)
        self.assertIn("Threshold Met:          False", out_ood)

    # 7. Strict Approval Enforcement
    def test_07_unapproved_source_omitted_from_ingest(self):
        """Confirms that unapproved sample documents are strictly omitted from active chunks."""
        registry = get_knowledge_registry()
        chunks = registry.ingest_sources(approved_only=True)
        unapproved_found = any(c.approval_status != "APPROVED" for c in chunks)
        self.assertFalse(unapproved_found)

        # Verify example-unapproved-sample-guideline was excluded
        sample_chunks = [c for c in chunks if "unapproved" in c.source_id.lower()]
        self.assertEqual(len(sample_chunks), 0)

    # 8. Interrupted Build & Atomic Recovery
    def test_08_interrupted_build_atomic_recovery(self):
        """If a temporary file is corrupted or interrupted, the active index is undamaged."""
        temp_dir = Path(tempfile.mkdtemp(prefix="test_atomic_"))
        try:
            retriever = RAGRetriever(index_dir=temp_dir)
            # Initial build
            retriever.rebuild_index()
            self.assertTrue(retriever.is_index_up_to_date())

            # Read initial metadata
            with open(retriever.metadata_path, "r", encoding="utf-8") as f:
                initial_meta = json.load(f)

            # Simulate interrupted build by creating an abandoned tmp file
            abandoned_tmp = retriever.index_dir / "index_metadata_tmp.json"
            abandoned_tmp.write_text("CORRUPTED_INCOMPLETE_JSON")

            # Active index remains valid and readable
            self.assertTrue(retriever.is_index_up_to_date())
            with open(retriever.metadata_path, "r", encoding="utf-8") as f:
                current_meta = json.load(f)
            self.assertEqual(initial_meta["created_at"], current_meta["created_at"])

            # Clean rebuild succeeds and replaces smoothly
            retriever.rebuild_index()
            self.assertTrue(retriever.is_index_up_to_date())

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # 9. Security Boundary: Rejects Unsupported Files & Paths
    def test_09_security_boundary_enforcement(self):
        """Attempts to validate or resolve files with illegal extensions or locations are blocked."""
        registry = get_knowledge_registry()

        # Reject path outside docs
        outside_path = BASE_DIR / "credentials" / "serviceAccountKey.json"
        with self.assertRaises(KnowledgeSecurityError):
            registry.validate_safe_path(outside_path)

        # Reject database file
        db_path = BASE_DIR / "storage" / "civicfix.db"
        with self.assertRaises(KnowledgeSecurityError):
            registry.validate_safe_path(db_path)

        # Reject unsupported extension even inside docs_dir
        fake_py = DOCS_DIR / "exploit.py"
        with self.assertRaises(KnowledgeSecurityError):
            registry.validate_safe_path(fake_py)

    # 10. Operational Health: GET /api/health includes safe rag_service
    def test_10_health_endpoint_rag_service(self):
        """GET /api/health includes safe RAG readiness telemetry."""
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("rag_service", data)
        rag_svc = data["rag_service"]
        self.assertIn("enabled", rag_svc)
        self.assertIn("status", rag_svc)
        self.assertIn("index_available", rag_svc)
        self.assertIn("chunk_count", rag_svc)
        self.assertIn("embedding_model", rag_svc)
        # Ensure no sensitive path or key in health output
        health_str = json.dumps(data)
        self.assertNotIn("C:\\CivicFix_AI", health_str)
        self.assertNotIn("gsk_", health_str)

    # 11. Operational Telemetry: GET /api/ai/status includes RAG telemetry
    def test_11_ai_status_rag_telemetry(self):
        """GET /api/ai/status returns rag_index_available and chunk counts."""
        resp = self.client.get("/api/ai/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("rag_index_available", data)
        self.assertTrue(data["rag_index_available"])
        self.assertIn("rag_chunk_count", data)
        self.assertGreater(data["rag_chunk_count"], 0)
        self.assertIn("rag_source_count", data)
        self.assertEqual(data["rag_source_count"], 2)


if __name__ == "__main__":
    unittest.main()
