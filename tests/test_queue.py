from contextlib import closing
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import queue

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        self.ticket=json.loads((Path(__file__).resolve().parents[1]/"examples/archipel-b03-001.json").read_text())

    def issue(self,number=1,priority=10,deps=()):
        body=json.dumps({"ticket":self.ticket,"priority":priority,"depends_on":list(deps)})
        fence=chr(96)*3
        return {"number":number,"state":"OPEN","labels":[{"name":queue.LABEL}],"body":fence+"devpilot\n"+body+"\n"+fence}

    def test_import_idempotent(self):
        for _ in range(2):
            queue.sync(self.state,[self.issue()])
        self.assertEqual(len(queue.listing(self.state)),1)
        self.assertEqual(queue.listing(self.state)[0]["status"],"pending")

    def ready(self):
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='ready',base='base',repo='repo'")

    def test_change_revokes(self):
        queue.sync(self.state,[self.issue()])
        self.ready()
        queue.sync(self.state,[self.issue(priority=99)])
        self.assertEqual(queue.listing(self.state)[0]["status"],"pending")
        self.assertIsNone(queue.listing(self.state)[0]["base"])

    def test_withdraw(self):
        queue.sync(self.state,[self.issue()])
        self.ready()
        queue.sync(self.state,[])
        self.assertEqual(queue.listing(self.state)[0]["status"],"withdrawn")

    def test_invalid(self):
        i=self.issue(deps=[1])
        self.assertEqual(len(queue.sync(self.state,[i])["errors"]),1)
        self.assertFalse(queue.listing(self.state))

    def test_priority_and_no_duplicate(self):
        issues=[self.issue(1,10),self.issue(2,20)]
        queue.sync(self.state,issues)
        self.ready()
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once",return_value={"status":"validated","run_id":"test"}) as run:
            self.assertEqual(queue.dispatch(self.state)["number"],2)
            self.assertEqual(queue.dispatch(self.state)["number"],1)
            self.assertEqual(queue.dispatch(self.state)["status"],"idle")
            self.assertEqual(run.call_count,2)

    def test_dependency_blocks(self):
        issues=[self.issue(1,deps=[2])]
        queue.sync(self.state,issues)
        self.ready()
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once") as run:
            self.assertEqual(queue.dispatch(self.state)["status"],"idle")
            run.assert_not_called()

    def test_pending_blocks(self):
        issues=[self.issue()]
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once") as run:
            self.assertEqual(queue.dispatch(self.state)["status"],"idle")
            run.assert_not_called()

    def test_running_blocks(self):
        issues=[self.issue()]
        queue.sync(self.state,issues)
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='running'")
        with patch("devpilot.queue.fetch_issues",return_value=issues):
            with self.assertRaises(ValueError):
                queue.dispatch(self.state)
