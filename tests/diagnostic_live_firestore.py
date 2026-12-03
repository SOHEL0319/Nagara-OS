"""
CivicFix AI — Live Cloud Firestore Diagnostic Verification
Project ID: civicfix-ai-f43bc
Executes real network read/write/delete against Cloud Firestore (default database).
Never exposes credentials, private keys, or tokens.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import uuid

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

def run_diagnostic():
    print("=" * 65)
    print("CivicFix AI — Live Cloud Firestore Connectivity Diagnostic")
    print("=" * 65)

    # 1. Verify credential file exists
    key_path = BASE_DIR / "credentials" / "serviceAccountKey.json"
    if not key_path.is_file():
        print("[FAIL] Service account key file missing at expected path.")
        sys.exit(1)
    print(f"[OK] Service account key file detected ({key_path.stat().st_size} bytes)")

    # 2. Initialize Firebase Admin SDK with service account
    import firebase_admin
    from firebase_admin import credentials, firestore

    if firebase_admin._apps:
        app = firebase_admin.get_app()
        print(f"[OK] Re-attached to existing Firebase app: {app.name} ({app.project_id})")
    else:
        cred = credentials.Certificate(str(key_path))
        app = firebase_admin.initialize_app(cred, {"projectId": "civicfix-ai-f43bc"})
        print(f"[OK] Initialized live Firebase Admin SDK for project: {app.project_id}")

    if app.project_id != "civicfix-ai-f43bc":
        print(f"[FAIL] Unexpected Firebase project ID: {app.project_id}")
        sys.exit(1)

    # 3. Instantiate Cloud Firestore Client
    try:
        db = firestore.client()
        print("[OK] Cloud Firestore client instantiated successfully.")
    except Exception as e:
        print(f"[FAIL] Cloud Firestore client instantiation failed: {e}")
        sys.exit(1)

    # 4. Generate unique diagnostic document ID
    unique_suffix = uuid.uuid4().hex[:12]
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    diag_id = f"diag_{timestamp_str}_{unique_suffix}"
    collection_name = "_diagnostics"

    doc_ref = db.collection(collection_name).document(diag_id)
    payload = {
        "diagnostic_id": diag_id,
        "environment": "live_verification",
        "project_id": "civicfix-ai-f43bc",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "purpose": "Phase 3 Real Firestore Connectivity Verification"
    }

    doc_created = False
    write_success = False
    read_success = False
    delete_success = False

    try:
        # 5. Write diagnostic document
        print(f"[...] Writing diagnostic document to {collection_name}/{diag_id}...")
        doc_ref.set(payload)
        doc_created = True
        write_success = True
        print("[OK] Real Cloud Firestore WRITE succeeded.")

        # 6. Read diagnostic document back
        print(f"[...] Reading back diagnostic document {diag_id}...")
        snapshot = doc_ref.get()
        if not snapshot.exists:
            print("[FAIL] Diagnostic document was written but could not be retrieved.")
        else:
            read_data = snapshot.to_dict()
            if read_data.get("diagnostic_id") == diag_id and read_data.get("project_id") == "civicfix-ai-f43bc":
                read_success = True
                print(f"[OK] Real Cloud Firestore READ succeeded and verified.")
            else:
                print(f"[FAIL] Document read back contains unexpected payload.")

    except Exception as err:
        print(f"[FAIL] Live Firestore operation encountered an exception: {type(err).__name__}: {err}")
    finally:
        # 7. Safe cleanup: delete only the created diagnostic document
        if doc_created:
            print(f"[...] Cleaning up diagnostic document {diag_id}...")
            try:
                doc_ref.delete()
                # Verify deletion
                verify_snap = doc_ref.get()
                if not verify_snap.exists:
                    delete_success = True
                    print("[OK] Diagnostic document cleaned up and deleted successfully.")
                else:
                    print("[WARN] Diagnostic document delete call completed but document still exists.")
            except Exception as del_err:
                print(f"[WARN] Failed to delete diagnostic document: {del_err}")

    print("=" * 65)
    print("Summary of Live Cloud Firestore Diagnostic:")
    print(f"  - Project ID: civicfix-ai-f43bc")
    print(f"  - Write Operation: {'PASSED' if write_success else 'FAILED'}")
    print(f"  - Read Operation:  {'PASSED' if read_success else 'FAILED'}")
    print(f"  - Delete Cleanup:  {'PASSED' if delete_success else 'FAILED'}")
    print("=" * 65)

    if write_success and read_success and delete_success:
        print("RESULT: LIVE CLOUD FIRESTORE CONNECTIVITY FULLY VERIFIED")
        sys.exit(0)
    else:
        print("RESULT: LIVE CLOUD FIRESTORE CONNECTIVITY FAILED")
        sys.exit(1)

if __name__ == "__main__":
    run_diagnostic()

