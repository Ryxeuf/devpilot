import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import adaptive as a, candidate, budget_recovery, queue, publisher, dashboard_views
from devpilot.adaptive_proof import restore
from test_budget_recovery import RecoveryFixture, fixture
from test_da101 import trace


def proof(reason="budget",output=1024,signature="one"):
    return dict(reason=reason,output=output,tokens=16384,seconds=900,signature=signature)


class Decisions(unittest.TestCase):
    def test_scales(self):
        self.assertEqual(a.decision(proof(),[]),2)
        self.assertEqual(a.decision(proof("length"),[]),3)
        self.assertEqual(a.decision(proof("memory"),[]),1)
        self.assertEqual(a.decision(proof(output=2048),[dict(proof(signature="two"),level=3)]),4)
        with self.assertRaisesRegex(ValueError,"stagnation"):
            a.decision(proof(),[dict(proof(),level=2)])
        with self.assertRaisesRegex(ValueError,"retry_limit"):
            a.decision(proof(),[],(3,0,0))
        for cost in ((1,200000,0),(1,0,6500)):
            with self.assertRaisesRegex(ValueError,"cumulative"):
                a.decision(proof(),[],cost)

    def test_only_host_levels(self):
        with self.assertRaises(ValueError):
            a.PlanBudget(80,100000,5000,8192)
        for level in a.LEVELS.values():
            budget=a.PlanBudget(*level)
            self.assertEqual(budget.calls*budget.output,budget.tokens)

    def test_resources(self):
        budget=a.PlanBudget(*a.LEVELS[3])
        host={"ram":{"available":14*1024**3},"swap":{"percent":10}}
        with patch.object(a.admission,"reason",return_value=None), patch.object(a.admission,"memory",return_value=host), patch.object(a.admission,"gpu",return_value=[{"temperature":74}]), patch.object(a.admission,"pressure",return_value=0):
            self.assertIsNone(a.resources(".",budget))
            host["swap"]["percent"]=31
            self.assertEqual(a.resources(".",budget),"waiting_for_headroom")
            host["swap"]["percent"]=0
            host["ram"]["available"]=11*1024**3
            self.assertEqual(a.resources(".",budget),"waiting_for_headroom")

    def test_checkpoint_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"runs"/"old"/"attempt-01"/"workspace"/"a.py"
            source.parent.mkdir(parents=True)
            source.write_text("changed")
            with self.assertRaisesRegex(ValueError,"checkpoint changed"):
                restore(root,dict(prior="old",checkpoint={"path":"a.py","sha":"bad"}),root,"a.py")
            self.assertFalse((root/"a.py").exists())

    def test_dashboard(self):
        row=dict(number=101,priority=1,status="ready",payload="{}",adaptive=dict(status="scheduled",level=3,ordinal=1))
        html=dashboard_views.board([row],dashboard_views.filters(""))
        self.assertIn("65536 tokens",html)
        self.assertIn("Reprise 1/3",html)


