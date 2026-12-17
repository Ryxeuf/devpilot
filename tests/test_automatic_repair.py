import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from devpilot.automatic_repair import configure
from devpilot.repair_diagnostics import matches_assertion

class AutomaticRepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        (self.state / "trust").mkdir(mode=0o700)
        self.path = self.state / "trust" / "archipel-repair.json"
        self.ticket = dict(max_attempts=2, targeted_checks=["feature"], global_checks=["regression"])
        self.registry = dict(checks={"feature": {"runtime":"python3"}, "regression":{"runtime":"python3"}})
        self.permanent = SimpleNamespace(max_attempts=2)
        self.config = dict(version=1, enabled=True, assertion_checks=["feature","regression"],
                           inference=dict(calls=8,tokens=8192,seconds=600,output=1024,context=32768))
    def write(self):
        self.path.write_text(json.dumps(self.config))
        self.path.chmod(0o600)
    def apply(self):
        with patch("devpilot.contract_qualification.load_rules", return_value=({"feature": {"expected":"assertion","assertion":"missing"}}, "digest")):
            configure(self.state,self.ticket,self.registry,self.permanent)
    def test_absent_is_disabled(self):
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_explicit_opt_in(self):
        self.write()
        self.apply()
        self.assertEqual(self.registry["repair"],dict(max_attempts=2,assertion_checks=["feature"],expected_assertions={"feature":"missing"}))
        self.assertEqual(self.registry["inference"],self.config["inference"])
    def test_disabled(self):
        self.config["enabled"]=False
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_attempt_cap(self):
        self.permanent.max_attempts=1
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_unapproved(self):
        self.config["assertion_checks"]=["regression"]
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_invalid_budget(self):
        self.config["inference"]["tokens"]=1024
        self.write()
        with self.assertRaises(ValueError):
            self.apply()
    def test_public_file(self):
        self.write()
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.apply()
    def test_non_python(self):
        self.registry["checks"]["feature"]["runtime"]="node"
        self.write()
        with self.assertRaises(ValueError):
            self.apply()
    def test_exact_message(self):
        log=self.state/"log"
        log.write_text("AssertionError: missing\n")
        self.assertTrue(matches_assertion(log,"missing"))
        self.assertFalse(matches_assertion(log,"other"))

    def test_revocation_changes_policy(self):
        self.write()
        self.apply()
        self.assertIn("repair",self.registry)
        self.path.unlink()
        self.registry.pop("repair")
        self.registry.pop("inference")
        self.apply()
        self.assertNotIn("repair",self.registry)

    def test_registry_repair_loop(self):
        self.exercise_loop()

    def test_registry_budget_exhaustion(self):
        self.exercise_loop(exhaust=True)

    def test_registry_wrong_assertion(self):
        self.exercise_loop(wrong=True)

    def exercise_loop(self, exhaust=False, wrong=False):
        from devpilot.registry import Policy
        from devpilot.repair import execute
        from devpilot.budget import Budget
        self.write()
        self.apply()
        root=self.state
        wt=root/"worktree"
        wt.mkdir()
        (wt/"game.js").write_text("baseline")
        (wt/"test.py").write_text("protected")
        ticket=dict(self.ticket,allowed_paths=["game.js"])
        self.registry.update(files=["game.js","test.py"],editable=["game.js"])
        for spec in self.registry["checks"].values():
            spec.update(script="test.py",timeout=10)
        policy=Policy(self.registry,"digest")
        calls=[]
        def check(workspace,cmd,log,**kw):
            passed=log.name=="check-regression.log" or (workspace/"game.js").read_text()=="correct"
            log.write_text("OK\\n" if passed else 'Traceback (most recent call last):\\n  File "/workspace/test.py", line 1, in <module>\\nAssertionError: missing\\n'.replace("\\n","\n"))
            if wrong and not passed:
                log.write_text(log.read_text().replace("missing","unexpected"))
            return dict(passed=passed,exit_code=0 if passed else 1,timed_out=False)
        def candidate(ticket,worktree,**kw):
            calls.append(kw)
            evidence=kw["evidence"]
            workspace=evidence/"workspace"
            workspace.mkdir()
            (workspace/"game.js").write_text("correct" if len(calls)==2 else "wrong")
            (workspace/"test.py").write_text("protected")
            (evidence/"candidate.diff").write_text(str(len(calls)))
            kw["session"].reserve(1024)
            return policy.validate(ticket,worktree,workspace,{},evidence)
        with patch("devpilot.repair.run_candidate",side_effect=candidate), patch("devpilot.m2_profile.run_check",side_effect=check):
            result=execute(ticket,wt,True,lambda *a,**kw:None,policy=policy,budget=Budget(1,1024,30) if exhaust else Budget())
        if exhaust or wrong:
            self.assertEqual(result["status"],"rejected")
            self.assertEqual(len(result["attempts"]),1)
            self.assertEqual(result["automatic_repair_eligible"],not wrong)
            return
        self.assertEqual(result["status"],"validated")
        self.assertEqual(len(result["attempts"]),2)
        self.assertIn("feature",calls[1]["feedback"][0])
        self.assertEqual(result["shared_budget"]["reserved"],2048)
        self.assertEqual((root/"attempt-01/candidate.diff").read_text(),"1")
