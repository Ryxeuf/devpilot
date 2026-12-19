import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from devpilot import queue, retry

class RetryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.policy="c"*64
        self.ticket={"schema_version":1,"id":"GENERIC-RETRY","profile":"local-registry",
            "objective":"fix","context_paths":["app.py"],"allowed_paths":["app.py"],
            "acceptance_criteria":["fixed"],"targeted_checks":["verify"],"global_checks":["regression"],"max_attempts":1}
        self.issue={"number":5,"state":"OPEN","labels":[{"name":queue.LABEL}],
            "body":"```devpilot\n"+json.dumps({"ticket":self.ticket,"priority":60,"depends_on":[]})+"\n```"}
        queue.sync(self.state,[self.issue])
        self.digest=queue.listing(self.state)[0]["digest"]
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='rejected',base=?,repo=?,run_id=?,reservation=?,policy_path=?,policy_sha256=?",
                (self.base,str(self.state),self.run,self.run,"policy",self.policy))
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db, db:
            db.execute("CREATE TABLE runs(id,ticket_json,repo,base_sha,status)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",(self.run,json.dumps(self.ticket),str(self.state),self.base,"rejected"))
        root=self.state/"runs"/self.run
        root.mkdir(parents=True)
        self.candidate=root/"candidate.diff"
        self.candidate.write_bytes(b"old patch")
        self.validation=root/"validation.json"
        self.validation.write_text(json.dumps({"status":"rejected","acceptance_verified":False,
            "checks_executed":True,"validation_profile":"local-registry","policy_sha256":self.policy,
            "candidate_sha256":hashlib.sha256(b"old patch").hexdigest(),
            "check_results":[{"id":"verify","passed":False},{"id":"regression","passed":True}]}))
        for name,value in [("devpilot.queue.fetch_issues",[self.issue]),("devpilot.lifecycle.remote_main",self.base),
                           ("devpilot.registry.load",SimpleNamespace(digest=self.policy,data={}))]:
            mock=patch(name,return_value=value)
            self.addCleanup(mock.stop)
            mock.start()

    def authorize(self):
        return retry.retry(self.state,5,self.run,self.digest,"Use explicit type validation.")

    def test_retry_preserves_previous(self):
        result=self.authorize()
        self.assertEqual(result["status"],"ready")
        self.assertEqual(self.candidate.read_bytes(),b"old patch")
        self.assertEqual(retry.history(self.state)[0]["previous_run"],self.run)
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT status FROM runs").fetchone()[0],"rejected")
        self.assertIsNone(queue.listing(self.state)[0]["run_id"])

    def test_retry_duplicate_blocked(self):
        self.authorize()
        with self.assertRaises(ValueError):
            self.authorize()

    def test_tampered_candidate_blocked(self):
        self.candidate.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"evidence mismatch"):
            self.authorize()
        self.assertEqual(queue.listing(self.state)[0]["status"],"rejected")

    def test_changed_remote_base_blocked(self):
        with patch("devpilot.lifecycle.remote_main",return_value="d"*40):
            with self.assertRaisesRegex(ValueError,"advanced"):
                self.authorize()

    def test_withdrawn_issue_blocked(self):
        with patch("devpilot.queue.fetch_issues",return_value=[]):
            with self.assertRaisesRegex(ValueError,"withdrawn"):
                self.authorize()

    def test_dispatch_links_new_run_and_feedback(self):
        self.authorize()
        with patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: {"status":"validated","run_id":kw["reserved_run_id"]}) as worker:
            result=queue.dispatch(self.state)
        self.assertNotEqual(result["run_id"],self.run)
        self.assertEqual(retry.history(self.state)[0]["next_run"],result["run_id"])
        self.assertEqual(worker.call_args.kwargs["retry_context"]["previous_run"],self.run)
        self.assertIn("Use explicit type validation",worker.call_args.kwargs["retry_context"]["diagnostic"])

    def test_restart_failed_requires_distinct_evidence(self):
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='failed'")
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db, db:
            db.execute("ALTER TABLE runs ADD COLUMN finished_at")
            db.execute("ALTER TABLE runs ADD COLUMN ticket_id")
            db.execute("UPDATE runs SET status='failed',finished_at='now',ticket_id=?",(self.ticket["id"],))
        with self.assertRaises(ValueError):
            self.authorize()
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            retry.restart_failed(self.state,5,self.run,self.digest)
        self.validation.unlink()
        self.candidate.unlink()
        with self.assertRaises(ValueError):
            retry.restart_failed(self.state,5,"f"*32,self.digest)
        for value in ("", "a\nb", "a"*1001, False):
            with self.assertRaises(ValueError):
                retry.restart_failed(self.state,5,self.run,self.digest,guidance=value)
        self.assertEqual(retry.restart_failed(self.state,5,self.run,self.digest,guidance="Preserve duplicates.")["status"],"ready")
        self.assertIn("Preserve duplicates.",retry.history(self.state)[0]["diagnostic"])
        self.assertEqual(json.loads(retry.history(self.state)[0]["previous_snapshot"])["status"],"failed")
        with self.assertRaises(ValueError):
            retry.restart_failed(self.state,5,self.run,self.digest)

    def test_pressure_restart_real_queue(self):
        from devpilot import memory_recovery as recovery
        policy = self.state/'automatic-contracts'/'fixture'/'policy.json'
        self.validation.unlink()
        self.candidate.unlink()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='ready',policy_path=?,run_id=NULL,reservation=NULL",(str(policy),))
        def fail(ticket,repo,base,state,*args,**kwargs):
            run = kwargs['reserved_run_id']
            (self.state/'runs'/run).mkdir()
            with closing(sqlite3.connect(self.state/'runs.sqlite3')) as db, db:
                for column in ('finished_at','ticket_id','error'):
                    db.execute('ALTER TABLE runs ADD COLUMN '+column)
                db.execute("UPDATE runs SET id=?,status='failed',finished_at='now',ticket_id=?,error=?",
                           (run,ticket['id'],recovery.STALL))
            raise RuntimeError(f'Run {run} failed: {recovery.STALL}')
        with patch('devpilot.auto_admission.guard'), patch('devpilot.admission.reason',return_value=None), \
                patch('devpilot.worker.run_once',side_effect=fail), patch('time.time',return_value=100), \
                patch('devpilot.admission.pressure',return_value=0):
            failed = queue.dispatch(self.state,adaptive=True)
            self.assertEqual(failed['status'],'failed')
            self.assertEqual(queue.dispatch(self.state)['reason'],'memory_cooldown')
            self.assertEqual(recovery.advance(self.state,automatic=True)['status'],'deferred')
            with patch('time.time',return_value=230):
                self.assertEqual(recovery.advance(self.state,automatic=True)['status'],'ready')
            self.assertIsNone(recovery.advance(self.state,automatic=True))
            self.assertEqual(retry.history(self.state)[0]['previous_run'],failed['run_id'])
