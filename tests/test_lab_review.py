import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from devpilot import benchmark as lab, lab_cases as cases, lab_review as review
from devpilot import lab_schedule as schedule, lab_profiles as models

SCRIPT = cases.PREFIX+"test_reception_da09_10.py"
SOURCE = b'# devpilot-cases-v1 [["elapsed","archipel-m2/multiplayer/play.html",1,"Check hours"],["eta","archipel-m2/multiplayer/play.html",1,"Keep ETA"]]\n'
FILES={cases.UI:b"old\n",SCRIPT:SOURCE}
INPUTS=FILES,dict(allowed_paths=[cases.UI],objective="test"),SCRIPT
FAIL=dict(exit_code=1,passed=False,timed_out=False)


def reject(ws,script,log):
    log.write_text("DEVPILOT_VALUES_V1 [0, 1]\nAssertionError: DA09-010 missing behavior\n")
    return FAIL


class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name).resolve()
        self.root=self.state/"benchmark-demo"
        self.trial=self.root/"1-120-A"
        self.trial.mkdir(parents=True,mode=0o700)
        self.root.chmod(0o700)
        self.workspace=self.trial/"workspace"
        cases.materialize(FILES,self.workspace)
        (self.workspace/cases.UI).write_bytes(b"edited\n")
        self.dest=self.state/"review"
        self.dest.mkdir()
        self.plan=dict(repeats=1,profiles={"A":{}},commits={"120":cases.CASES["120"][0]},version={})
        self.rows=[dict(profile="A",case="120",edits=1,status="budget_exhausted",
                        repeat=1,passed=False,seconds=1,ram_mib=1,vram_mib=1,calls=12,
                        reserved=24576,tool_errors=0,textual=0)]
        (self.root/"plan.json").write_text(json.dumps(self.plan))
        (self.root/"results.json").write_text(json.dumps(self.rows))
        self.args=SimpleNamespace(rescore=self.root,repo=self.state,check=False)

    def test_legacy_replay_readonly_no_ollama(self):
        before=lab.candidate.manifest(self.root)
        with patch.object(cases,"inputs",return_value=INPUTS),patch.object(
                lab,"baseline"),patch.object(cases,"check",side_effect=reject) as check,patch.object(
                models,"api") as api, patch.object(lab.candidate,"run_agent") as agent:
            lab.run(self.args,self.dest)
            api.assert_not_called()
            agent.assert_not_called()
            self.assertTrue(check.call_args.args[0].is_relative_to(self.dest))
        self.assertEqual(lab.candidate.manifest(self.root),before)
        item=review.load(self.dest/"review.json")[0]
        self.assertEqual(item["status"],"budget_exhausted")
        self.assertFalse(item["publishable"])
        self.assertEqual(item["score"]["failed"],["elapsed"])
        self.assertEqual(item["score"]["correct"],1)

    def test_reject_tampered_test_and_symlink(self):
        with patch.object(cases,"check") as check:
            (self.workspace/SCRIPT).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                review.evaluate(self.dest,"120",INPUTS,self.workspace)
            (self.workspace/SCRIPT).unlink()
            (self.workspace/SCRIPT).symlink_to(self.root/"plan.json")
            with self.assertRaises(ValueError):
                review.evaluate(self.root,"120",INPUTS,self.workspace)
            check.assert_not_called()

    def test_reject_path_from_results(self):
        self.rows[0]["folder"]="../parent"
        (self.root/"results.json").write_text(json.dumps(self.rows))
        with self.assertRaises(ValueError):
            review.archive(self.root)

    def test_incomplete_measurement(self):
        log=self.dest/"log"
        log.write_text("DEVPILOT_VALUES_V1 [1]\nAssertionError: DA09-010 missing behavior\n")
        with self.assertRaises(ValueError):
            review.score("120",INPUTS,FAIL,log)
        with self.assertRaises(ValueError):
            review.score("120",INPUTS,dict(passed=True),log)

    def test_offline_pass_is_not_approval(self):
        def passed(ws,script,log):
            log.write_text("DEVPILOT_VALUES_V1 [1, 1]\n")
            return dict(passed=True)
        with patch.object(cases,"check",side_effect=passed):
            _,_,rows=review.archive(self.root)
            review.rescore(self.root,self.dest,{"120":INPUTS},rows)
        row=review.load(self.dest/"review.json")[0]
        self.assertFalse(row["publishable"])
        self.assertEqual(row["score"]["correct"],2)
        self.assertEqual(row["status"],"budget_exhausted")

    def test_resume_legacy_skips_completed(self):
        args=SimpleNamespace(resume=self.root,repo=self.state,prepare=False,state_dir=self.state,check=False)
        with patch.object(cases,"inputs",return_value=INPUTS),patch.object(lab,"baseline"),patch.object(
                models,"prepare",return_value={}),patch.object(models,"api",side_effect=[{"models":[]},{}]),patch.object(
                lab,"trial") as trial:
            lab.run(args,self.root)
            trial.assert_not_called()
        self.assertEqual(len(review.load(self.root/"results.json")),1)

    def test_reject_conventions_and_select_only_pinned_advice(self):
        p=self.state/"notes"
        p.write_text('{"other":"bad"}')
        with self.assertRaises(ValueError):
            schedule.conventions(p)
        prior=dict(status="rejected",score=dict(failed=["elapsed","evil"]))
        ticket=schedule.prepare(INPUTS,"120",{"120":"hours"},prior)[1]
        self.assertIn("Check hours",ticket["objective"])
        self.assertNotIn("evil",ticket["objective"])


