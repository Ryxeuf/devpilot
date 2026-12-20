import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from io import BytesIO
from email.message import Message

from devpilot import benchmark as lab, lab_cases as cases, lab_profiles as models
from devpilot import relay, tool_compat
from devpilot.budget import Budget
from devpilot.streaming import Session


class Profiles(unittest.TestCase):
    def test_six_profiles_same_budget(self):
        for key in "ABCDEF":
            b = models.LabBudget(key)
            self.assertEqual((b.calls,b.tokens,b.output,b.seconds),(12,24576,2048,600))
            self.assertEqual(b.context,16384 if key=="D" else 32768)
            self.assertNotEqual(b.alias,models.BASE)
        with self.assertRaises(ValueError):
            models.LabBudget("external")

    def test_host_routing_after_validation(self):
        for budget,expected in [(Budget(),relay.MODEL),(models.LabBudget("F"),"devpilot-da15-f:latest")]:
            request = json.dumps(dict(model=relay.MODEL,stream=True,
                                 messages=[dict(role="user",content="edit")])).encode()
            handler = object.__new__(relay.Gateway)
            handler.server = SimpleNamespace(live_enabled=True,inference_enabled=False,
                streaming_enabled=False,tool_policy=tool_compat.WRITE,budget=budget,
                metrics_path=None,session=Session(12,24576,600),upstream_port=11434,opencode_enabled=True)
            handler.path = "/v1/chat/completions"
            handler.headers = Message()
            handler.headers["Content-Type"]="application/json"
            handler.headers["Content-Length"]=str(len(request))
            handler.rfile=BytesIO(request)
            handler.close_connection=True
            with patch("devpilot.live.progressive") as forward:
                handler.do_POST()
                self.assertEqual(forward.call_args.args[0]["model"],expected)
            with self.assertRaises(ValueError):
                tool_compat.normalize_tools(request.replace(relay.MODEL.encode(),b"devpilot-da15-a:latest"),
                                            tool_compat.WRITE,budget)

    def test_create_distinct_local_only(self):
        b=models.LabBudget("D")
        info=dict(capabilities=["tools"],modelfile="FROM /var/lib/ollama/blobs/sha256-"+"a"*64,
                  parameters="\n".join(f"{k} {v}" for k,v in b.parameters.items()))
        tags=dict(models=[dict(name=models.BASE,digest="base")])
        both=dict(models=tags["models"]+[dict(name=b.alias,digest="d")])
        with patch.object(models,"api",side_effect=[tags,info,dict(status="success"),both,info]) as api:
            self.assertEqual(models.prepare(b,True)["digest"],"d")
            self.assertEqual(api.call_args_list[2].args[1]["from"],models.BASE)
        with patch.object(models,"api",side_effect=[both,info,dict(info,parameters="")]) as api:
            with self.assertRaisesRegex(ValueError,"refusing overwrite"):
                models.prepare(b,True)
            self.assertNotIn("create",[c.args[0] for c in api.call_args_list])
        with patch.object(models,"api",return_value=dict(models=[])):
            with self.assertRaisesRegex(ValueError,"missing local"):
                models.prepare(b,True)

    def test_unload_only_own(self):
        b=models.LabBudget("B")
        with patch.object(models,"api",return_value=dict(models=[dict(name=models.BASE)])) as api:
            self.assertIsNone(models.unload(b))
            self.assertEqual(api.call_count,1)
        with patch.object(models,"api",side_effect=[dict(models=[dict(name=b.alias,context_length=32768)]),
                                                   {},dict(models=[])]) as api:
            self.assertEqual(models.unload(b),32768)
            self.assertEqual(api.call_args_list[1].args[1]["keep_alive"],0)


