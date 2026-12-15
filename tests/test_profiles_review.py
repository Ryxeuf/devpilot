from contextlib import closing
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from devpilot.budget import Budget
from devpilot.profiles import is_m2,validate_base
from devpilot.review import decide,list_runs
from devpilot import m2_profile

class ProfileTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(Budget(16,16384,900).calls,16)
        for args in [(33,32768,600),(16,8192,600),(8,8192,1201),(True,8192,600)]:
            with self.assertRaises(ValueError):
                Budget(*args)

    def test_profile(self):
        t={"id":"M2-NEW","profile":"archipel-m2","allowed_paths":[m2_profile.TARGET,m2_profile.TRACE],
           "targeted_checks":list(m2_profile.IDS),"global_checks":[]}
        self.assertTrue(is_m2(t))
        self.assertEqual(set(m2_profile.approved(t)),m2_profile.IDS)

    def test_base(self):
        t={"profile":"archipel-m2"}
        new="a"*40
        with self.assertRaises(ValueError):
            validate_base(t,None,new)
        validate_base(t,None,new,new)

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.id="a"*32
        self.run=self.root/"runs"/self.id
        self.run.mkdir(parents=True)
        (self.run/"candidate.diff").write_text("candidate")
        self.digest=hashlib.sha256(b"candidate").hexdigest()
        (self.run/"validation.json").write_text(json.dumps({"status":"validated","acceptance_verified":True,"candidate_sha256":self.digest}))
        with closing(sqlite3.connect(self.root/"runs.sqlite3")) as db, db:
            db.execute("CREATE TABLE runs(id,ticket_id,status,base_sha,started_at)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",(self.id,"T","validated","b"*40,"now"))

    def test_approval(self):
        r=decide(self.root,self.id,self.digest,"approved","reviewed")
        self.assertFalse(r["publication"])
        self.assertEqual(list_runs(self.root)[0]["review"],"approved")
        with self.assertRaises(ValueError):
            decide(self.root,self.id,self.digest,"rejected","again")

    def test_tampering(self):
        (self.run/"candidate.diff").write_text("changed")
        with self.assertRaises(ValueError):
            decide(self.root,self.id,self.digest,"approved","reviewed")

    def test_rejection(self):
        self.assertEqual(decide(self.root,self.id,self.digest,"rejected","bad")["decision"],"rejected")
