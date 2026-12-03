"""
manage_labelstudio_server.py
----------------------------
Windows-compatible, graceful server lifecycle controller for isolated Label Studio instances.
CivicFix AI - EXP11 Phase 9.2.1-B1

Enforces:
- Direct Python module invocation avoiding intermediate stub wrappers.
- Windows SIGBREAK translation to sys.exit(0) for clean Django WSGI shutdown and WAL flush.
- Strict loopback binding (127.0.0.1) on dedicated port (default 8088).
- Dedicated synthetic data directory (C:\\CivicFix_AI\\label_studio_data_synthetic).
- Safe disk-based log redirection (no stdout pipe buffer deadlocks).
- Graceful shutdown via CTRL_BREAK_EVENT yielding clean return code 0.
- Distinct forced termination fallback path (clearly logged as FORCED).
- Clean socket release verification (socket.connect_ex).
- Orphan process detection.
"""

import os
import sys
import time
import json
import signal
import socket
import argparse
import subprocess
import ctypes
from ctypes import wintypes
import requests

DEFAULT_PORT = 8090
DEFAULT_HOST = "127.0.0.1"
DEFAULT_DATA_DIR = r"C:\CivicFix_AI\label_studio_data_real"
DEFAULT_DOC_ROOT = r"C:\CivicFix_AI"
ISOLATED_PYTHON = r"C:\CivicFix_AI\.venv-labelstudio\Scripts\python.exe"
PID_FILE_NAME = "labelstudio_server.pid"
ALT_PID_FILE_NAME = "label_studio_server.pid"
LOG_FILE_NAME = "label_studio_server.log"

kernel32 = ctypes.windll.kernel32 if sys.platform == "win32" else None
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
WAIT_OBJECT_0 = 0

