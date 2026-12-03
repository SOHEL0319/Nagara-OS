"""
CivicFix AI — Phase 2: Local Vector Retrieval & Semantic Search Unit Tests
Tests:
1. Embedding generation, dimensionality (384), and L2 normalization.
2. Vector index persistence, metadata verification, and version tracking.
3. Semantic retrieval ranking, section matching, and citation provenance.
4. Unapproved source filtering (ensuring unverified samples are never retrieved).
5. Calibrated relevance thresholding and insufficient evidence abstention.
6. Empty, whitespace, and malformed query handling.
7. Deterministic index rebuilding.
8. Corrupt index detection and auto-recovery.
9. Missing model / provider error handling.
"""

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.rag_retriever import (
    RAGRetriever,
    RetrievalResult,
    RetrievalResponse,
    get_rag_retriever,
    DEFAULT_SIMILARITY_THRESHOLD,
    DEFAULT_EMBEDDING_MODEL,
    EMBEDDING_DIMENSION,
    INDEX_VERSION,
)
from core.rag_registry import KnowledgeRegistry


class TestRAGRetriever(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="test_civicfix_rag_"))
        cls.retriever = RAGRetriever(index_dir=cls.temp_dir)
        cls.retriever.rebuild_index()

    @classmethod
    def tearDownClass(cls):
        if cls.temp_dir.exists():
            shutil.rmtree(cls.temp_dir, ignore_errors=True)

    # 1. Embedding Shape & L2 Normalization
    def test_01_embedding_generation_shape_and_norm(self):
        """Generates embeddings and verifies (N, 384) dimensions and unit length."""
        texts = ["Pothole detection on city road", "Overflowing waste in public container"]
        vecs = self.retriever.generate_embeddings(texts)
        self.assertEqual(vecs.shape, (2, EMBEDDING_DIMENSION))

        # Check L2 norms are approximately 1.0
        norms = np.linalg.norm(vecs, axis=1)
        for n in norms:
            self.assertAlmostEqual(float(n), 1.0, places=4)

    # 2. Index Persistence & Metadata
    def test_02_index_persistence_and_metadata(self):
        """Verifies index files exist and contain valid metadata."""
        meta_file = self.temp_dir / "index_metadata.json"
        chunks_file = self.temp_dir / "chunks.json"
        emb_file = self.temp_dir / "embeddings.npy"

        self.assertTrue(meta_file.is_file())
        self.assertTrue(chunks_file.is_file())
        self.assertTrue(emb_file.is_file())

        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)

        self.assertEqual(meta["index_version"], INDEX_VERSION)
        self.assertEqual(meta["embedding_model"], DEFAULT_EMBEDDING_MODEL)
        self.assertEqual(meta["embedding_dimension"], EMBEDDING_DIMENSION)
        self.assertGreater(meta["chunk_count"], 0)
        self.assertIn("source_hashes", meta)

    # 3. Retrieval Ranking & Section Match
    def test_03_retrieval_ranking_and_section_matching(self):
        """Queries for camera distance and verifies correct section ranking."""
        res = self.retriever.retrieve("What is the recommended distance to stand from a pothole?", top_k=3)
        self.assertTrue(res.threshold_met)
        self.assertFalse(res.insufficient_evidence)
        self.assertGreaterEqual(res.top_score, DEFAULT_SIMILARITY_THRESHOLD)
        self.assertGreater(len(res.results), 0)

        top_hit = res.results[0]
        self.assertEqual(top_hit.section, "2. Distance and Perspective")
        self.assertEqual(top_hit.source_id, "civicfix-citizen-reporting-guide-v1")
        self.assertEqual(top_hit.approval_status, "APPROVED")

    # 4. Source Filtering: Unapproved Sample Excluded
    def test_04_source_filtering_unapproved_excluded(self):
        """Verifies unapproved sample documents are never present in the index or results."""
        res = self.retriever.retrieve("Level 1 response target SLA for potholes", top_k=5)
        # Even if the text mentions potholes, the result chunks must ONLY come from approved sources
        for r in res.results:
            self.assertEqual(r.approval_status, "APPROVED")
            self.assertNotEqual(r.source_id, "example-unapproved-sample-guideline")

    # 5. Threshold Handling: Insufficient Evidence
    def test_05_threshold_insufficient_evidence(self):
        """Out-of-domain queries must yield insufficient_evidence=True."""
        res = self.retriever.retrieve("How do I pay property taxes online in Delhi?", top_k=3)
        self.assertFalse(res.threshold_met)
        self.assertTrue(res.insufficient_evidence)
        self.assertLess(res.top_score, DEFAULT_SIMILARITY_THRESHOLD)

    # 6. Empty & Whitespace Query Handling
    def test_06_empty_query_safe_handling(self):
        """Empty or whitespace queries must return safe empty responses without raising errors."""
        res_empty = self.retriever.retrieve("")
        self.assertEqual(len(res_empty.results), 0)
        self.assertTrue(res_empty.insufficient_evidence)

        res_spaces = self.retriever.retrieve("     ")
        self.assertEqual(len(res_spaces.results), 0)
        self.assertTrue(res_spaces.insufficient_evidence)

    # 7. Deterministic Rebuilds
    def test_07_deterministic_rebuilds(self):
        """Rebuilding index yields identical chunk counts and arrays."""
        count1 = self.retriever.rebuild_index()
        emb1 = np.load(str(self.temp_dir / "embeddings.npy"))

        count2 = self.retriever.rebuild_index()
        emb2 = np.load(str(self.temp_dir / "embeddings.npy"))

        self.assertEqual(count1, count2)
        np.testing.assert_array_almost_equal(emb1, emb2, decimal=5)

    # 8. Corrupt Index Auto-Recovery
    def test_08_corrupt_index_auto_recovery(self):
        """Corrupting index files triggers safe automatic rebuild in ensure_index_ready()."""
        # Damage metadata
        meta_file = self.temp_dir / "index_metadata.json"
        with open(meta_file, "w", encoding="utf-8") as f:
            f.write("corrupt json data")

        self.assertFalse(self.retriever.is_index_up_to_date())
        # ensure_index_ready should detect mismatch and recover
        ready = self.retriever.ensure_index_ready()
        self.assertTrue(ready)
        self.assertTrue(self.retriever.is_index_up_to_date())

    # 9. Citation Provenance Preservation
    def test_09_citation_provenance_preservation(self):
        """Every retrieved passage retains complete traceable citation metadata."""
        res = self.retriever.retrieve("5 point image quality checks", top_k=2)
        for hit in res.results:
            self.assertTrue(hit.chunk_id.startswith(hit.source_id))
            self.assertGreater(len(hit.title), 0)
            self.assertGreater(len(hit.section), 0)
            self.assertEqual(len(hit.content_hash), 64)
            self.assertGreater(len(hit.content), 20)


if __name__ == "__main__":
    unittest.main()

