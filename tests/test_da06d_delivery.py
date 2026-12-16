"""DA-06D: real publication ledger, simulated external delivery boundaries."""
from contextlib import closing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from devpilot import delivery
from devpilot.publication import ledger


class DeliveryResilienceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.run = "a" * 32
        self.row = dict(status="validated", run_id=self.run, reservation=self.run)
        self.stop = threading.Event()
        for name in ("approve", "publisher.publish", "ci.inspect", "merger.merge"):
            mock = patch("devpilot.delivery." + name)
            self.addCleanup(mock.stop)
            setattr(self, name.split(".")[-1], mock.start())

    def published(self):
        with closing(ledger(self.state)) as db, db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,6,'ci_pending',NULL)",
                       (self.run, "devpilot/" + self.run, "c"*40, "b"*40))

    def test_invalid_candidate_never_published(self):
        self.approve.side_effect = ValueError("reception failed")
        with self.assertRaises(ValueError):
            delivery.advance(self.state, self.row, self.stop)
        self.publish.assert_not_called()
        self.merge.assert_not_called()

    def test_nonvalidated_candidate_never_approved(self):
        for status in ("failed", "rejected", "running"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                delivery.advance(self.state, dict(self.row, status=status), self.stop)
        self.approve.assert_not_called()
        self.publish.assert_not_called()
        self.merge.assert_not_called()

    def test_nonpassing_ci_never_merges_or_republishes(self):
        self.published()
        for status in ("failed", "pending", "blocked", "stale_base", "closed"):
            with self.subTest(status=status):
                self.inspect.return_value = {"status": status}
                result = delivery.advance(self.state, self.row, self.stop)
                self.assertEqual(result["status"], status)
                self.assertFalse(result["remote_writes"])
        self.publish.assert_not_called()
        self.merge.assert_not_called()

    def test_restart_after_publication_uses_persisted_ledger(self):
        self.published()
        self.inspect.return_value = {"status": "pending"}
        for _ in range(2):
            self.assertEqual(delivery.advance(self.state, self.row, threading.Event())["status"], "pending")
        self.inspect.return_value = {"status": "passed"}
        self.merge.return_value = {"status": "merged", "remote_writes": True}
        self.assertEqual(delivery.advance(self.state, self.row, threading.Event())["status"], "merged")
        self.publish.assert_not_called()
        self.merge.assert_called_once_with(self.state, self.run, execute=True)

    def test_stop_after_ci_prevents_merge(self):
        self.published()
        def inspect(*args):
            self.stop.set()
            return {"status": "passed"}
        self.inspect.side_effect = inspect
        result = delivery.advance(self.state, self.row, self.stop)
        self.assertFalse(result["remote_writes"])
        self.merge.assert_not_called()
        self.publish.assert_not_called()
