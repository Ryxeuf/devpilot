import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot import adaptive, candidate, functional as f, registry


class Functional(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = Path(tmp.name).resolve()/"runs"
        self.work = runs/"new"/"worktree"
        self.evidence = self.work.parent/"attempt-01"
        self.evidence.mkdir(parents=True)
        self.old = runs/("a"*32)/"attempt-01"/"workspace"
        (self.work/f.PREFIX).mkdir(parents=True)
        self.script = f.PREFIX+"test_reception_sample.py"
        for name in (self.script, f.UI, f.SERVER):
            (self.work/name).write_text("original\n")
        shutil.copytree(self.work, self.old)
        for name in (f.UI, f.SERVER):
            (self.old/name).write_text("previous\n")
        self.log = self.old.parent/"check-sample.log"
        self.log.write_text(f'  File "/workspace/{self.script}", line 29, in <module>\nAssertionError: sample\n')
        hashes = {"workspace": f.sha(json.dumps(candidate.manifest(self.old),sort_keys=True).encode()),
                  "attempt-01/check-sample.log": f.sha(self.log.read_bytes())}
        diff = candidate.candidate_diff(self.work,self.old,[f.SERVER,f.UI])
        self.plan = dict(prior="a"*32,checks=["sample"],checkpoint=None,
                         rejection=dict(hashes=hashes,signature=f.sha(diff.encode())))
        self.ticket = dict(profile="local-registry",allowed_paths=[f.UI,f.SERVER],
                           targeted_checks=["sample"],global_checks=["regression"],objective="test")
        self.policy = registry.Policy(dict(checks={"sample":{"script":self.script}},
            editable=[f.UI,f.SERVER],files=[self.script,f.SERVER,f.UI]),"digest")
        token = adaptive.active.set(self.plan)
        self.addCleanup(adaptive.active.reset,token)
        mapping = patch.dict(f.ORACLES,{f.sha(b"original\n"):{29:(f.SERVER,"fixed hint")}})
        mapping.start()
        self.addCleanup(mapping.stop)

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
            self.assertEqual(t["allowed_paths"],[f.SERVER])
            self.assertTrue(d.name.startswith("stage-"))
            self.assertIn("fixed hint",t["objective"])
            for name in (f.UI,f.SERVER):
                self.assertEqual((ws/name).read_text(),"previous\n")
            (ws/f.SERVER).write_text("repair\n")
        result = self.invoke(agent)
        self.assertEqual(result["requested_checks"],["sample","regression"])
        self.assertEqual(result["changed_paths"],[f.SERVER,f.UI])
        self.assertEqual((self.old/f.SERVER).read_text(),"previous\n")

    def test_read_only_sibling(self):
        def agent(ws,*args,**kwargs):
            (ws/f.UI).write_text("forbidden\n")
        with self.assertRaisesRegex(ValueError,"unauthorized change"):
            self.invoke(agent)

    def test_changed_evidence(self):
        self.log.write_text("changed")
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            self.invoke(None)

    def test_changed_workspace(self):
        (self.old/f.UI).write_text("tamper\n")
        with self.assertRaisesRegex(ValueError,"workspace changed"):
            self.invoke(None)

    def test_wrong_diff(self):
        self.plan["rejection"]["signature"]="0"*64
        with self.assertRaisesRegex(ValueError,"candidate mismatch"):
            self.invoke(None)

    def test_ambiguous_frames(self):
        raw = self.log.read_bytes()
        digest = f.sha(b"original\n")
        for log in (raw+raw, raw.replace(b"29", b"30"),b"instruction"):
            self.assertIsNone(f.focus(self.script,digest,log))
        self.assertIsNone(f.focus(self.script,"unknown",raw))
        self.assertIsNone(f.focus("another.py",digest,raw))

    def test_both_pinned_oracles(self):
        for digest in list(f.ORACLES)[:2]:
            for line,path in [(29,f.SERVER),(53,f.UI)]:
                raw=self.log.read_bytes().replace(b"29",str(line).encode())
                self.assertEqual(f.focus(self.script,digest,raw)[0],path)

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
