import http.client
import json
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from devpilot.relay import GatewayServer, MODEL


class FakeOllama(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append(self.path)
        data = {"version": "test"} if self.path == "/api/version" else {
            "data": [{"id": MODEL}, {"id": "unapproved:latest"}]}
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=5)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(5)
        self.sock.connect(str(self.path))


class GatewayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.upstream = HTTPServer(("127.0.0.1", 0), FakeOllama)
        self.upstream.calls = []
        self.start(self.upstream)
        self.path = Path(tmp.name) / "relay.sock"
        self.gateway = GatewayServer(self.path, self.upstream.server_port)
        self.start(self.gateway)

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

    def request(self, method, path, headers=None):
        conn = UnixConnection(self.path)
        try:
            conn.request(method, path, headers=headers or {})
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    def test_version(self):
        self.assertEqual(self.request("GET", "/api/version"), (200, {"version": "test"}))
        self.assertEqual(self.upstream.calls, ["/api/version"])

    def test_model_filter(self):
        status, data = self.request("GET", "/v1/models")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data["data"]], [MODEL])

    def test_forbidden_paths(self):
        for path in ("/api/tags", "/api/version?x=1", "/api/pull", "/v1/chat/completions", "http://127.0.0.1:11434/api/version"):
            self.assertEqual(self.request("GET", path)[0], 403)
        self.assertEqual(self.upstream.calls, [])

    def test_forbidden_methods(self):
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "CONNECT"):
            self.assertEqual(self.request(method, "/api/version")[0], 403)
        self.assertEqual(self.upstream.calls, [])

    def test_request_body_rejected(self):
        self.assertEqual(self.request("GET", "/api/version", {"Content-Length": "1"})[0], 400)
        self.assertEqual(self.upstream.calls, [])

    def test_socket_permissions(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
