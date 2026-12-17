import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from devpilot import queue, rejected_requalification as rq
from devpilot.contract_builder import canonical

class RejectedRequalificationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.new="c"*40
        self.ticket=dict(targeted_checks=["target"],global_checks=["global"])
        payload=canonical(dict(ticket=self.ticket))
        self.digest=hashlib.sha256(payload.encode()).hexdigest()
        self.policy="d"*64
        record=dict(proposal=dict(number=49,ticket_sha256=self.digest,base=self.base,repo=str(self.root),policy_sha256=self.policy),provenance={})
        parent=self.root/"automatic-contracts"/hashlib.sha256(canonical(record).encode()).hexdigest()
        parent.mkdir(parents=True,mode=0o700)
        parent.parent.chmod(0o700)
        (parent/"binding.json").write_text(canonical(record))
        (parent/"binding.json").chmod(0o600)
        with closing(queue.db_open(self.root)) as db,db:
            db.execute("INSERT INTO queue VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(49,self.digest,payload,80,"[]","rejected",self.base,str(self.root),self.run,None,str(parent/"policy.json"),self.policy,self.run))
        with closing(sqlite3.connect(self.root/"runs.sqlite3")) as db,db:
            db.execute("CREATE TABLE runs(id,status,finished_at,repo,base_sha,ticket_json)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",(self.run,"rejected","now",str(self.root),self.base,json.dumps(self.ticket)))
        self.evidence=self.root/"runs"/self.run
        self.evidence.mkdir(parents=True)
        (self.evidence/"candidate.diff").write_text("wrong")
        (self.evidence/"report.md").write_text("rejected")
        (self.evidence/"validation.json").write_text(json.dumps(dict(status="rejected",acceptance_verified=False,checks_executed=True,diff_check=True,validation_profile="local-registry",policy_sha256=self.policy,candidate_sha256=hashlib.sha256(b"wrong").hexdigest(),check_results=[dict(id="target",passed=False),dict(id="global",passed=True)])))
        for target,name,value in ((rq,"load",SimpleNamespace(digest=self.policy)),(rq.contracts,"binding",None),(rq.publisher,"remote_main",self.new),(rq.provenance,"revalidate_stale",{}),(rq.provenance,"revalidate",{}),(rq.auto_admission,"verify_origin",None),(rq.prepublication,"snapshot",(None,None))):
            p=patch.object(target,name,return_value=value)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)
    def authorize(self):
        return rq.authorize(self.root,49,self.run,self.digest)
    def test_archive_and_pending(self):
        before={p.name:p.read_bytes() for p in self.evidence.iterdir()}
        self.assertEqual(self.authorize()["status"],"pending")
        row=queue.listing(self.root)[0]
        self.assertIsNone(row["run_id"])
        self.assertIsNone(row["policy_path"])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.evidence.iterdir()})
        with closing(queue.db_open(self.root)) as db:
            self.assertEqual(db.execute("SELECT previous_run FROM rejected_requalifications").fetchone()[0],self.run)
            with self.assertRaises(ValueError):
                rq.guard(db,row)
        with self.assertRaises(ValueError):
            self.authorize()
    def test_tampered_candidate(self):
        (self.evidence/"candidate.diff").write_text("changed")
        with self.assertRaises(ValueError):
            self.authorize()
        self.assertEqual(queue.listing(self.root)[0]["status"],"rejected")
    def test_revoked_provenance(self):
        self.revalidate_stale.side_effect=ValueError("revoked")
        with self.assertRaises(ValueError):
            self.authorize()
    def test_remote_branch(self):
        self.snapshot.return_value=("f"*40,None)
        with self.assertRaises(ValueError):
            self.authorize()
    def test_same_base(self):
        self.remote_main.return_value=self.base
        with self.assertRaises(ValueError):
            self.authorize()
    def test_digest_pin(self):
        self.authorize()
        with patch.object(queue,"parse_issue",return_value=(49,"changed","{}",80,"[]")):
            queue.sync(self.root,[{}])
        self.assertEqual(queue.listing(self.root)[0]["status"],"withdrawn")
        self.assertEqual(queue.listing(self.root)[0]["digest"],self.digest)
    def test_rollback(self):
        with closing(queue.db_open(self.root)) as db,db:
            db.execute("CREATE TRIGGER interrupt_retry BEFORE UPDATE ON queue BEGIN SELECT RAISE(ABORT,'interrupt'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.authorize()
        self.assertEqual(queue.listing(self.root)[0]["status"],"rejected")
        with closing(queue.db_open(self.root)) as db,db:
            db.execute("DROP TRIGGER interrupt_retry")
        self.assertEqual(self.authorize()["status"],"pending")

    def test_archive_rechecked_before_dispatch(self):
        self.authorize()
        row=dict(queue.listing(self.root)[0],base=self.new)
        rq.verify_archive(self.root,row,{})
        (self.evidence/"report.md").write_text("tampered")
        with self.assertRaises(ValueError):
            rq.verify_archive(self.root,row,{})

    def test_manual_policy_cannot_bypass_archive(self):
        self.authorize()
        row=dict(queue.listing(self.root)[0],base=self.new,policy_path=str(self.root/"manual.json"))
        with self.assertRaises(ValueError):
            rq.auto_admission.guard(self.root,row)

    def test_old_base_cannot_be_reused(self):
        self.authorize()
        row=dict(queue.listing(self.root)[0],base=self.base)
        with self.assertRaises(ValueError):
            rq.verify_archive(self.root,row,{})

    def test_remote_publication_after_authorization(self):
        self.authorize()
        self.snapshot.return_value=("f"*40,12)
        with self.assertRaises(ValueError):
            rq.verify_archive(self.root,dict(queue.listing(self.root)[0],base=self.new),{})
