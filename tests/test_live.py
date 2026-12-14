import json
import unittest
from devpilot.live import TOOL, Frames, request
from devpilot.relay import MODEL

def body(**kw):
    return {"model":MODEL,"stream":True,"max_tokens":128,
            "messages":[{"role":"user","content":"hello"}],**kw}

def frame(delta, reason=None):
    return json.dumps({"choices":[{"index":0,"delta":delta,"finish_reason":reason}]}).encode()

class LiveTests(unittest.TestCase):
    def test_request(self):
        obj=body(tools=[TOOL])
        self.assertEqual(request(json.dumps(obj).encode()),obj)

    def test_unknown_tool(self):
        with self.assertRaises(ValueError):
            request(json.dumps(body(tools=[{"type":"function","function":{"name":"shell"}}])).encode())

    def test_text(self):
        f=Frames(body())
        self.assertIn(b"hello",f.accept(frame({"content":"hello"})))
        f.accept(frame({},"stop"))
        self.assertEqual(f.accept(b"[DONE]"),b"data: [DONE]\n\n")

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            Frames(body()).accept(b"[DONE]")

    def test_tool_fragments(self):
        f=Frames(body(tools=[TOOL]))
        f.accept(frame({"tool_calls":[{"index":0,"id":"x","type":"function","function":{"name":"lab_echo","arguments":"{"}}]}))
        f.accept(frame({"tool_calls":[{"index":0,"function":{"arguments":'"text":"ok"}'}}]}))
        f.accept(frame({},"tool_calls"))
        self.assertIn(b"DONE",f.accept(b"[DONE]"))

    def test_bad_tool(self):
        with self.assertRaises(ValueError):
            Frames(body(tools=[TOOL])).accept(frame({"tool_calls":[{"index":0,"function":{"name":"shell"}}]}))

    def test_history(self):
        messages=body()["messages"]+[{"role":"assistant","content":None,"tool_calls":[{"id":"x","type":"function","function":{"name":"lab_echo","arguments":"{\"text\":\"ok\"}"}}]},
            {"role":"tool","tool_call_id":"x","content":"ok"}]
        request(json.dumps(body(messages=messages,tools=[TOOL])).encode())
        with self.assertRaises(ValueError):
            request(json.dumps(body(messages=messages[:-1],tools=[TOOL])).encode())

    def test_tool_not_declared(self):
        with self.assertRaises(ValueError):
            Frames(body()).accept(frame({"tool_calls":[{"index":0,"function":{"name":"lab_echo"}}]}))
