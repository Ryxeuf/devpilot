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


class AdmissionFlowTests(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        from contextlib import ExitStack
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name).resolve()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.row = {"number": 42, "status": "pending", "deps": "[]", "digest": "d"*64,
                    "payload": '{"ticket":{"profile":"local-registry"}}'}
        self.proposal = {"number": 42, "repo": "/repo", "base": "a"*40,
                         "ticket_sha256": "d"*64, "policy_sha256": "b"*64, "policy": {}}
        self.mock(a.trust, "load", return_value=SimpleNamespace(enabled=True, repo="/repo"))
        self.mock(a.contracts, "binding", return_value=None)
        self.inspect = self.mock(a.provenance, "inspect", return_value={"author":"Ryxeuf", "base":"a"*40})
        self.mock(a, "refresh_base")
        self.mock(a.builder, "prepare", return_value=self.proposal)
        self.qualify = self.mock(a.qualification, "qualify", return_value={"status":"qualified"})
        self.mock(a, "proof_manifest", return_value={"evidence.json":"digest"})
        self.guard = self.mock(a, "guard")
        self.authorize = self.mock(a.queue, "authorize", return_value={"status":"ready"})

    def mock(self, obj, name, **kwargs):
        return self.stack.enter_context(patch.object(obj, name, **kwargs))

    def admit(self, rows=None):
        return a.admit(self.state, [self.row] if rows is None else rows, threading.Event())

    def test_qualified_admission(self):
        self.assertEqual(self.admit()["status"], "ready")
        self.assertTrue(self.qualify.call_args.kwargs["persist_evidence"])
        self.guard.assert_called_once()
        self.authorize.assert_called_once()
        self.assertTrue(self.authorize.call_args.args[5].is_file())

    def test_rejected_qualification(self):
        self.qualify.return_value = {"status":"rejected"}
        self.assertEqual(self.admit()["status"], "admission_blocked")
        self.authorize.assert_not_called()

    def test_revocation_before_authorize(self):
        self.guard.side_effect = ValueError("revoked")
        self.assertEqual(self.admit()["status"], "admission_blocked")
        self.authorize.assert_not_called()

    def test_dependency_wait(self):
        self.row["deps"] = "[41]"
        self.assertIsNone(self.admit())
        self.inspect.assert_not_called()

    def test_ready_prevents_duplicate(self):
        self.assertIsNone(self.admit([dict(self.row, status="ready"), self.row]))
        self.authorize.assert_not_called()

    def test_failed_not_reactivated(self):
        self.assertIsNone(self.admit([dict(self.row, status="failed")]))
        self.inspect.assert_not_called()

    def test_skip_blocked_ticket(self):
        self.inspect.side_effect = [ValueError("untrusted"), {"author":"Ryxeuf", "base":"a"*40}]
        self.assertEqual(self.admit([dict(self.row, number=41), self.row])["status"], "ready")
        self.authorize.assert_called_once()

    def test_repeat_after_interruption(self):
        self.authorize.side_effect = [OSError("interrupted"), {"status":"ready"}]
        self.assertEqual(self.admit()["status"], "admission_blocked")
        self.assertEqual(self.admit()["status"], "ready")
        self.assertEqual(len(list((self.state / "automatic-contracts").iterdir())), 1)
