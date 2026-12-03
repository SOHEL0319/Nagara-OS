"""
CivicFix AI — Phase 1: Knowledge Registry & Source Ingestion Unit Tests
Tests:
1. Source manifest schema and metadata validation.
2. Cryptographic SHA-256 file integrity verification.
3. Path containment guards and traversal exploit prevention (storage, credentials, .env).
4. Deterministic Markdown section-aware chunking.
5. Ingestion idempotency and duplicate chunk prevention.
6. Approval status filtering (guaranteeing unapproved content is excluded from verified retrieval).
"""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.rag_registry import (
    KnowledgeRegistry,
    SourceMetadata,
    DocumentChunk,
    KnowledgeSecurityError,
    get_knowledge_registry,
    KNOWLEDGE_DIR,
    DOCS_DIR,
    MANIFEST_PATH,
)


class TestRAGRegistry(unittest.TestCase):
    def setUp(self):
        self.registry = KnowledgeRegistry()

    # 1. Manifest Loading & Schema
    def test_01_manifest_loading_and_validation(self):
        """Verifies knowledge/sources.json exists, is valid JSON, and schema parses properly."""
        sources = self.registry.load_manifest()
        self.assertGreaterEqual(len(sources), 3)

        source_ids = [s.source_id for s in sources]
        self.assertIn("civicfix-citizen-reporting-guide-v1", source_ids)
        self.assertIn("civicfix-road-defect-classification-v1", source_ids)
        self.assertIn("example-unapproved-sample-guideline", source_ids)

        for s in sources:
            self.assertTrue(s.source_id.isascii())
            self.assertGreater(len(s.title), 3)
            self.assertEqual(len(s.content_sha256), 64)

    # 2. Cryptographic SHA-256 Verification
    def test_02_sha256_integrity_verification(self):
        """Verifies every source document matches its declared SHA-256 hash."""
        sources = self.registry.load_manifest()
        for s in sources:
            valid, msg = self.registry.verify_source_integrity(s)
            self.assertTrue(valid, f"Source '{s.source_id}' failed hash integrity: {msg}")

        # Tampered hash must fail
        tampered = sources[0].model_copy(update={"content_sha256": "0000000000000000000000000000000000000000000000000000000000000000"})
        valid, msg = self.registry.verify_source_integrity(tampered)
        self.assertFalse(valid)
        self.assertIn("mismatch", msg.lower())

    # 3. Path Traversal Prevention: Parent directory & SQLite DB
    def test_03_path_traversal_to_database_blocked(self):
        """Attempts to access the production SQLite database via traversal must raise KnowledgeSecurityError."""
        malicious_paths = [
            DOCS_DIR / ".." / ".." / "storage" / "civicfix.db",
            Path(r"..\storage\civicfix.db"),
            BASE_DIR / "storage" / "civicfix.db",
        ]
        for p in malicious_paths:
            with self.assertRaises(KnowledgeSecurityError):
                self.registry.validate_safe_path(p)

    # 4. Path Traversal Prevention: Credentials & .env
    def test_04_path_traversal_to_credentials_blocked(self):
        """Attempts to access serviceAccountKey.json or .env must raise KnowledgeSecurityError."""
        malicious_paths = [
            DOCS_DIR / ".." / ".." / "credentials" / "serviceAccountKey.json",
            DOCS_DIR / ".." / ".." / ".env",
            BASE_DIR / "credentials" / "serviceAccountKey.json",
            BASE_DIR / ".env",
        ]
        for p in malicious_paths:
            with self.assertRaises(KnowledgeSecurityError):
                self.registry.validate_safe_path(p)

    # 5. Path Traversal Prevention: Absolute paths outside docs_dir
    def test_05_absolute_path_outside_docs_blocked(self):
        """Absolute paths outside knowledge/docs must be strictly rejected."""
        outside_path = Path("C:/Windows/System32/drivers/etc/hosts")
        with self.assertRaises(KnowledgeSecurityError):
            self.registry.validate_safe_path(outside_path)

    # 6. Deterministic Document Chunking
    def test_06_markdown_chunking_deterministic(self):
        """Chunking the same Markdown document multiple times must yield identical chunks and hashes."""
        guide_path = DOCS_DIR / "citizen_reporting_guide.md"
        with open(guide_path, "r", encoding="utf-8") as f:
            content = f.read()

        run1 = self.registry.chunk_markdown_text(
            text=content,
            source_id="test-guide",
            title="Citizen Guide",
            approval_status="APPROVED",
        )
        run2 = self.registry.chunk_markdown_text(
            text=content,
            source_id="test-guide",
            title="Citizen Guide",
            approval_status="APPROVED",
        )

        self.assertGreater(len(run1), 0)
        self.assertEqual(len(run1), len(run2))

        for c1, c2 in zip(run1, run2):
            self.assertEqual(c1.chunk_id, c2.chunk_id)
            self.assertEqual(c1.content_hash, c2.content_hash)
            self.assertEqual(c1.section, c2.section)
            self.assertEqual(c1.content, c2.content)

        # Check section preservation
        sections = [c.section for c in run1]
        self.assertTrue(any("Safety First" in s for s in sections))
        self.assertTrue(any("Distance" in s for s in sections))

    # 7. Ingestion Idempotency & Unique Chunk IDs
    def test_07_ingestion_idempotency_and_uniqueness(self):
        """Ingestion produces a collision-free list of chunks with unique IDs."""
        chunks1 = self.registry.ingest_sources(approved_only=True)
        chunks2 = self.registry.ingest_sources(approved_only=True)

        self.assertEqual(len(chunks1), len(chunks2))

        # Check chunk ID uniqueness
        ids = [c.chunk_id for c in chunks1]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate chunk IDs detected in ingestion!")

        # Check hash stability
        hashes1 = [c.content_hash for c in chunks1]
        hashes2 = [c.content_hash for c in chunks2]
        self.assertEqual(hashes1, hashes2)

    # 8. Approval Status Filtering (Production Safety)
    def test_08_unapproved_source_filtering(self):
        """When approved_only=True, unapproved samples are excluded. When False, they are included."""
        approved_chunks = self.registry.ingest_sources(approved_only=True)
        all_chunks = self.registry.ingest_sources(approved_only=False)

        approved_source_ids = set(c.source_id for c in approved_chunks)
        all_source_ids = set(c.source_id for c in all_chunks)

        self.assertNotIn("example-unapproved-sample-guideline", approved_source_ids)
        self.assertIn("example-unapproved-sample-guideline", all_source_ids)
        self.assertGreater(len(all_chunks), len(approved_chunks))

    # 9. Chunk Metadata Provenance
    def test_09_chunk_metadata_provenance(self):
        """Every chunk must retain full provenance metadata."""
        chunks = self.registry.ingest_sources(approved_only=True)
        for c in chunks:
            self.assertIsNotNone(c.chunk_id)
            self.assertIsNotNone(c.source_id)
            self.assertIsNotNone(c.title)
            self.assertIsNotNone(c.section)
            self.assertIsNotNone(c.content_hash)
            self.assertEqual(c.approval_status, "APPROVED")
            self.assertGreater(c.character_count, 0)
            self.assertGreater(c.word_count, 0)
            self.assertEqual(c.character_count, len(c.content))


if __name__ == "__main__":
    unittest.main()

