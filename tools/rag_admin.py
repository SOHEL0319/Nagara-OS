"""
CivicFix AI — Safe Knowledge Ingestion & RAG Administration CLI
Provides commands for:
  - status: Inspect index health, model readiness, version, chunk count, and build timestamps.
  - list: Enumerate all registered knowledge sources and their verification/approval status.
  - validate: Rigorously check path containment, file extensions, and cryptographic SHA-256 hashes.
  - build: Deterministically and atomically rebuild the vector index from approved sources only.
           Supports --dry-run for non-destructive inspection.
  - query: Test semantic retrieval against the active index with provenance evaluation.

Strict Security Boundaries:
  - NEVER promotes unapproved samples or unverified documents into the production retrieval index.
  - REJECTS path traversal, symbolic link escapes, unsupported extensions, and paths outside knowledge/docs/.
  - NEVER indexes credentials, .env files, SQLite databases, uploads, overlays, or model weights.
  - Atomically writes index files via temporary staging to prevent corruption during interrupted builds.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Optional, List, Dict, Any

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.rag_registry import (
    KnowledgeRegistry,
    KnowledgeSecurityError,
    SourceMetadata,
    get_knowledge_registry,
    KNOWLEDGE_DIR,
    DOCS_DIR,
    ALLOWED_DOC_EXTENSIONS,
)
from core.rag_retriever import (
    RAGRetriever,
    RetrievalResponse,
    get_rag_retriever,
    DEFAULT_SIMILARITY_THRESHOLD,
    DEFAULT_EMBEDDING_MODEL,
    INDEX_VERSION,
)
from core.config import RAG_ENABLED, RAG_SIMILARITY_THRESHOLD, RAG_TOP_K


def cmd_status(args: argparse.Namespace) -> int:
    """Displays safe operational health telemetry for the RAG index and knowledge base."""
    print("=" * 65)
    print("CivicFix AI — Knowledge Base & Vector Index Status")
    print("=" * 65)

    registry = get_knowledge_registry()
    retriever = get_rag_retriever()
    ret_status = retriever.get_status()

    sources = registry.load_manifest()
    approved_count = sum(1 for s in sources if s.is_approved)
    sample_count = len(sources) - approved_count

    print(f"RAG Feature Flag (Global): {'ENABLED' if RAG_ENABLED else 'DISABLED (Default)'}")
    print(f"Calibrated Similarity Threshold: {RAG_SIMILARITY_THRESHOLD:.2f}")
    print(f"Default Top-K Passages:          {RAG_TOP_K}")
    print(f"Embedding Model:                 {ret_status['embedding_model']}")
    print(f"Embedding Dimension:             384 (FastEmbed BGE-Small ONNX)")
    print(f"Index Readiness:                 {ret_status['status']}")
    print(f"Index Available on Disk:         {ret_status['index_available']}")
    print(f"Index Version:                   {ret_status['index_version']}")
    print(f"Indexed Chunks:                  {ret_status['chunk_count']}")
    print(f"Indexed Sources:                 {ret_status['source_count']}")
    print(f"Last Build Timestamp:            {ret_status['last_built_at'] or 'Never'}")
    print(f"Manifest Sources Registered:     {len(sources)} ({approved_count} Approved, {sample_count} Unapproved Sample)")
    print("=" * 65)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """Lists registered knowledge sources with approval and integrity status."""
    registry = get_knowledge_registry()
    sources = registry.list_sources_summary()

    if not sources:
        print("[INFO] No knowledge sources registered in sources.json.")
        return 0

    print("=" * 75)
    print(f"{'Source ID':<35} {'Status':<18} {'Integrity':<10} {'Title'}")
    print("-" * 75)
    for s in sources:
        integ_label = "OK" if s["integrity_valid"] else "FAIL"
        print(f"{s['source_id']:<35} {s['approval_status']:<18} {integ_label:<10} {s['title'][:40]}")
    print("=" * 75)
    print(f"Total Sources: {len(sources)}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Validates source manifest, path containment, allowed extensions, and SHA-256 hashes."""
    print("=" * 70)
    print("CivicFix AI — Knowledge Base Security & Integrity Validation")
    print("=" * 70)

    registry = get_knowledge_registry()
    all_valid, sources = registry.validate_all()

    has_errors = False
    for s in sources:
        sid = s["source_id"]
        status = s["approval_status"]
        integ_valid = s["integrity_valid"]
        msg = s["integrity_status"]

        if integ_valid:
            print(f"[PASS] {sid:<35} ({status:<16}) -> {msg}")
        else:
            print(f"[FAIL] {sid:<35} ({status:<16}) -> {msg}")
            has_errors = True

    print("=" * 70)
    if has_errors or not all_valid:
        print("RESULT: VALIDATION FAILED (One or more sources have integrity or path violations)")
        return 1
    else:
        print(f"RESULT: ALL {len(sources)} SOURCES VALIDATED SUCCESSFULLY (Exit Code: 0)")
        return 0


