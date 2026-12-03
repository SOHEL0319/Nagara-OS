"""
run_manager_daemon.py
---------------------
Runs Label Studio lifecycle manager in daemon mode to keep Windows Job Object alive.
"""
import os
import sys
import subprocess
import time
import ctypes

python_exe = r"C:\CivicFix_AI\.venv-labelstudio\Scripts\python.exe"
manager_script = r"C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\tools\manage_labelstudio_server.py"
data_dir = r"C:\CivicFix_AI\label_studio_data_real"
port = "8090"
host = "127.0.0.1"

print("[MANAGER DAEMON] Starting Label Studio server via manager...")
res = subprocess.run([
    python_exe,
    manager_script,
    "start",
    "--port", port,
    "--host", host,
    "--data-dir", data_dir,
    "--doc-root", r"C:\CivicFix_AI"
], check=True)

pid_file = os.path.join(data_dir, "labelstudio_server.pid")
with open(pid_file, "r") as f:
    server_pid = int(f.read().strip())
print(f"[MANAGER DAEMON] Server started with PID {server_pid}. Keeping daemon session active.")

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
while True:
    h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, server_pid)
    if not h:
        print(f"[MANAGER DAEMON] Server process {server_pid} terminated.")
        break
    ctypes.windll.kernel32.CloseHandle(h)
    time.sleep(1)

