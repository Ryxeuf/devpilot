import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from devpilot import candidate, generation_recovery as gen, queue, registry, agent_diagnostics
from devpilot.budget import Budget
from devpilot.streaming import Session
from test_budget_recovery import RecoveryFixture
from test_generation_recovery import truncated


def interrupted(name):
    parts = [json.loads(line) for line in truncated("edit").splitlines()]
    parts[1]["part"]["state"]["input"] = {"filePath": "/workspace/"+name}
    return "\n".join(map(json.dumps, parts))


class DA10(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workspace = self.root/"workspace"
        self.workspace.mkdir()
        self.ticket = {"allowed_paths":["a.py","b.py"],"objective":"two edits"}
        for path in self.ticket["allowed_paths"]:
            (self.workspace/path).write_text("base")

    def test_scoped_steps(self):
        session = Session(8,16384,900)
        seen = []
        def agent(workspace, evidence, ticket, feedback, budget, session):
            seen.append((ticket["allowed_paths"], session.attempt_call_limit))
            self.assertIsNotNone(session.reserve(budget.output))
            (workspace/ticket["allowed_paths"][0]).write_text("edit")
        with patch.object(candidate,"run_agent",side_effect=agent):
            candidate.staged_edit(self.workspace,self.root,self.ticket,(),Budget(8,16384,900,2048),session)
        self.assertEqual(seen, [(["a.py"],4),(["b.py"],8)])
        self.assertEqual(session.reserved,4096)

    def test_wrong_stage(self):
        def wrong(*args, **kwargs):
            (self.workspace/"b.py").write_text("edit")
        with patch.object(candidate,"run_agent",side_effect=wrong) as run:
            with self.assertRaisesRegex(ValueError,"unauthorized"):
                candidate.staged_edit(self.workspace,self.root,self.ticket,(),Budget(),None)
            run.assert_called_once()

    def test_delta(self):
        with self.assertRaisesRegex(ValueError,'added.*extra.*removed.*missing'):
            candidate.changes({"missing":1},{"extra":2},set())

    def test_outcome(self):
        with closing(queue.db_open(self.root)) as db, db:
            gen.schema(db)
            db.execute("INSERT INTO generation_events VALUES(98,'old','d',1)")
        self.assertEqual(gen.report(self.root)[0]["status"],"unknown")
        gen.record_outcome(self.root,{"run_id":"old"},"refused","x"*999)
        self.assertEqual(len(gen.report(self.root)[0]["reason"]),300)

    def test_partial(self):
        attempt = self.root/"attempt-01"
        attempt.mkdir()
        self.workspace.rename(self.root/"worktree")
        import shutil
        shutil.copytree(self.root/"worktree",attempt/"workspace")
        (attempt/"workspace"/"a.py").write_text("partial")
        policy = registry.Policy({"files":["a.py","b.py"]},"sha")
        row = dict(payload=json.dumps(dict(ticket=self.ticket)),policy_path="",repo="",base="",policy_sha256="sha")
        def verify(name="a.py"):
            raw = interrupted(name)
            (attempt/"agent-events.jsonl").write_text(raw)
            return gen.verify_partial(attempt,agent_diagnostics.classify(raw,0,True),row)
        with patch.object(registry,"load",return_value=policy):
            self.assertEqual(len(verify()),64)
            for path in ("b.py","../bad","bad.py"):
                with self.assertRaises(ValueError):
                    verify(path)
            (attempt/"workspace"/"unexpected").touch()
            with self.assertRaises(ValueError):
                verify()


class PartialRecovery(RecoveryFixture):
    def test_restart_clean_and_detect_tamper(self):
        def stop(workspace,evidence,*args,**kwargs):
            raw = interrupted(self.f.source)
            (workspace/self.f.source).write_text("incomplete")
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(agent_diagnostics.classify(raw,0,True)))
            raise ValueError(gen.LENGTH)
        with patch.object(candidate,"run_agent",side_effect=stop), patch("devpilot.admission.reason",return_value=None):
            first = queue.dispatch(self.state,adaptive=True)
        self.assertEqual(first["status"],"failed")
        self.assertEqual(gen.advance(self.state)["status"],"pending")
        self.assertEqual(gen.report(self.state)[0]["status"],"authorized")
        self.assert_ready()
        def fix(workspace,*args,**kwargs):
            self.assertNotEqual((workspace/self.f.source).read_text(),"incomplete")
            (workspace/self.f.source).write_text("def increment(n):\n    return n + 1\n")
        result = self.dispatch(fix)
        self.assertEqual(result["status"],"validated")
        from devpilot import publisher
        self.enterContext(patch.object(publisher,"fetch_issues",return_value=[self.issue]))
        publisher.verify_ticket(self.state,result["run_id"])
        old = self.state/"runs"/first["run_id"]/"attempt-01"/"workspace"
        (old/self.f.source).write_text("changed")
        with self.assertRaises(ValueError):
            publisher.verify_ticket(self.state,result["run_id"])
