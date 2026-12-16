import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot.agent_diagnostics import summarize
from devpilot.qualification import trial, fixture


class LabTests(unittest.TestCase):
    def test_redaction(self):
        raw=json.dumps(dict(type="tool_use",part=dict(tool="read",state=dict(status="completed",output="secret"))))
        summary=summarize(raw)
        self.assertEqual(summary["read_bytes"],6)
        self.assertNotIn("secret",str(summary))

    def test_oracle(self):
        with tempfile.TemporaryDirectory() as tmp, patch("devpilot.qualification.run_agent") as agent:
            for task in ("simple","large","feature","multiple","long"):
                agent.side_effect=None
                self.assertFalse(trial(Path(tmp),task,1024)["passed"])
                def correct(workspace,*args,**kwargs):
                    (workspace/"sample.py").write_text(fixture(task)[1])
                agent.side_effect=correct
                self.assertTrue(trial(Path(tmp),task,1024)["passed"])

    def test_projected_references(self):
        from devpilot.candidate import reference_paths
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ("app.js","test.js"):
                (root/name).touch()
            (root/"link.js").symlink_to(root/"test.js")
            ticket=dict(allowed_paths=["app.js"],context_paths=[
                "app.js","missing.js","../outside","test.js","link.js"])
            self.assertEqual(reference_paths(ticket,root),["test.js"])

    def test_transport_redaction(self):
        from devpilot.agent_diagnostics import transport_summary
        raw='{"status":"interrupted","reserved":1024,"error":"private"}\n{"status":"rejected"}\nnull'
        self.assertEqual(transport_summary(raw),dict(calls=1,reserved=1024,transport_failures=2))
