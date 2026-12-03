"""
CivicFix AI — Municipal Database Migration CLI
File: scripts/migrate_database.py

WP-01 compliant migration CLI wrapper.
Supports explicit, safe migration of demonstration and application databases
with automatic pre-migration backup verification via SQLite's native Online Backup API.
"""

import argparse
import json
import os
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.database import (
    LATEST_SCHEMA_VERSION,
    DB_PATH,
    STORAGE_DIR,
)
from tools.migrate_db import (
    get_db_status,
    check_db_integrity,
    execute_migration,
    rollback_from_backup,
    MigrationSecurityError,
    MigrationExecutionError,
)


def main():
    parser = argparse.ArgumentParser(
        description="CivicFix AI WP-01 Compliant Database Migration CLI"
    )
    parser.add_argument(
        "action",
        nargs="?",
        default="migrate",
        choices=["migrate", "status", "check", "rollback"],
        help="Migration action to perform (default: 'migrate')"
    )
    parser.add_argument(
        "--db", "--db-path",
        dest="db_path",
        type=str,
        default=None,
        help="Path to the SQLite database file to inspect or migrate"
    )
    parser.add_argument(
        "--backup-dir",
        type=str,
        default=None,
        help="Directory to store pre-migration backups (default: backups/db)"
    )
    parser.add_argument(
        "--backup-file",
        type=str,
        default=None,
        help="Path to backup file for rollback"
    )
    parser.add_argument(
        "--target-version",
        type=int,
        default=LATEST_SCHEMA_VERSION,
        help=f"Target schema version (default: {LATEST_SCHEMA_VERSION})"
    )
    parser.add_argument(
        "--allow-prod",
        action="store_true",
        help="Explicitly authorize production database migration"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress JSON receipt output"
    )

    args = parser.parse_args()

    # Determine target database
    if args.db_path:
        target_db = Path(args.db_path).resolve()
    else:
        # Default to demo database if in demo mode or STORAGE_DIR / atmakur_demo.db
        env_mode = os.environ.get("CIVICFIX_ENV", "").upper()
        if env_mode == "ATMAKUR_DEMO":
            target_db = (STORAGE_DIR / "atmakur_demo.db").resolve()
        else:
            target_db = DB_PATH.resolve()

    b_dir = Path(args.backup_dir).resolve() if args.backup_dir else (BASE_DIR / "backups" / "db")

    try:
        if args.action == "status":
            res = get_db_status(target_db)
        elif args.action == "check":
            res = check_db_integrity(target_db)
        elif args.action == "migrate":
            res = execute_migration(
                db_path=target_db,
                target_version=args.target_version,
                backup_dir=b_dir,
                allow_prod_migration=args.allow_prod
            )
        elif args.action == "rollback":
            if not args.backup_file:
                sys.stderr.write("ERROR: --backup-file is required for rollback.\n")
                sys.exit(1)
            res = rollback_from_backup(target_db, Path(args.backup_file).resolve())

        if not args.quiet:
            print(json.dumps(res, indent=2))
        sys.exit(0)

    except Exception as err:
        sys.stderr.write(f"MIGRATION ERROR: {err}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