class Schedule(unittest.TestCase):
    def test_progressive_and_cap(self):
        rows=[]
        for n in (12,24,48):
            self.assertEqual(schedule.next_budget(rows,True),n)
            rows.append(dict(status="rejected",budget=n))
        self.assertIsNone(schedule.next_budget(rows,True))
        self.assertIsNone(schedule.next_budget(rows[:1],False))
        self.assertIsNone(schedule.next_budget([dict(status="pass")],True))
        self.assertEqual(models.LabBudget("D",48).tokens,98304)
        with self.assertRaises(ValueError):
            models.LabBudget("A",49)

    def test_pressure_bounded(self):
        r=dict(status="resource_pressure",budget=12)
        self.assertEqual(schedule.next_budget([r],False),12)
        self.assertIsNone(schedule.next_budget([r,r],True))
        self.assertIsNone(schedule.next_budget([dict(r,budget=24),dict(status="rejected",budget=48),r],True))

    def test_stability(self):
        with patch.object(schedule.time,"sleep"),patch.object(schedule.adaptive,"resources",
                side_effect=[None,"memory_stall",None,None,None]) as check:
            schedule.stable(None,None,cooling=True)
            self.assertEqual(check.call_count,5)
        with patch.object(schedule.time,"sleep"),patch.object(schedule.adaptive,"resources",return_value="low_memory"):
            with self.assertRaisesRegex(ValueError,"resume"):
                schedule.stable(None,None,attempts=2)

class ReplayIntegration(unittest.TestCase):
    def test_isolated_copy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            script=cases.PREFIX+"test_reception_da12_01.py"
            test=b"from pathlib import Path\nassert Path(__file__).with_name('play.html').read_text()=='edited\\n'\n"
            files={script:test,cases.UI:b"before\n"}
            workspace=root/"source"
            cases.materialize(files,workspace)
            (workspace/cases.UI).write_bytes(b"edited\n")
            inputs=files,dict(allowed_paths=[cases.UI]),script
            result=review.evaluate(root,"108",inputs,workspace)
            self.assertEqual(result["correct"],1)
            self.assertEqual((workspace/script).read_bytes(),test)

    def test_pressure_moves_profile_to_tail(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            args=SimpleNamespace(check=False,prepare=False,repo=root,state_dir=root,
                                 cases=["120"],profiles=["A","D"],repeats=1)
            calls=[]
            def fake(folder,case,inputs,budget):
                calls.append(budget.profile)
                ok=len(calls)>1
                return dict(case=case,profile=budget.profile,edits=int(ok),
                            status="pass" if ok else "resource_pressure",passed=ok,
                            seconds=1,ram_mib=1,vram_mib=1,calls=1,reserved=2048,tool_errors=0,textual=0)
            with patch.object(cases,"inputs",return_value=INPUTS),patch.object(
                    lab,"baseline"),patch.object(models,"api",return_value={"models":[]}),patch.object(
                    models,"prepare",return_value={}),patch.object(models,"unload",return_value=None),patch.object(
                    lab.adaptive,"resources",return_value=None),patch.object(
                    schedule,"stable") as stable,patch.object(lab,"trial",side_effect=fake),patch("builtins.print"):
                lab.run(args,root)
                self.assertTrue(stable.call_args_list[1].kwargs["cooling"])
            self.assertEqual(calls,["A","D","A"])
