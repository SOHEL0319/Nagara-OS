"""
CivicFix AI - EXP11-P4 Dashboard Local Review Server (Corrected)
Provides local HTTP service and REST API for the human image review dashboard:
- Serves static assets (HTML dashboard, staged images, thumbnails)
- API endpoint to fetch existing owner decisions: GET /api/owner_decisions
- API endpoint to verify server health: GET /api/health
- API endpoint to record owner decisions: POST /api/save_decision
- Appends decisions atomically to acquisition/metadata/EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv
- Enforces fsync to guarantee physical disk persistence
- Handles CORS preflight and error responses cleanly
"""

import sys
import os
import csv
import json
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
import urllib.parse
import webbrowser

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
meta_dir = exp11_root / "acquisition" / "metadata"
c3_registry_path = meta_dir / "EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv"
c2_registry_path = meta_dir / "EXP11_P4_C2_HUMAN_REVIEW_REGISTRY.csv"

FIELDNAMES = [
    "image_id",
    "original_filename",
    "sha256",
    "reviewer_id",
    "decision_timestamp_utc",
    "owner_decision",
    "reviewer_notes",
    "p4_c2_decision",
    "duplicate_cluster_id",
    "review_status",
    "workflow_status"
]

DEFAULT_PORT = 8050

class ReviewDashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(exp11_root), **kwargs)

    def send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")

    def end_headers(self):
        self.send_cors_headers()
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.send_header("Content-Length", "0")
        super().end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        
        # Route root to dashboard
        if parsed.path in ["/", "/index.html", "/dashboard"]:
            self.send_response(302)
            self.send_header("Location", "/visualizations/EXP11_P4_IMAGE_REVIEW_DASHBOARD.html")
            self.end_headers()
            return
            
        # API: Health check
        if parsed.path == "/api/health":
            self.handle_health_check()
            return

        # API: Get owner decisions
        if parsed.path == "/api/owner_decisions":
            self.handle_get_decisions()
            return
            
        # API: Status summary
        if parsed.path == "/api/status":
            self.handle_get_status()
            return

        # API: Automated Scan Report
        if parsed.path == "/api/scan_report":
            self.handle_get_scan_report()
            return

        # API: Duplicate Groups Report
        if parsed.path == "/api/duplicate_groups":
            self.handle_get_duplicate_groups()
            return

        # API: AI Recommendations Report
        if parsed.path == "/api/recommendations":
            self.handle_get_recommendations()
            return
            
        # Otherwise serve static files from exp11_root
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        
        # API: Save decision
        if parsed.path == "/api/save_decision":
            self.handle_save_decision()
            return
            
        # 404
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"status": "error", "message": "Endpoint not found"}).encode("utf-8"))

    def handle_health_check(self):
        payload = json.dumps({
            "status": "ok",
            "service": "CivicFix AI Review Server",
            "registry_path": str(c3_registry_path),
            "registry_exists": c3_registry_path.exists(),
            "time_utc": datetime.now(timezone.utc).isoformat()
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_get_scan_report(self):
        report_path = meta_dir / "EXP11_AUTOMATED_SCAN_REPORT.json"
        if report_path.exists():
            payload = report_path.read_bytes()
        else:
            payload = json.dumps({"status": "error", "message": "Scan report not found. Run tools/exp11_automated_scanner.py"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_get_duplicate_groups(self):
        dup_path = meta_dir / "EXP11_DUPLICATE_GROUPS_REPORT.json"
        if dup_path.exists():
            payload = dup_path.read_bytes()
        else:
            payload = json.dumps({"status": "error", "message": "Duplicate groups report not found."}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_get_recommendations(self):
        rec_path = meta_dir / "EXP11_CANDIDATE_RECOMMENDATIONS_REPORT.json"
        if rec_path.exists():
            payload = rec_path.read_bytes()
        else:
            payload = json.dumps({"status": "error", "message": "Recommendations report not found."}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_get_decisions(self):
        decisions = []
        if c3_registry_path.exists():
            with open(c3_registry_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                decisions = list(reader)
                
        payload = json.dumps({"status": "ok", "decisions": decisions, "count": len(decisions)}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_get_status(self):
        decisions = []
        if c3_registry_path.exists():
            with open(c3_registry_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                decisions = list(reader)
                
        latest = {}
        latest_wf = {}
        for d in decisions:
            img = d["image_id"]
            dec = d["owner_decision"]
            if dec == "CONFIRM_DUPLICATE":
                dec = "CONFIRM DUPLICATE"
            elif dec == "NOT_A_DUPLICATE":
                dec = "NOT A DUPLICATE"
            elif dec == "NEEDS_REVIEW":
                dec = "NEEDS REVIEW"
                
            wf = d.get("workflow_status", "")
            latest[img] = dec
            # Do not count rejected or duplicate candidates in workflow status metrics
            if dec not in ["REJECT", "CONFIRM DUPLICATE"] and wf:
                latest_wf[img] = wf
            elif dec in ["REJECT", "CONFIRM DUPLICATE"] and img in latest_wf:
                latest_wf.pop(img, None)
            
        from collections import Counter
        counts = Counter(latest.values())
        wf_counts = Counter(latest_wf.values())
        
        status_data = {
            "status": "ok",
            "total_images": 600,
            "reviewed_count": len(latest),
            "unreviewed_count": 600 - len(latest),
            "accept_count": counts.get("ACCEPT", 0),
            "reject_count": counts.get("REJECT", 0),
            "needs_review_count": counts.get("NEEDS REVIEW", 0),
            "duplicate_confirmed_count": counts.get("CONFIRM DUPLICATE", 0),
            "not_duplicate_count": counts.get("NOT A DUPLICATE", 0),
            "wf_in_process_count": wf_counts.get("IN_PROCESS", 0),
            "wf_completed_count": wf_counts.get("COMPLETED", 0),
            "wf_immediate_action_count": wf_counts.get("IMMEDIATE_ACTION", 0) + wf_counts.get("LIMITED_ACTION", 0)
        }
        
        payload = json.dumps(status_data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def handle_save_decision(self):
        try:
            content_len = int(self.headers.get("Content-Length", 0))
            if content_len == 0:
                self.send_json_error(400, "Empty request body")
                return
                
            post_body = self.rfile.read(content_len)
            data = json.loads(post_body.decode("utf-8"))
        except Exception as e:
            self.send_json_error(400, f"Malformed JSON request: {e}")
            return
            
        img_id = str(data.get("image_id", "")).strip()
        raw_decision = str(data.get("owner_decision", "")).strip().upper()
        
        # Standardize decision representations (support both space and underscore variants)
        decision_map = {
            "ACCEPT": "ACCEPT",
            "REJECT": "REJECT",
            "NEEDS REVIEW": "NEEDS REVIEW",
            "NEEDS_REVIEW": "NEEDS REVIEW",
            "CONFIRM DUPLICATE": "CONFIRM DUPLICATE",
            "CONFIRM_DUPLICATE": "CONFIRM DUPLICATE",
            "NOT A DUPLICATE": "NOT A DUPLICATE",
            "NOT_A_DUPLICATE": "NOT A DUPLICATE"
        }
        
        if not img_id:
            self.send_json_error(400, "Missing required parameter: 'image_id'")
            return
            
        if raw_decision not in decision_map:
            self.send_json_error(400, f"Invalid decision '{raw_decision}'. Must be one of: {sorted(list(set(decision_map.values())))}")
            return
            
        decision = decision_map[raw_decision]
        raw_wf = str(data.get("workflow_status", "")).strip().upper()
        if raw_wf == "LIMITED_ACTION":
            raw_wf = "IMMEDIATE_ACTION"
            
        if decision in ["REJECT", "CONFIRM DUPLICATE"]:
            # REJECT and CONFIRM DUPLICATE do not require/have a workflow status
            wf_status = ""
        else:
            # ACCEPT, NEEDS REVIEW, NOT A DUPLICATE
            allowed_wf = {"IN_PROCESS", "COMPLETED", "IMMEDIATE_ACTION"}
            if not raw_wf:
                wf_status = "IN_PROCESS"  # Default to IN_PROCESS
            elif raw_wf in allowed_wf:
                wf_status = raw_wf
            else:
                self.send_json_error(400, f"Invalid workflow_status '{raw_wf}'. Must be one of: {sorted(list(allowed_wf))}")
                return
            
        now_utc = datetime.now(timezone.utc).isoformat()
        
        record = {
            "image_id": img_id,
            "original_filename": str(data.get("original_filename", "")).strip(),
            "sha256": str(data.get("sha256", "")).strip(),
            "reviewer_id": str(data.get("reviewer_id", "PROJECT_OWNER")).strip() or "PROJECT_OWNER",
            "decision_timestamp_utc": now_utc,
            "owner_decision": decision,
            "reviewer_notes": str(data.get("reviewer_notes", "")).strip(),
            "p4_c2_decision": str(data.get("p4_c2_decision", "")).strip(),
            "duplicate_cluster_id": str(data.get("duplicate_cluster_id", "NONE")).strip() or "NONE",
            "review_status": f"OWNER_{decision.replace(' ', '_')}",
            "workflow_status": wf_status
        }
        
        # Append to CSV with fsync guarantee
        try:
            file_exists = c3_registry_path.exists()
            is_empty = (not file_exists) or (c3_registry_path.stat().st_size == 0)
            
            with open(c3_registry_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
                if is_empty:
                    writer.writeheader()
                writer.writerow(record)
                f.flush()
                os.fsync(f.fileno())
                
        except Exception as e:
            self.send_json_error(500, f"Filesystem write failed: {e}")
            return
            
        print(f"[C3 Server] SUCCESS: Recorded {decision} [{wf_status}] for {img_id} ({record['reviewer_notes']})")
        
        resp_data = {
            "status": "ok",
            "message": f"Successfully persisted decision '{decision}' for candidate {img_id}",
            "saved_record": record
        }
        payload = json.dumps(resp_data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_json_error(self, code, message):
        payload = json.dumps({"status": "error", "message": message}).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

def run_server(port=DEFAULT_PORT, open_browser=False):
    # Search for an available port starting from port
    server_address = None
    httpd = None
    for try_port in [port, 8051, 8081, 8000, 8090]:
        try:
            server_address = ("127.0.0.1", try_port)
            httpd = HTTPServer(server_address, ReviewDashboardHandler)
            port = try_port
            break
        except OSError:
            continue
            
    if not httpd:
        print(f"Error: Could not bind to any test port (tried {port}, 8051, 8081, 8000).")
        sys.exit(1)
        
    dashboard_url = f"http://127.0.0.1:{port}/visualizations/EXP11_P4_IMAGE_REVIEW_DASHBOARD.html"
    print("=" * 70)
    print("=== CIVICFIX AI -- EXP11-P4 OWNER REVIEW DASHBOARD SERVER ===")
    print("=" * 70)
    print(f"Server Active:     http://127.0.0.1:{port}/")
    print(f"Dashboard URL:     {dashboard_url}")
    print(f"Target Registry:   {c3_registry_path}")
    print("Health Endpoint:   http://127.0.0.1:{}/api/health".format(port))
    print("Save API Endpoint: http://127.0.0.1:{}/api/save_decision (POST)".format(port))
    print("=" * 70)
    print("Server ready for owner review. Press Ctrl+C to terminate.")
    print("=" * 70)
    
    if open_browser:
        try:
            webbrowser.open(dashboard_url)
        except Exception:
            pass
            
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[C3 Server] Shutting down gracefully.")
        httpd.server_close()

if __name__ == "__main__":
    p = DEFAULT_PORT
    open_b = False
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        p = int(sys.argv[1])
    if "--open" in sys.argv:
        open_b = True
    run_server(p, open_b)
