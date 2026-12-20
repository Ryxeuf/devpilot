"""Reconstructed event shapes, never real model output."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot import agent_diagnostics, generation_recovery as gen, registry

PLAY = "archipel-m2/multiplayer/play.html"
NAV = "archipel-m2/multiplayer/navigation.cjs"
TEST = "archipel-m2/multiplayer/test_reception_da09_10.py"


def trace(sequence):
    events = []
    for tool, path in sequence:
        events.extend([
            {"type": "step_start"},
            {"type": "text", "part": {"text": "Short explanation"}},
            {"type": "tool_use", "part": {"tool": tool, "state": {
                "status": "completed", "input": {"filePath": "/workspace/"+path} if path else {}}}},
            {"type": "step_finish", "part": {"reason": "tool-calls"}},
        ])
    return events + [{"type": "step_start"},
                     {"type": "text", "part": {"text": "<tool_call> interrupted"}},
                     {"type": "step_finish", "part": {"reason": "length"}}]


class NarratedSteps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.attempt = Path(tmp.name)/"attempt-01"
        self.attempt.mkdir()

    def save(self, events, edited):
        raw = "\n".join(map(json.dumps, events))
        (self.attempt/"agent-events.jsonl").write_text(raw)
        return agent_diagnostics.classify(raw, 0, edited)

    def test_98(self):
        events = trace([("read", PLAY)]*2)
        gen.validate_diagnostic(self.attempt, gen.LENGTH, self.save(events, False))

    def test_100_and_101(self):
        for tree in (self.attempt/"workspace", self.attempt.parent/"worktree"):
            for name in (PLAY, NAV, TEST):
                file = tree/name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("original")
        (self.attempt/"workspace"/PLAY).write_text("interrupted")
        policy = registry.Policy({"files": [PLAY,NAV,TEST]}, "sha")
        row = dict(payload=json.dumps({"ticket":{"allowed_paths":[PLAY,NAV]}}),
                   repo="", base="", policy_path="", policy_sha256="sha")
        with patch.object(registry, "load", return_value=policy):
            for number, paths in [(100,[PLAY,NAV,NAV,None,PLAY,None,None]),
                                  (101,[PLAY,NAV,PLAY,NAV,None,None,PLAY,TEST])]:
                with self.subTest(number=number):
                    steps = [("read" if p else "grep",p) for p in paths]
                    for name in (TEST,NAV):
                        diag = self.save(trace(steps+[("edit",name)]), True)
                        with self.assertRaises(ValueError):
                            gen.verify_partial(self.attempt, diag, row)
                    diag = self.save(trace(steps+[("edit",PLAY)]), True)
                    self.assertEqual(len(gen.verify_partial(self.attempt, diag, row)), 64)

    def test_malformed_steps(self):
        ok = trace([("read",PLAY)])
        for events in (ok[-3:], ok[:3]+ok[-2:], ok[:-1], ok+ok,
                       ok[:3]+[ok[1]]+ok[3:], trace([("bash",None)]),
                       trace([("edit",PLAY)]), trace([("write",PLAY)]),
                       [ok[0],{"type":"text","part":{"text":42}}]+ok[2:]):
            with self.assertRaises(ValueError):
                gen.validate_truncated_text(events)

    def test_stage_refusal_requires_read_only_steps(self):
        events = trace([("read", PLAY)]*3)
        gen.validate_truncated_text(events[:-3], completed_only=True)
        for malformed in ([],events,events[:-4],trace([("edit",PLAY)])[:-3]):
            with self.assertRaises(ValueError):
                gen.validate_truncated_text(malformed, completed_only=True)
