"""
CivicFix AI — Controlled Knowledge Base & RAG Registry
Provides:
1. Source manifest loading and schema validation.
2. Cryptographic SHA-256 file content verification.
3. Path containment security guards (preventing traversal to storage, credentials, .env).
4. Deterministic Markdown section and paragraph chunking.
5. Idempotent document ingestion with approval status filtering.

Strict Security Boundaries:
- NEVER ingests SQLite database, citizen reports, uploads, credentials, or .env files.
- Restricts document reading strictly to C:\\CivicFix_AI\\knowledge\\docs.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger("civicfix.rag_registry")

BASE_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BASE_DIR / "knowledge"
DOCS_DIR = KNOWLEDGE_DIR / "docs"
MANIFEST_PATH = KNOWLEDGE_DIR / "sources.json"

# Forbidden paths that must NEVER be accessed by ingestion
FORBIDDEN_DIR_NAMES = {"storage", "credentials", ".git", ".venv", "models", "scratch"}
FORBIDDEN_FILE_PATTERNS = {".env", "serviceAccountKey", "civicfix.db"}
ALLOWED_DOC_EXTENSIONS = {".md", ".txt"}

VALID_APPROVAL_STATUSES = {"APPROVED", "UNAPPROVED_SAMPLE", "PENDING_REVIEW", "REVOKED"}


class KnowledgeSecurityError(Exception):
    """Raised when an illegal path traversal or unauthorized directory access is detected."""
    pass


class SourceMetadata(BaseModel):
    """Metadata schema representing an approved or sample knowledge source."""
    source_id: str = Field(..., pattern=r"^[a-zA-Z0-9_\-]+$")
    title: str = Field(..., min_length=3, max_length=200)
    publisher: str = Field(..., min_length=2, max_length=150)
    relative_path: str = Field(...)
    approval_status: str = Field(...)
    category: str = Field(default="general")
    version: str = Field(default="1.0")
    content_sha256: str = Field(..., min_length=64, max_length=64)
    published_date: Optional[str] = None
    verified_date: Optional[str] = None
    source_url: Optional[str] = None
    description: Optional[str] = None

    @field_validator("approval_status")
    def validate_status(cls, v):
        if v not in VALID_APPROVAL_STATUSES:
            raise ValueError(f"Invalid approval_status: {v}. Must be one of {VALID_APPROVAL_STATUSES}")
        return v

    @property
    def is_approved(self) -> bool:
        return self.approval_status == "APPROVED"


class DocumentChunk(BaseModel):
    """Represents a deterministic text chunk extracted from an approved source document."""
    chunk_id: str
    source_id: str
    title: str
    section: str
    content: str
    content_hash: str
    chunk_index: int
    total_chunks: int
    approval_status: str
    character_count: int
    word_count: int


class KnowledgeRegistry:
    """Manages the controlled source document manifest and chunking pipeline."""

    def __init__(self, knowledge_dir: Path = KNOWLEDGE_DIR):
        self.knowledge_dir = Path(knowledge_dir).resolve()
        self.docs_dir = (self.knowledge_dir / "docs").resolve()
        self.manifest_path = (self.knowledge_dir / "sources.json").resolve()
        try:
            self.docs_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def validate_safe_path(self, target_path: Path) -> Path:
        """Strictly verifies that target_path resides safely within self.docs_dir.

        Blocks:
        - Relative path traversal (..)
        - Absolute paths outside docs_dir
        - Symbolic links pointing outside docs_dir
        - Access to production storage, credentials, or environment files
        """
        # Symbolic link check
        if target_path.is_symlink():
            try:
                sym_target = target_path.resolve()
                if not sym_target.is_relative_to(self.docs_dir):
                    raise KnowledgeSecurityError(
                        f"Symbolic link escape blocked: '{target_path}' links to outside path '{sym_target}'"
                    )
            except Exception as e:
                raise KnowledgeSecurityError(f"Invalid symbolic link: {e}")

        try:
            resolved = target_path.resolve()
        except Exception as e:
            raise KnowledgeSecurityError(f"Cannot resolve path: {target_path} ({e})")

        # Explicit containment check
        if not resolved.is_relative_to(self.docs_dir):
            raise KnowledgeSecurityError(
                f"Path traversal blocked: '{resolved}' is outside approved knowledge directory '{self.docs_dir}'"
            )

        # Check for allowed document extension
        if resolved.suffix and resolved.suffix.lower() not in ALLOWED_DOC_EXTENSIONS:
            raise KnowledgeSecurityError(
                f"Unsupported document extension '{resolved.suffix}'. Only {sorted(ALLOWED_DOC_EXTENSIONS)} are permitted."
            )

        # Check for forbidden directory names in path parts
        for part in resolved.parts:
            if part in FORBIDDEN_DIR_NAMES:
                raise KnowledgeSecurityError(
                    f"Access to forbidden directory '{part}' is strictly prohibited."
                )

        # Check for forbidden file names
        for pattern in FORBIDDEN_FILE_PATTERNS:
            if pattern in resolved.name:
                raise KnowledgeSecurityError(
                    f"Access to sensitive file '{resolved.name}' is strictly prohibited."
                )

        return resolved

    @staticmethod
    def calculate_file_sha256(file_path: Path) -> str:
        """Calculates cryptographic SHA-256 hash of a file."""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest().upper()

    @staticmethod
    def calculate_text_sha256(text: str) -> str:
        """Calculates cryptographic SHA-256 hash of a string."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()

    def load_manifest(self) -> List[SourceMetadata]:
        """Loads and validates source metadata from sources.json."""
        if not self.manifest_path.is_file():
            logger.warning("Sources manifest not found at %s", self.manifest_path)
            return []

        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logger.error("Failed to parse sources manifest: %s", e)
            raise ValueError(f"Corrupt sources manifest at {self.manifest_path}: {e}")

        sources_raw = data.get("sources", [])
        validated_sources = []
        for s in sources_raw:
            try:
                meta = SourceMetadata(**s)
                validated_sources.append(meta)
            except Exception as e:
                logger.error("Invalid source metadata for '%s': %s", s.get("source_id"), e)
                raise

        return validated_sources

    def get_source_path(self, source: SourceMetadata) -> Path:
        """Resolves and validates the absolute path for a source document."""
        # relative_path is expected relative to knowledge directory (e.g. docs/file.md)
        # or relative to docs_dir (e.g. file.md)
        rel = Path(source.relative_path)
        if rel.parts and rel.parts[0] == "docs":
            candidate = self.knowledge_dir / rel
        else:
            candidate = self.docs_dir / rel
        return self.validate_safe_path(candidate)

    def verify_source_integrity(self, source: SourceMetadata) -> Tuple[bool, str]:
        """Verifies that the document exists and its SHA-256 matches the manifest."""
        try:
            doc_path = self.get_source_path(source)
            if not doc_path.is_file():
                return False, f"Document file missing: {doc_path.name}"
            actual_hash = self.calculate_file_sha256(doc_path)
            if actual_hash != source.content_sha256.upper():
                return False, f"SHA-256 mismatch (Expected {source.content_sha256}, got {actual_hash})"
            return True, "Integrity verified"
        except KnowledgeSecurityError as se:
            return False, f"Security violation: {se}"
        except Exception as e:
            return False, f"Verification error: {e}"

    def list_sources_summary(self) -> List[Dict[str, Any]]:
        """Returns structured status for all sources registered in sources.json."""
        sources = self.load_manifest()
        summary = []
        for s in sources:
            is_valid, msg = self.verify_source_integrity(s)
            item = {
                "source_id": s.source_id,
                "title": s.title,
                "approval_status": s.approval_status,
                "is_approved": s.is_approved,
                "relative_path": s.relative_path,
                "integrity_valid": is_valid,
                "integrity_status": msg,
                "sha256_prefix": s.content_sha256[:12] + "...",
                "category": s.category,
                "version": s.version,
            }
            summary.append(item)
        return summary

    def validate_all(self) -> Tuple[bool, List[Dict[str, Any]]]:
        """Validates all registered sources and returns (overall_valid, details)."""
        summary = self.list_sources_summary()
        all_valid = len(summary) > 0 and all(s["integrity_valid"] for s in summary)
        return all_valid, summary

    def chunk_markdown_text(
        self,
        text: str,
        source_id: str,
        title: str,
        approval_status: str,
        max_chunk_chars: int = 800,
        overlap_chars: int = 100
    ) -> List[DocumentChunk]:
        """Deterministically segments Markdown into structured section-aware chunks.

        Heuristic:
        1. Breaks on Markdown headings (# Title, ## Section, ### Subsection).
        2. If a section body exceeds max_chunk_chars, breaks on paragraph boundaries (\\n\\n).
        3. Generates unique, stable chunk IDs and hashes.
        """
        lines = text.splitlines()
        sections: List[Tuple[str, List[str]]] = []
        current_section = "Introduction"
        current_lines: List[str] = []

        heading_pattern = re.compile(r"^(#{1,4})\s+(.+)$")

        for line in lines:
            m = heading_pattern.match(line.strip())
            if m:
                if current_lines:
                    sections.append((current_section, current_lines))
                    current_lines = []
                current_section = m.group(2).strip()
            else:
                current_lines.append(line)

        if current_lines:
            sections.append((current_section, current_lines))

        raw_chunks: List[Tuple[str, str]] = []  # (section, text)

        for sec_title, sec_lines in sections:
            sec_text = "\n".join(sec_lines).strip()
            if not sec_text:
                continue

            # If section text fits in a single chunk, keep intact
            if len(sec_text) <= max_chunk_chars:
                raw_chunks.append((sec_title, sec_text))
            else:
                # Split into paragraphs
                paragraphs = [p.strip() for p in sec_text.split("\n\n") if p.strip()]
                curr_chunk = ""
                for p in paragraphs:
                    if len(curr_chunk) + len(p) + 2 <= max_chunk_chars:
                        curr_chunk = f"{curr_chunk}\n\n{p}".strip() if curr_chunk else p
                    else:
                        if curr_chunk:
                            raw_chunks.append((sec_title, curr_chunk))
                        # Handle huge single paragraph
                        if len(p) > max_chunk_chars:
                            start = 0
                            while start < len(p):
                                end = min(start + max_chunk_chars, len(p))
                                raw_chunks.append((sec_title, p[start:end]))
                                start += max_chunk_chars - overlap_chars
                            curr_chunk = ""
                        else:
                            curr_chunk = p
                if curr_chunk:
                    raw_chunks.append((sec_title, curr_chunk))

        # Build DocumentChunk objects with deterministic IDs
        total_chunks = len(raw_chunks)
        document_chunks = []
        for idx, (sec_title, chunk_text) in enumerate(raw_chunks):
            chunk_id = f"{source_id}_c{idx:03d}"
            c_hash = self.calculate_text_sha256(chunk_text)
            chunk = DocumentChunk(
                chunk_id=chunk_id,
                source_id=source_id,
                title=title,
                section=sec_title,
                content=chunk_text,
                content_hash=c_hash,
                chunk_index=idx,
                total_chunks=total_chunks,
                approval_status=approval_status,
                character_count=len(chunk_text),
                word_count=len(chunk_text.split()),
            )
            document_chunks.append(chunk)

        return document_chunks

    def ingest_sources(self, approved_only: bool = True) -> List[DocumentChunk]:
        """Ingests all registered sources, validates integrity, and produces deterministic chunks.

        Args:
            approved_only: If True, only sources with approval_status == "APPROVED" are ingested.
        """
        sources = self.load_manifest()
        all_chunks: List[DocumentChunk] = []

        for src in sources:
            if approved_only and not src.is_approved:
                logger.info("Skipping unapproved source: %s (status: %s)", src.source_id, src.approval_status)
                continue

            valid, msg = self.verify_source_integrity(src)
            if not valid:
                logger.error("Skipping invalid source %s: %s", src.source_id, msg)
                continue

            doc_path = self.get_source_path(src)
            try:
                with open(doc_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                logger.error("Failed to read document %s: %s", doc_path, e)
                continue

            chunks = self.chunk_markdown_text(
                text=content,
                source_id=src.source_id,
                title=src.title,
                approval_status=src.approval_status,
            )
            all_chunks.extend(chunks)

        logger.info("Ingestion complete. Generated %d chunks across sources.", len(all_chunks))
        return all_chunks


# Global convenience accessor
_registry_instance: Optional[KnowledgeRegistry] = None

def get_knowledge_registry() -> KnowledgeRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = KnowledgeRegistry()
    return _registry_instance

