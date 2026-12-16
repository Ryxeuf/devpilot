import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from devpilot import queue, publication, prepublication, requalification as rq


class RequalificationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.stop=threading.Event()
        self.base="a"*40
        self.new="b"*40
        self.run="c"*32
        self.seed(self.run)
        for target, name, value in ((rq.contracts,"binding",None),(rq.publisher,"remote_main",self.new),
                                    (rq.auto_admission,"guard",None),(rq.prepublication,"snapshot",(None,None))):
            p=patch.object(target,name,return_value=value)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)

    def seed(self,run,ref=None,number=None):
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("DELETE FROM queue")
            db.execute("""INSERT INTO queue(number,digest,payload,priority,deps,status,base,repo,run_id,error,policy_path,policy_sha256,reservation)
                VALUES(1,'digest','{}',80,'[]','delivery_isolated',?,?,?,?,?,?,?)""",
                (self.base,str(self.state/"repo"),run,"stale_base before publication",str(self.state/"automatic-contracts"/"key"/"policy.json"),"d"*64,run))
        e=dict(run_id=run,base=self.base,repo=str(self.state/"repo"),branch="devpilot/"+run,ref=ref,pr_number=number)
        with closing(publication.ledger(self.state)) as db,db:
            prepublication.tables(db)
            db.execute("INSERT INTO prepublication_isolation VALUES(?,?)",(run,json.dumps(e)))

    def advance(self):
        return rq.advance(self.state,queue.listing(self.state),self.stop)

    def test_persistent_limit_and_old_binding_removed(self):
        for run in (self.run,"e"*32):
            if run!=self.run:
                self.seed(run)
            self.assertEqual(self.advance()["status"],"requalification_pending")
            row=queue.listing(self.state)[0]
            self.assertEqual(row["status"],"pending")
            for key in ("run_id","reservation","base","policy_path","policy_sha256"):
                self.assertIsNone(row[key])
            self.assertIsNone(self.advance())
        self.seed("f"*32)
        self.assertIsNone(self.advance())
        self.assertEqual(rq.archived(self.state),{self.run,"e"*32})
        self.assertEqual(queue.listing(self.state)[0]["status"],"delivery_isolated")

    def test_revocation_and_remote_race(self):
        self.guard.side_effect=ValueError("revoked")
        with self.assertRaises(ValueError):
            self.advance()
        self.guard.side_effect=None
        self.snapshot.return_value=("f"*40,None)
        with self.assertRaises(ValueError):
            self.advance()
        self.assertEqual(rq.archived(self.state),set())
        self.assertEqual(queue.listing(self.state)[0]["status"],"delivery_isolated")

    def test_published_candidate_not_requeued(self):
        self.seed("e"*32,ref="f"*40,number=7)
        with self.assertRaises(ValueError):
            self.advance()

    def test_closed_remote_pr_requalification(self):
        self.seed("e"*32,ref="f"*40,number=7)
        with closing(publication.ledger(self.state)) as db,db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,7,'closed',NULL)",("e"*32,"devpilot/"+"e"*32,"f"*40,self.base))
        self.snapshot.return_value=("f"*40,7)
        pr=dict(number=7,head=dict(sha="f"*40,ref="devpilot/"+"e"*32,repo=dict(full_name=queue.REPO)),base=dict(ref="main",repo=dict(full_name=queue.REPO)),merged=False,state="open")
        with patch.object(rq.ci,"api",return_value=pr):
            def close(*args,**kwargs):
                with closing(publication.ledger(self.state)) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM retirement_intents").fetchone()[0],1)
                pr["state"]="closed"
                raise TimeoutError("response lost after closure")
            with patch.object(rq.subprocess,"run",side_effect=close) as command:
                with self.assertRaises(TimeoutError):
                    self.advance()
                self.assertEqual(queue.listing(self.state)[0]["status"],"delivery_isolated")
                self.assertEqual(self.advance()["status"],"requalification_pending")
                self.assertEqual(command.call_count,1)
        self.assertEqual(rq.archived(self.state),{"e"*32})

    def test_digest_pinned_after_requeue(self):
        self.advance()
        with patch.object(queue,"parse_issue",return_value=(1,"changed","{}",80,"[]")):
            queue.sync(self.state,[{}])
        self.assertEqual(queue.listing(self.state)[0]["status"],"withdrawn")
        self.assertEqual(queue.listing(self.state)[0]["digest"],"digest")

    def test_concurrent_publication_lock(self):
        import fcntl
        with (self.state/"publication.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.advance()
        self.assertEqual(rq.archived(self.state),set())

    def test_archives_do_not_exhaust_active_cap(self):
        from devpilot import service
        for i in range(12):
            run=format(i+1,"032x")
            self.seed(run)
            with closing(queue.db_open(self.state)) as db,db:
                db.execute("UPDATE queue SET number=?",(i+1,))
            self.advance()
        self.assertEqual(len(service.isolated_observations(self.state,limit=1)),12)

    def test_transaction_rollback(self):
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("CREATE TRIGGER interrupt_requeue BEFORE UPDATE ON queue BEGIN SELECT RAISE(ABORT,'interrupted'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.advance()
        self.assertEqual(rq.archived(self.state),set())
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("DROP TRIGGER interrupt_requeue")
        self.assertEqual(self.advance()["status"],"requalification_pending")

    def test_stop_and_ci_failure(self):
        self.stop.set()
        self.assertIsNone(self.advance())
        self.stop.clear()
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("UPDATE queue SET error='Delivery failed; isolated PR #7'")
        self.assertIsNone(self.advance())
        self.guard.assert_not_called()
