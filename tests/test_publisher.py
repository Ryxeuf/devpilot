from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from devpilot import publisher as p

class PublisherTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.commit="c"*40
        self.branch="devpilot/"+self.run
        self.row={"ticket_json":'{"profile":"local-registry"}',"base_sha":self.base,"ticket_id":"TEST"}
        self.binding={"number":2,"policy_path":"policy","policy_sha256":"d"*64}
        self.prepared={"branch":self.branch,"commit_sha":self.commit,"base_sha":self.base,"status":"prepared"}
        self.pr={"number":3,"isDraft":True}
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        def mock(name,**kw):
            return self.stack.enter_context(patch(name,**kw))
        self.approved=mock("devpilot.publisher.approved",return_value=(self.row,self.state,b"patch",["app.py"]))
        self.ticket=mock("devpilot.publisher.verify_ticket",return_value=self.binding)
        self.policy=mock("devpilot.registry.load",return_value=SimpleNamespace(digest="d"*64))
        self.main=mock("devpilot.publisher.remote_main",return_value=self.base)
        self.git=mock("devpilot.publisher.git",return_value=p.ORIGINS[0])
        self.gate=mock("devpilot.publisher.gate")
        self.prepare=mock("devpilot.publisher.prepare",return_value=self.prepared)
        self.verify=mock("devpilot.publisher.verify_commit")
        self.remote=mock("devpilot.publisher.remote_branch",return_value=None)
        self.find=mock("devpilot.publisher.find_pr",return_value=None)
        self.create=mock("devpilot.publisher.subprocess.run")
        self.observe=mock("devpilot.publisher.observe",return_value={"status":"ci_pending"})

    def test_dry_run(self):
        result=p.publish(self.state,self.run)
        self.assertTrue(result["would_push"])
        self.assertTrue(result["would_create_pr"])
        self.create.assert_not_called()
        self.observe.assert_not_called()
        self.assertEqual(self.git.call_count,1)

    def test_stale_base(self):
        self.main.return_value="e"*40
        with self.assertRaisesRegex(ValueError,"advanced"):
            p.publish(self.state,self.run,execute=True)
        self.prepare.assert_not_called()

    def test_policy_changed(self):
        self.policy.return_value=SimpleNamespace(digest="e"*64)
        with self.assertRaisesRegex(ValueError,"policy changed"):
            p.publish(self.state,self.run,execute=True)
        self.prepare.assert_not_called()

    def test_missing_protection(self):
        self.gate.side_effect=ValueError("not verified")
        with self.assertRaises(ValueError):
            p.publish(self.state,self.run,execute=True)
        self.prepare.assert_not_called()

    def test_wrong_remote(self):
        self.git.return_value="https://github.com/other/repo"
        with self.assertRaisesRegex(ValueError,"destination"):
            p.publish(self.state,self.run,execute=True)
        self.prepare.assert_not_called()

    def test_conflicting_branch(self):
        self.remote.return_value="e"*40
        with self.assertRaisesRegex(ValueError,"overwrite"):
            p.publish(self.state,self.run,execute=True)
        self.create.assert_not_called()

    def test_publish(self):
        self.remote.side_effect=[None,self.commit]
        self.find.side_effect=[None,None,self.pr]
        result=p.publish(self.state,self.run,execute=True)
        self.assertEqual(result["status"],"ci_pending")
        self.assertIn("--draft",self.create.call_args.args[0])
        args=self.create.call_args.args[0]
        self.assertEqual(args[args.index("--body")+1],"Validated local run: "+self.run+"\nCloses #2")
        self.assertIn("--force-with-lease=refs/heads/"+self.branch+":",self.git.call_args.args)
        self.observe.assert_called_once_with(self.state,self.run,3)

    def test_resume_after_push(self):
        self.remote.return_value=self.commit
        self.find.side_effect=[None,None,self.pr]
        p.publish(self.state,self.run,execute=True)
        self.assertEqual(self.git.call_count,1)
        self.create.assert_called_once()

    def test_existing_pr(self):
        self.remote.return_value=self.commit
        self.find.return_value=self.pr
        p.publish(self.state,self.run,execute=True)
        self.create.assert_not_called()
        self.observe.assert_called_once()

class ProtectionGateTests(unittest.TestCase):
    def test_gate_requires_integration(self):
        policy={k:True for k in ("rulesets_readable","bypass_verified","strict","pull_request_required","deletion_blocked","force_push_blocked")}
        with patch("devpilot.publisher.protection",return_value=dict(policy,ruleset_checks=[{"context":p.CHECK,"integration_id":1}])):
            with self.assertRaisesRegex(ValueError,"GitHub Actions"):
                p.gate()
        with patch("devpilot.publisher.protection",return_value=dict(policy,ruleset_checks=[{"context":p.CHECK,"integration_id":p.INTEGRATION}])):
            self.assertTrue(p.gate()["strict"])
