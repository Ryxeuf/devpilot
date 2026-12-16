from contextlib import closing, ExitStack
import json
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from devpilot import prepublication as pre, publication, queue, service


class PrepublicationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.commit="c"*40
        self.branch="devpilot/"+self.run
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("INSERT INTO queue(number,digest,payload,priority,deps,status,base,repo,run_id,reservation,policy_path,policy_sha256) VALUES(1,'digest','{}',10,'[]','validated',?,'repo',?,?,'policy','approved')",(self.base,self.run,self.run))
        self.binding=queue.listing(self.state)[0]
        with closing(publication.ledger(self.state)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,status TEXT,finished_at TEXT,base_sha TEXT,ticket_json TEXT)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",(self.run,"validated","now",self.base,"{}"))
            db.execute("CREATE TABLE IF NOT EXISTS reviews(run_id TEXT PRIMARY KEY,decision TEXT)")
        path=self.state/"runs"/self.run
        path.mkdir(parents=True)
        (path/"validation.json").write_text(json.dumps(dict(diff_check=True,candidate_sha256="digest")))
        stack=ExitStack()
        self.addCleanup(stack.close)
        for name,value in (("publisher.remote_main","d"*40),("publication.checked_evidence",({},Path("repo"),b"patch",[])),("publisher.verify_ticket",self.binding),("registry.load",SimpleNamespace(digest="approved")),("publisher.verify_commit",None),("snapshot",(None,None))):
            mock=stack.enter_context(patch("devpilot.prepublication."+name,return_value=value))
            setattr(self,name.split(".")[-1],mock)

    def prepare(self):
        with closing(publication.ledger(self.state)) as db,db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,NULL,'prepared',NULL)",(self.run,self.branch,self.commit,self.base))

    def recover(self):
        return pre.recover(self.state,self.binding,threading.Event())

    def test_no_publication_persists(self):
        self.assertEqual(self.recover()["status"],"delivery_isolated")
        queue.sync(self.state,[])
        self.assertEqual(queue.listing(self.state)[0]["status"],"delivery_isolated")
        self.assertEqual(service.isolated_observations(self.state)[0]["status"],"isolated_partial")

    def test_pushed_branch(self):
        self.prepare()
        self.snapshot.return_value=(self.commit,None)
        self.assertEqual(self.recover()["status"],"delivery_isolated")
        self.verify_commit.assert_called_once()

    def test_unregistered_remote_rejected(self):
        self.snapshot.return_value=(self.commit,None)
        with self.assertRaises(ValueError):
            self.recover()
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_changed_snapshot_rejected(self):
        self.snapshot.side_effect=[(None,None),(self.commit,None)]
        with self.assertRaises(ValueError):
            self.recover()

    def test_unchanged_base(self):
        self.remote_main.return_value=self.base
        self.assertIsNone(self.recover())
        self.snapshot.assert_not_called()
