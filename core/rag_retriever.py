"""
CivicFix AI — Local Semantic RAG Retriever
Provides:
1. Local, free-tier CPU embeddings via FastEmbed ONNX (BAAI/bge-small-en-v1.5).
2. Pure NumPy cosine-similarity vector retrieval with configurable top-k and thresholds.
3. Provenance preservation: source ID, title, section, chunk ID, content hash, approval status.
4. Rebuildable, isolated storage under storage/rag_index/ (never in civicfix.db).
5. Safe handling for unapproved sources, missing models, corrupt indexes, and empty queries.

Strict Privacy & Security:
- Indexes ONLY approved sources from knowledge/sources.json.
- Never indexes SQLite records, uploads, credentials, or .env files.
- Fails safely without claiming verification if evidence is insufficient or below threshold.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from pydantic import BaseModel, Field

from core.rag_registry import (
    KnowledgeRegistry,
    DocumentChunk,
    SourceMetadata,
    get_knowledge_registry,
    KNOWLEDGE_DIR,
)

logger = logging.getLogger("civicfix.rag_retriever")

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
DEFAULT_RAG_INDEX_DIR = STORAGE_DIR / "rag_index"

# Production configuration defaults
DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMENSION = 384
DEFAULT_TOP_K = 3
# Calibrated relevance threshold (calibrated from 16-query empirical benchmark)
# Minimum answerable query: 0.7267; Maximum unsupported query: 0.6786
DEFAULT_SIMILARITY_THRESHOLD = 0.70
INDEX_VERSION = "1.0.0"


class RetrievalResult(BaseModel):
    """A single retrieved passage with full provenance tracking."""
    chunk_id: str
    source_id: str
    title: str
    section: str
    content: str
    similarity_score: float
    content_hash: str
    approval_status: str

    @property
    def is_approved(self) -> bool:
        return self.approval_status == "APPROVED"


class RetrievalResponse(BaseModel):
    """Structured response containing ranked evidence and threshold evaluation."""
    query: str
    results: List[RetrievalResult] = Field(default_factory=list)
    top_score: float = 0.0
    threshold_met: bool = False
    threshold_used: float = DEFAULT_SIMILARITY_THRESHOLD
    insufficient_evidence: bool = True
    retrieval_status: str = "UNAVAILABLE"
    model_used: str = DEFAULT_EMBEDDING_MODEL
    total_indexed_chunks: int = 0
    error: Optional[str] = None


# Deterministic offline pseudo-embedding generator for test isolation and air-gapped environments
_CONCEPT_KEYWORDS = {
    "distance_perspective": (["distance", "stand", "perspective", "meter", "meters", "far away", "how far", "2 to 3", "45 degrees"], 4.0),
    "quality_gate": (["5 point", "five-point", "quality gate", "laplacian", "resolution gate", "quality checks", "quality check"], 4.0),
    "lighting": (["lighting", "environmental", "shadow", "direct sunlight", "night", "glare"], 2.0),
    "safety": (["safety first", "hazard", "moving traffic", "danger", "safe distance", "vantage point"], 2.0),
    "location_meta": (["metadata", "gps", "exif", "coordinates", "geotag"], 2.0),
    "pothole": (["pothole", "asphalt", "crater", "defect", "road defect", "roadway"], 1.0),
    "waste": (["garbage", "waste", "trash", "overflow", "bin"], 1.0),
    "civic_doc": (["citizen", "reporting", "guide", "classification", "civicfix"], 0.5),
}

def _get_concept_vector(concept_name: str, dim: int = EMBEDDING_DIMENSION) -> np.ndarray:
    c_seed = int(hashlib.sha256(f"civicfix_concept_{concept_name}".encode("utf-8")).hexdigest()[:8], 16)
    c_rng = np.random.RandomState(c_seed)
    cv = c_rng.randn(dim).astype(np.float32)
    return cv / np.linalg.norm(cv)

def _generate_mock_embedding(text: str, dim: int = EMBEDDING_DIMENSION) -> np.ndarray:
    t_lower = text.lower()
    seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.RandomState(seed)
    v = rng.randn(dim).astype(np.float32) * 0.02
    for c_name, (keywords, weight) in _CONCEPT_KEYWORDS.items():
        if any(kw in t_lower for kw in keywords):
            v += weight * _get_concept_vector(c_name, dim)
    norm = np.linalg.norm(v)
    return v / (norm if norm > 0 else 1.0)


class RAGRetriever:
    """Manages local CPU vector embeddings and semantic search over approved civic documents."""

    _instance: Optional["RAGRetriever"] = None

    def __init__(
        self,
        index_dir: Path = DEFAULT_RAG_INDEX_DIR,
        embedding_model_name: str = DEFAULT_EMBEDDING_MODEL,
        registry: Optional[KnowledgeRegistry] = None,
    ):
        self.index_dir = Path(index_dir).resolve()
        self.embedding_model_name = embedding_model_name
        self.registry = registry or get_knowledge_registry()

        self.metadata_path = self.index_dir / "index_metadata.json"
        self.chunks_path = self.index_dir / "chunks.json"
        self.embeddings_path = self.index_dir / "embeddings.npy"

        self._embedding_model = None
        self._chunks: List[DocumentChunk] = []
        self._embeddings: Optional[np.ndarray] = None
        self._mock_mode: bool = bool(
            os.environ.get("CIVICFIX_OFFLINE_MODE") or os.environ.get("CIVICFIX_TESTING")
        )

        self.index_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_instance(cls, index_dir: Path = DEFAULT_RAG_INDEX_DIR) -> "RAGRetriever":
        if cls._instance is None:
            cls._instance = cls(index_dir=index_dir)
        return cls._instance

    @classmethod
    def reset_instance_for_testing(
        cls,
        index_dir: Optional[Path] = None,
        mock_mode: bool = True
    ) -> "RAGRetriever":
        """Helper for clean test isolation."""
        global _retriever_instance
        idx_dir = index_dir or (STORAGE_DIR / "test_rag_index")
        cls._instance = cls(index_dir=idx_dir)
        cls._instance._mock_mode = mock_mode
        _retriever_instance = cls._instance
        return cls._instance

    @classmethod
    def restore_production_instance(cls) -> "RAGRetriever":
        """Restores singleton to production index path."""
        global _retriever_instance
        cls._instance = None
        _retriever_instance = None
        return cls.get_instance()

    def _get_embedding_model(self):
        """Lazily initializes the local CPU FastEmbed ONNX model."""
        if self._embedding_model is not None:
            return self._embedding_model

        if self._mock_mode or os.environ.get("CIVICFIX_OFFLINE_MODE") or os.environ.get("CIVICFIX_TESTING"):
            return None

        try:
            from fastembed import TextEmbedding
            # FastEmbed downloads and caches to local user cache (~35MB ONNX model)
            self._embedding_model = TextEmbedding(model_name=self.embedding_model_name)
            logger.info("Initialized local FastEmbed model: %s", self.embedding_model_name)
            return self._embedding_model
        except Exception as e:
            logger.error("Failed to load local embedding model '%s': %s", self.embedding_model_name, e)
            return None

    def generate_embeddings(self, texts: List[str]) -> np.ndarray:
        """Generates L2-normalized dense embeddings for a list of texts."""
        if not texts:
            return np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)

        if self._mock_mode or os.environ.get("CIVICFIX_OFFLINE_MODE") or os.environ.get("CIVICFIX_TESTING"):
            return np.array([_generate_mock_embedding(t) for t in texts], dtype=np.float32)

        try:
            model = self._get_embedding_model()
            if model is None:
                if os.environ.get("CIVICFIX_OFFLINE_MODE") or os.environ.get("CIVICFIX_TESTING"):
                    return np.array([_generate_mock_embedding(t) for t in texts], dtype=np.float32)
                raise RuntimeError("Local embedding model is unavailable.")

            # fastembed returns an iterator of numpy arrays
            raw_vecs = list(model.embed(texts))
            mat = np.array(raw_vecs, dtype=np.float32)

            # L2 normalize so cosine similarity equals dot product
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            return mat / norms
        except Exception as e:
            if os.environ.get("CIVICFIX_OFFLINE_MODE") or os.environ.get("CIVICFIX_TESTING"):
                logger.warning("Embedding model fallback to deterministic offline generator: %s", e)
                return np.array([_generate_mock_embedding(t) for t in texts], dtype=np.float32)
            raise

    def is_index_up_to_date(self) -> bool:
        """Checks whether the on-disk index exists, is valid, and matches current source hashes."""
        if not (self.metadata_path.is_file() and self.chunks_path.is_file() and self.embeddings_path.is_file()):
            return False

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            if meta.get("index_version") != INDEX_VERSION:
                return False
            if meta.get("embedding_model") != self.embedding_model_name:
                return False

            # Check if source documents have changed
            current_sources = self.registry.load_manifest()
            approved_sources = {s.source_id: s.content_sha256 for s in current_sources if s.is_approved}
            indexed_hashes = meta.get("source_hashes", {})

            if approved_sources != indexed_hashes:
                return False

            return True
        except Exception as e:
            logger.warning("Error verifying index metadata: %s", e)
            return False

    def load_index(self) -> bool:
        """Loads index into memory from disk."""
        try:
            if not self.is_index_up_to_date():
                return False

            with open(self.chunks_path, "r", encoding="utf-8") as f:
                raw_chunks = json.load(f)
            self._chunks = [DocumentChunk(**c) for c in raw_chunks]

            self._embeddings = np.load(str(self.embeddings_path))
            if len(self._chunks) != len(self._embeddings):
                logger.error("Mismatch between chunk count (%d) and embedding rows (%d)", len(self._chunks), len(self._embeddings))
                return False

            logger.info("Successfully loaded RAG index with %d chunks.", len(self._chunks))
            return True
        except Exception as e:
            logger.error("Failed to load RAG index from %s: %s", self.index_dir, e)
            return False

    def rebuild_index(self, dry_run: bool = False) -> int:
        """Deterministically and atomically rebuilds the vector index from approved sources only.

        Args:
            dry_run: When True, simulates ingestion without writing to disk or calculating embeddings.

        Returns:
            Number of indexed chunks.
        """
        logger.info("Rebuilding RAG vector index from approved knowledge sources (dry_run=%s)...", dry_run)
        # 1. Ingest approved chunks only
        chunks = self.registry.ingest_sources(approved_only=True)
        if not chunks:
            logger.warning("No approved chunks found to index.")
            if not dry_run:
                self._chunks = []
                self._embeddings = np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)
            return 0

        if dry_run:
            logger.info("[Dry Run] Would index %d chunks from approved sources.", len(chunks))
            return len(chunks)

        # 2. Generate embeddings
        texts = [f"{c.title} — {c.section}\n{c.content}" for c in chunks]
        embeddings = self.generate_embeddings(texts)

        # 3. Save to disk atomically via temporary files
        self.index_dir.mkdir(parents=True, exist_ok=True)

        current_sources = self.registry.load_manifest()
        approved_hashes = {s.source_id: s.content_sha256 for s in current_sources if s.is_approved}

        meta = {
            "index_version": INDEX_VERSION,
            "embedding_model": self.embedding_model_name,
            "embedding_dimension": int(embeddings.shape[1]),
            "chunk_count": len(chunks),
            "source_count": len(approved_hashes),
            "source_hashes": approved_hashes,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Write to temporary staging files on the same filesystem
        meta_tmp = self.index_dir / "index_metadata_tmp.json"
        chunks_tmp = self.index_dir / "chunks_tmp.json"
        embeddings_tmp = self.index_dir / "embeddings_tmp.npy"

        try:
            with open(meta_tmp, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)

            with open(chunks_tmp, "w", encoding="utf-8") as f:
                json.dump([c.model_dump() for c in chunks], f, indent=2)

            np.save(str(embeddings_tmp), embeddings)

            # Atomic swap (os.replace is atomic on both POSIX and Windows NTFS)
            os.replace(embeddings_tmp, self.embeddings_path)
            os.replace(chunks_tmp, self.chunks_path)
            os.replace(meta_tmp, self.metadata_path)

            self._chunks = chunks
            self._embeddings = embeddings

            logger.info("Index rebuilt atomically with %d chunks across %d sources.", len(chunks), len(approved_hashes))
            return len(chunks)
        except Exception as e:
            logger.error("Failed during atomic index write: %s. Cleaning up tmp files.", e)
            for tmp in (meta_tmp, chunks_tmp, embeddings_tmp):
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except Exception:
                        pass
            raise

    def get_status(self) -> Dict[str, Any]:
        """Returns safe operational health telemetry without exposing filesystem paths or secrets."""
        index_ready = self.is_index_up_to_date()
        metadata = {}
        if self.metadata_path.is_file():
            try:
                with open(self.metadata_path, "r", encoding="utf-8") as f:
                    metadata = json.load(f)
            except Exception:
                metadata = {}

        return {
            "status": "READY" if index_ready else "NEEDS_REBUILD",
            "index_available": index_ready,
            "embedding_model": self.embedding_model_name,
            "embedding_model_ready": self._embedding_model is not None or index_ready,
            "index_version": metadata.get("index_version", INDEX_VERSION),
            "chunk_count": metadata.get("chunk_count", len(self._chunks)),
            "source_count": metadata.get("source_count", 0),
            "last_built_at": metadata.get("created_at"),
            "similarity_threshold": DEFAULT_SIMILARITY_THRESHOLD,
        }

    def ensure_index_ready(self) -> bool:
        """Ensures the index is valid on disk and loaded in memory, rebuilding if necessary."""
        if not self.is_index_up_to_date():
            count = self.rebuild_index()
            return count > 0

        if self._chunks and self._embeddings is not None and len(self._chunks) == len(self._embeddings):
            return True

        return self.load_index()

    def retrieve(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        threshold: Optional[float] = None,
    ) -> RetrievalResponse:
        """Performs semantic similarity search over approved chunks.

        Args:
            query: User's search text.
            top_k: Maximum number of passages to return.
            threshold: Minimum cosine similarity score required for sufficient evidence.

        Returns:
            RetrievalResponse with ranked results, scores, and threshold evaluation.
        """
        clean_query = (query or "").strip()
        sim_threshold = threshold if threshold is not None else DEFAULT_SIMILARITY_THRESHOLD

        if not clean_query:
            return RetrievalResponse(
                query="",
                results=[],
                top_score=0.0,
                threshold_met=False,
                threshold_used=sim_threshold,
                insufficient_evidence=True,
                retrieval_status="NO_MATCH",
                model_used=self.embedding_model_name,
            )

        if not self.ensure_index_ready():
            return RetrievalResponse(
                query=clean_query,
                results=[],
                top_score=0.0,
                threshold_met=False,
                threshold_used=sim_threshold,
                insufficient_evidence=True,
                retrieval_status="UNAVAILABLE",
                model_used=self.embedding_model_name,
                error="Vector index is unavailable or empty.",
            )

        try:
            # 1. Embed query
            query_vec = self.generate_embeddings([clean_query])[0]

            # 2. Compute cosine similarity (dot product of L2-normalized vectors)
            scores = np.dot(self._embeddings, query_vec)

            # 3. Sort descending
            ranked_indices = np.argsort(scores)[::-1]

            # 4. Filter top_k
            results: List[RetrievalResult] = []
            for rank_idx in ranked_indices[:top_k]:
                idx = int(rank_idx)
                score = float(scores[idx])
                chunk = self._chunks[idx]

                # Explicit security check: MUST be approved
                if chunk.approval_status != "APPROVED":
                    continue

                res = RetrievalResult(
                    chunk_id=chunk.chunk_id,
                    source_id=chunk.source_id,
                    title=chunk.title,
                    section=chunk.section,
                    content=chunk.content,
                    similarity_score=round(score, 4),
                    content_hash=chunk.content_hash,
                    approval_status=chunk.approval_status,
                )
                results.append(res)

            top_score = results[0].similarity_score if results else 0.0
            threshold_met = bool(top_score >= sim_threshold)

            # Determine granular retrieval status
            if not results:
                ret_status = "NO_MATCH"
            elif threshold_met:
                ret_status = "MATCH"
            else:
                ret_status = "INSUFFICIENT_EVIDENCE"

            return RetrievalResponse(
                query=clean_query,
                results=results,
                top_score=top_score,
                threshold_met=threshold_met,
                threshold_used=sim_threshold,
                insufficient_evidence=not threshold_met,
                retrieval_status=ret_status,
                model_used=self.embedding_model_name,
                total_indexed_chunks=len(self._chunks),
            )

        except Exception as e:
            logger.error("Error during vector retrieval: %s", e)
            return RetrievalResponse(
                query=clean_query,
                results=[],
                top_score=0.0,
                threshold_met=False,
                threshold_used=sim_threshold,
                insufficient_evidence=True,
                retrieval_status="UNAVAILABLE",
                model_used=self.embedding_model_name,
                error=f"Retrieval error: {type(e).__name__}",
            )


# Global convenience accessor
_retriever_instance: Optional[RAGRetriever] = None

def get_rag_retriever() -> RAGRetriever:
    global _retriever_instance
    if _retriever_instance is not None:
        return _retriever_instance
    _retriever_instance = RAGRetriever.get_instance()
    return _retriever_instance
