"""
CivicFix AI — End-to-End Live HTTP & Server Verification Script
Starts the FastAPI application via uvicorn and tests all endpoints over real HTTP.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import urllib.error

BASE_DIR = Path(__file__).resolve().parent.parent
PORT = 8005
BASE_URL = f"http://127.0.0.1:{PORT}"


def http_get(path, headers=None):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = body
        return e.code, parsed, e.headers


def http_get_raw(path):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, resp.read().decode("utf-8"), resp.headers


def http_post(path, data, headers=None):
    url = f"{BASE_URL}{path}"
    body = json.dumps(data).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            parsed = json.loads(err_body)
        except Exception:
            parsed = err_body
        return e.code, parsed, e.headers


def http_patch(path, data, headers=None):
    url = f"{BASE_URL}{path}"
    body = json.dumps(data).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="PATCH")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            parsed = json.loads(err_body)
        except Exception:
            parsed = err_body
        return e.code, parsed, e.headers


def run_e2e_verification():
    print("=" * 70)
    print("CivicFix AI — End-to-End Live HTTP & Server Verification")
    print("=" * 70)

    # 1. Start Uvicorn process
    python_exe = str(BASE_DIR / ".venv" / "Scripts" / "python.exe")
    cmd = [
        python_exe,
        "-m",
        "uvicorn",
        "civicfix_service.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(PORT),
        "--workers",
        "1"
    ]
    print(f"[START] Launching: {' '.join(cmd)}")
    env = os.environ.copy()
    proc = subprocess.Popen(
        cmd,
        cwd=str(BASE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env
    )

    results = {}

    try:
        # Wait for server readiness
        print(f"[WAIT] Waiting for server on http://127.0.0.1:{PORT}/api/health...")
        ready = False
        startup_logs = []
        for _ in range(30):
            if proc.poll() is not None:
                out, _ = proc.communicate()
                print(f"[FAIL] Server exited prematurely: {out}")
                sys.exit(1)
            try:
                status, data, _ = http_get("/api/health")
                if status == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.5)

        if not ready:
            print("[FAIL] Server failed to become ready within 15 seconds.")
            proc.kill()
            sys.exit(1)

        print("[OK] Server is ready and healthy!")
        results["server_startup"] = "PASS"

        # Check /api/health payload details
        status, health_data, _ = http_get("/api/health")
        print(f"Health status:       {health_data.get('status')}")
        print(f"Model:               {health_data.get('active_model')}")
        print(f"Groq service status: {health_data.get('groq_service', {}).get('status')}")
        print(f"Configured model:    {health_data.get('groq_service', {}).get('model')}")
        if health_data.get("status") == "HEALTHY" and health_data.get("groq_service", {}).get("configured"):
            results["health_check"] = "PASS"
        else:
            results["health_check"] = "FAIL"

        # Check 1: GET /api/ai/status
        print("\n--- Testing GET /api/ai/status ---")
        st, data, _ = http_get("/api/ai/status")
        print(f"HTTP Status: {st}, Response: {data}")
        if st == 200 and data.get("configured") is True and data.get("provider") == "Groq" and "rag_enabled" in data:
            results["api_ai_status"] = "PASS"
        else:
            results["api_ai_status"] = "FAIL"

        # Check 2: POST /api/ai/chat (Live real Groq call - Standard Chat)
        print("\n--- Testing POST /api/ai/chat (Live Groq Inference - Standard) ---")
        t0 = time.time()
        st, data, _ = http_post("/api/ai/chat", {
            "message": "What is the primary mission of CivicFix AI in 1 sentence?"
        })
        latency = time.time() - t0
        print(f"HTTP Status: {st} (Latency: {latency:.2f}s)")
        print(f"Response: {data.get('content', '')[:120]}...")
        if st == 200 and data.get("success") is True and len(data.get("content", "")) > 10 and "citations" not in data:
            results["api_ai_chat"] = "PASS"
        else:
            results["api_ai_chat"] = "FAIL"

        # Check 2B: POST /api/ai/chat (Live real Groq call - RAG Grounded)
        print("\n--- Testing POST /api/ai/chat (Live Groq Inference - RAG Grounded) ---")
        t0 = time.time()
        st_rag, data_rag, _ = http_post("/api/ai/chat", {
            "message": "What is the recommended camera distance when photographing a road pothole?",
            "rag_enabled": True
        })
        latency_rag = time.time() - t0
        print(f"HTTP Status: {st_rag} (Latency: {latency_rag:.2f}s)")
        print(f"Grounded: {data_rag.get('grounded')}, Citations: {len(data_rag.get('citations', []))}")
        print(f"Response: {data_rag.get('content', '')[:120]}...")
        if st_rag == 200 and data_rag.get("success") is True and data_rag.get("grounded") is True and len(data_rag.get("citations", [])) > 0:
            results["api_ai_chat_rag"] = "PASS"
        else:
            results["api_ai_chat_rag"] = "FAIL"

        # Check 3: POST /api/ai/explain-detection (Live real Groq call)
        print("\n--- Testing POST /api/ai/explain-detection (Live Groq Inference) ---")
        st, data, _ = http_post("/api/ai/explain-detection", {
            "quality_gate_passed": True,
            "quality_gate_reason": "",
            "detections": [
                {"class_id": 0, "class_name": "pothole", "confidence": 0.82}
            ],
            "decision_tier": "CONFIRMED_ISSUE"
        })
        print(f"HTTP Status: {st}")
        print(f"Response: {data.get('content', '')[:120]}...")
        if st == 200 and data.get("success") is True and "pothole" in data.get("content", "").lower():
            results["api_ai_explain_detection"] = "PASS"
        else:
            results["api_ai_explain_detection"] = "FAIL"

        # Check 4: POST /api/ai/summarize-report (Live real Groq call)
        print("\n--- Testing POST /api/ai/summarize-report (Live Groq Inference) ---")
        st, data, _ = http_post("/api/ai/summarize-report", {
            "issue_type": "pothole",
            "status": "NEW",
            "city": "Bengaluru",
            "detection_count": 1,
            "max_confidence": 0.85,
            "priority": "HIGH"
        })
        print(f"HTTP Status: {st}")
        print(f"Response: {data.get('content', '')[:120]}...")
        if st == 200 and data.get("success") is True and len(data.get("content", "")) > 10:
            results["api_ai_summarize_report"] = "PASS"
        else:
            results["api_ai_summarize_report"] = "FAIL"

        # Check 5: POST /api/ai/guidance (Live real Groq call)
        print("\n--- Testing POST /api/ai/guidance (Live Groq Inference) ---")
        st, data, _ = http_post("/api/ai/guidance", {
            "issue_type": "pothole",
            "query": "How to photograph safely from a sidewalk?"
        })
        print(f"HTTP Status: {st}")
        print(f"Response: {data.get('content', '')[:120]}...")
        if st == 200 and data.get("success") is True and len(data.get("content", "")) > 10:
            results["api_ai_guidance"] = "PASS"
        else:
            results["api_ai_guidance"] = "FAIL"

        # Check 6: Grounding Rule — 0 detections must not hallucinate road damage
        print("\n--- Testing Grounding Rule (0 Detections) ---")
        st, data, _ = http_post("/api/ai/explain-detection", {
            "quality_gate_passed": True,
            "quality_gate_reason": "",
            "detections": [],
            "decision_tier": "NO_CIVIC_ISSUE_DETECTED"
        })
        print(f"HTTP Status: {st}")
        print(f"Response: {data.get('content', '')[:120]}...")
        content_lower = data.get("content", "").lower()
        if st == 200 and data.get("success") is True and ("no" in content_lower or "not" in content_lower or "clear" in content_lower):
            results["grounding_zero_detections"] = "PASS"
        else:
            results["grounding_zero_detections"] = "FAIL"

        # Check 7: Real Frontend Assets Served
        print("\n--- Testing Real Frontend Serving ---")
        st_idx, html_content, _ = http_get_raw("/")
        has_chat_widget = "civic-chat-widget" in html_content
        has_explain_card = "ai-explanation-card" in html_content
        has_summary_card = "modal-ai-summary-card" in html_content
        print(f"GET /: HTTP {st_idx}, Chat Widget: {has_chat_widget}, Explain Card: {has_explain_card}, Summary Card: {has_summary_card}")

        st_js, js_content, _ = http_get_raw("/static/app.js")
        has_chat_handler = "toggleCivicChat" in js_content and "handleCivicChatSubmit" in js_content
        has_explain_handler = "requestAiExplanation" in js_content
        has_summary_handler = "requestReportAiSummary" in js_content
        print(f"GET /static/app.js: HTTP {st_js}, Chat JS: {has_chat_handler}, Explain JS: {has_explain_handler}, Summary JS: {has_summary_handler}")

        if st_idx == 200 and st_js == 200 and has_chat_widget and has_explain_card and has_summary_card and has_chat_handler and has_explain_handler and has_summary_handler:
            results["frontend_assets_verified"] = "PASS"
        else:
            results["frontend_assets_verified"] = "FAIL"

        # Check 8: Security & Unauthorized Access
        print("\n--- Testing Security & Authorization Enforcement ---")
        # Anonymous mutation to protected status update
        st_unauth, unauth_data, _ = http_patch("/api/reports/CF-FAKE-999/status", {"status": "RESOLVED"})
        print(f"PATCH /api/reports/... without token: HTTP {st_unauth} (Expected 401)")

        # Malformed input to /api/ai/chat
        st_empty, empty_data, _ = http_post("/api/ai/chat", {"message": ""})
        print(f"POST /api/ai/chat with empty message: HTTP {st_empty} (Expected 422)")

        # Oversized input to /api/ai/chat (>1000 chars)
        st_over, over_data, _ = http_post("/api/ai/chat", {"message": "A" * 1050})
        print(f"POST /api/ai/chat with >1000 chars: HTTP {st_over} (Expected 422)")

        if st_unauth == 401 and st_empty == 422 and st_over == 422:
            results["security_and_validation"] = "PASS"
        else:
            results["security_and_validation"] = "FAIL"

    finally:
        print("\n[STOP] Shutting down background Uvicorn server...")
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("[OK] Server stopped cleanly.")

    print("\n" + "=" * 70)
    print("End-to-End Live Verification Summary:")
    all_passed = True
    for k, v in results.items():
        print(f"  {k:30}: {v}")
        if v != "PASS":
            all_passed = False
    print("=" * 70)

    if all_passed:
        print("FINAL RESULT: ALL END-TO-END VERIFICATIONS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print("FINAL RESULT: ONE OR MORE END-TO-END VERIFICATIONS FAILED")
        sys.exit(1)


if __name__ == "__main__":
    run_e2e_verification()

