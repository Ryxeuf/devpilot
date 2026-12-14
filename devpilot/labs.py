"""Run read-only gateway acceptance on a trusted Linux host."""
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from .relay import GatewayServer


def ollama_lab(inference=False, streaming=False):
    with tempfile.TemporaryDirectory(prefix="devpilot-") as tmp:
        path = Path(tmp) / "relay.sock"
        server = GatewayServer(path, inference_enabled=inference, streaming_enabled=streaming)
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
            if inference:
                script = '''
import http.client, json, socket
def req(body):
    conn = http.client.HTTPConnection("localhost", timeout=315)
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(315)
    sock.connect("/relay/relay.sock")
    conn.sock = sock
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body),
                     {"Content-Type": "application/json"})
        res = conn.getresponse()
        return res.status, json.loads(res.read())
    finally:
        conn.close()
def check(ok, label):
    if not ok:
        raise RuntimeError(label)
    print(label + ": PASS", flush=True)
try:
    with socket.create_connection(("127.0.0.1", 11434), timeout=2):
        raise RuntimeError("Direct upstream reachable")
except OSError:
    print("Direct upstream blocked: PASS", flush=True)
body = {"model": "archipel-coder:latest", "stream": False, "max_tokens": 64,
        "messages": [{"role": "user", "content": "Reply with exactly DEVPILOT_OK"}]}
check(req(dict(body, model="other"))[0] == 400, "Unapproved model blocked")
check(req(dict(body, stream=True))[0] == 400, "Streaming blocked")
check(req(dict(body, max_tokens=4097))[0] == 400, "Token limit")
status, result = req(body)
if status != 200:
    raise RuntimeError(str(result))
print(json.dumps(result, ensure_ascii=True), flush=True)
check(result["choices"][0]["message"]["content"].strip() == "DEVPILOT_OK", "Model response")
check(req(body)[0] == 429, "Single inference quota")
print("B05-C.4: SUCCESS")
'''
            if streaming:
                script = '''
import http.client, json, socket
def req(body):
    conn = http.client.HTTPConnection("localhost", timeout=315)
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(315)
    sock.connect("/relay/relay.sock")
    conn.sock = sock
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body),
                     {"Content-Type": "application/json"})
        res = conn.getresponse()
        return res.status, res.getheader("X-DevPilot-Elapsed"), res.read().decode()
    finally:
        conn.close()
def check(ok, label):
    if not ok:
        raise RuntimeError(label)
    print(label + ": PASS", flush=True)
try:
    with socket.create_connection(("127.0.0.1", 11434), timeout=2):
        raise RuntimeError("Direct upstream reachable")
except OSError:
    print("Direct upstream blocked: PASS", flush=True)
body = {"model":"archipel-coder:latest", "stream":True, "max_tokens":64,
        "messages":[{"role":"user","content":"Reply with exactly DEVPILOT_OK"}]}
check(req(dict(body, model="other"))[0] == 400, "Unapproved model blocked")
check(req(dict(body, tools=[]))[0] == 400, "Tools blocked")
check(req(dict(body, max_tokens=257))[0] == 429, "Session token budget")
for i in range(2):
    status, elapsed, wire = req(body)
    if status != 200:
        raise RuntimeError(wire)
    frames = [line[6:] for line in wire.splitlines() if line.startswith("data: ")]
    check(frames[-1] == "[DONE]", "SSE termination")
    chunks = [json.loads(frame) for frame in frames[:-1]]
    text = "".join(c["delta"].get("content") or "" for chunk in chunks for c in chunk["choices"])
    print(json.dumps({"call":i+1,"text":text,"elapsed_seconds":elapsed,
                      "chunks":len(chunks)}, ensure_ascii=True), flush=True)
    check(text.strip() == "DEVPILOT_OK", "Model response")
check(req(body)[0] == 429, "Session call quota")
print("B05-C.4b1: SUCCESS")
'''
            argv = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                    "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
                    "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
                    "--tmpfs", "/tmp", "--dir", "/home", "--ro-bind", tmp, "/relay",
                    "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin",
                    "--chdir", "/tmp", "/usr/bin/python3", "-c", script]
            return subprocess.run(argv, timeout=690 if streaming else (330 if inference else 45), check=False, stdin=subprocess.DEVNULL,
                                  close_fds=True).returncode
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
