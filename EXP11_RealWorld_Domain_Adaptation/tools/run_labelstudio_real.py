"""
run_labelstudio_real.py
-----------------------
Dedicated service runner for CivicFix AI Phase 9.2.1-C4 real-world annotation campaign.
Binds to 127.0.0.1:8090 with dedicated data directory C:\\CivicFix_AI\\label_studio_data_real.
"""

import os
import sys
import atexit

EXPECTED_PYTHON = r"C:\CivicFix_AI\.venv-labelstudio\Scripts\python.exe"

DATA_DIR = r"C:\CivicFix_AI\label_studio_data_real"
pid_files = [
    os.path.join(DATA_DIR, "labelstudio_server.pid"),
    os.path.join(DATA_DIR, "label_studio_server.pid")
]

def cleanup_pid():
    for pf in pid_files:
        if os.path.exists(pf):
            try:
                os.remove(pf)
            except OSError:
                pass

def main():
    if os.path.normpath(sys.executable).lower() != os.path.normpath(EXPECTED_PYTHON).lower():
        raise RuntimeError(f"Invalid Python interpreter: {sys.executable}. Expected: {EXPECTED_PYTHON}")

    os.environ["LABEL_STUDIO_DISABLE_TELEMETRY"] = "true"
    os.environ["LABEL_STUDIO_BASE_DATA_DIR"] = DATA_DIR
    os.environ["LABEL_STUDIO_HOST"] = "http://127.0.0.1:8090"
    os.environ["HOST"] = "http://127.0.0.1:8090"
    os.environ["LABEL_STUDIO_PORT"] = "8090"
    os.environ["LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED"] = "true"
    os.environ["LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT"] = r"C:\CivicFix_AI"
    os.environ["SECRET_KEY"] = "styeu0nk5%z*eur3(b&#sqt&m+ju$yz7o&%5!!_(ynqvc^v$a7"

    for pf in pid_files:
        try:
            with open(pf, "w") as f:
                f.write(str(os.getpid()))
        except OSError:
            pass

    atexit.register(cleanup_pid)

    from label_studio.server import main as ls_main
    sys.argv = ["label-studio", "start", "--port", "8090", "--host", "http://127.0.0.1:8090", "--internal-host", "127.0.0.1", "--no-browser"]
    try:
        ls_main()
    finally:
        cleanup_pid()

if __name__ == "__main__":
    main()