class Integration(RecoveryFixture):
    def setUp(self):
        cls=fixture.QualificationIntegrationTests
        original=cls.setUp
        def dual(f):
            original(f)
            f.write_source("src/view.py","x=0\n")
            f.commit()
            f.policy["editable"].append("src/view.py")
            f.payload["ticket"]["allowed_paths"].append("src/view.py")
            f.write_config()
        with patch.object(cls,"setUp",dual):
            super().setUp()
        self.enterContext(patch.object(a,"resources",return_value=None))
        self.enterContext(patch.object(publisher,"fetch_issues",return_value=[self.issue]))

    def quota(self,workspace,evidence,*args,**kwargs):
        raw="\n".join(map(json.dumps,trace([("read",self.f.source)])[:-3]))
        (evidence/"agent-events.jsonl").write_text(raw)
        (evidence/"agent-diagnostic.json").write_text(json.dumps(dict(category="budget_exhausted",verified_edit=False)))
        (evidence/"metrics.jsonl").write_text(json.dumps(dict(status="budget_refused",reasons=["calls"])))
        raise ValueError(budget_recovery.ERROR)

    def test_resume_and_tamper(self):
        result=self.dispatch(self.quota)
        self.assertEqual(result["status"],"failed",result)
        self.assertIsNone(a.advance(self.state,[self.row()]))
        a.configure(self.state,49,result["run_id"],self.digest,True)
        self.assertEqual(a.advance(self.state,[self.row()])["level"],2)
        self.assert_ready()
        def partial(workspace,evidence,ticket,feedback,budget,session):
            if evidence.name=="stage-02":
                return self.quota(workspace,evidence)
            (workspace/self.f.source).write_text("def increment(n):\n    return n + 1\n")
            raw=json.dumps(dict(type="tool_use",part=dict(tool="edit",state=dict(
                status="completed",input=dict(filePath=self.f.source)))))+"\n"+json.dumps(
                dict(type="step_finish",part=dict(reason="stop")))
            from devpilot.agent_diagnostics import classify
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(classify(raw,0,True)))
            (evidence/"metrics.jsonl").write_text("{}")
        second=self.dispatch(partial)
        self.assertEqual(second["status"],"failed",second)
        result=a.advance(self.state,[self.row()])
        self.assertEqual(result.get("level"),3,result)
        self.assert_ready()
        def finish(workspace,evidence,ticket,feedback,budget,session):
            self.assertEqual(evidence.name,"stage-02")
            self.assertIn("return n + 1",(workspace/self.f.source).read_text())
            (workspace/"src/view.py").write_text("x=1\n")
        last=self.dispatch(finish)
        self.assertEqual(last["status"],"validated",last)
        publisher.verify_ticket(self.state,last["run_id"])
        old=self.state/"runs"/second["run_id"]/"attempt-01"/"workspace"/self.f.source
        old.write_text("changed")
        with self.assertRaises(ValueError):
            publisher.verify_ticket(self.state,last["run_id"])

    def test_new_base_and_scope(self):
        first=self.dispatch(self.quota)
        a.configure(self.state,49,first["run_id"],self.digest,True)
        self.advance()
        self.assertEqual(a.advance(self.state,[self.row()])["status"],"pending")
        self.assert_ready()
        def invalid(workspace,evidence,*args,**kwargs):
            (workspace/"extra").touch()
            self.quota(workspace,evidence)
        self.dispatch(invalid)
        self.assertEqual(a.advance(self.state,[self.row()])["status"],"blocked")
        self.assertIsNone(a.advance(self.state,[self.row()]))

    def test_existing_generation_and_stage_chain(self):
        from devpilot import agent_diagnostics, stage_recovery, generation_recovery
        def truncate(workspace,evidence,*args,**kwargs):
            raw="\n".join(map(json.dumps,trace([("read",self.f.source)])))
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(agent_diagnostics.classify(raw,0,False)))
            raise ValueError(generation_recovery.LENGTH)
        with patch.object(candidate,"run_agent",side_effect=truncate),patch("devpilot.admission.reason",return_value=None):
            first=queue.dispatch(self.state,adaptive=True)
        self.assertEqual(first["status"],"failed",first)
        self.assertEqual(generation_recovery.advance(self.state)["status"],"pending")
        self.assert_ready()
        def legacy(workspace,evidence,*args,**kwargs):
            try:
                self.quota(workspace,evidence)
            finally:
                metrics=[dict(call=i,reserved=2048,status="complete") for i in range(1,5)]
                metrics.append(dict(status="budget_refused",reasons=["attempt_calls","attempt_tokens"],calls=4,reserved=8192))
                (evidence/"metrics.jsonl").write_text("\n".join(map(json.dumps,metrics)))
        second=self.dispatch(legacy)
        stage_recovery.authorize(self.state,49,second["run_id"],self.digest)
        third=self.dispatch(self.quota)
        a.configure(self.state,49,third["run_id"],self.digest,True)
        self.advance()
        plan=a.advance(self.state,[self.row()])
        self.assertEqual(plan.get("level"),3,plan)
        self.assert_ready()
        fourth=self.dispatch(self.quota)
        self.assertEqual(fourth["status"],"failed",fourth)
        self.assertEqual(a.advance(self.state,[self.row()])["reason"],"retry_limit")
