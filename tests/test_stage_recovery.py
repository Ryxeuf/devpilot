import json
from unittest.mock import patch

from devpilot import (candidate, generation_recovery as gen, stage_recovery as stage,
                      budget_recovery, queue, publisher, agent_diagnostics)
from test_budget_recovery import RecoveryFixture, fixture
from test_da101 import trace


class StageRetry(RecoveryFixture):
    def setUp(self):
        cls = fixture.QualificationIntegrationTests
        original = cls.setUp
        def dual(f):
            original(f)
            f.write_source("src/view.py", "version = 1\n")
            f.commit()
            f.policy["editable"].append("src/view.py")
            f.payload["ticket"]["allowed_paths"].append("src/view.py")
            f.write_config()
        with patch.object(cls, "setUp", dual):
            super().setUp()

    def test_scoped_recovery(self):
        def first(workspace, evidence, *args, **kwargs):
            raw = "\n".join(map(json.dumps, trace([("read",self.f.source)])))
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(agent_diagnostics.classify(raw,0,False)))
            raise ValueError(gen.LENGTH)
        with patch.object(candidate,"run_agent",side_effect=first), patch("devpilot.admission.reason",return_value=None):
            result = queue.dispatch(self.state,adaptive=True)
        self.assertEqual(result["status"],"failed",result)
        self.assertEqual(gen.advance(self.state)["status"],"pending")
        self.assert_ready()

        def stop(workspace,evidence,ticket,feedback,budget,session):
            self.assertEqual(session.attempt_call_limit,8)
            self.assertEqual(budget.tokens,32768)
            self.assertIn("At most 8 calls",ticket["objective"])
            raw = "\n".join(map(json.dumps, trace([("read",self.f.source)]*3)[:-3]))
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(dict(category="budget_exhausted",verified_edit=False)))
            metrics = [dict(call=i,reserved=2048,status="complete") for i in range(1,5)]
            metrics.append(dict(status="budget_refused", reasons=["attempt_calls","attempt_tokens"],calls=4,reserved=8192))
            (evidence/"metrics.jsonl").write_text("\n".join(map(json.dumps,metrics)))
            raise ValueError(budget_recovery.ERROR)
        result = self.dispatch(stop)
        self.assertEqual(result["status"],"failed",result)
        run = result["run_id"]
        args = (self.state,49,run,self.digest)
        attempt = self.state/"runs"/run/"attempt-01"
        log = attempt/"stage-01"/"agent-events.jsonl"
        original = log.read_text()
        log.write_text(original.replace('"read"','"edit"'))
        with self.assertRaises(ValueError):
            stage.authorize(*args)
        log.write_text(original)
        extra = attempt/"workspace"/"unexpected"
        extra.touch()
        with self.assertRaises(ValueError):
            stage.authorize(*args)
        extra.unlink()
        self.assertEqual(stage.authorize(*args)["status"],"ready")
        with self.assertRaises(ValueError):
            stage.authorize(*args)
        def fix(workspace,evidence,ticket,feedback,budget,session):
            name = ticket["allowed_paths"][0]
            text = "def increment(n):\n    return n + 1\n" if name == self.f.source else "version = 2\n"
            (workspace/name).write_text(text)
        result = self.dispatch(fix)
        self.assertEqual(result["status"],"validated",result)
        with patch.object(publisher,"fetch_issues",return_value=[self.issue]):
            publisher.verify_ticket(self.state,result["run_id"])
            log.write_text(original+"\n")
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,result["run_id"])
