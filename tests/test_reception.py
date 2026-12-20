import unittest
import tempfile
from pathlib import Path
from devpilot import reception as r

class ReceptionTests(unittest.TestCase):
    def data(self):
        return {"version": 1, "checks": {"reception-demo": {"script": r.TEST_PREFIX + "demo.py", "assertion": "missing behavior"}}}

    def parse(self, data=None, editable=()):
        return r.parse(self.data() if data is None else data, editable, lambda p: p.encode())

    def test_valid(self):
        checks, rules = self.parse()
        self.assertEqual(checks["reception-demo"]["runtime"], "python3")
        self.assertEqual(rules["reception-demo"]["expected"], "assertion")
        self.assertIn(r.MANIFEST, rules["reception-demo"]["protected"])

    def test_no_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(r.load(Path(tmp)), ({}, {}))

    def test_editable_script(self):
        with self.assertRaises(ValueError):
            self.parse(editable=[r.TEST_PREFIX + "demo.py"])

    def test_traversal(self):
        data = self.data(); data["checks"]["reception-demo"]["script"] = r.TEST_PREFIX + "x/../demo.py"
        with self.assertRaises(ValueError): self.parse(data)

    def test_override(self):
        data = self.data(); data["checks"]["crew-orders"] = data["checks"].pop("reception-demo")
        with self.assertRaises(ValueError): self.parse(data)

    def test_extra_field(self):
        data = self.data(); data["checks"]["reception-demo"]["runtime"] = "bash"
        with self.assertRaises(ValueError): self.parse(data)

    def test_assertion(self):
        data = self.data(); data["checks"]["reception-demo"]["assertion"] = ""
        with self.assertRaises(ValueError): self.parse(data)

    def test_digest_change(self):
        data = self.data(); _, first = self.parse(data)
        _, second = r.parse(data, [], lambda p: b"changed")
        self.assertNotEqual(first, second)

    def test_expanded_capacity(self):
        spec = self.data()["checks"]["reception-demo"]
        data = {"version":1,"checks":{f"reception-{i}":spec for i in range(96)}}
        self.assertEqual(len(self.parse(data)[0]),96)
        data["checks"]["reception-extra"]=spec
        with self.assertRaises(ValueError):
            self.parse(data)
