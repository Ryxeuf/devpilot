"""Disposable Unix gateway, simulated upstream, no model or project access."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot.budget import Budget
from devpilot.opencode_lab import config
from devpilot.relay import GatewayServer, MODEL
from devpilot.streaming import Session
from devpilot.tool_compat import WRITE
from test_agent_tools import body
from test_relay import UnixConnection


class ProfileLab(unittest.TestCase):
    def test_reservations(self):
        session = Session()
        for value in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                session.reserve(value)
        self.assertEqual((session.calls, session.reserved), (0, 0))

    def test_profiles(self):
        for output in (1024, 2048, 4096):
            with self.subTest(output=output), tempfile.TemporaryDirectory() as tmp:
                budget = Budget(2, 2 * output, 30, output)
                limits = config("edit", budget)["provider"]["devpilot"]["models"][MODEL]["limit"]
                self.assertEqual(limits, {"context": 32768, "output": output})
                path = Path(tmp) / "gateway"
                seen = []

                def upstream(obj, port, timeout, emit, metrics, factory):
                    seen.append(obj["max_tokens"])
                    if len(seen) == 1:
                        raise ValueError("interrupted")
                    emit(b"data: [DONE]\\n\\n", time.monotonic() + 1)

                with GatewayServer(path, live_enabled=True, opencode_enabled=True,
                                   tool_policy=WRITE, budget=budget) as server, patch(
                                       "devpilot.live.progressive", upstream):
                    thread = threading.Thread(target=server.serve_forever, args=(0.01,))
                    thread.start()
                    try:
                        for expected in (502, 200, 429):
                            client = UnixConnection(path)
                            try:
                                client.request("POST", "/v1/chat/completions",
                                               body(max_tokens=999999, max_completion_tokens=999999),
                                               {"Content-Type": "application/json"})
                                response = client.getresponse()
                                response.read()
                                self.assertEqual(response.status, expected)
                                self.assertEqual(server.quota_refused.is_set(),expected==429)
                            finally:
                                client.close()
                    finally:
                        server.shutdown()
                        thread.join()
                    self.assertEqual(seen, [output, output])
                    self.assertEqual(server.session.reserved, 2 * output)