def is_port_in_use(port, host=DEFAULT_HOST):
    """Returns True if the port is currently listening or bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        if s.connect_ex((host, port)) == 0:
            return True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test_sock:
            test_sock.bind((host, port))
            return False
    except OSError:
        return True

def get_pid_file_paths(data_dir=DEFAULT_DATA_DIR):
    return [os.path.join(data_dir, PID_FILE_NAME), os.path.join(data_dir, ALT_PID_FILE_NAME)]

def get_pid_file_path(data_dir=DEFAULT_DATA_DIR):
    return os.path.join(data_dir, PID_FILE_NAME)

def get_log_file_path(data_dir=DEFAULT_DATA_DIR):
    return os.path.join(data_dir, LOG_FILE_NAME)

def read_saved_pid(data_dir=DEFAULT_DATA_DIR):
    for pid_file in get_pid_file_paths(data_dir):
        if os.path.exists(pid_file):
            try:
                with open(pid_file, "r") as f:
                    content = f.read().strip()
                    if content:
                        return int(content)
            except (ValueError, IOError):
                pass
    return None

def write_saved_pid(pid, data_dir=DEFAULT_DATA_DIR):
    for pid_file in get_pid_file_paths(data_dir):
        try:
            with open(pid_file, "w") as f:
                f.write(str(pid))
        except OSError:
            pass

def remove_saved_pid(data_dir=DEFAULT_DATA_DIR):
    for pid_file in get_pid_file_paths(data_dir):
        if os.path.exists(pid_file):
            try:
                os.remove(pid_file)
            except OSError:
                pass

def check_process_alive(pid):
    """Checks if a process ID is currently alive on Windows using GetExitCodeProcess."""
    if pid is None or pid <= 0:
        return False
    if sys.platform == "win32" and kernel32:
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            exit_code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(h, ctypes.byref(exit_code)):
                return exit_code.value == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(h)
    else:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

def get_process_exit_code(pid):
    """Returns the process exit code if terminated, or None if still active."""
    if sys.platform == "win32" and kernel32:
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return None
        try:
            exit_code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(h, ctypes.byref(exit_code)):
                if exit_code.value != STILL_ACTIVE:
                    return exit_code.value
            return None
        finally:
            kernel32.CloseHandle(h)
    return None

def start_server(port=DEFAULT_PORT, host=DEFAULT_HOST, data_dir=DEFAULT_DATA_DIR, document_root=DEFAULT_DOC_ROOT, timeout=60):
    """Starts Label Studio directly via Python module in isolated environment with graceful signal handling."""
    os.makedirs(data_dir, exist_ok=True)
    
    # 1. Preflight check: verify port is free
    if is_port_in_use(port, host):
        print(f"[ERROR] Port {host}:{port} is already in use! Cannot start server.")
        return False

    # Check if a recorded process is already alive
    existing_pid = read_saved_pid(data_dir)
    if existing_pid and check_process_alive(existing_pid):
        print(f"[WARNING] Server process with PID {existing_pid} is already running.")
        return True

    # 2. Prepare environment
    env = os.environ.copy()
    env["LABEL_STUDIO_DISABLE_TELEMETRY"] = "true"
    env["LABEL_STUDIO_BASE_DATA_DIR"] = data_dir
    # Pass full URL for HOST and LABEL_STUDIO_HOST to prevent Django settings warning
    env["LABEL_STUDIO_HOST"] = f"http://{host}:{port}"
    env["HOST"] = f"http://{host}:{port}"
    env["LABEL_STUDIO_PORT"] = str(port)

    # Dynamic secret key detection from data_dir/.env
    env_file = os.path.join(data_dir, ".env")
    secret_key = None
    if os.path.exists(env_file):
        try:
            with open(env_file, "r", encoding="utf-8") as ef:
                for line in ef:
                    line = line.strip()
                    if line.startswith("SECRET_KEY="):
                        secret_key = line.split("=", 1)[1].strip()
        except Exception:
            pass
    if secret_key:
        env["SECRET_KEY"] = secret_key
    else:
        env["SECRET_KEY"] = "styeu0nk5%z*eur3(b&#sqt&m+ju$yz7o&%5!!_(ynqvc^v$a7"

    doc_root = document_root or DEFAULT_DOC_ROOT
    if doc_root:
        env["LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED"] = "true"
        env["LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT"] = doc_root

    log_path = get_log_file_path(data_dir)
    with open(log_path, "a", encoding="utf-8") as init_log:
        init_log.write(f"\n--- SERVER LAUNCH AT {time.strftime('%Y-%m-%dT%H:%M:%SZ')} ---\n")

    # 3. Controlled spawn with CREATE_NEW_PROCESS_GROUP
    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP

    # Python bootstrap registering SIGBREAK -> sys.exit(0) for clean WSGI/Django shutdown
    launcher_code = (
        "import signal, sys;"
        "signal.signal(signal.SIGBREAK, lambda sig, frame: sys.exit(0));"
        "from label_studio.server import main;"
        "main()"
    )

    cmd = [
        ISOLATED_PYTHON,
        "-c", launcher_code,
        "start",
        "--port", str(port),
        "--host", f"http://{host}:{port}",
        "--internal-host", host,
        "--no-browser"
    ]
    
    print(f"[STARTING] Launching graceful Label Studio server on {host}:{port}...")
    print(f"  Python:     {ISOLATED_PYTHON}")
    print(f"  Data dir:   {data_dir}")
    print(f"  Log file:   {log_path}")

    log_file = open(log_path, "a", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        creationflags=creation_flags
    )
    
    write_saved_pid(proc.pid, data_dir)
    print(f"[SPAWNED] Direct Python process started with PID: {proc.pid}")

    # 4. Health probe loop
    print(f"[HEALTH CHECK] Probing http://{host}:{port}/api/health (timeout: {timeout}s)...")
    start_time = time.time()
    healthy = False
    while time.time() - start_time < timeout:
        if proc.poll() is not None:
            print(f"[FAIL] Server process exited unexpectedly with code {proc.returncode}!")
            remove_saved_pid(data_dir)
            log_file.close()
            return False
        try:
            r = requests.get(f"http://{host}:{port}/api/health", timeout=2.0)
            if r.status_code == 200:
                healthy = True
                elapsed = time.time() - start_time
                print(f"[HEALTHY] Label Studio is ready after {elapsed:.1f}s.")
                break
        except Exception:
            pass
        time.sleep(1.0)

    log_file.close()

    if not healthy:
        print(f"[ERROR] Health check timed out after {timeout}s.")
        stop_server(data_dir=data_dir, port=port, host=host)
        return False

    return True

def stop_server(data_dir=DEFAULT_DATA_DIR, port=DEFAULT_PORT, host=DEFAULT_HOST, timeout=15, force_only=False):
    """
    Terminates the server process.
    - If force_only is False: Attempts graceful application shutdown via CTRL_BREAK_EVENT/SIGINT.
    - If graceful shutdown times out or force_only is True: Invokes forced-termination fallback.
    Returns (success_bool, termination_type_str, exit_code).
    """
    pid = read_saved_pid(data_dir)
    if not pid:
        if is_port_in_use(port, host):
            print(f"[WARNING] Port {host}:{port} is listening but no PID file was found.")
        return True, "ALREADY_STOPPED", 0

    if not check_process_alive(pid):
        print(f"[INFO] Process {pid} is no longer running.")
        exit_code = get_process_exit_code(pid)
        remove_saved_pid(data_dir)
        return True, "ALREADY_STOPPED", exit_code

    h_proc = None
    if sys.platform == "win32" and kernel32:
        h_proc = kernel32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)

    try:
        if not force_only:
            print(f"[GRACEFUL SHUTDOWN INITIATED] Dispatching CTRL_BREAK_EVENT to PID {pid}...")
            if sys.platform == "win32":
                try:
                    kernel32.GenerateConsoleCtrlEvent(1, pid)
                except Exception as e:
                    print(f"  Note on sending CTRL_BREAK: {e}.")
            else:
                try:
                    os.kill(pid, signal.SIGINT)
                except OSError:
                    pass

            # Wait for graceful exit
            terminated = False
            if h_proc:
                wait_res = kernel32.WaitForSingleObject(h_proc, int(timeout * 1000))
                terminated = (wait_res == WAIT_OBJECT_0)
            else:
                start_wait = time.time()
                while time.time() - start_wait < timeout:
                    if not check_process_alive(pid):
                        terminated = True
                        break
                    time.sleep(0.5)

            if terminated:
                exit_code_val = None
                if h_proc:
                    ec = wintypes.DWORD()
                    if kernel32.GetExitCodeProcess(h_proc, ctypes.byref(ec)):
                        exit_code_val = ec.value
                else:
                    exit_code_val = get_process_exit_code(pid)

                print(f"[GRACEFUL SHUTDOWN SUCCESS] Process {pid} cleanly terminated with code {exit_code_val}.")
                remove_saved_pid(data_dir)
                time.sleep(1.0)
                port_released = not is_port_in_use(port, host)
                if port_released:
                    print(f"[PORT RELEASED] Port {host}:{port} is completely free.")
                else:
                    print(f"[WARNING] Port {host}:{port} is still active after process exit!")
                return port_released, "GRACEFUL", exit_code_val

            print(f"[TIMEOUT] Process {pid} did not exit within {timeout}s.")

        # Forced termination fallback
        print(f"[FORCED TERMINATION FALLBACK] Terminating process {pid} forcefully...")
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/PID", str(pid), "/T"], capture_output=True)
            else:
                os.kill(pid, signal.SIGKILL)
        except Exception as e:
            print(f"  Error during forced termination: {e}")

        if h_proc:
            kernel32.WaitForSingleObject(h_proc, 5000)
            ec = wintypes.DWORD()
            exit_code_val = ec.value if kernel32.GetExitCodeProcess(h_proc, ctypes.byref(ec)) else None
        else:
            time.sleep(1.0)
            exit_code_val = get_process_exit_code(pid)

        remove_saved_pid(data_dir)
        port_released = not is_port_in_use(port, host)
        print(f"[FORCED TERMINATION COMPLETE] Process {pid} killed (Exit code: {exit_code_val}, Port released: {port_released}).")
        return port_released, "FORCED", exit_code_val
    finally:
        if h_proc:
            kernel32.CloseHandle(h_proc)

def status_server(port=DEFAULT_PORT, host=DEFAULT_HOST, data_dir=DEFAULT_DATA_DIR):
    """Reports status of server, PID, port, and health."""
    pid = read_saved_pid(data_dir)
    alive = check_process_alive(pid) if pid else False
    port_busy = is_port_in_use(port, host)
    
    print("==================================================")
    print("LABEL STUDIO SERVER STATUS")
    print("==================================================")
    print(f"  Target:     http://{host}:{port}")
    print(f"  Data dir:   {data_dir}")
    print(f"  Saved PID:  {pid} (Alive: {alive})")
    print(f"  Port {port}: {'OCCUPIED' if port_busy else 'FREE'}")
    
    if alive and port_busy:
        try:
            r = requests.get(f"http://{host}:{port}/api/health", timeout=2.0)
            if r.status_code == 200:
                print(f"  Health:     HEALTHY (HTTP {r.status_code})")
            else:
                print(f"  Health:     UNHEALTHY (HTTP {r.status_code})")
        except Exception as e:
            print(f"  Health:     UNREACHABLE ({e})")
    elif alive and not port_busy:
        print("  State:      PROCESS RUNNING BUT PORT NOT LISTENING (Starting up or stalled)")
    elif not alive and port_busy:
        print("  State:      PORT CONFLICT (Different process listening)")
    else:
        print("  State:      STOPPED (Clean)")

    return alive and port_busy

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Label Studio Lifecycle Manager")
    parser.add_argument("action", choices=["start", "stop", "restart", "status", "force-stop"], help="Action to execute")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Port to bind (default: {DEFAULT_PORT})")
    parser.add_argument("--host", type=str, default=DEFAULT_HOST, help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--data-dir", type=str, default=DEFAULT_DATA_DIR, help="Data directory")
    parser.add_argument("--doc-root", type=str, default=DEFAULT_DOC_ROOT, help="Document root for local files")
    parser.add_argument("--timeout", type=int, default=60, help="Startup/Shutdown timeout seconds")

    args = parser.parse_args()

    if args.action == "start":
        ok = start_server(args.port, args.host, args.data_dir, args.doc_root, args.timeout)
        sys.exit(0 if ok else 1)
    elif args.action == "stop":
        ok, term_type, code = stop_server(args.data_dir, args.port, args.host, args.timeout, force_only=False)
        sys.exit(0 if ok else 1)
    elif args.action == "force-stop":
        ok, term_type, code = stop_server(args.data_dir, args.port, args.host, args.timeout, force_only=True)
        sys.exit(0 if ok else 1)
    elif args.action == "restart":
        print("[RESTART] Executing server restart...")
        stop_server(args.data_dir, args.port, args.host, args.timeout)
        time.sleep(1.0)
        ok = start_server(args.port, args.host, args.data_dir, args.doc_root, args.timeout)
        sys.exit(0 if ok else 1)
    elif args.action == "status":
        status_server(args.port, args.host, args.data_dir)
        sys.exit(0)
