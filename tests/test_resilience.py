import argparse
import json
from pathlib import Path
import tempfile
import unittest
from devpilot.state_path import state_path
from devpilot.agent_diagnostics import classify

class ResilienceTests(unittest.TestCase):
    def test_empty(self):
        for value in ("","   "):
            with self.assertRaises(argparse.ArgumentTypeError):
                state_path(value)
    def test_checkout(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            (p/".git").mkdir()
            with self.assertRaises(argparse.ArgumentTypeError):
                state_path(str(p/"state"))
    def test_worktree(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            (p/".git").write_text("gitdir: elsewhere")
            with self.assertRaises(argparse.ArgumentTypeError):
                state_path(str(p))
    def test_external(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"state"
            self.assertEqual(state_path(str(p)),p.resolve())
            self.assertFalse(p.exists())
    def test_length(self):
        raw=json.dumps({"type":"step_finish","part":{"reason":"length"}})
        self.assertEqual(classify(raw,0,False)["category"],"generation_limit")
    def test_text_tool(self):
        raw=json.dumps({"type":"text","part":{"text":"<tool_call>"}})
        self.assertEqual(classify(raw,0,False)["category"],"textual_tool_call")
    def test_exit(self):
        self.assertEqual(classify("",1,True)["category"],"agent_exit_nonzero")
    def test_no_edit(self):
        self.assertEqual(classify("invalid",0,False)["category"],"no_verified_edit")
    def test_completed(self):
        self.assertEqual(classify("",0,True)["category"],"completed")
    def test_no_raw_text(self):
        raw=json.dumps({"type":"text","part":{"text":"private raw output"}})
        self.assertNotIn("private",json.dumps(classify(raw,0,False)))
