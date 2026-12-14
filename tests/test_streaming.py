import json
import unittest
from unittest.mock import patch
from devpilot.streaming import Session, validate_sse, validate_stream_request, stream
from devpilot.inference import MODEL

def frame(delta, reason=None):
    return ("data: " + json.dumps({"choices":[{"index":0,"delta":delta,
                "finish_reason":reason}]}) + "\n\n").encode()

GOOD = frame({"role":"assistant","content":"OK"}) + frame({}, "stop") + b"data: [DONE]\n\n"


class StreamingTests(unittest.TestCase):
    def test_complete(self):
        self.assertIn(b"data: [DONE]", validate_sse(GOOD, 64))

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            validate_sse(frame({"content":"OK"}), 64)

    def test_tool_rejected(self):
        with self.assertRaises(ValueError):
            validate_sse(frame({"tool_calls":[]}) + GOOD, 64)

    def test_trailing_data(self):
        with self.assertRaises(ValueError):
            validate_sse(GOOD + frame({}), 64)

    def test_session(self):
        session = Session()
        self.assertIsNone(session.reserve(257))
        self.assertIsNotNone(session.reserve(128))
        self.assertIsNotNone(session.reserve(128))
        self.assertIsNone(session.reserve(1))

    def test_session_expired(self):
        session = Session()
        session.deadline = 0
        self.assertIsNone(session.reserve(1))

    def test_validate_request(self):
        obj = {"model":MODEL, "messages":[{"role":"user","content":"hello"}],
               "stream":True,"max_tokens":64}
        self.assertEqual(validate_stream_request(json.dumps(obj).encode()), obj)
        obj["tools"] = []
        with self.assertRaises(ValueError):
            validate_stream_request(json.dumps(obj).encode())

    def test_transport(self):
        with patch("devpilot.streaming.subprocess.run") as run:
            run.return_value.stdout = GOOD
            wire, elapsed = stream({"max_tokens":64})
            self.assertIn(b"[DONE]", wire)
            self.assertGreaterEqual(elapsed, 0)
            self.assertEqual(run.call_args.kwargs["timeout"], 300)
