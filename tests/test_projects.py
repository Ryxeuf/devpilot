import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from devpilot import projects

class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def add(self,slug="demo",remote="Owner/demo"):
        return projects.register(self.root,slug,remote)
    def issue(self,number=5):
        ticket={"schema_version":1,"id":"DEMO-001","profile":"local-registry",
                "objective":"Correct a calculation","context_paths":["app.py"],
                "allowed_paths":["app.py"],"acceptance_criteria":["Correct value"],
                "targeted_checks":["verify"],"global_checks":["regression"],"max_attempts":1}
        return {"number":number,"state":"OPEN","labels":[{"name":"devpilot-ready"}],
                "body":chr(96)*3+"devpilot\n"+json.dumps({"ticket":ticket,"priority":60,"depends_on":[]})+"\n"+chr(96)*3}
    def test_legacy_preserved(self):
        self.assertEqual(projects.listing(self.root)[0]["slug"],"archipel")
        self.assertFalse((self.root/"queue.sqlite3").exists())
    def test_register_idempotent(self):
        self.assertEqual(self.add(),self.add())
    def test_identity_immutable(self):
        self.add()
        with self.assertRaises(ValueError):
            self.add(remote="Owner/other")
    def test_duplicate_remote(self):
        self.add()
        with self.assertRaises(ValueError):
            self.add("other","owner/DEMO")
    def test_invalid_identity(self):
        for slug,remote in [("archipel","Owner/demo"),("../demo","Owner/demo"),("demo","Ryxeuf/archipel"),("demo","--bad/arg")]:
            with self.assertRaises(ValueError):
                self.add(slug,remote)
    def test_issue_numbers_isolated(self):
        self.add()
        self.add("other","Owner/other")
        with patch("devpilot.projects.fetch",return_value=[self.issue()]):
            projects.sync(self.root,"demo")
            projects.sync(self.root,"other")
        self.assertEqual(projects.backlog(self.root,"demo")[0]["slug"],"demo")
        self.assertEqual(projects.backlog(self.root,"other")[0]["slug"],"other")
        self.assertFalse((self.root/"queue.sqlite3").exists())
    def test_withdrawn_retained(self):
        self.add()
        with patch("devpilot.projects.fetch",side_effect=[[self.issue()],[]]):
            projects.sync(self.root,"demo")
            projects.sync(self.root,"demo")
        self.assertEqual(projects.backlog(self.root,"demo")[0]["status"],"withdrawn")
    def test_invalid_snapshot_preserved(self):
        self.add()
        with patch("devpilot.projects.fetch",side_effect=[[self.issue()],[self.issue(),self.issue()]]):
            projects.sync(self.root,"demo")
            with self.assertRaises(ValueError):
                projects.sync(self.root,"demo")
        self.assertEqual(projects.backlog(self.root,"demo")[0]["status"],"observed")
    def test_unknown_project(self):
        with self.assertRaises(ValueError):
            projects.sync(self.root,"missing")
    def test_legacy_sync_not_routed(self):
        with self.assertRaises(ValueError):
            projects.sync(self.root,"archipel")
