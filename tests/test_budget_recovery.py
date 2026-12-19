"""Integration with real Git, SQLite, admission, worker and sandbox checks.

Only GitHub observations and the nondeterministic OpenCode model are replaced.
The two historical runs are produced through the actual dispatch path.
"""
from contextlib import closing, ExitStack
import fcntl
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from devpilot import (auto_admission, budget_recovery as recovery, candidate,
                      contract_builder, lifecycle, provenance, publisher, queue,
                      rejected_requalification, retry)
import test_contract_qualification_integration as fixture


class BudgetEvidenceTests(unittest.TestCase):
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            attempt = root/"attempt-01"
            attempt.mkdir(mode=0o700)
            (attempt/"metrics.jsonl").symlink_to("/dev/null")
            with self.assertRaises((ValueError, OSError)):
                recovery.manifest(root)

    def test_last_attempt_must_be_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"events.jsonl").write_text("{}")
            for n in (1, 2):
                attempt = root/f"attempt-{n:02d}"
                attempt.mkdir(mode=0o700)
                if n == 1:
                    (attempt/"agent-diagnostic.json").write_text(json.dumps(
                        {"category": "budget_exhausted", "verified_edit": False}))
            with self.assertRaises((ValueError, OSError)):
                recovery.manifest(root)


@unittest.skipUnless(shutil.which("git") and shutil.which("bwrap"), "Git and Bubblewrap required")
class RecoveryFixture(unittest.TestCase):
    def setUp(self):
        f = fixture.QualificationIntegrationTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.f = f
        self.state = f.state
        f.git("remote", "add", "origin", publisher.ORIGINS[0])
        self.private("archipel-identity.json", {"version": 1, "repository_id": "repo-node",
                                                "authors": {"Ryxeuf": "owner-node"}})
        self.issue = {"number": 49, "state": "OPEN", "labels": [{"name": queue.LABEL}],
                      "body": chr(96)*3+"devpilot\n"+json.dumps(f.payload)+"\n"+chr(96)*3}
        self.remote = {"id": "repo-node", "nameWithOwner": "Ryxeuf/archipel",
                       "defaultBranchRef": {"name": "main", "target": {"oid": f.base}},
                       "issue": dict(self.issue, id="issue-node", lastEditedAt=None,
                                     includesCreatedEdit=False, authorAssociation="OWNER",
                                     author={"login": "Ryxeuf", "id": "owner-node"},
                                     labels={"totalCount": 1, "nodes": self.issue["labels"],
                                             "pageInfo": {"hasNextPage": False}})}
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(provenance, "fetch", side_effect=lambda n: self.remote))
        stack.enter_context(patch.object(queue, "fetch_issues", return_value=[self.issue]))
        for module in (publisher, lifecycle):
            stack.enter_context(patch.object(module, "remote_main", side_effect=lambda: self.f.base))
        # Fetch is the only Git network operation; origin/base verification remains real.
        def refresh(repo, base):
            auto_admission.verify_origin(repo)
            contract_builder.verify_base(repo, base)
        stack.enter_context(patch.object(auto_admission, "refresh_base", side_effect=refresh))
        self.snapshot = stack.enter_context(patch.object(recovery.prepublication, "snapshot", return_value=(None, None)))
        queue.sync(self.state, [self.issue])
        self.digest = self.row()["digest"]
        self.assert_ready()
    def private(self, name, obj):
        path = self.f.trust/name
        path.write_text(json.dumps(obj))
        path.chmod(0o600)

    def opt_in(self, renewed):
        budget = recovery.TARGET if renewed else dict(recovery.TARGET, calls=8, tokens=8192, seconds=600)
        config = {"version": 1, "enabled": True, "assertion_checks": ["feature"], "inference": budget}
        if renewed:
            config["reserve_percent"] = 50
        self.private("archipel-repair.json", config)

    def advance(self):
        self.f.write_source("README.md", "advance "+self.f.base+"\n")
        self.f.commit()
        self.remote["defaultBranchRef"]["target"]["oid"] = self.f.base

    def row(self):
        return queue.listing(self.state)[0]

    def admit(self):
        return auto_admission.admit(self.state, queue.listing(self.state), threading.Event())

    def assert_ready(self):
        result = self.admit()
        self.assertEqual(result["status"], "ready", result)

    def dispatch(self, agent):
        with patch.object(candidate, "run_agent", side_effect=agent):
            return queue.dispatch(self.state)

    def reject(self, workspace, evidence, ticket, feedback, budget, **kwargs):
        (workspace/self.f.source).write_text("def increment(n):\n    return n\n")

    def exhaust(self, workspace, evidence, ticket, feedback, budget, *, session):
        calls = 7 if evidence.name == "attempt-01" else 1
        for _ in range(calls):
            self.assertIsNotNone(session.reserve(budget.output))
        (evidence/"metrics.jsonl").write_text('{"reserved":1024}\n'*calls)
        if evidence.name == "attempt-01":
            self.reject(workspace, evidence, ticket, feedback, budget)
        else:
            self.assertIsNone(session.reserve(budget.output))
            (evidence/"agent-diagnostic.json").write_text(json.dumps(
                {"category": "budget_exhausted", "verified_edit": False}))
            (evidence/"agent-events.jsonl").write_text("UNTRUSTED LOG: do not replay me")
            raise ValueError(recovery.ERROR)

    def evidence(self, run):
        directory = self.state/"runs"/run
        # Worktree/workspace contents excluded: evidence bytes and paths retained.
        return {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob("*")
                if p.is_file() and not any(part in ("worktree", "workspace") for part in p.relative_to(directory).parts)}

