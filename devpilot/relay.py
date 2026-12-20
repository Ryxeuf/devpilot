"""B05-C.3 read-only Ollama gateway. No inference or management operations."""
import http.client
import json
import os
import socketserver
import subprocess
import time
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

MODEL = "archipel-coder:latest"
MAX_RESPONSE = 262144


class Gateway(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):
        if self.path not in ("/api/version", "/v1/models"):
            return self.reply(403, {"error": "path forbidden"})
        if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length") not in (None, ["0"]):
            return self.reply(400, {"error": "request body forbidden"})
        # Construct a new request; never forward client headers or destinations.
        conn = http.client.HTTPConnection("127.0.0.1", self.server.upstream_port, timeout=5)
        try:
            conn.request("GET", self.path, headers={"Accept": "application/json"})
            res = conn.getresponse()
            raw = res.read(MAX_RESPONSE + 1)
            if res.status != 200 or len(raw) > MAX_RESPONSE:
                raise ValueError("invalid upstream response")
            data = json.loads(raw)
            if self.path == "/api/version":
                version = data["version"]
                if not isinstance(version, str) or len(version) > 100:
                    raise ValueError("invalid version")
                result = {"version": version}
            else:
                models = data["data"]
                if not isinstance(models, list):
                    raise ValueError("invalid model list")
                result = {"object": "list", "data": [
                    {"id": MODEL, "object": "model", "owned_by": "library"}
                    for m in models if isinstance(m, dict) and m.get("id") == MODEL
                ][:1]}
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            return self.reply(502, {"error": "upstream unavailable or invalid"})
        finally:
            conn.close()
        self.reply(200, result)

    def do_POST(self):
        if not (self.server.inference_enabled or self.server.streaming_enabled or self.server.live_enabled) or self.path != "/v1/chat/completions":
            return self.deny()
        from .inference import MAX_REQUEST, infer, validate_request
        lengths = self.headers.get_all("Content-Length")
        if (self.headers.get_all("Transfer-Encoding") or not lengths or len(lengths) != 1
                or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 6
                or self.headers.get_all("Content-Type") != ["application/json"]):
            return self.reply(400, {"error": "invalid framing"})
        size = int(lengths[0])
        if not 1 <= size <= MAX_REQUEST:
            return self.reply(413, {"error": "invalid size"})
        raw = b""
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("incomplete body")
            if self.server.tool_policy:
                from .tool_compat import normalize_tools
                obj=normalize_tools(raw,self.server.tool_policy,self.server.budget)
            elif self.server.opencode_enabled:
                from .opencode_compat import normalize
                obj = normalize(raw)
            elif self.server.live_enabled:
                from .live import request
                obj = request(raw)
            elif self.server.streaming_enabled:
                from .streaming import validate_stream_request
                obj = validate_stream_request(raw)
            else:
                obj = validate_request(raw)
        except (OSError, ValueError, UnicodeError, RecursionError):
            if self.server.opencode_enabled and self.server.metrics_path:
                from .opencode_compat import diagnostic
                with self.server.metrics_path.open("a",encoding="utf-8") as log:
                    log.write(json.dumps({"status":"rejected","request_shape":diagnostic(raw)})+"\n")
            return self.reply(400, {"error": "invalid request"})
        if self.server.live_enabled:
            from .live import progressive
            timeout = self.server.session.reserve(obj["max_tokens"])
            if timeout is None:
                if self.server.metrics_path:
                    with self.server.metrics_path.open("a",encoding="utf-8") as log:
                        log.write(json.dumps({"status":"budget_refused","reasons":list(self.server.session.refusal),"calls":self.server.session.calls,"reserved":self.server.session.reserved})+"\n")
                self.server.quota_refused.set()
                return self.reply(429, {"error":"session budget exhausted"})
            metrics = {"call":self.server.session.calls,"reserved":obj["max_tokens"]}
            if self.server.tool_policy and getattr(self.server, "staged", False):
                from .stage_focus import restrict
                restrict(obj, self.server.session, metrics, self.server.stage_start)
            from .lab_profiles import LabBudget
            if type(self.server.budget) is LabBudget and self.server.tool_policy:
                remaining = self.server.session.attempt_call_limit-self.server.session.calls
                if remaining <= 2:
                    # No more exploratory calls. Leave the final response for completion.
                    tools = [t for t in obj.get("tools",[])
                             if t["function"]["name"] in ("edit","write")]
                    obj.pop("tools",None)
                    if remaining and tools:
                        obj["tools"]=tools
                    metrics["lab_finalization"]=True
                obj = dict(obj, model=self.server.budget.alias)
                metrics["lab_profile"] = self.server.budget.profile
            elif self.server.opencode_enabled and getattr(self.server, "compact_context", False):
                obj = dict(obj, model="archipel-coder-16k:latest")
                metrics["ollama_context_profile"] = 16384
            started = False
            def emit(frame, deadline):
                nonlocal started
                remain = deadline-time.monotonic()
                if remain <= 0:
                    raise TimeoutError("client deadline")
                self.request.settimeout(remain)
                if not started:
                    started = True
                    self.send_response(200)
                    self.send_header("Content-Type","text/event-stream")
                    self.send_header("Connection","close")
                    self.end_headers()
                self.wfile.write(frame)
                self.wfile.flush()
            try:
                if self.server.tool_policy:
                    from .tool_compat import ToolFrames
                    progressive(obj,self.server.upstream_port,timeout,emit,metrics,ToolFrames)
                else:
                    progressive(obj,self.server.upstream_port,timeout,emit,metrics)
            except (OSError, ValueError, TypeError, RecursionError, subprocess.SubprocessError):
                if not started:
                    self.request.settimeout(5)
                    self.reply(502,{"error":"upstream interrupted"})
            finally:
                self.close_connection=True
                if self.server.metrics_path:
                    with self.server.metrics_path.open("a",encoding="utf-8") as log:
                        log.write(json.dumps(metrics)+"\n")
            return
        if self.server.streaming_enabled:
            from .streaming import stream
            timeout = self.server.session.reserve(obj["max_tokens"])
            if timeout is None:
                return self.reply(429, {"error": "session budget exhausted"})
            try:
                wire, elapsed = stream(obj, self.server.upstream_port, timeout)
            except subprocess.TimeoutExpired:
                return self.reply(504, {"error": "upstream timeout"})
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                return self.reply(502, {"error": "invalid upstream stream"})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(wire)))
            self.send_header("X-DevPilot-Elapsed", str(elapsed))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(wire)
            self.close_connection = True
            return
        if self.server.inference_used:
            return self.reply(429, {"error": "lab quota exhausted"})
        self.server.inference_used = True
        try:
            data = infer(obj, self.server.upstream_port)
        except subprocess.TimeoutExpired:
            return self.reply(504, {"error": "upstream timeout"})
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, subprocess.SubprocessError):
            return self.reply(502, {"error": "invalid upstream"})
        self.reply(200, data)

    def deny(self):
        self.reply(403, {"error": "method forbidden"})

    do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = do_CONNECT = do_TRACE = deny


