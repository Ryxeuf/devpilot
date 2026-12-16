from contextlib import closing
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import queue

class QueueTests(unittest.TestCase):
    def simulate_failure(self, **changes):
        import sqlite3
        issues=[self.issue()]
        queue.sync(self.state,issues)
        self.ready()

        def fail(*args, reserved_run_id, **kwargs):
            fields=dict(id=reserved_run_id, ticket_id=self.ticket["id"],
                        ticket_json=json.dumps(self.ticket), repo="repo",
                        base_sha="base", status="failed", finished_at="now")
            fields.update(changes)
            with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db, db:
                db.execute("CREATE TABLE runs(id,ticket_id,ticket_json,repo,base_sha,status,finished_at)")
                db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)",tuple(fields.values()))
            raise ValueError("agent failed")

        with patch("devpilot.queue.fetch_issues",return_value=issues), patch("devpilot.worker.run_once",side_effect=fail):
            return queue.drain(self.state)

    def test_terminal_failure_stops_drain_with_evidence(self):
        result=self.simulate_failure()
        self.assertEqual(result["status"],"failed")
        row=queue.listing(self.state)[0]
        self.assertEqual(row["status"],"failed")
        self.assertEqual(row["run_id"],result["results"][0]["run_id"])
        self.assertEqual(row["error"],"agent failed")

    def test_ambiguous_failure_requires_recovery(self):
        for key,value in dict(id="other",ticket_id="other",ticket_json="{}",repo="other",
                              base_sha="other",status="validated",finished_at=None).items():
            with self.subTest(key=key):
                self.state=Path(self.tmp.name)/key
                with self.assertRaisesRegex(ValueError,"agent failed"):
                    self.simulate_failure(**{key:value})
                self.assertEqual(queue.listing(self.state)[0]["status"],"running")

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
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: {"status":"validated","run_id":kw["reserved_run_id"]}) as run:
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

    def test_drain_order(self):
        issues=[self.issue(1,10),self.issue(2,20)]
        queue.sync(self.state,issues)
        self.ready()
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: {"status":"validated","run_id":kw["reserved_run_id"]}):
            result=queue.drain(self.state)
        self.assertEqual(result["status"],"idle")
        self.assertEqual([x["number"] for x in result["results"]],[2,1])

    def test_drain_stops_rejected(self):
        issues=[self.issue(1),self.issue(2)]
        queue.sync(self.state,issues)
        self.ready()
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: {"status":"rejected","run_id":kw["reserved_run_id"]}):
            self.assertEqual(queue.drain(self.state)["status"],"rejected")
        self.assertEqual({x["status"] for x in queue.listing(self.state)},{"ready","rejected"})

    def test_interrupted_reservation(self):
        issues=[self.issue()]
        queue.sync(self.state,issues)
        self.ready()
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.worker.run_once",side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                queue.dispatch(self.state)
        self.assertEqual(queue.listing(self.state)[0]["status"],"running")
        self.assertEqual(queue.recover(self.state,1)["status"],"reauthorize")
        self.assertEqual(queue.listing(self.state)[0]["status"],"pending")

    def generic_ticket(self):
        self.ticket.update(id="GENERIC-1",profile="local-registry",allowed_paths=["app.py"],targeted_checks=["verify"],global_checks=["verify"])

    def test_generic_ingest(self):
        self.generic_ticket()
        self.assertFalse(queue.sync(self.state,[self.issue()])["errors"])
        self.assertEqual(queue.listing(self.state)[0]["status"],"pending")

    def test_generic_policy_revoked(self):
        self.generic_ticket()
        issues=[self.issue()]
        queue.sync(self.state,issues)
        self.ready()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET policy_path='policy',policy_sha256='old'")
        from types import SimpleNamespace
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.lifecycle.remote_main",return_value="base"),patch("devpilot.registry.load",return_value=SimpleNamespace(digest="new")),patch("devpilot.worker.run_once") as run:
            self.assertEqual(queue.dispatch(self.state)["status"],"reauthorize")
            run.assert_not_called()

    def test_generic_dispatch_policy_bound(self):
        self.generic_ticket()
        issues=[self.issue()]
        queue.sync(self.state,issues)
        self.ready()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET policy_path='policy',policy_sha256='approved'")
        from types import SimpleNamespace
        with patch("devpilot.queue.fetch_issues",return_value=issues),patch("devpilot.lifecycle.remote_main",return_value="base"),patch("devpilot.registry.load",return_value=SimpleNamespace(digest="approved",data={"inference":dict(calls=8,tokens=32768,seconds=900,output=4096,context=32768)})),patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: {"status":"validated","run_id":kw["reserved_run_id"]}) as run:
            self.assertEqual(queue.dispatch(self.state)["status"],"validated")
            self.assertEqual(run.call_args.kwargs["expected_policy_sha256"],"approved")
            self.assertEqual(run.call_args.kwargs["budget"].output,4096)

    def test_adaptive_deferral_does_not_reserve(self):
        self.generic_ticket()
        issues=[self.issue()]
        queue.sync(self.state,issues)
        self.ready()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET policy_path='policy',policy_sha256='approved'")
        from types import SimpleNamespace
        with patch("devpilot.queue.fetch_issues",return_value=issues), \
             patch("devpilot.lifecycle.remote_main",return_value="base"), \
             patch("devpilot.registry.load",return_value=SimpleNamespace(digest="approved",data={})), \
             patch("devpilot.admission.reason",return_value="gpu_busy"),patch("devpilot.worker.run_once") as worker:
            self.assertEqual(queue.dispatch(self.state,adaptive=True)["status"],"deferred")
            worker.assert_not_called()
            row=queue.listing(self.state)[0]
            self.assertEqual(row["status"],"ready")
            self.assertIsNone(row["reservation"])

    def test_pinned_authorization_checks_digest_before_ready(self):
        from types import SimpleNamespace
        self.generic_ticket()
        queue.sync(self.state,[self.issue()])
        digest=queue.listing(self.state)[0]["digest"]
        base="a"*40
        with patch("devpilot.worker.git",side_effect=[base,str(self.state),base,str(self.state)]), \
             patch("devpilot.registry.load",return_value=SimpleNamespace(digest="b"*64)):
            with self.assertRaisesRegex(ValueError,"differs from local"):
                queue.authorize(self.state,1,digest,self.state,base,"policy",expected_policy="c"*64)
            self.assertEqual(queue.listing(self.state)[0]["status"],"pending")
            queue.authorize(self.state,1,digest,self.state,base,"policy",expected_policy="b"*64)
            self.assertEqual(queue.listing(self.state)[0]["status"],"ready")