class BudgetRecoveryIntegrationTests(RecoveryFixture):
    def setUp(self):
        super().setUp()
        self.first = self.dispatch(self.reject)["run_id"]
        self.assertEqual(self.row()["status"], "rejected")

        self.advance()
        self.opt_in(False)
        rejected_requalification.authorize(self.state, 49, self.first, self.digest)
        self.assert_ready()
        self.previous = self.dispatch(self.exhaust)["run_id"]
        self.old = self.row()
        self.assertEqual(self.old["status"], "failed")
        self.assertEqual(self.old["error"], f"Run {self.previous} failed: {recovery.ERROR}")
        self.opt_in(True)
        self.archives = {run: self.evidence(run) for run in (self.first, self.previous)}

    def authorize(self, **kw):
        return recovery.authorize(self.state, 49, self.previous, self.digest, **kw)

    def assert_archives(self):
        for run, before in self.archives.items():
            self.assertEqual(before, self.evidence(run))

    def test_end_to_end_new_base_repair_and_publication_guard(self):
        self.advance()
        result = self.authorize(guidance="Check both the named and manual branches.")
        self.assertEqual(result["status"], "pending")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(self.row()["base"], None)
        self.assert_ready()
        bound = self.row()
        self.assertEqual(bound["base"], self.f.base)
        self.assertEqual(bound["policy_sha256"], result["policy_sha256"])
        self.assertNotEqual(bound["policy_sha256"], self.old["policy_sha256"])
        history = retry.history(self.state)[0]
        self.assertIsNone(history["next_run"])

        def repair_agent(workspace, evidence, ticket, feedback, budget, *, session):
            self.assertEqual(budget.calls, 24)
            self.assertEqual(budget.tokens, 24576)
            self.assertEqual(budget.seconds, 900)
            self.assertNotIn("UNTRUSTED LOG", repr(feedback))
            self.assertIn("named and manual", repr(feedback))
            self.assertEqual((workspace/self.f.source).read_text(), "def increment(n):\n    return n - 1\n")
            if evidence.name == "attempt-01":
                self.assertEqual(session.attempt_call_limit, 12)
                for _ in range(12):
                    self.assertIsNotNone(session.reserve(1024))
                self.reject(workspace, evidence, ticket, feedback, budget)
            else:
                self.assertEqual(session.attempt_call_limit, 24)
                self.assertIn("Trusted check feature", repr(feedback))
                for _ in range(12):
                    self.assertIsNotNone(session.reserve(1024))
                (workspace/self.f.source).write_text("def increment(n):\n    return n + 1\n")

        run = self.dispatch(repair_agent)
        self.assertEqual(run["status"], "validated")
        self.assertEqual(run["attempts"], 2)
        self.assertNotIn(run["run_id"], (self.first, self.previous))
        self.assertTrue(run["acceptance_verified"])
        self.assertEqual(retry.history(self.state)[0]["next_run"], run["run_id"])
        validation = json.loads((self.state/"runs"/run["run_id"]/"validation.json").read_text())
        self.assertEqual(validation["shared_budget"]["calls"], 24)
        self.assertTrue(all(c["passed"] for c in validation["check_results"]))
        with patch.object(publisher, "fetch_issues", return_value=[self.issue]):
            self.assertEqual(publisher.verify_ticket(self.state, run["run_id"])["number"], 49)
        self.assert_archives()
        self.assertEqual(self.f.git("status", "--short"), "")
        with self.assertRaises(ValueError):
            self.authorize()
        # A consumed authorization cannot dispatch again, even if a reservation
        # was manually reset to ready after an interrupted recovery.
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='ready',run_id=NULL,reservation=NULL")
        self.assertEqual(self.dispatch(repair_agent)["status"], "reauthorize")
        self.assertEqual(self.admit()["status"], "admission_blocked")

    def test_same_base_and_manual_bypass(self):
        self.assertEqual(self.authorize()["base"], self.old["base"])
        with self.assertRaises(ValueError):
            queue.authorize(self.state, 49, self.digest, self.f.repo, self.old["base"], self.old["policy_path"])
        self.assertEqual(self.row()["status"], "pending")
        self.assert_ready()
        self.assert_archives()

    def test_old_proofs_and_prior_archive_rechecked(self):
        self.authorize()
        self.assert_ready()
        (self.state/"runs"/self.first/"report.md").write_text("tampered")
        self.assertEqual(self.dispatch(self.reject)["status"], "reauthorize")
        self.assertEqual(self.row()["status"], "pending")
        self.assertEqual(self.admit()["status"], "admission_blocked")

    def test_budget_evidence_tamper_after_admission(self):
        self.authorize()
        self.assert_ready()
        (self.state/"runs"/self.previous/"attempt-02"/"metrics.jsonl").write_text("tampered")
        self.assertEqual(self.dispatch(self.reject)["status"], "reauthorize")

    def test_local_policy_scope_and_remote_identity_cannot_change(self):
        self.f.catalog["checks"]["feature"]["timeout"] = 31
        self.f.write_config()
        with self.assertRaisesRegex(ValueError, "scope, trust or checks"):
            self.authorize()
        self.assertEqual(self.row(), self.old)
        self.f.catalog["checks"]["feature"]["timeout"] = 30
        self.f.write_config()
        self.remote["issue"]["lastEditedAt"] = "changed"
        with self.assertRaises(ValueError):
            self.authorize()
        self.assertEqual(self.row(), self.old)
        self.assert_archives()

    def test_remote_publication_and_rollback(self):
        self.snapshot.return_value = ("f"*40, 100)
        with self.assertRaises(ValueError):
            self.authorize()
        self.snapshot.return_value = (None, None)
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("CREATE TRIGGER interrupt_retry BEFORE UPDATE ON queue BEGIN SELECT RAISE(ABORT,'interrupt'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.authorize()
        self.assertEqual(self.row(), self.old)
        self.assertEqual(retry.history(self.state), [])
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("DROP TRIGGER interrupt_retry")
        self.assertEqual(self.authorize()["status"], "pending")
        self.assert_archives()

    def test_lock_and_changed_digest(self):
        with (self.state/"worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises((OSError, ValueError)):
                self.authorize()
        self.authorize()
        changed = dict(self.issue, body=self.issue["body"].replace("Correct increment", "Changed objective"))
        queue.sync(self.state, [changed])
        self.assertEqual(self.row()["status"], "withdrawn")
        self.assertEqual(self.row()["digest"], self.digest)
        self.assert_archives()
