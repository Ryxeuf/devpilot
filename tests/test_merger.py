from contextlib import closing, ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from devpilot import merger
from devpilot.publication import ledger
from devpilot import merge_intent

class MergerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.commit="c"*40
        self.row={"base_sha":self.base,"approved_digest":"d"*64,"ticket_json":'{"profile":"local-registry"}'}
        self.pr={"number":6,"state":"open","merged":False,"draft":True,"mergeable":True,"mergeable_state":"clean",
                 "head":{"sha":self.commit,"ref":"devpilot/"+self.run,"repo":{"full_name":merger.REPO}},
                 "base":{"sha":self.base,"ref":"main","repo":{"full_name":merger.REPO}}}
        with closing(ledger(self.state)) as db,db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,6,'ci_passed',NULL)",
                       (self.run,"devpilot/"+self.run,self.commit,self.base))
        stack=ExitStack()
        self.addCleanup(stack.close)
        def mock(name,**kw):
            return stack.enter_context(patch("devpilot.merger."+name,**kw))
        self.approved=mock("approved",return_value=(self.row,self.state,b"patch",[]))
        self.verify=mock("verify_commit")
        self.ticket=mock("verify_ticket",return_value={"policy_path":"policy","policy_sha256":"e"*64})
        self.load=mock("load",return_value=SimpleNamespace(digest="e"*64))
        self.api=mock("api",return_value=self.pr)
        self.ci=mock("inspect",return_value={"status":"passed","commit":self.commit,"pr_number":6})
        self.main=mock("remote_main",return_value=self.base)
        self.command=mock("subprocess.run")
        self.reconcile=mock("reconcile",return_value={"status":"merged","queue_done":True,"merge_commit":"f"*40})
    def test_dry_run(self):
        result=merger.merge(self.state,self.run)
        self.assertTrue(result["would_merge"])
        self.assertTrue(result["would_mark_ready"])
        self.command.assert_not_called()
        self.reconcile.assert_not_called()
    def test_failed_ci(self):
        self.ci.return_value["status"]="failed"
        with self.assertRaisesRegex(ValueError,"CI not passed"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
    def test_stale_base(self):
        self.main.return_value="a"*40
        with self.assertRaisesRegex(ValueError,"base advanced"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
    def test_wrong_head(self):
        self.pr["head"]["sha"]="a"*40
        with self.assertRaisesRegex(ValueError,"identity"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
    def test_policy_changed(self):
        self.load.return_value=SimpleNamespace(digest="a"*64)
        with self.assertRaisesRegex(ValueError,"policy changed"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
    def test_draft_to_merge(self):
        def command(argv,**kw):
            if argv[2]=="ready":
                self.pr["draft"]=False
            elif argv[2]=="merge":
                with closing(ledger(self.state)) as db:
                    merge_intent.require(self.state,dict(db.execute("SELECT * FROM publications").fetchone()))
        self.command.side_effect=command
        result=merger.merge(self.state,self.run,execute=True)
        self.assertEqual(result["status"],"merged")
        self.assertEqual(self.command.call_count,2)
        argv=self.command.call_args.args[0]
        self.assertIn("--match-head-commit",argv)
        self.assertIn(self.commit,argv)
        self.assertNotIn("--admin",argv)
        self.assertNotIn("--auto",argv)
        self.assertEqual(self.ci.call_count,2)
        self.reconcile.assert_called_once_with(self.state,self.run,6)
    def test_recheck_blocks_after_ready(self):
        self.command.side_effect=lambda *a,**kw:self.pr.update(draft=False)
        self.ci.side_effect=[self.ci.return_value,{"status":"pending","commit":self.commit,"pr_number":6}]
        with self.assertRaisesRegex(ValueError,"CI not passed"):
            merger.merge(self.state,self.run,execute=True)
        self.assertEqual(self.command.call_count,1)
        self.reconcile.assert_not_called()
    def test_existing_merge_reconciles(self):
        self.pr.update(merged=True,state="closed")
        self.assertEqual(merger.merge(self.state,self.run)["status"],"already_merged")
        with self.assertRaisesRegex(ValueError,"lacks trusted merge intent"):
            merger.merge(self.state,self.run,execute=True)
        self.reconcile.assert_not_called()
        with closing(ledger(self.state)) as db:
            merge_intent.record(self.state,dict(db.execute("SELECT * FROM publications").fetchone()))
        self.assertEqual(merger.merge(self.state,self.run,execute=True)["status"],"already_merged")
        self.command.assert_not_called()
        self.reconcile.assert_called_once()
    def test_unclean_merge_state(self):
        self.pr.update(draft=False,mergeable_state="blocked")
        with self.assertRaisesRegex(ValueError,"not clean"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
    def test_closed_pr(self):
        self.pr.update(state="closed")
        with self.assertRaisesRegex(ValueError,"not open"):
            merger.merge(self.state,self.run,execute=True)
        self.command.assert_not_called()
