from contextlib import closing
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import lifecycle,queue
from devpilot.publication import ledger
from devpilot import merge_intent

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

    def record_intent(self):
        with closing(ledger(self.state)) as db:
            merge_intent.record(self.state,dict(db.execute('SELECT * FROM publications').fetchone()))

    def test_external_merge_without_intent(self):
        with patch('devpilot.lifecycle.observe',return_value={'status':'merged'}):
            with self.assertRaisesRegex(ValueError,'lacks trusted merge intent'):
                lifecycle.reconcile(self.state,self.run,1)
        self.assertEqual(queue.listing(self.state)[0]['status'],'validated')

    def test_merge_confirmed(self):
        self.record_intent()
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
        self.record_intent()
        with patch("devpilot.lifecycle.observe",return_value={"status":"merged"}),patch("devpilot.lifecycle.remote_main",return_value="e"*40),patch("devpilot.lifecycle.subprocess.check_output",return_value=b'{"status":"diverged"}'):
            with self.assertRaisesRegex(ValueError,"not confirmed"):
                lifecycle.reconcile(self.state,self.run,1)
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_stale_plan(self):
        with closing(ledger(self.state)) as db, db:
            db.execute("UPDATE publications SET status='prepared'")
        with patch("devpilot.lifecycle.approved",return_value=({"base_sha":self.base},self.state,b"",[])),patch("devpilot.lifecycle.git",return_value="d"*40),patch("devpilot.lifecycle.remote_main",return_value="e"*40):
            with self.assertRaisesRegex(ValueError,"advanced"):
                lifecycle.plan(self.state,self.run)

    def ruleset_response(self, bypass=None, missing=False):
        def read(argv, **kwargs):
            path=argv[2]
            if path.endswith("/protection"):
                import subprocess
                raise subprocess.CalledProcessError(1,argv)
            if path.endswith("/rules/branches/main"):
                return json.dumps([
                    {"type":"pull_request","ruleset_id":42},
                    {"type":"deletion","ruleset_id":42},
                    {"type":"non_fast_forward","ruleset_id":42},
                    {"type":"required_status_checks","ruleset_id":42,"parameters":{
                        "strict_required_status_checks_policy":True,
                        "required_status_checks":[{"context":"m2-navigation","integration_id":15368}]}}
                ]).encode()
            detail={"id":42,"name":"Main","enforcement":"active"}
            if not missing:
                detail["bypass_actors"]=[] if bypass is None else bypass
            return json.dumps(detail).encode()
        return read

    def test_ruleset_protection(self):
        with patch("devpilot.lifecycle.subprocess.check_output",side_effect=self.ruleset_response()):
            result=lifecycle.protection()
        self.assertTrue(result["rulesets_readable"])
        self.assertTrue(result["bypass_verified"])
        self.assertTrue(result["strict"])
        self.assertTrue(result["pull_request_required"])
        self.assertTrue(result["deletion_blocked"])
        self.assertTrue(result["force_push_blocked"])
        self.assertEqual(result["required_checks"],["m2-navigation"])
        self.assertFalse(result["automatic_publication"])

    def test_ruleset_bypass(self):
        with patch("devpilot.lifecycle.subprocess.check_output",side_effect=self.ruleset_response([{"actor_id":1}])):
            self.assertFalse(lifecycle.protection()["bypass_verified"])

    def test_ruleset_unknown_bypass(self):
        with patch("devpilot.lifecycle.subprocess.check_output",side_effect=self.ruleset_response(missing=True)):
            self.assertFalse(lifecycle.protection()["bypass_verified"])

    def test_protection_unavailable(self):
        import subprocess
        with patch("devpilot.lifecycle.subprocess.check_output",side_effect=subprocess.CalledProcessError(1,["gh"])):
            result=lifecycle.protection()
        self.assertFalse(result["readable"])
        self.assertFalse(result["rulesets_readable"])
        self.assertFalse(result["automatic_publication"])
