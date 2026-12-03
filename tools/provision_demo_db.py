"""
CivicFix AI — Demonstration Database Provisioning CLI Tool
File: tools/provision_demo_db.py

Provisions an isolated SQLite database and demonstration storage structure
strictly for the Atmakur Municipality Controlled Demonstration (Requirement R-01 Stage 3).

Guarantees:
1. Refuses execution unless environment is explicitly ATMAKUR_DEMO.
2. Structurally rejects any targeting of production civicfix.db.
3. Two-phase staging write with atomic commit to prevent partial initialization.
4. Pre-populates strictly vetted synthetic fixtures (CF-DEMO-2026-0001 through 0005).
5. All demonstration records flagged with is_synthetic = 1 and simulated coordinate tags.
6. Initialized with schema_version = 2 and report_sequences bootstrap.
7. Emits structured JSON audit receipt with SHA-256 fingerprint.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Dict, Any, Optional, List, Tuple
import uuid

# Base paths
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.environment import EnvironmentDescriptor, EnvironmentMode, EnvironmentConfigurationError
from core.fs_security import validate_path_containment, PathTraversalError


class ProvisioningSecurityError(Exception):
    """Raised when safety preconditions for demonstration provisioning fail."""
    pass


class DatabaseAlreadyExistsError(ProvisioningSecurityError):
    """Raised when destination database already exists. Overwrite is prohibited to prevent data loss."""
    pass


# Canonical Schema DDL for Atmakur Demonstration Database
DEMO_SCHEMA_DDL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

-- 1. Reports Table with Synthetic Demarcation
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT UNIQUE NOT NULL,
    issue_type TEXT NOT NULL,
    confidence REAL NOT NULL,
    reliability TEXT NOT NULL,
    estimated_severity TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    accuracy_meters REAL,
    location_source TEXT DEFAULT 'NONE',
    location_verified INTEGER DEFAULT 0,
    location_timestamp TEXT,
    address TEXT,
    image_path TEXT NOT NULL,
    annotated_image_path TEXT,
    bounding_boxes TEXT,
    recommended_action TEXT,
    status TEXT NOT NULL DEFAULT 'NEW',
    admin_notes TEXT,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

-- 2. Status Lifecycle Audit Table
CREATE TABLE IF NOT EXISTS status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    changed_by TEXT NOT NULL DEFAULT 'system',
    timestamp TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(report_id) REFERENCES reports(report_id)
);

-- 3. Decoupled User Feedback Table
CREATE TABLE IF NOT EXISTS user_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT,
    prediction_class TEXT NOT NULL,
    confidence REAL NOT NULL,
    user_feedback TEXT NOT NULL,
    user_correction TEXT,
    image_reference TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    timestamp TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(report_id) REFERENCES reports(report_id)
);

-- 4. Atomic Report Sequence Registry (R-02 Support)
CREATE TABLE IF NOT EXISTS report_sequences (
    seq_name TEXT PRIMARY KEY,
    current_val INTEGER NOT NULL
);

-- 5. Schema Version Tracking Table
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL,
    environment TEXT NOT NULL
);

-- Indexes for demonstration queries
CREATE INDEX IF NOT EXISTS idx_demo_reports_status ON reports(status);
CREATE INDEX IF NOT EXISTS idx_demo_reports_issue ON reports(issue_type);
CREATE INDEX IF NOT EXISTS idx_demo_reports_severity ON reports(estimated_severity);
CREATE INDEX IF NOT EXISTS idx_demo_reports_created ON reports(created_at);
CREATE INDEX IF NOT EXISTS idx_demo_feedback_timestamp ON user_feedback(timestamp);
"""

