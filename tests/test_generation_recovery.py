import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory

from devpilot import (agent_diagnostics, candidate, generation_recovery as gen,
                      memory_recovery, publisher, queue, retry)
from test_budget_recovery import RecoveryFixture

RAW=json.dumps({"type":"step_finish","part":{"reason":"length"}})


def truncated(tool="read", status="completed", marker="<tool_call>"):
    return "\n".join(map(json.dumps, [
        {"type":"step_start"},
        {"type":"tool_use","part":{"tool":tool,"state":{"status":status}}},
        {"type":"step_finish","part":{"reason":"tool-calls"}},
        {"type":"step_start"},
        {"type":"text","part":{"text":marker+" DO NOT REPLAY"}},
        {"type":"step_finish","part":{"reason":"length"}},
    ]))


class GenerationEvidence(TestCase):
    def test_issue_75_read_then_truncated_text(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for marker in ("<tool_call>", "<function=edit>"):
                raw = truncated(marker=marker)
                (root/"agent-events.jsonl").write_text(raw)
                diag = agent_diagnostics.classify(raw,0,False)
                self.assertTrue(diag["textual_tool_marker"])
                gen.validate_diagnostic(root,gen.LENGTH,diag)

    def test_marker_never_excuses_writes_or_ambiguous_steps(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for raw in (truncated("write"),truncated("edit","error"),truncated("bash"),
                        truncated(status="error"),truncated()+"\n"+RAW,
                        truncated().replace("step_start","unknown"),
                        truncated().replace('"tool": "read"', '"tool":"edit","tool":"read"')):
                (root/"agent-events.jsonl").write_text(raw)
                with self.assertRaises(ValueError):
                    gen.validate_diagnostic(root,gen.LENGTH,agent_diagnostics.classify(raw,0,False))

    def test_denies_ambiguous_evidence(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            diag=agent_diagnostics.classify(RAW,0,False)
            events=root/"agent-events.jsonl"
            events.write_text(RAW)
            gen.validate_diagnostic(root,gen.LENGTH,diag)
            for key, value in (("verified_edit",True),("textual_tool_marker",True),("exit_code",1)):
                with self.assertRaises(ValueError):
                    gen.validate_diagnostic(root,gen.LENGTH,dict(diag,**{key:value}))
            for raw in ('', 'bad', '{"type":"error"}\n'+RAW,
                        '{"type":"tool_use","part":{"tool":"edit"}}\n'+RAW):
                events.write_text(raw)
                with self.assertRaises(ValueError):
                    gen.validate_diagnostic(root,gen.LENGTH,diag)


class AutomaticRecovery(RecoveryFixture):
    def trigger_failure(self, reason=gen.LENGTH, raw=RAW):
        def stop(workspace,evidence,*args,**kwargs):
            diagnostic=(agent_diagnostics.classify(raw,0,False) if reason==gen.LENGTH else
                        dict(category="resource_pressure",reason="memory_stall",verified_edit=False))
            (evidence/"agent-diagnostic.json").write_text(json.dumps(diagnostic))
            (evidence/"agent-events.jsonl").write_text(raw)
            raise ValueError(reason)
        with patch.object(candidate,"run_agent",side_effect=stop), patch("devpilot.admission.reason",return_value=None):
            result=queue.dispatch(self.state,adaptive=True)
        self.assertEqual(result["status"],"failed",result)
        return result["run_id"]

    def test_fresh_base_and_delivery_guard(self):
        first=self.trigger_failure()
        self.advance()
        self.assertEqual(gen.advance(self.state)["status"],"pending")
        self.assert_ready()
        def fix(workspace,evidence,ticket,feedback,*args,**kwargs):
            self.assertEqual(feedback,(gen.GUIDANCE,))
            (workspace/self.f.source).write_text("def increment(n):\n    return n + 1\n")
        result=self.dispatch(fix)
        self.assertEqual(result["status"],"validated")
        self.assertNotEqual(first,result["run_id"])
        with patch.object(publisher,"fetch_issues",return_value=[self.issue]):
            publisher.verify_ticket(self.state,result["run_id"])
            (self.state/"runs"/first/"attempt-01"/"agent-events.jsonl").write_text("changed")
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,result["run_id"])

    def test_manual_recovery_after_automatic_refusal_on_previous_version(self):
        from devpilot import budget_recovery
        from contextlib import closing
        first = self.trigger_failure(raw=truncated())
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE generation_events SET consumed=1")
        self.advance()
        self.assertIsNone(gen.advance(self.state))
        result = budget_recovery.authorize(self.state,49,first,self.digest,automatic_error=gen.LENGTH)
        self.assertEqual(result["status"],"pending")
        self.assert_ready()
        def fix(workspace,evidence,ticket,feedback,*args,**kwargs):
            self.assertEqual(feedback,(gen.GUIDANCE,))
            (workspace/self.f.source).write_text("def increment(n):\n    return n + 1\n")
        result = self.dispatch(fix)
        self.assertEqual(result["status"],"validated")
        with patch.object(publisher,"fetch_issues",return_value=[self.issue]):
            publisher.verify_ticket(self.state,result["run_id"])
        with self.assertRaises(ValueError):
            budget_recovery.authorize(self.state,49,first,self.digest,automatic_error=gen.LENGTH)

    def test_same_base_retry_once(self):
        first=self.trigger_failure()
        self.assertEqual(gen.advance(self.state)["previous_run"],first)
        self.assert_ready()
        self.trigger_failure()
        self.assertIsNone(gen.advance(self.state))
        self.assertEqual(len(retry.history(self.state)),1)

    def test_changed_authorization(self):
        self.trigger_failure()
        self.remote["issue"]["lastEditedAt"]="changed"
        with self.assertRaises(ValueError):
            gen.advance(self.state)
        self.assertIsNone(gen.advance(self.state))
        self.assertEqual(self.row()["status"],"failed")

    def test_stale_pressure_after_cooldown(self):
        with patch("time.time",return_value=1000),patch("devpilot.admission.pressure",return_value=0):
            self.trigger_failure(memory_recovery.STALL)
            self.advance()
            self.assertEqual(memory_recovery.advance(self.state,automatic=True)["status"],"deferred")
            with patch("time.time",return_value=1125):
                self.assertEqual(memory_recovery.advance(self.state,automatic=True)["status"],"pending")
        self.assert_ready()
