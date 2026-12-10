"""B05-C.3 read-only Ollama gateway. No inference or management operations."""
import http.client
import json
import os
import socketserver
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

    def deny(self):
        self.reply(403, {"error": "method forbidden"})

    do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = do_CONNECT = do_TRACE = deny


class GatewayServer(socketserver.UnixStreamServer):
    """Serial request handling; the upstream port is trusted host configuration."""

    def __init__(self, path, upstream_port=11434):
        self.upstream_port = upstream_port
        super().__init__(str(path), Gateway)
        os.chmod(path, 0o600)
        self.path = Path(path)

    def server_close(self):
        super().server_close()
        if hasattr(self, "path"):
            self.path.unlink(missing_ok=True)