# Vetted Synthetic Demonstration Fixtures (Atmakur Municipal Corridors)
SYNTHETIC_FIXTURES = [
    {
        "report_id": "CF-DEMO-2026-0001",
        "issue_type": "pothole",
        "confidence": 0.912,
        "reliability": "HIGH",
        "estimated_severity": "MEDIUM",
        "created_at": "2026-11-13T08:30:00Z",
        "updated_at": "2026-11-13T08:30:00Z",
        "latitude": 15.877200,
        "longitude": 78.586100,
        "accuracy_meters": 4.5,
        "location_source": "DEVICE_GPS",
        "location_verified": 1,
        "location_timestamp": "2026-11-13T08:29:55Z",
        "address": "RTC Bus Stand Road, Ward 4, Atmakur (SIMULATED COORDINATES)",
        "image_path": "storage/atmakur_demo_uploads/demo_fixture_pothole_01.jpg",
        "annotated_image_path": "storage/atmakur_demo_uploads/annotated/demo_fixture_pothole_01_ann.jpg",
        "bounding_boxes": json.dumps([{"box_2d": [180, 140, 360, 480], "label": "pothole", "confidence": 0.912}]),
        "recommended_action": "Standard cold-mix asphalt patch within 48 hours",
        "status": "NEW",
        "admin_notes": json.dumps({
            "fixture_type": "SYNTHETIC_DEMO",
            "provenance": "CONTROLLED_PILOT_DEMONSTRATION",
            "field_verified": False,
            "legal_disclaimer": "DEMONSTRATION DATA ONLY. Synthetic fixture for pilot walkthrough."
        }),
        "is_synthetic": 1,
        "history": [("NEW", "system", "2026-11-13T08:30:00Z", "Initial synthetic intake")]
    },
    {
        "report_id": "CF-DEMO-2026-0002",
        "issue_type": "garbage_overflow",
        "confidence": 0.884,
        "reliability": "HIGH",
        "estimated_severity": "HIGH",
        "created_at": "2026-11-13T09:15:00Z",
        "updated_at": "2026-11-13T09:45:00Z",
        "latitude": 15.878500,
        "longitude": 78.587300,
        "accuracy_meters": 6.0,
        "location_source": "USER_SELECTED",
        "location_verified": 1,
        "location_timestamp": "2026-11-13T09:14:40Z",
        "address": "Main Bazar Market Yard, Ward 2, Atmakur (SIMULATED COORDINATES)",
        "image_path": "storage/atmakur_demo_uploads/demo_fixture_garbage_02.jpg",
        "annotated_image_path": "storage/atmakur_demo_uploads/annotated/demo_fixture_garbage_02_ann.jpg",
        "bounding_boxes": json.dumps([{"box_2d": [120, 90, 440, 520], "label": "garbage_overflow", "confidence": 0.884}]),
        "recommended_action": "Urgent municipal sanitation vehicle dispatch",
        "status": "UNDER_REVIEW",
        "admin_notes": json.dumps({
            "fixture_type": "SYNTHETIC_DEMO",
            "provenance": "CONTROLLED_PILOT_DEMONSTRATION",
            "field_verified": False,
            "legal_disclaimer": "DEMONSTRATION DATA ONLY. Synthetic fixture for pilot walkthrough."
        }),
        "is_synthetic": 1,
        "history": [
            ("NEW", "system", "2026-11-13T09:15:00Z", "Initial synthetic intake"),
            ("UNDER_REVIEW", "sanitation_inspector", "2026-11-13T09:45:00Z", "Triage assigned to morning route")
        ]
    },
    {
        "report_id": "CF-DEMO-2026-0003",
        "issue_type": "pothole",
        "confidence": 0.951,
        "reliability": "VERY_HIGH",
        "estimated_severity": "HIGH",
        "created_at": "2026-11-13T10:00:00Z",
        "updated_at": "2026-11-13T10:30:00Z",
        "latitude": 15.876100,
        "longitude": 78.584900,
        "accuracy_meters": 3.8,
        "location_source": "PHOTO_EXIF",
        "location_verified": 1,
        "location_timestamp": "2026-11-13T09:59:12Z",
        "address": "Municipal Office Road, Ward 1, Atmakur (SIMULATED COORDINATES)",
        "image_path": "storage/atmakur_demo_uploads/demo_fixture_pothole_03.jpg",
        "annotated_image_path": "storage/atmakur_demo_uploads/annotated/demo_fixture_pothole_03_ann.jpg",
        "bounding_boxes": json.dumps([{"box_2d": [200, 160, 420, 500], "label": "pothole", "confidence": 0.951}]),
        "recommended_action": "High-priority resurfacing; heavy vehicular traffic corridor",
        "status": "VERIFIED",
        "admin_notes": json.dumps({
            "fixture_type": "SYNTHETIC_DEMO",
            "provenance": "CONTROLLED_PILOT_DEMONSTRATION",
            "field_verified": False,
            "legal_disclaimer": "DEMONSTRATION DATA ONLY. Synthetic fixture for pilot walkthrough."
        }),
        "is_synthetic": 1,
        "history": [
            ("NEW", "system", "2026-11-13T10:00:00Z", "Initial synthetic intake"),
            ("VERIFIED", "assistant_engineer", "2026-11-13T10:30:00Z", "Road engineer site verification complete")
        ]
    },
    {
        "report_id": "CF-DEMO-2026-0004",
        "issue_type": "pothole",
        "confidence": 0.825,
        "reliability": "MEDIUM",
        "estimated_severity": "LOW",
        "created_at": "2026-11-13T11:20:00Z",
        "updated_at": "2026-11-13T12:00:00Z",
        "latitude": 15.879000,
        "longitude": 78.588000,
        "accuracy_meters": 8.2,
        "location_source": "DEVICE_GPS",
        "location_verified": 1,
        "location_timestamp": "2026-11-13T11:19:45Z",
        "address": "Kurnool Highway Approach, Atmakur (SIMULATED COORDINATES)",
        "image_path": "storage/atmakur_demo_uploads/demo_fixture_pothole_04.jpg",
        "annotated_image_path": "storage/atmakur_demo_uploads/annotated/demo_fixture_pothole_04_ann.jpg",
        "bounding_boxes": json.dumps([{"box_2d": [240, 200, 340, 380], "label": "pothole", "confidence": 0.825}]),
        "recommended_action": "Routine maintenance schedule; minor surface erosion",
        "status": "IN_PROGRESS",
        "admin_notes": json.dumps({
            "fixture_type": "SYNTHETIC_DEMO",
            "provenance": "CONTROLLED_PILOT_DEMONSTRATION",
            "field_verified": False,
            "legal_disclaimer": "DEMONSTRATION DATA ONLY. Synthetic fixture for pilot walkthrough."
        }),
        "is_synthetic": 1,
        "history": [
            ("NEW", "system", "2026-11-13T11:20:00Z", "Initial synthetic intake"),
            ("IN_PROGRESS", "road_contractor", "2026-11-13T12:00:00Z", "Work order issued to maintenance team")
        ]
    },
    {
        "report_id": "CF-DEMO-2026-0005",
        "issue_type": "garbage_overflow",
        "confidence": 0.938,
        "reliability": "VERY_HIGH",
        "estimated_severity": "MEDIUM",
        "created_at": "2026-11-13T12:30:00Z",
        "updated_at": "2026-11-13T14:00:00Z",
        "latitude": 15.875500,
        "longitude": 78.583500,
        "accuracy_meters": 5.1,
        "location_source": "DEVICE_GPS",
        "location_verified": 1,
        "location_timestamp": "2026-11-13T12:29:30Z",
        "address": "Area Hospital Junction, Ward 3, Atmakur (SIMULATED COORDINATES)",
        "image_path": "storage/atmakur_demo_uploads/demo_fixture_garbage_05.jpg",
        "annotated_image_path": "storage/atmakur_demo_uploads/annotated/demo_fixture_garbage_05_ann.jpg",
        "bounding_boxes": json.dumps([{"box_2d": [150, 110, 400, 460], "label": "garbage_overflow", "confidence": 0.938}]),
        "recommended_action": "Sanitation clearance completed; bin sanitized",
        "status": "RESOLVED",
        "admin_notes": json.dumps({
            "fixture_type": "SYNTHETIC_DEMO",
            "provenance": "CONTROLLED_PILOT_DEMONSTRATION",
            "field_verified": False,
            "legal_disclaimer": "DEMONSTRATION DATA ONLY. Synthetic fixture for pilot walkthrough."
        }),
        "is_synthetic": 1,
        "history": [
            ("NEW", "system", "2026-11-13T12:30:00Z", "Initial synthetic intake"),
            ("RESOLVED", "health_inspector", "2026-11-13T14:00:00Z", "Waste cleared and area disinfected")
        ]
    }
]