def cmd_build(args: argparse.Namespace) -> int:
    """Deterministically and atomically builds the vector index from approved documents only."""
    is_dry_run = getattr(args, "dry_run", False)
    force = getattr(args, "force", False)

    print("=" * 70)
    mode_str = "DRY-RUN (Simulation Only)" if is_dry_run else "LIVE REBUILD"
    print(f"CivicFix AI — Vector Index Ingestion [{mode_str}]")
    print("=" * 70)

    registry = get_knowledge_registry()
    retriever = get_rag_retriever()

    # Pre-validation: ensure manifest sources are valid
    all_valid, source_details = registry.validate_all()
    if not all_valid:
        print("[FAIL] Knowledge source integrity check failed. Aborting build.")
        for s in source_details:
            if not s["integrity_valid"]:
                print(f"       -> {s['source_id']}: {s['integrity_status']}")
        return 1

    approved_sources = [s for s in source_details if s["is_approved"]]
    unapproved_sources = [s for s in source_details if not s["is_approved"]]

    print(f"Approved Sources to Ingest ({len(approved_sources)}):")
    for s in approved_sources:
        print(f"  + [APPROVED] {s['source_id']:<35} ({s['title']})")

    if unapproved_sources:
        print(f"\nExcluded Unapproved Sources ({len(unapproved_sources)}):")
        for s in unapproved_sources:
            print(f"  - [{s['approval_status']}] {s['source_id']:<35} ({s['title']})")

    if not approved_sources:
        print("\n[WARNING] No approved sources available for ingestion. Index will be empty.")
        return 1

    if not is_dry_run and not force and retriever.is_index_up_to_date():
        print("\n[INFO] Vector index is already up-to-date with current approved source hashes.")
        print("Use --force to rebuild anyway.")
        return 0

    t0 = time.time()
    try:
        chunk_count = retriever.rebuild_index(dry_run=is_dry_run)
        duration = time.time() - t0
        print("-" * 70)
        if is_dry_run:
            print(f"[DRY-RUN COMPLETE] Would index {chunk_count} chunks from {len(approved_sources)} approved sources.")
            print("No disk files were modified.")
        else:
            print(f"[BUILD COMPLETE] Successfully indexed {chunk_count} chunks in {duration:.2f}s.")
            print(f"Index atomically persisted under storage/rag_index/.")
        print("=" * 70)
        return 0
    except Exception as e:
        print(f"[ERROR] Build failed: {e}")
        return 1


def cmd_query(args: argparse.Namespace) -> int:
    """Tests semantic retrieval against the active vector index."""
    query_text = args.query.strip()
    if not query_text:
        print("[ERROR] Query text cannot be empty.")
        return 1

    top_k = args.top_k or RAG_TOP_K
    threshold = args.threshold if args.threshold is not None else RAG_SIMILARITY_THRESHOLD

    print("=" * 70)
    print(f"CivicFix AI — Semantic Search Test")
    print(f"Query:     \"{query_text}\"")
    print(f"Threshold: {threshold:.2f} | Top-K: {top_k}")
    print("=" * 70)

    retriever = get_rag_retriever()
    resp = retriever.retrieve(query_text, top_k=top_k, threshold=threshold)

    print(f"Retrieval Status:       {resp.retrieval_status}")
    print(f"Top Score:              {resp.top_score:.4f}")
    print(f"Threshold Met:          {resp.threshold_met}")
    print(f"Insufficient Evidence:  {resp.insufficient_evidence}")
    print(f"Candidate Passages:     {len(resp.results)}")

    if resp.results:
        print("\nRetrieved Evidence Passages:")
        print("-" * 70)
        for i, res in enumerate(resp.results, start=1):
            mark = "[PASS]" if res.similarity_score >= threshold else "[BELOW THRESHOLD]"
            print(f"#{i} {mark} Score: {res.similarity_score:.4f} | [{res.source_id}] {res.title} — {res.section}")
            print(f"   Chunk ID: {res.chunk_id}")
            print(f"   Excerpt:  {res.content[:160]}...")
            print()
    else:
        print("\nNo matching approved passages found.")

    print("=" * 70)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag_admin",
        description="CivicFix AI — Safe Knowledge Ingestion & RAG Administration CLI",
    )
    subparsers = parser.add_subparsers(dest="subcommand", help="Available subcommands")

    # status
    p_status = subparsers.add_parser("status", help="Show index health, version, and operational telemetry")
    p_status.set_defaults(func=cmd_status)

    # list
    p_list = subparsers.add_parser("list", help="List registered knowledge sources and approval status")
    p_list.set_defaults(func=cmd_list)

    # validate
    p_validate = subparsers.add_parser("validate", help="Validate source file paths, extensions, and SHA-256 hashes")
    p_validate.set_defaults(func=cmd_validate)

    # build
    p_build = subparsers.add_parser("build", help="Atomically rebuild vector index from approved documents only")
    p_build.add_argument("--dry-run", action="store_true", help="Simulate ingestion without writing files")
    p_build.add_argument("--force", action="store_true", help="Force rebuild even if index is up-to-date")
    p_build.set_defaults(func=cmd_build)

    # query
    p_query = subparsers.add_parser("query", help="Test semantic retrieval for a given query string")
    p_query.add_argument("query", type=str, help="Search query string")
    p_query.add_argument("--top-k", type=int, default=RAG_TOP_K, help=f"Maximum passages to retrieve (default: {RAG_TOP_K})")
    p_query.add_argument("--threshold", type=float, default=None, help=f"Similarity threshold (default: {RAG_SIMILARITY_THRESHOLD})")
    p_query.set_defaults(func=cmd_query)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

