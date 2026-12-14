import json
import tempfile
import unittest
from pathlib import Path
from devpilot.tool_compat import normalize_tools,ToolFrames,READ
from devpilot.opencode_lab import config,snapshot,verify_task
from devpilot.relay import MODEL

def tool(name):
    return {"type":"function","function":{"name":name,"parameters":{"type":"object"}}}

def body(**kw):
    return json.dumps({"model":MODEL,"stream":True,"messages":[{"role":"user","content":"read"}],
                       "tools":[tool("read"),tool("bash")],**kw}).encode()

def frame(delta,reason=None):
    return json.dumps({"choices":[{"index":0,"delta":delta,"finish_reason":reason}]}).encode()

class AgentTests(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(normalize_tools(body(),READ)["tools"],[{"type":"function","function":{"name":"read","description":"","parameters":{"type":"object"}}}])

    def test_history(self):
        messages=[{"role":"assistant","content":None,"tool_calls":[{"id":"x","type":"function","function":{"name":"read","arguments":"{}"}}]},
                  {"role":"tool","tool_call_id":"x","content":"result"}]
        normalize_tools(body(messages=messages),READ)
        with self.assertRaises(ValueError):
            normalize_tools(body(messages=messages[:-1]),READ)

    def test_hold(self):
        f=ToolFrames(normalize_tools(body(),READ))
        self.assertEqual(f.accept(frame({"tool_calls":[{"index":0,"id":"x","function":{"name":"read","arguments":"{}"}}]})),b"")
        self.assertEqual(f.accept(frame({},"tool_calls")),b"")
        f.accept(b"[DONE]")
        self.assertIn(b"read",f.final_frames())

    def test_forbidden(self):
        f=ToolFrames(normalize_tools(body(),READ))
        with self.assertRaises(ValueError):
            f.accept(frame({"tool_calls":[{"index":0,"function":{"name":"bash"}}]}))

    def test_permissions(self):
        self.assertEqual(config("read")["permission"].get("edit"),None)
        self.assertEqual(config("edit")["permission"]["edit"],"allow")
        self.assertEqual(config("edit")["permission"]["*"],"deny")

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a"
            p.write_text("a")
            before=snapshot(Path(d))
            p.write_text("b")
            self.assertNotEqual(before,snapshot(Path(d)))

    def test_evidence(self):
        raw='{"type":"tool_use","part":{"tool":"read","state":{"status":"completed"}}}\n{"type":"text","part":{"text":"token"}}'
        self.assertTrue(verify_task(raw,"token",READ,{"read"}))
        self.assertFalse(verify_task(raw,"wrong",READ,{"read"}))