class Benchmark(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.files={cases.UI:b"before\n","test.py":b"protected\n"}
        self.inputs=(self.files,dict(allowed_paths=[cases.UI],objective="sample"),"test.py")

    def test_schedule(self):
        tasks=list(lab.order(list("ABCDEF"),list(cases.CASES),2))
        self.assertEqual(len(set(tasks)),48)
        self.assertEqual(tasks[0][2],"A")
        self.assertEqual(tasks[24][2],"B")

    def test_hash_and_script_pins(self):
        with patch.object(cases.subprocess,"check_output",return_value=b"other"):
            with self.assertRaisesRegex(ValueError,"projection"):
                cases.inputs(self.root,"120")
        with self.assertRaises(ValueError):
            cases.check(self.root,"evil.py",self.root/"log")

    def trial(self, path, outcome):
        def fake(ws,folder,ticket,budget,session):
            session.reserve(budget.output)
            (ws/path).write_text("after\n")
        monitor=Mock()
        monitor.snapshot.return_value=([dict(ram=dict(used=1048576),gpu=[dict(used_mib=2)])],False)
        with patch.object(lab,"Monitor",return_value=monitor), patch.object(
                lab.candidate,"run_agent",side_effect=fake), patch.object(cases,"check",return_value=outcome) as check:
            return lab.trial(self.root,"108",self.inputs,models.LabBudget("A")),check

    def test_pass_and_report(self):
        row, check=self.trial(cases.UI,dict(passed=True))
        check.assert_called_once()
        self.assertTrue(row["passed"])
        self.assertEqual((row["ram_mib"],row["vram_mib"],row["reserved"]),(1,2,2048))
        lab.summary(self.root,[row])
        self.assertIn("1/1",(self.root/"report.md").read_text())
        self.assertEqual(json.loads((self.root/"results.json").read_text()),[row])

    def test_scope_before_check(self):
        row,check=self.trial("test.py",dict(passed=True))
        self.assertEqual(row["status"],"scope_error")
        check.assert_not_called()

    def test_timeout_not_a_rejection(self):
        row,_=self.trial(cases.UI,dict(passed=False,exit_code=None,timed_out=True))
        self.assertEqual(row["status"],"check_error")

    def test_dry_without_ollama(self):
        args=SimpleNamespace(check=True,repo=self.root,cases=["120"])
        with patch.object(cases,"inputs",return_value=self.inputs),patch.object(
                lab,"baseline") as baseline,patch.object(models,"api") as api:
            lab.run(args,self.root)
            baseline.assert_called_once()
            api.assert_not_called()

    def test_busy_preserves_production(self):
        args=SimpleNamespace(check=False,repo=self.root,cases=[])
        with patch.object(models,"api",return_value=dict(models=[dict(name=models.BASE)])),patch.object(
                models,"prepare") as prepare,patch.object(lab,"trial") as trial:
            with self.assertRaisesRegex(ValueError,"occupied"):
                lab.run(args,self.root)
            prepare.assert_not_called()
            trial.assert_not_called()

    def test_entire_grid_with_fake_inference(self):
        def fake(ws,folder,ticket,budget,session):
            session.reserve(budget.output)
            (ws/cases.UI).write_text("candidate\n")
        args=SimpleNamespace(check=False,prepare=True,repo=self.root,state_dir=self.root,
                             cases=list(cases.CASES),profiles=list(models.PROFILES),repeats=1)
        monitor=Mock()
        monitor.snapshot.return_value=([],False)
        with patch.object(cases,"inputs",return_value=self.inputs), patch.object(
                lab,"baseline"), patch.object(models,"api",return_value={"models":[]}), patch.object(
                models,"prepare",return_value={}), patch.object(models,"unload",side_effect=lambda b:b.context) as unload, patch.object(
                lab.adaptive,"resources",return_value=None), patch.object(lab,"Monitor",return_value=monitor), patch.object(
                lab.candidate,"run_agent",side_effect=fake), patch.object(cases,"check",return_value={"passed":True}), patch.object(lab.review,"score",return_value={"correct":1,"total":1,"failed":[]}),patch("builtins.print"):
            lab.run(args,self.root)
        results=json.loads((self.root/"results.json").read_text())
        self.assertEqual(len(results),24)
        self.assertEqual(unload.call_count,24)
        self.assertTrue(all(r["passed"] for r in results))
        self.assertFalse((self.root/"queue.sqlite3").exists())
        self.assertFalse((self.root/"runs.sqlite3").exists())
