from contextlib import closing
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import lifecycle,queue
from devpilot.publication import ledger

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.merge="c"*40
        with closing(ledger(self.state)) as db, db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,?,?,?)",
                (self.run,"devpilot/"+self.run,"d"*40,self.base,1,"merged",
                 json.dumps({"mergeCommit":{"oid":self.merge}})))
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("INSERT INTO queue(number,digest,payload,priority,deps,status,base,run_id) VALUES(?,?,?,?,?,?,?,?)",
                (1,"digest","{}",50,"[]","validated",self.base,self.run))

    def test_merge_confirmed(self):
        with patch("devpilot.lifecycle.observe",return_value={"status":"merged"}),patch("devpilot.lifecycle.remote_main",return_value="e"*40),patch("devpilot.lifecycle.subprocess.check_output",return_value=json.dumps({"status":"ahead","merge_base_commit":{"sha":self.merge}}).encode()):
            self.assertTrue(lifecycle.reconcile(self.state,self.run,1)["queue_done"])
            self.assertTrue(lifecycle.reconcile(self.state,self.run,1)["queue_done"])
        self.assertEqual(queue.listing(self.state)[0]["status"],"done")
        queue.sync(self.state,[])
        self.assertEqual(queue.listing(self.state)[0]["status"],"done")

    def test_unmerged(self):
        with patch("devpilot.lifecycle.observe",return_value={"status":"ci_passed"}):
            self.assertFalse(lifecycle.reconcile(self.state,self.run,1)["queue_done"])
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_wrong_ancestry(self):
        with patch("devpilot.lifecycle.observe",return_value={"status":"merged"}),patch("devpilot.lifecycle.remote_main",return_value="e"*40),patch("devpilot.lifecycle.subprocess.check_output",return_value=b'{"status":"diverged"}'):
            with self.assertRaises(ValueError):
                lifecycle.reconcile(self.state,self.run,1)
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_stale_plan(self):
        with closing(ledger(self.state)) as db, db:
            db.execute("UPDATE publications SET status='prepared'")
        with patch("devpilot.lifecycle.approved",return_value=({"base_sha":self.base},self.state,b"",[])),patch("devpilot.lifecycle.git",return_value="d"*40),patch("devpilot.lifecycle.remote_main",return_value="e"*40):
            with self.assertRaisesRegex(ValueError,"advanced"):
                lifecycle.plan(self.state,self.run)
