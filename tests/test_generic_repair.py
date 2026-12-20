from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from devpilot.repair import execute
from devpilot.repair_diagnostics import classify
from devpilot.budget import Budget

class GenericRepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.wt=self.root/"worktree"
        self.wt.mkdir()
        self.ticket={"id":"generic","max_attempts":3}
        self.policy=SimpleNamespace(data={"repair":{"max_attempts":2,"assertion_checks":["verify"]}})
        self.calls=[]
    def invoke(self,eligible=True,exhaust=False,policy=None,budget=None):
        def fake(ticket,worktree,**kw):
            self.calls.append(kw)
            (kw["evidence"]/"candidate.diff").write_text(str(len(self.calls)))
            if exhaust:
                kw["session"].reserve(kw["budget"].output)
            success=len(self.calls)>1
            return {"status":"validated" if success else "rejected","automatic_repair_eligible":eligible,
                    "check_results":[{"id":"verify","passed":success}]}
        with patch("devpilot.repair.run_candidate",side_effect=fake):
            return execute(self.ticket,self.wt,True,lambda *a,**kw:None,policy=policy or self.policy,
                           budget=budget or (Budget(1,1024,30) if exhaust else Budget(8,8192,60)))
    def test_protected_scenario_feedback(self):
        self.policy.data["checks"]={"verify":{"script":"test_feature.py"}}
        self.invoke()
        self.assertIn("test_feature.py"," ".join(self.calls[1]["feedback"]))

    def test_large_output_shared_reservations(self):
        result=self.invoke(exhaust=True,budget=Budget(2,8192,60,4096))
        self.assertEqual(result["shared_budget"]["reserved"],8192)
        self.assertEqual(result["shared_budget"]["calls"],2)

    def test_repair_shared_session(self):
        result=self.invoke()
        self.assertEqual(result["status"],"validated")
        self.assertEqual(len(self.calls),2)
        self.assertIs(self.calls[0]["session"],self.calls[1]["session"])
        self.assertIn("verify",self.calls[1]["feedback"][0])
        self.assertEqual((self.root/"attempt-01/candidate.diff").read_text(),"1")
    def test_unknown_stops(self):
        self.assertEqual(len(self.invoke(eligible=False)["attempts"]),1)
    def test_budget_stops(self):
        self.assertEqual(len(self.invoke(exhaust=True)["attempts"]),1)
    def test_legacy_policy_stops(self):
        self.assertEqual(len(self.invoke(policy=SimpleNamespace(data={}))["attempts"]),1)
    def test_classification(self):
        log=self.root/"check.log"
        log.write_text('Traceback (most recent call last):\n  File "/workspace/test_app.py", line 3, in <module>\nAssertionError: example\n')
        outcome={"passed":False,"exit_code":1,"timed_out":False}
        self.assertEqual(classify(outcome,log,"test_app.py",True),"assertion")
        self.assertEqual(classify(outcome,log,"other.py",True),"unknown")
        self.assertEqual(classify(outcome,log,"test_app.py",False),"unknown")
        self.assertEqual(classify(dict(outcome,timed_out=True),log,"test_app.py",True),"timeout")
        self.assertEqual(classify(dict(outcome,exit_code=2),log,"test_app.py",True),"unknown")

    def test_syntax_hint_never_replays_source(self):
        from devpilot.repair_diagnostics import feedback,syntax_hint,DUPLICATE
        log=self.root/"log"
        log.write_text("SyntaxError: Identifier 'private' has already been declared\n")
        self.assertEqual(syntax_hint(log),DUPLICATE)
        self.assertNotIn("private",syntax_hint(log))
        log.write_text("SyntaxError: arbitrary content\n")
        self.assertIsNone(syntax_hint(log))
        item=dict(id="approved",passed=False,hint="duplicate_declaration")
        self.assertIn(DUPLICATE,feedback([item])[0])
        self.assertNotIn("secret",feedback([dict(item,hint="secret")])[0])

    def test_legacy_hint_requires_approved_check(self):
        from devpilot.repair_diagnostics import duplicate_evidence
        ticket=dict(targeted_checks=["approved"],global_checks=[])
        item=dict(id="approved",category="assertion",passed=False)
        log=self.root/"check-approved.log"
        log.write_text("SyntaxError: Identifier 'private' has already been declared\n")
        validation=dict(check_results=[item])
        self.assertTrue(duplicate_evidence(self.root,validation,ticket))
        item["category"]="unknown"
        self.assertFalse(duplicate_evidence(self.root,validation,ticket))
        item.update(category="assertion",id="other",hint="duplicate_declaration")
        self.assertFalse(duplicate_evidence(self.root,validation,ticket))

    def test_partition_refusal_without_verified_candidate_does_not_unlock_repair(self):
        policy = SimpleNamespace(data={"repair": {"max_attempts": 2, "assertion_checks": ["verify"], "reserve_percent": 50}})
        events = []
        def exhausted(ticket, worktree, **kw):
            session = kw["session"]
            for _ in range(12):
                self.assertIsNotNone(session.reserve(1024))
            self.assertIsNone(session.reserve(1024))
            raise ValueError("relay refused additional inference: budget exhausted")
        with patch("devpilot.repair.run_candidate", side_effect=exhausted) as run:
            with self.assertRaisesRegex(ValueError, "budget exhausted"):
                execute(self.ticket, self.wt, True, lambda name, **details: events.append((name, details)),
                        policy=policy, budget=Budget(24,24576,900))
        run.assert_called_once()
        self.assertFalse((self.root/"attempt-02").exists())
        self.assertFalse((self.root/"validation.json").exists())
        event = next(details for name, details in events if name == "attempt_budget")
        self.assertIn("attempt_calls", event["refusal"])
