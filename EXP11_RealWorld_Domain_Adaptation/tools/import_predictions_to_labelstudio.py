"""
import_predictions_to_labelstudio.py
-----------------------------------
Ingests offline generated EXP04 pre-annotation predictions into Label Studio.
CivicFix AI - EXP11 Phase 9.2.1-B1

Supports:
1. REST API ingestion via POST /api/predictions/ (HTTP 201 Created).
2. Direct SQLite ingestion for offline / test fixture environments.
3. Preserves prediction immutability in the 'prediction' table.
"""

import os
import sys
import json
import sqlite3
import argparse
from datetime import datetime, timezone
import requests

def import_via_rest(predictions_data, host="127.0.0.1", port=8088, token=None):
    """
    Ingests predictions via Label Studio REST API.
    """
    base_url = f"http://{host}:{port}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Token {token}"

    imported = 0
    for img_id, pred in predictions_data.items():
        task_id = pred.get("task_id", 1)
        payload = {
            "model_version": pred.get("model_version", "EXP04_PROD"),
            "result": pred.get("result", []),
            "score": pred.get("score", 0.5),
            "task": task_id
        }
        res = requests.post(f"{base_url}/api/predictions/", json=payload, headers=headers, timeout=5.0)
        if res.status_code == 201:
            imported += 1
        else:
            print(f"[WARNING] Task {task_id} prediction POST returned status {res.status_code}: {res.text}")
    return imported

def import_via_sqlite(predictions_data, db_path):
    """
    Ingests predictions directly into Label Studio SQLite database table 'prediction'.
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"SQLite DB not found: {db_path}")

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")

    imported = 0
    for img_id, pred in predictions_data.items():
        task_id = pred.get("task_id", 1)
        result_json = json.dumps(pred.get("result", []))
        model_version = pred.get("model_version", "EXP04_PROD")
        score = pred.get("score", 0.5)

        cur.execute(
            """
            INSERT INTO "prediction" 
            ("result", "score", "model_version", "created_at", "updated_at", "task_id", "mislabeling")
            VALUES (?, ?, ?, ?, ?, ?, 0.0)
            """,
            (result_json, score, model_version, now_str, now_str, task_id)
        )
        imported += 1

    conn.commit()
    conn.close()
    return imported

def main():
    parser = argparse.ArgumentParser(description="Import EXP04 predictions to Label Studio")
    parser.add_argument("--input", required=True, help="Path to preannotations_raw.json")
    parser.add_argument("--host", default="127.0.0.1", help="Host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8088, help="Port (default: 8088)")
    parser.add_argument("--token", default=None, help="Label Studio API Token")
    parser.add_argument("--sqlite-db", default=None, help="Direct SQLite DB path for offline import")

    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    if args.sqlite_db:
        count = import_via_sqlite(data, args.sqlite_db)
        print(f"[SUCCESS] Ingested {count} prediction records into SQLite DB: {args.sqlite_db}")
    else:
        count = import_via_rest(data, args.host, args.port, args.token)
        print(f"[SUCCESS] Ingested {count} prediction records via REST API.")

if __name__ == "__main__":
    main()

