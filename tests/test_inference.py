import json
import unittest
from unittest.mock import patch
import subprocess

from devpilot.inference import MODEL, validate_request, infer
from devpilot.relay import GatewayServer
from test_relay import UnixConnection


def body(**overrides):
    return {"model": MODEL, "messages": [{"role": "user", "content": "hello"}],
            "stream": False, "max_tokens": 64, **overrides}


class ValidationTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_request(json.dumps(body()).encode()), body())

    def test_invalid(self):
        for obj in [body(model="other"), body(stream=True), body(max_tokens=True),
                    body(max_tokens=4097), body(tools=[]), body(messages=[{"role":"tool","content":"x"}]),
                    body(messages=[{"role":"user","content":[{"type":"image_url"}]}])]:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                validate_request(json.dumps(obj).encode())

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            validate_request(b'{"model":"a","model":"b"}')

    def test_inference_timeout(self):
        with patch("devpilot.inference.subprocess.run", side_effect=subprocess.TimeoutExpired("test", 1)):
            with self.assertRaises(subprocess.TimeoutExpired):
                infer(body(), timeout=1)


class InferenceGatewayTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        import threading
        from pathlib import Path
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "relay.sock"
        self.gateway = GatewayServer(self.path, inference_enabled=True)
        thread = threading.Thread(target=self.gateway.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(self.gateway.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.gateway.shutdown)

    def request(self, obj):
        conn = UnixConnection(self.path)
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(obj),
                         {"Content-Type": "application/json"})
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    def test_reject_and_quota(self):
        with patch("devpilot.inference.infer", return_value={"ok": True}) as fake:
            self.assertEqual(self.request(body(model="other"))[0], 400)
            fake.assert_not_called()
            self.assertEqual(self.request(body())[0], 200)
            self.assertEqual(self.request(body())[0], 429)
            fake.assert_called_once()

    def test_timeout(self):
        with patch("devpilot.inference.infer", side_effect=subprocess.TimeoutExpired("test", 1)):
            self.assertEqual(self.request(body())[0], 504)
            self.assertEqual(self.request(body())[0], 429)
