import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from devpilot import admission, planning
from devpilot.budget import Budget


class AdmissionTests(unittest.TestCase):
    @patch("devpilot.admission.pressure", return_value=0)
    def test_capacity(self,pressure):
        with patch("devpilot.admission.memory",return_value=dict(ram=dict(available=9*1024**3),swap=None)), \
             patch("devpilot.admission.shutil.disk_usage") as disk, patch("devpilot.admission.gpu") as gpu:
            disk.return_value.free=10*1024**3
            gpu.return_value=None
            self.assertEqual(admission.reason(".",Budget()),"missing_telemetry")
            gpu.return_value=[dict(temperature=55,utilization=30)]
            self.assertIsNone(admission.reason(".",Budget()))
            self.assertEqual(admission.reason(".",Budget(8,32768,900,4096)),"low_memory")
            gpu.return_value[0]["temperature"]=82
            self.assertEqual(admission.reason(".",Budget()),"gpu_temperature")
            gpu.return_value[0].update(temperature=50,utilization=99)
            self.assertEqual(admission.reason(".",Budget()),"gpu_busy")

    def test_planning_separate(self):
        with tempfile.TemporaryDirectory() as state, patch("devpilot.planning.subprocess.check_output") as fetch:
            fetch.return_value=json.dumps([dict(number=1,title="a",labels=[]),
                dict(number=2,title="b",labels=[dict(name="devpilot-ready")])]).encode()
            planning.refresh(state)
            planning.refresh(state)
            fetch.assert_called_once()
            self.assertEqual(json.loads((Path(state)/"planning.json").read_text()),[dict(number=1,title="a")])
            self.assertFalse((Path(state)/"queue.sqlite3").exists())

    def test_stalled_memory(self):
        from unittest.mock import Mock
        import subprocess
        with patch("devpilot.admission.read",return_value="some avg10=9.00\nfull avg10=5.12 avg60=2"):
            self.assertEqual(admission.pressure(),5.12)
        proc=Mock()
        proc.wait.side_effect=subprocess.TimeoutExpired("fixture",2)
        with tempfile.TemporaryDirectory() as tmp, patch("devpilot.admission.runtime_limit",return_value="memory_stall"):
            with self.assertRaisesRegex(ValueError,"memory_stall"):
                admission.wait_agent(proc,30,Path(tmp))
            self.assertEqual(json.loads((Path(tmp)/"agent-diagnostic.json").read_text())["category"],"resource_pressure")

    def test_refused_call_stops_wait_even_if_client_retries(self):
        from unittest.mock import Mock
        import threading
        import subprocess
        event=threading.Event()
        proc=Mock()
        proc.wait.return_value=0
        with tempfile.TemporaryDirectory() as tmp, patch("devpilot.admission.runtime_limit",return_value=None):
            self.assertEqual(admission.wait_agent(proc,30,Path(tmp),event),0)
            event.set()
            proc.wait.side_effect=subprocess.TimeoutExpired("OpenCode",2)
            with self.assertRaisesRegex(ValueError,"budget exhausted"):
                admission.wait_agent(proc,30,Path(tmp),event)
            self.assertEqual(json.loads((Path(tmp)/"agent-diagnostic.json").read_text())["category"],"budget_exhausted")