class GatewayServer(socketserver.UnixStreamServer):
    """Serial request handling; the upstream port is trusted host configuration."""

    def __init__(self, path, upstream_port=11434, *, inference_enabled=False, streaming_enabled=False, live_enabled=False, metrics_path=None, opencode_enabled=False, tool_policy=None, budget=None, session=None):
        if tool_policy and not (opencode_enabled and live_enabled):
            raise ValueError('tool policy requires live OpenCode')
        self.quota_refused=threading.Event()
        self.budget=budget
        self.tool_policy=tool_policy
        if opencode_enabled and not live_enabled:
            raise ValueError("OpenCode probe requires live mode")
        self.opencode_enabled = opencode_enabled
        if sum((inference_enabled, streaming_enabled, live_enabled)) > 1:
            raise ValueError("choose a single lab mode")
        self.live_enabled = live_enabled
        self.metrics_path = Path(metrics_path) if metrics_path else None
        self.streaming_enabled = streaming_enabled
        if streaming_enabled or live_enabled:
            from .streaming import Session
            self.session = session if session is not None else ((Session(budget.calls,budget.tokens,budget.seconds) if budget else Session(20,8192,600)) if tool_policy else Session())
        self.inference_enabled = inference_enabled
        self.inference_used = False
        self.upstream_port = upstream_port
        super().__init__(str(path), Gateway)
        os.chmod(path, 0o600)
        self.path = Path(path)

    def server_close(self):
        super().server_close()
        if hasattr(self, "path"):
            self.path.unlink(missing_ok=True)
