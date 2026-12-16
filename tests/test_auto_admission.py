import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import auto_admission as a, service


class AutomaticAdmissionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name).resolve()

    def test_requires_delivery(self):
        with self.assertRaises(ValueError):
            service.tick(self.state, auto_admit=True)

    def test_disabled(self):
        with patch.object(a.trust, "load", return_value=None), patch.object(a.provenance, "inspect") as inspect:
            self.assertIsNone(a.admit(self.state, [], threading.Event()))
            inspect.assert_not_called()

    def test_manual_policy_unchanged(self):
        a.guard(self.state, {"policy_path": str(self.state / "manual.json")})

    def test_missing_automatic_binding(self):
        root = self.state / "automatic-contracts"
        root.mkdir(mode=0o700)
        directory = root / "example"
        directory.mkdir(mode=0o700)
        with self.assertRaises(OSError):
            a.guard(self.state, {"policy_path": str(directory / "policy.json")})

    def test_atomic_creation(self):
        path = self.state / "binding.json"
        a.atomic_file(path, b"original")
        a.atomic_file(path, b"original")
        with self.assertRaises(ValueError):
            a.atomic_file(path, b"replacement")
        self.assertEqual(path.read_bytes(), b"original")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_pending_copy(self):
        row = {"status": "validated", "number": 1}
        self.assertEqual(a.pending(row)["status"], "pending")
        self.assertEqual(row["status"], "validated")
