import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from devpilot import resources as r

class ResourceTests(unittest.TestCase):
    def test_cpu_delta(self):
        a=r.cpu_counters("cpu 10 0 10 80 0 0 0 0 3 0")
        b=r.cpu_counters("cpu 20 0 20 160 0 0 0 0 5 0")
        self.assertEqual(r.cpu_delta(a,b),{"cpu":20.0})
    def test_cpu_reset(self):
        self.assertEqual(r.cpu_delta({"cpu":(100,50)},{"cpu":(20,10)}),{})
    def test_ram(self):
        v=r.memory("MemTotal: 1000 kB\nMemAvailable: 400 kB\nCached: 100 kB")
        self.assertEqual(v["ram"]["percent"],60)
        self.assertIsNone(v["swap"])
    def test_zero_swap(self):
        self.assertIsNone(r.memory("SwapTotal: 0 kB\nSwapFree: 0 kB")["swap"]["percent"])
    def test_disk(self):
        self.assertEqual(r.disk_counters("8 0 sda 1 0 10 0 1 0 20 0 0 0 0",{"sda"}),{"sda":(5120,10240)})
    def test_net(self):
        self.assertEqual(r.net_counters("eth0: 10 0 0 0 0 0 0 0 20 0 0 0 0 0 0 0"),{"eth0":(10,20)})
    def test_rates(self):
        self.assertEqual(r.rates({"a":(10,20),"b":(50,50)},{"a":(30,60),"b":(10,20)},2),{"a":[10,20]})
    def test_gpu_missing(self):
        with patch("devpilot.resources.shutil.which",return_value=None):
            self.assertIsNone(r.gpu())
    def test_gpu_parse(self):
        v=r.parse_gpu("RTX 3070, 90, 6000, 8192, 65, N/A, 1200")[0]
        self.assertEqual(v["utilization"],90)
        self.assertIsNone(v["watts"])
    def test_nonfinite(self):
        self.assertIsNone(r.number("nan"))
        self.assertIsNone(r.number("inf"))
    def test_monitor_bounded(self):
        with tempfile.TemporaryDirectory() as t:
            m=r.Monitor(Path(t))
            for i in range(160):
                m.history.append(i)
            values,error=m.snapshot()
            self.assertEqual(len(values),150)
            self.assertFalse(error)
    def test_empty_render(self):
        html=r.render([])
        self.assertIn("première mesure",html)
        self.assertIn('content="2"',html)
