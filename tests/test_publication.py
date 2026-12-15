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