def provision_atmakur_demonstration_database(
    force_overwrite: bool = False,
    quiet: bool = False
) -> Dict[str, Any]:
    """
    Executes the two-phase provisioning workflow for the Atmakur demonstration database.
    Fails safely if destination database already exists. Destructive overwrites are prohibited.
    Returns structured audit receipt.
    """
    # 1. Environment Verification
    env_mode = os.environ.get("CIVICFIX_ENV")
    if env_mode != EnvironmentMode.ATMAKUR_DEMO.value:
        raise ProvisioningSecurityError(
            f"SECURITY ERROR: CIVICFIX_ENV must be set to 'ATMAKUR_DEMO' before provisioning. Current: '{env_mode}'."
        )

    # 2. Derive authoritative descriptor
    descriptor = EnvironmentDescriptor.from_environment()

    # 3. Canonical Target Destination Guard (Strictly reject civicfix.db)
    final_db_path = descriptor.db_path.resolve()
    prod_db_path = (BASE_DIR / "storage" / "civicfix.db").resolve()
    if final_db_path == prod_db_path or "civicfix.db" in final_db_path.name.lower():
        raise ProvisioningSecurityError(
            f"CRITICAL SAFETY VIOLATION: Cannot provision demonstration database onto production database '{final_db_path}'!"
        )

    # 4. Existing Database Guard (Fail-Closed — Overwrites are strictly prohibited)
    if final_db_path.exists():
        raise DatabaseAlreadyExistsError(
            f"Demonstration database already exists at '{final_db_path}'. "
            f"Provisioning refused to prevent data loss. Overwriting existing databases is prohibited."
        )

    # 5. Provision demonstration directories
    storage_root = descriptor.uploads_dir.parent.resolve()
    demo_dirs = [
        descriptor.uploads_dir,
        descriptor.annotated_dir,
        descriptor.exports_dir,
        descriptor.temp_dir,
    ]
    for d in demo_dirs:
        d_resolved = d.resolve()
        # Verify containment inside storage root
        if not d_resolved.is_relative_to(storage_root):
            raise ProvisioningSecurityError(f"Directory '{d_resolved}' escapes storage root '{storage_root}'.")
        d_resolved.mkdir(parents=True, exist_ok=True)

    # 6. Two-Phase Staging Path
    staging_id = uuid.uuid4().hex
    staging_db_path = descriptor.temp_dir / f"atmakur_demo.staging.{staging_id}.db"

    try:
        # 7. Execute DDL and Ingest Fixtures on Staging File
        conn = sqlite3.connect(str(staging_db_path))
        conn.row_factory = sqlite3.Row
        with conn:
            conn.executescript(DEMO_SCHEMA_DDL)

            # Record schema version v2
            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO schema_version (version, applied_at, environment) VALUES (?, ?, ?)",
                (2, now_iso, EnvironmentMode.ATMAKUR_DEMO.value)
            )

            # Bootstrap sequence to exactly 5 (so next report is CF-DEMO-2026-0006)
            conn.execute(
                "INSERT INTO report_sequences (seq_name, current_val) VALUES ('report_demo_2026', 5)"
            )

            # Insert 5 synthetic demonstration fixtures
            for fix in SYNTHETIC_FIXTURES:
                conn.execute("""
                    INSERT INTO reports (
                        report_id, issue_type, confidence, reliability, estimated_severity,
                        created_at, updated_at, latitude, longitude, accuracy_meters,
                        location_source, location_verified, location_timestamp, address,
                        image_path, annotated_image_path, bounding_boxes, recommended_action,
                        status, admin_notes, is_synthetic
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    fix["report_id"], fix["issue_type"], fix["confidence"], fix["reliability"],
                    fix["estimated_severity"], fix["created_at"], fix["updated_at"],
                    fix["latitude"], fix["longitude"], fix["accuracy_meters"],
                    fix["location_source"], fix["location_verified"], fix["location_timestamp"],
                    fix["address"], fix["image_path"], fix["annotated_image_path"],
                    fix["bounding_boxes"], fix["recommended_action"], fix["status"],
                    fix["admin_notes"], fix["is_synthetic"]
                ))

                for h in fix["history"]:
                    old_st = None if h[0] == "NEW" else "NEW"
                    conn.execute("""
                        INSERT INTO status_history (report_id, old_status, new_status, changed_by, timestamp, notes)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (fix["report_id"], old_st, h[0], h[1], h[2], h[3]))

            # Seed 1 initial feedback record for demo verification
            conn.execute("""
                INSERT INTO user_feedback (
                    report_id, prediction_class, confidence, user_feedback, user_correction,
                    image_reference, latitude, longitude, timestamp, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "CF-DEMO-2026-0001", "pothole", 0.912, "CONFIRMED", None,
                "storage/atmakur_demo_uploads/demo_fixture_pothole_01.jpg",
                15.877200, 78.586100, now_iso, "Synthetic initial verification feedback"
            ))

        # 8. Integrity check on staging DB
        check_cur = conn.cursor()
        integrity = check_cur.execute("PRAGMA integrity_check;").fetchone()[0]
        if integrity.lower() != "ok":
            raise ProvisioningSecurityError(f"Staging database integrity check failed: '{integrity}'.")

        # Check table counts
        table_rows = check_cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        table_names = sorted([r[0] for r in table_rows if not r[0].startswith("sqlite_")])
        conn.close()

        # 9. Atomic Move to Destination
        # Enforce destination does not exist prior to atomic placement
        if final_db_path.exists():
            raise DatabaseAlreadyExistsError(
                f"Destination '{final_db_path}' exists immediately prior to atomic placement. Aborting provisioning."
            )

        os.replace(str(staging_db_path), str(final_db_path))

        # 10. Compute SHA-256 fingerprint
        db_bytes = final_db_path.read_bytes()
        sha256_hash = hashlib.sha256(db_bytes).hexdigest()

        receipt = {
            "status": "SUCCESS",
            "timestamp": now_iso,
            "environment": EnvironmentMode.ATMAKUR_DEMO.value,
            "target_database": str(final_db_path),
            "size_bytes": len(db_bytes),
            "sha256_fingerprint": sha256_hash,
            "schema_version": 2,
            "tables_provisioned": table_names,
            "synthetic_fixtures_seeded": len(SYNTHETIC_FIXTURES),
            "integrity_check": integrity,
            "directories_provisioned": [str(d) for d in demo_dirs]
        }

        if not quiet:
            print(json.dumps(receipt, indent=2))

        return receipt

    except Exception as e:
        if staging_db_path.exists():
            try:
                staging_db_path.unlink()
            except Exception:
                pass
        raise


def main():
    parser = argparse.ArgumentParser(description="Provision Atmakur Demonstration Database")
    parser.add_argument("--quiet", action="store_true", help="Suppress stdout receipt output")
    args = parser.parse_args()

    try:
        receipt = provision_atmakur_demonstration_database(quiet=args.quiet)
        sys.exit(0)
    except Exception as err:
        sys.stderr.write(f"PROVISIONING ERROR: {err}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
