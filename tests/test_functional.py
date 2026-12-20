import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot import adaptive, candidate, functional as f, registry


PREFIX="demo/"
UI=PREFIX+"client.js"
SERVER=PREFIX+"api.js"
SOURCE='# devpilot-cases-v1 [["sample","demo/api.js",240,"fixed hint"]]\n'


class Functional(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = Path(tmp.name).resolve()/"runs"
        self.work = runs/"new"/"worktree"
        self.evidence = self.work.parent/"attempt-01"
        self.evidence.mkdir(parents=True)
        self.old = runs/("a"*32)/"attempt-01"/"workspace"
        (self.work/PREFIX).mkdir(parents=True)
        self.script = PREFIX+"test_reception_sample.py"
        for name in (self.script, UI, SERVER):
            (self.work/name).write_text("original\n")
        (self.work/self.script).write_text(SOURCE)
        shutil.copytree(self.work, self.old)
        for name in (UI, SERVER):
            (self.old/name).write_text("previous\n")
        self.log = self.old.parent/"check-sample.log"
        self.log.write_text(f'DEVPILOT_VALUES_V1 [600]\n  File "/workspace/{self.script}", line 29, in <module>\nAssertionError: sample\n')
        hashes = {"workspace": f.sha(json.dumps(candidate.manifest(self.old),sort_keys=True).encode()),
                  "attempt-01/check-sample.log": f.sha(self.log.read_bytes())}
        diff = candidate.candidate_diff(self.work,self.old,[SERVER,UI])
        self.plan = dict(prior="a"*32,checks=["sample"],checkpoint=None,
                         rejection=dict(hashes=hashes,signature=f.sha(diff.encode())))
        self.ticket = dict(profile="local-registry",allowed_paths=[UI,SERVER],
                           targeted_checks=["sample"],global_checks=["regression"],objective="test")
        self.policy = registry.Policy(dict(checks={"sample":{"script":self.script}},
            editable=[UI,SERVER],files=[self.script,SERVER,UI]),"digest")
        token = adaptive.active.set(self.plan)
        self.addCleanup(adaptive.active.reset,token)

    def invoke(self, agent):
        with patch.object(candidate,"run_agent",side_effect=agent), patch.object(
                self.policy,"validate",side_effect=lambda t,w,s,v,e:v) as validate:
            result = candidate.run_candidate(self.ticket,self.work,validate_checks=True,
                evidence=self.evidence,policy=self.policy,budget=object())
            validate.assert_called_once()
            self.assertEqual(validate.call_args.args[0],self.ticket)
            return result

    def test_scoped_repair_and_full_validation(self):
        def agent(ws,d,t,*args,**kwargs):
            self.assertEqual(t["allowed_paths"],[SERVER])
            self.assertTrue(d.name.startswith("stage-"))
            self.assertIn("fixed hint",t["objective"])
            for name in (UI,SERVER):
                self.assertEqual((ws/name).read_text(),"previous\n")
            (ws/SERVER).write_text("repair\n")
        result = self.invoke(agent)
        self.assertEqual(result["requested_checks"],["sample","regression"])
        self.assertEqual(result["changed_paths"],[SERVER,UI])
        self.assertEqual((self.old/SERVER).read_text(),"previous\n")

    def test_read_only_sibling(self):
        def agent(ws,*args,**kwargs):
            (ws/UI).write_text("forbidden\n")
        with self.assertRaisesRegex(ValueError,"unauthorized change"):
            self.invoke(agent)

    def test_changed_evidence(self):
        self.log.write_text("changed")
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            self.invoke(None)

    def test_changed_workspace(self):
        (self.old/UI).write_text("tamper\n")
        with self.assertRaisesRegex(ValueError,"workspace changed"):
            self.invoke(None)

    def test_wrong_diff(self):
        self.plan["rejection"]["signature"]="0"*64
        with self.assertRaisesRegex(ValueError,"candidate mismatch"):
            self.invoke(None)

    def test_same_base_required(self):
        from unittest.mock import Mock
        db = Mock()
        step = dict(next_run=None,prior=self.plan["prior"],level=2,
                    snapshot=json.dumps({"base":"a"}),
                    proof=json.dumps(dict(self.plan["rejection"],reason="assertion")))
        with patch.object(adaptive,"steps",return_value=[step]), patch.object(
                adaptive,"enabled",return_value=True):
            for base in ["a","b"]:
                plan = adaptive.reserve(db,dict(number=112,base=base),"reservation")
                self.assertEqual(bool(plan["rejection"]),base=="a")
