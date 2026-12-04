"""
CivicFix AI — Cloud Firestore Repository Layer
Project ID: civicfix-ai-f43bc (Spark Free Tier)
Provides:
1. Secure backend repository layer for Cloud Firestore.
2. Spark Plan-compliant operations (bounded queries, efficient writes).
3. Schema compatibility with CivicFix incident reports and feedback data models.
4. Non-invasive design: SQLite remains primary; Firestore operates as cloud storage repository.
"""

from datetime import datetime, timezone
import logging
import os
from typing import Optional, Dict, Any, List

logger = logging.getLogger("civicfix.firestore")

COLLECTION_REPORTS = "reports"
COLLECTION_FEEDBACK = "user_feedback"
COLLECTION_METADATA = "metadata"
COLLECTION_PROFILES = "user_profiles"


class FirestoreRepository:
    _instance: Optional["FirestoreRepository"] = None

    def __init__(self, client=None):
        self._client = client
        self._is_mock = False
        self._mock_data: Dict[str, Dict[str, Any]] = {
            COLLECTION_REPORTS: {},
            COLLECTION_FEEDBACK: {},
            COLLECTION_PROFILES: {},
            COLLECTION_METADATA: {"analytics": {"total_reports": 0, "potholes": 0, "garbage_overflow": 0}}
        }

        if self._client is None:
            self._init_client()

    def _init_client(self):
        try:
            from core.firebase_auth import initialize_firebase_admin, is_firebase_initialized

            has_admin = initialize_firebase_admin()
            if has_admin and is_firebase_initialized():
                import firebase_admin
                from firebase_admin import firestore
                self._client = firestore.client()
                self._is_mock = False
                logger.info("[Firestore] Initialized live Cloud Firestore client.")
            else:
                logger.info("[Firestore] Firebase service account credentials absent or inactive. Running in safe offline mock repository mode.")
                self._is_mock = True
        except Exception as e:
            logger.warning(f"[Firestore] Live client initialization deferred or unavailable: {e}. Using mock repository.")
            self._is_mock = True

    @classmethod
    def get_instance(cls) -> "FirestoreRepository":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def set_mock_instance(cls, mock_instance: "FirestoreRepository"):
        cls._instance = mock_instance

    @classmethod
    def reset_instance(cls):
        cls._instance = None

    @property
    def is_live(self) -> bool:
        return self._client is not None and not self._is_mock

    # --- Reports Repository Operations ---

    def create_report(self, report_dict: Dict[str, Any]) -> str:
        """
        Creates a new incident report in Firestore.
        Uses report_id as document key.
        """
        report_id = report_dict.get("report_id")
        if not report_id:
            raise ValueError("report_id is required to create Firestore report document.")

        clean_doc = dict(report_dict)
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_doc.setdefault("created_at", now_iso)
        clean_doc.setdefault("updated_at", now_iso)
        clean_doc.setdefault("status", "NEW")

        if self.is_live:
            try:
                doc_ref = self._client.collection(COLLECTION_REPORTS).document(report_id)
                doc_ref.set(clean_doc)
                logger.info(f"[Firestore] Created report document: {report_id}")
                return report_id
            except Exception as e:
                logger.error(f"[Firestore] Failed to set document {report_id}: {e}")
                raise

        # Mock / Local fallback
        self._mock_data[COLLECTION_REPORTS][report_id] = clean_doc
        return report_id

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves an incident report document by ID."""
        if self.is_live:
            try:
                doc_ref = self._client.collection(COLLECTION_REPORTS).document(report_id)
                snapshot = doc_ref.get()
                if snapshot.exists:
                    return snapshot.to_dict()
                return None
            except Exception as e:
                logger.error(f"[Firestore] Failed to read document {report_id}: {e}")
                return None

        return self._mock_data[COLLECTION_REPORTS].get(report_id)

    def list_reports(
        self,
        status: Optional[str] = None,
        issue_type: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Retrieves incident reports with bounded query limits (Spark Tier safety).
        """
        clamped_limit = min(max(1, limit), 100)

        if self.is_live:
            try:
                query = self._client.collection(COLLECTION_REPORTS)
                if status and status.upper() != "ALL":
                    query = query.where("status", "==", status.upper())
                if issue_type:
                    query = query.where("issue_type", "==", issue_type)
                query = query.limit(clamped_limit)
                docs = query.stream()
                return [d.to_dict() for d in docs]
            except Exception as e:
                logger.error(f"[Firestore] Failed to list reports: {e}")
                return []

        # Mock / Local fallback
        results = []
        for doc in self._mock_data[COLLECTION_REPORTS].values():
            if status and status.upper() != "ALL" and doc.get("status") != status.upper():
                continue
            if issue_type and doc.get("issue_type") != issue_type:
                continue
            results.append(dict(doc))
            if len(results) >= clamped_limit:
                break
        return results

    def update_report_status(
        self,
        report_id: str,
        new_status: str,
        changed_by: str,
        notes: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Updates the lifecycle status of an incident report in Firestore
        and appends an entry to the status_history audit subcollection or array.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        history_entry = {
            "old_status": None,
            "new_status": new_status,
            "changed_by": changed_by,
            "timestamp": now_iso,
            "notes": notes
        }

        if self.is_live:
            try:
                doc_ref = self._client.collection(COLLECTION_REPORTS).document(report_id)
                snapshot = doc_ref.get()
                if not snapshot.exists:
                    return None

                current_data = snapshot.to_dict()
                old_status = current_data.get("status")
                history_entry["old_status"] = old_status

                update_payload = {
                    "status": new_status,
                    "updated_at": now_iso
                }
                if notes:
                    update_payload["admin_notes"] = notes

                # Atomic document update
                doc_ref.update(update_payload)

                # Record in subcollection to avoid document size bloat
                history_ref = doc_ref.collection("status_history").document()
                history_ref.set(history_entry)

                current_data.update(update_payload)
                return current_data
            except Exception as e:
                logger.error(f"[Firestore] Failed to update status for {report_id}: {e}")
                return None

        # Mock / Local fallback
        report = self._mock_data[COLLECTION_REPORTS].get(report_id)
        if not report:
            return None
        history_entry["old_status"] = report.get("status")
        report["status"] = new_status
        report["updated_at"] = now_iso
        if notes:
            report["admin_notes"] = notes
        report.setdefault("status_history", []).append(history_entry)
        return report

    # --- User Feedback Repository Operations ---

    def record_feedback(self, feedback_dict: Dict[str, Any]) -> str:
        """Records ground-truth user feedback document."""
        clean_doc = dict(feedback_dict)
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_doc.setdefault("timestamp", now_iso)

        if self.is_live:
            try:
                doc_ref = self._client.collection(COLLECTION_FEEDBACK).document()
                doc_ref.set(clean_doc)
                logger.info(f"[Firestore] Recorded feedback document: {doc_ref.id}")
                return doc_ref.id
            except Exception as e:
                logger.error(f"[Firestore] Failed to record feedback: {e}")
                raise

        # Mock
        fid = f"fb_{len(self._mock_data[COLLECTION_FEEDBACK]) + 1}"
        self._mock_data[COLLECTION_FEEDBACK][fid] = clean_doc
        return fid

    # --- User Profiles Repository Operations ---

    @staticmethod
    def _profile_doc_id(email: str) -> str:
        clean = (email or "").strip().lower()
        return clean.replace("/", "_").replace(" ", "_")

    def get_user_profile(self, email: str) -> Optional[Dict[str, Any]]:
        """Retrieves persisted user profile document keyed by lowercase email."""
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return None
        doc_id = self._profile_doc_id(clean_email)
        if self.is_live:
            try:
                snap = self._client.collection(COLLECTION_PROFILES).document(doc_id).get()
                if snap.exists:
                    data = snap.to_dict() or {}
                    data.setdefault("email", clean_email)
                    return data
            except Exception as e:
                logger.warning(f"[Firestore] Failed to read profile {clean_email}: {e}")
            return None
        return self._mock_data.get(COLLECTION_PROFILES, {}).get(clean_email)

    def upsert_user_profile(self, profile_dict: Dict[str, Any]) -> bool:
        """Persists user profile document keyed by lowercase email in Firestore (non-fatal if offline)."""
        clean_email = (profile_dict.get("email") or "").strip().lower()
        if not clean_email:
            return False
        doc = dict(profile_dict)
        doc["email"] = clean_email
        doc_id = self._profile_doc_id(clean_email)
        if self.is_live:
            try:
                self._client.collection(COLLECTION_PROFILES).document(doc_id).set(doc, merge=True)
                return True
            except Exception as e:
                logger.warning(f"[Firestore] Failed to mirror profile {clean_email}: {e}")
                return False
        self._mock_data.setdefault(COLLECTION_PROFILES, {})[clean_email] = doc
        return True

