import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot.registry import load
from devpilot.candidate import manifest

class RegistryTests(unittest.TestCase):
    def test_inference_digest_and_limits(self):
        old=self.load().digest
        profile=dict(calls=8,tokens=32768,seconds=900,output=4096,context=32768)
        self.p["inference"]=profile
        self.assertNotEqual(old,self.load().digest)
        for override in (dict(output=True),dict(output=8192),dict(context=65536),
                         dict(tokens=65536),dict(calls=9),dict(seconds=1201),dict(model="other")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.p["inference"]=dict(profile,**override)
                self.load()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.repo=self.root/"repo"
        self.repo.mkdir()
        (self.repo/"app.py").write_text("x=1\n")
        (self.repo/"test_app.py").write_text("import app\nassert app.x==2\n")
        self.base="a"*40
        self.path=self.root/"policy.json"
        self.p={"version":1,"repo":str(self.repo),"base":self.base,
                "files":["app.py","test_app.py"],"editable":["app.py"],
                "checks":{"verify":{"runtime":"python3","script":"test_app.py","timeout":10}},
                "required":["verify"]}
        self.ticket={"profile":"local-registry","allowed_paths":["app.py"],
                     "targeted_checks":["verify"],"global_checks":[]}
    def load(self):
        self.path.write_text(json.dumps(self.p))
        return load(self.path,self.repo,self.base,self.ticket)
    def test_valid(self):
        policy=self.load()
        self.assertEqual(len(policy.digest),64)
        self.assertEqual(set(policy.projection(manifest(self.repo))),{"app.py","test_app.py"})
    def test_unknown(self):
        self.ticket["global_checks"]=["unknown"]
        with self.assertRaises(ValueError): self.load()
    def test_missing_required(self):
        self.ticket["targeted_checks"]=[]
        with self.assertRaises(ValueError): self.load()
    def test_wrong_base(self):
        self.p["base"]="b"*40
        with self.assertRaises(ValueError): self.load()
    def test_command_injection(self):
        self.p["checks"]["verify"]["runtime"]="python3; sh"
        with self.assertRaises(ValueError): self.load()
    def test_editable_check(self):
        self.p["checks"]["verify"]["script"]="app.py"
        with self.assertRaises(ValueError): self.load()
    def test_inside_repo(self):
        self.path=self.repo/"policy.json"
        with self.assertRaises(ValueError): self.load()
    def test_symlink(self):
        target=self.root/"target.json"
        target.write_text(json.dumps(self.p))
        self.path.symlink_to(target)
        with self.assertRaises(ValueError): load(self.path,self.repo,self.base,self.ticket)
    def test_protected_input(self):
        policy=self.load()
        ws=self.root/"workspace"
        ws.mkdir()
        (ws/"app.py").write_text("x=2\n")
        (ws/"test_app.py").write_text("pass\n")
        with self.assertRaises(ValueError): policy.validate(self.ticket,self.repo,ws,{},self.root)
    def test_check_result(self):
        policy=self.load()
        ws=self.root/"workspace"
        ws.mkdir()
        (ws/"app.py").write_text("x=2\n")
        (ws/"test_app.py").write_bytes((self.repo/"test_app.py").read_bytes())
        with patch("devpilot.m2_profile.run_check",return_value=True) as runner:
            result=policy.validate(self.ticket,self.repo,ws,{},self.root)
        self.assertTrue(result["acceptance_verified"])
        self.assertEqual(result["policy_sha256"],policy.digest)
        self.assertEqual(runner.call_args.args[1],("/usr/bin/python3","/workspace/test_app.py"))
