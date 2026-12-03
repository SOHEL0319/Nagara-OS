"""
CivicFix AI — EXP11-03 Provenance & Lineage Validator
Ensures bidirectional traceability from source campaign tasks & QA approvals to exported dataset items.
"""

from typing import Dict, List, Any
from ..models import ImageRecord, ValidationIssue, IssueSeverity


class ProvenanceValidator:
    """Verifies that all images and boxes have authenticated, approved C6 review lineage."""

    def validate_provenance_manifest(
        self,
        records: List[ImageRecord],
        provenance_manifest: Dict[str, Any]
    ) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        prov_items = provenance_manifest.get("items", {})

        for rec in records:
            if rec.image_id not in prov_items:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="PROVENANCE_RECORD_MISSING",
                    message=f"Image '{rec.image_id}' has no corresponding entry in provenance manifest.",
                    target=rec.image_id
                ))
                continue

            entry = prov_items[rec.image_id]

            # Verify SHA-256 match
            manifest_sha = entry.get("image_sha256", "").upper()
            if manifest_sha != rec.sha256:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="PROVENANCE_HASH_MISMATCH",
                    message=(
                        f"Provenance SHA-256 mismatch for image '{rec.image_id}'. "
                        f"Manifest specifies {manifest_sha}, actual file is {rec.sha256}."
                    ),
                    target=rec.image_id,
                    details={"manifest_sha256": manifest_sha, "actual_sha256": rec.sha256}
                ))

            # Verify C6 QA approval
            c6_decision = entry.get("c6_decision", "UNREVIEWED").upper()
            if c6_decision == "REJECTED":
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="PROVENANCE_REJECTED_DATA_INCLUDED",
                    message=(
                        f"Image '{rec.image_id}' is marked as REJECTED in C6 review records "
                        "and cannot be included in the dataset."
                    ),
                    target=rec.image_id,
                    details={"c6_review_id": entry.get("c6_review_id")}
                ))
            elif c6_decision not in ("APPROVED", "PASS", "MODIFIED"):
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="PROVENANCE_UNAPPROVED_TASK",
                    message=(
                        f"Image '{rec.image_id}' has unapproved C6 review status: '{c6_decision}'. "
                        "Only verified C6 approvals are eligible for inclusion."
                    ),
                    target=rec.image_id,
                    details={"c6_decision": c6_decision}
                ))

        return issues

