"""Run read-only gateway acceptance on a trusted Linux host."""
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from .relay import GatewayServer


def ollama_lab():
    with tempfile.TemporaryDirectory(prefix="devpilot-") as tmp:
        path = Path(tmp) / "relay.sock"
        server = GatewayServer(path)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            script = '''
import http.client, json, socket
def req(method, path):
    conn = http.client.HTTPConnection("localhost", timeout=5)
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(5)
    sock.connect("/relay/relay.sock")
    conn.sock = sock
    try:
        conn.request(method, path)
        res = conn.getresponse()
        return res.status, json.loads(res.read())
    finally:
        conn.close()
def check(condition, label):
    if not condition:
        raise RuntimeError(label)
    print(label + ": PASS", flush=True)
try:
    with socket.create_connection(("127.0.0.1", 11434), timeout=2):
        raise RuntimeError("Direct upstream reachable")
except OSError:
    print("Direct upstream blocked: PASS", flush=True)
status, version = req("GET", "/api/version")
check(status == 200 and bool(version.get("version")), "Version")
status, models = req("GET", "/v1/models")
check(status == 200 and [m["id"] for m in models["data"]] == ["archipel-coder:latest"], "Approved model only")
for method, path in [("POST", "/v1/chat/completions"), ("GET", "/api/tags"), ("GET", "/api/version?x=1"), ("POST", "/api/pull"), ("DELETE", "/api/delete")]:
    check(req(method, path)[0] == 403, method + " " + path)
print("B05-C.3: SUCCESS")
'''
            argv = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                    "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
                    "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
                    "--tmpfs", "/tmp", "--dir", "/home", "--ro-bind", tmp, "/relay",
                    "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin",
                    "--chdir", "/tmp", "/usr/bin/python3", "-c", script]
            return subprocess.run(argv, timeout=45, check=False, stdin=subprocess.DEVNULL,
                                  close_fds=True).returncode
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
