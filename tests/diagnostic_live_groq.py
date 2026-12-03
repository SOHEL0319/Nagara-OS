"""
CivicFix AI — Live Groq API Connectivity Diagnostic
Verifies live network inference against Groq API endpoint.
Never exposes the API key, tokens, or credentials.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.groq_service import GroqService, DEFAULT_GROQ_MODEL


def run_diagnostic():
    print("=" * 65)
    print("CivicFix AI — Live Groq API Connectivity Diagnostic")
    print("=" * 65)

    svc = GroqService.get_instance()
    status = svc.get_status()

    print(f"Provider:            {status['provider']}")
    print(f"Configured:          {status['configured']}")
    print(f"Configured Model:    {status['model']}")
    print(f"Request Timeout:     {status['timeout_seconds']}s")

    if not status["configured"]:
        print("\n[FAIL] GROQ_API_KEY is not set or is empty in C:\\CivicFix_AI\\.env.")
        print("Please set GROQ_API_KEY in C:\\CivicFix_AI\\.env to run live diagnostic.")
        sys.exit(1)

    print("\n[1/3] Executing live test call to Groq API (Chat Assistant)...")
    try:
        start_time = datetime.now(timezone.utc)
        result = svc.chat_citizen("Briefly explain how citizens can report road damage in 1 sentence.")
        latency = (datetime.now(timezone.utc) - start_time).total_seconds()

        if not result.get("success"):
            print(f"[FAIL] Groq API call failed: {result.get('error')} ({result.get('code')})")
            sys.exit(1)

        print(f"[OK] Live Chat response received in {latency:.2f}s!")
        print(f"Model used:          {result.get('model')}")
        print(f"Sample response:     {result.get('content')[:120]}...")

    except Exception as e:
        print(f"[FAIL] Unexpected error during live Groq test: {type(e).__name__}: {e}")
        sys.exit(1)

    print("\n[2/3] Executing live test call (Detection Explanation Grounding)...")
    try:
        det_result = svc.explain_detection({
            "quality_gate_passed": True,
            "quality_gate_reason": "",
            "detections": [{"class_id": 0, "class_name": "pothole", "confidence": 0.88}],
            "decision_tier": "CONFIRMED_ISSUE"
        })
        if not det_result.get("success"):
            print(f"[FAIL] Detection explanation call failed: {det_result.get('error')}")
            sys.exit(1)
        print("[OK] Live Detection Explanation verified!")
        print(f"Sample explanation:  {det_result.get('content')[:120]}...")
    except Exception as e:
        print(f"[FAIL] Unexpected error: {e}")
        sys.exit(1)

    print("\n[3/3] Executing live test call (Municipal Report Summarization)...")
    try:
        sum_result = svc.summarize_report({
            "id": "CF-LIVE-DIAG",
            "issue_type": "pothole",
            "status": "NEW",
            "city": "Bengaluru",
            "detection_count": 1,
            "max_confidence": 0.88,
            "priority": "HIGH"
        })
        if not sum_result.get("success"):
            print(f"[FAIL] Report summarization call failed: {sum_result.get('error')}")
            sys.exit(1)
        print("[OK] Live Report Summarization verified!")
        print(f"Sample summary:      {sum_result.get('content')[:120]}...")
    except Exception as e:
        print(f"[FAIL] Unexpected error: {e}")
        sys.exit(1)

    print("\n[4/4] Executing live test call (RAG Grounded Chat & Citations)...")
    try:
        rag_start = datetime.now(timezone.utc)
        rag_result = svc.chat_citizen_rag("What is the recommended camera distance when photographing a road pothole?")
        rag_latency = (datetime.now(timezone.utc) - rag_start).total_seconds()
        if not rag_result.get("success"):
            print(f"[FAIL] RAG chat call failed: {rag_result.get('error')}")
            sys.exit(1)
        if not rag_result.get("grounded"):
            print(f"[FAIL] Expected grounded response, but got insufficient_evidence={rag_result.get('insufficient_evidence')}")
            sys.exit(1)
        print(f"[OK] Live RAG response received in {rag_latency:.2f}s!")
        print(f"Grounded:            {rag_result.get('grounded')}")
        print(f"Citations count:     {len(rag_result.get('citations', []))}")
        print(f"Primary citation:    {rag_result.get('citations', [{}])[0].get('source_id')}")
        print(f"Sample response:     {rag_result.get('content')[:140]}...")

        # Also test live abstention
        abstain_result = svc.chat_citizen_rag("How do I renew my commercial vehicle registration and driver's license?")
        if not abstain_result.get("insufficient_evidence"):
            print("[FAIL] Expected abstention for out-of-domain query, but got evidence.")
            sys.exit(1)
        print("[OK] Live RAG abstention verified for out-of-domain query!")
        print(f"Abstention snippet:  {abstain_result.get('content')[:120]}...")
    except Exception as e:
        print(f"[FAIL] Unexpected error during RAG test: {e}")
        sys.exit(1)

    print("\n" + "=" * 65)
    print("RESULT: LIVE GROQ API & RAG GROUNDING FULLY VERIFIED (Exit Code: 0)")
    print("=" * 65)
    sys.exit(0)


if __name__ == "__main__":
    run_diagnostic()

