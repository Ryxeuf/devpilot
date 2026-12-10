import copy
import json
import unittest
from pathlib import Path
from devpilot.ticket import validate

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "ticket.json"

class TicketTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text())

    def test_valid(self):
        self.assertEqual(validate(self.data)["id"], "EXAMPLE-001")

    def test_unknown_field(self):
        self.data["command"] = "echo bad"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_unsafe_paths(self):
        for path in ("../outside", "/tmp/file", "src//a", "src/./a", "src\\a", ".git/config"):
            with self.subTest(path=path):
                data = copy.deepcopy(self.data)
                data["allowed_paths"] = [path]
                with self.assertRaises(ValueError):
                    validate(data)

    def test_protected(self):
        for path in ("tests/test_economy.py", "tools/verify.py", "AGENTS.md", ".github/workflows/ci.yml"):
            with self.subTest(path=path):
                data = copy.deepcopy(self.data)
                data["allowed_paths"] = [path]
                with self.assertRaises(ValueError):
                    validate(data)

    def test_command_injection(self):
        self.data["global_checks"] = ["verify; echo bad"]
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_attempts(self):
        for value in (0, 4, True, "3"):
            with self.subTest(value=value):
                self.data["max_attempts"] = value
                with self.assertRaises(ValueError):
                    validate(self.data)
