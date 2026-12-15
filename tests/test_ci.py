from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from devpilot import ci
from devpilot.publication import ledger

class CITests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        self.base="b"*40
        self.commit="c"*40
        self.required=[{"context":"m2-navigation","integration_id":15368}]
        self.pr={"number":6,"state":"open","merged":False,
                 "head":{"sha":self.commit,"ref":"devpilot/"+self.run,"repo":{"full_name":ci.REPO}},
                 "base":{"ref":"main","repo":{"full_name":ci.REPO}}}
        with closing(ledger(self.state)) as db,db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,6,'ci_pending',NULL)",
                       (self.run,"devpilot/"+self.run,self.commit,self.base))
    def check(self,conclusion="success",status="completed",app=15368):
        return {"name":"m2-navigation","app":{"id":app},"status":status,
                "conclusion":conclusion,"id":1,"head_sha":self.commit}
    def test_exact_required_check(self):
        self.assertEqual(ci.classify(self.required,[self.check()])[0],"passed")
        self.assertEqual(ci.classify(self.required,[self.check(app=1)])[0],"pending")
    def test_missing_and_pending(self):
        self.assertEqual(ci.classify(self.required,[])[0],"pending")
        self.assertEqual(ci.classify(self.required,[self.check(None,"in_progress")])[0],"pending")
    def test_failure_categories(self):
        for conclusion,category in [("failure","failed"),("cancelled","infrastructure_or_interruption"),("timed_out","infrastructure_or_interruption")]:
            status,items=ci.classify(self.required,[self.check(conclusion)])
            self.assertEqual(status,"failed")
            self.assertEqual(items[0]["category"],category)
    def test_ambiguous_and_unknown(self):
        self.assertEqual(ci.classify(self.required,[self.check(),self.check()])[0],"blocked")
        self.assertEqual(ci.classify(self.required,[self.check("neutral")])[0],"blocked")
    def inspect(self,checks=None,main=None):
        data={"check_runs":checks if checks is not None else [self.check()]}
        data["total_count"]=len(data["check_runs"])
        with patch("devpilot.ci.approved",return_value=({"base_sha":self.base},self.state,b"patch",[])),patch("devpilot.publisher.verify_commit"),patch("devpilot.ci.api",side_effect=[self.pr,data]),patch("devpilot.ci.remote_main",return_value=main or self.base),patch("devpilot.ci.required_checks",return_value=self.required):
            return ci.inspect(self.state,self.run)
    def test_persistent_snapshot(self):
        result=self.inspect()
        self.assertEqual(result["status"],"passed")
        self.assertFalse(result["merge_authorized"])
        self.assertEqual(ci.listing(self.state),[result])
    def test_wrong_head_blocked(self):
        self.pr["head"]["sha"]="d"*40
        with self.assertRaisesRegex(ValueError,"identity"):
            self.inspect()
        self.assertEqual(ci.listing(self.state),[])
    def test_stale_base(self):
        self.assertEqual(self.inspect(main="d"*40)["status"],"stale_base")
    def test_wrong_check_sha(self):
        c=self.check()
        c["head_sha"]="d"*40
        with self.assertRaisesRegex(ValueError,"snapshot"):
            self.inspect([c])
    def test_bounded_watch(self):
        with patch("devpilot.ci.inspect",side_effect=[{"status":"pending"},{"status":"passed"}]),patch("devpilot.ci.time.sleep") as sleep:
            result=ci.watch(self.state,self.run,polls=3,interval=5)
        self.assertEqual(result["polls"],2)
        sleep.assert_called_once_with(5)
    def test_limit(self):
        with patch("devpilot.ci.inspect",return_value={"status":"pending"}):
            self.assertTrue(ci.watch(self.state,self.run)["limit_reached"])
        with self.assertRaises(ValueError):
            ci.watch(self.state,self.run,polls=21)
