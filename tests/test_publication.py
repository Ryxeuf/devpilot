from contextlib import closing
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from devpilot.publication import prepare,classify
from devpilot.review import decide

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.repo=self.root/"repo"
        self.repo.mkdir()
        self.state=self.root/"state"
        self.id="a"*32
        self.run=self.state/"runs"/self.id
        self.run.mkdir(parents=True)
        self.git("init","-q")
        self.git("config","user.name","Test")
        self.git("config","user.email","test@example.invalid")
        self.git("remote","add","origin","https://github.com/Ryxeuf/archipel.git")
        (self.repo/"sample.py").write_text("a = 1\n")
        self.git("add",".")
        self.git("commit","-qm","base")
        self.base=self.git("rev-parse","HEAD")
        (self.repo/"sample.py").write_text("a = 2\n")
        patch=self.git("diff")+"\n"
        (self.repo/"sample.py").write_text("a = 1\n")
        (self.run/"candidate.diff").write_text(patch)
        self.digest=hashlib.sha256(patch.encode()).hexdigest()
        (self.run/"validation.json").write_text(json.dumps({"status":"validated","acceptance_verified":True,
            "candidate_sha256":self.digest,"changed_paths":["sample.py"]}))
        ticket={"schema_version":1,"id":"FIXTURE","objective":"change a","context_paths":["sample.py"],
            "allowed_paths":["sample.py"],"acceptance_criteria":["a equals 2"],"targeted_checks":["fixture"],
            "global_checks":["verify"],"max_attempts":1}
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db, db:
            db.execute("CREATE TABLE runs(id,ticket_id,status,base_sha,repo,ticket_json)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",(self.id,"FIXTURE","validated",self.base,str(self.repo),json.dumps(ticket)))

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.repo),*args],text=True).strip()

    def approve(self):
        decide(self.state,self.id,self.digest,"approved","reviewed")

    def test_prepare(self):
        self.approve()
        r=prepare(self.state,self.id)
        self.assertEqual(self.git("show",r["commit_sha"]+":sample.py"),"a = 2")
        self.assertEqual(self.git("rev-parse","HEAD"),self.base)
        self.assertEqual(self.git("status","--short"),"")
        self.assertEqual(prepare(self.state,self.id)["commit_sha"],r["commit_sha"])

    def test_pending(self):
        with self.assertRaises(ValueError):
            prepare(self.state,self.id)

    def test_tampered(self):
        self.approve()
        (self.run/"candidate.diff").write_text("tampered")
        with self.assertRaises(ValueError):
            prepare(self.state,self.id)

    def test_wrong_remote(self):
        self.approve()
        self.git("remote","set-url","origin","https://github.com/other/repo.git")
        with self.assertRaises(ValueError):
            prepare(self.state,self.id)

    def test_ci(self):
        self.assertEqual(classify({"state":"OPEN","statusCheckRollup":[]}),"no_checks")
        self.assertEqual(classify({"state":"OPEN","statusCheckRollup":[{"status":"COMPLETED","conclusion":"SUCCESS"}]}),"ci_passed")
        self.assertEqual(classify({"state":"OPEN","statusCheckRollup":[{"state":"FAILURE"}]}),"ci_failed")
        self.assertEqual(classify({"state":"OPEN","statusCheckRollup":[{"status":"IN_PROGRESS"}]}),"ci_pending")
        self.assertEqual(classify({"state":"MERGED"}),"merged")

    def generic_binding(self,approve=True):
        from devpilot.queue import db_open
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db, db:
            ticket=json.loads(db.execute("SELECT ticket_json FROM runs").fetchone()[0])
            ticket["profile"]="local-registry"
            db.execute("UPDATE runs SET ticket_json=?",(json.dumps(ticket),))
        payload=json.dumps({"ticket":ticket,"priority":10,"depends_on":[]},sort_keys=True,separators=(",",":"))
        with closing(db_open(self.state)) as db, db:
            db.execute("""INSERT INTO queue(number,digest,payload,priority,deps,status,base,repo,run_id,policy_path,policy_sha256,reservation)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (1,hashlib.sha256(payload.encode()).hexdigest(),payload,10,"[]","validated",self.base,str(self.repo),self.id,"/local/policy.json","b"*64,self.id))
        path=self.run/"validation.json"
        data=json.loads(path.read_text())
        data.update(validation_profile="local-registry",policy_sha256="b"*64,checks_executed=True,
                    check_results=[{"id":"fixture","passed":True},{"id":"verify","passed":True}])
        path.write_text(json.dumps(data))
        if approve: self.approve()

    def test_generic_publication_bound(self):
        self.generic_binding()
        self.assertEqual(prepare(self.state,self.id)["status"],"prepared")

    def test_generic_policy_mismatch(self):
        self.generic_binding()
        path=self.run/"validation.json"
        data=json.loads(path.read_text())
        data["policy_sha256"]="c"*64
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"authorization evidence mismatch"):
            prepare(self.state,self.id)

    def test_generic_failed_check(self):
        self.generic_binding()
        path=self.run/"validation.json"
        data=json.loads(path.read_text())
        data["check_results"][0]["passed"]=False
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"check evidence mismatch"):
            prepare(self.state,self.id)

    def test_generic_missing_binding(self):
        from devpilot.queue import db_open
        self.generic_binding()
        with closing(db_open(self.state)) as db, db:
            db.execute("DELETE FROM queue")
        with self.assertRaisesRegex(ValueError,"queue binding required"):
            prepare(self.state,self.id)

    def test_generic_payload_digest_mismatch(self):
        from devpilot.queue import db_open
        self.generic_binding()
        with closing(db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET digest=?",("0"*64,))
        with self.assertRaisesRegex(ValueError,"ticket digest mismatch"):
            prepare(self.state,self.id)

    def test_automatic_decision_and_tamper(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from devpilot import delivery,queue,review
        self.generic_binding(approve=False)
        with closing(sqlite3.connect(self.state/"runs.sqlite3")) as db,db:
            db.execute("ALTER TABLE runs ADD COLUMN finished_at TEXT DEFAULT 'now'")
        path=self.run/"validation.json"
        data=json.loads(path.read_text())
        data["diff_check"]=True
        binding=queue.listing(self.state)[0]
        with patch("devpilot.publisher.verify_ticket",return_value=binding), \
             patch("devpilot.registry.load",return_value=SimpleNamespace(digest="b"*64)), \
             patch("devpilot.publisher.remote_main",return_value=self.base), \
             patch("devpilot.ci.required_checks"):
            data["check_results"][0]["passed"]=False
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                delivery.approve(self.state,self.id)
            with closing(review.connect(self.state)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],0)
            data["check_results"][0]["passed"]=True
            path.write_text(json.dumps(data))
            delivery.approve(self.state,self.id)
            delivery.approve(self.state,self.id)
            with closing(review.connect(self.state)) as db:
                decision=db.execute("SELECT * FROM reviews").fetchone()
                self.assertTrue(decision["note"].startswith("Automated"))
                self.assertEqual(decision["candidate_sha256"],self.digest)

    def test_automatic_transitions(self):
        from unittest.mock import patch
        from threading import Event
        from devpilot import delivery,publication,queue
        self.generic_binding()
        row=queue.listing(self.state)[0]
        stop=Event()
        with patch("devpilot.publisher.remote_main",return_value=self.base),patch("devpilot.delivery.approve"),patch("devpilot.publisher.publish",return_value={"pr_number":3}) as publish, \
             patch("devpilot.ci.inspect") as inspect,patch("devpilot.merger.merge") as merge:
            self.assertEqual(delivery.advance(self.state,row,stop)["status"],"published")
            publish.assert_called_once_with(self.state,self.id,execute=True)
            prepare(self.state,self.id)
            with closing(publication.ledger(self.state)) as db,db:
                db.execute("UPDATE publications SET pr_number=3")
            for status in ("blocked","failed","pending"):
                inspect.return_value={"status":status}
                self.assertEqual(delivery.advance(self.state,row,stop)["status"],status)
            merge.assert_not_called()
            inspect.return_value={"status":"passed"}
            delivery.advance(self.state,row,stop)
            stop.set()
            delivery.advance(self.state,row,stop)
            merge.assert_called_once_with(self.state,self.id,execute=True)
            self.assertEqual(publish.call_count,1)
