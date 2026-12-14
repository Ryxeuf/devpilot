import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot.repair import execute

class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.wt=self.root/"worktree"
        self.wt.mkdir()
        self.ticket={"id":"fixture","max_attempts":2}
        self.events=[]
        self.calls=[]

    def fake(self,statuses):
        def run(ticket,worktree,*,validate_checks,evidence,feedback):
            self.calls.append(feedback)
            status=statuses[len(self.calls)-1]
            (evidence/"candidate.diff").write_text(str(len(self.calls)))
            return {"status":status,"check_results":[{"id":"fixture","passed":status!="rejected"}]}
        return run

    def invoke(self,statuses,validate=True):
        with patch("devpilot.repair.run_candidate",side_effect=self.fake(statuses)):
            return execute(self.ticket,self.wt,validate,lambda name,**kw:self.events.append(name))

    def test_retry(self):
        r=self.invoke(["rejected","validated"])
        self.assertEqual(self.calls,[(),("fixture",)])
        self.assertEqual(r["approval_status"],"pending")
        self.assertEqual(len(r["attempts"]),2)
        self.assertEqual((self.root/"attempt-01/candidate.diff").read_text(),"1")
        self.assertEqual((self.root/"candidate.diff").read_text(),"2")

    def test_exhausted(self):
        r=self.invoke(["rejected","rejected"])
        self.assertEqual(r["status"],"rejected")
        self.assertEqual(len(self.calls),2)

    def test_success_first(self):
        self.assertEqual(len(self.invoke(["validated"])["attempts"]),1)

    def test_no_validation(self):
        self.assertEqual(len(self.invoke(["candidate"],False)["attempts"]),1)

    def test_error_no_retry(self):
        with patch("devpilot.repair.run_candidate",side_effect=ValueError("scope")) as run:
            with self.assertRaises(ValueError):
                execute(self.ticket,self.wt,True,lambda name,**kw:None)
            self.assertEqual(run.call_count,1)
