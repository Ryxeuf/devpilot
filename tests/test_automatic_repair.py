import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from devpilot.automatic_repair import configure
from devpilot.repair_diagnostics import matches_assertion

class AutomaticRepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        (self.state / "trust").mkdir(mode=0o700)
        self.path = self.state / "trust" / "archipel-repair.json"
        self.ticket = dict(max_attempts=2, targeted_checks=["feature"], global_checks=["regression"])
        self.registry = dict(checks={"feature": {"runtime":"python3"}, "regression":{"runtime":"python3"}})
        self.permanent = SimpleNamespace(max_attempts=2)
        self.config = dict(version=1, enabled=True, assertion_checks=["feature","regression"],
                           inference=dict(calls=8,tokens=8192,seconds=600,output=1024,context=32768))
    def write(self):
        self.path.write_text(json.dumps(self.config))
        self.path.chmod(0o600)
    def apply(self):
        with patch("devpilot.contract_qualification.load_rules", return_value=({"feature": {"expected":"assertion","assertion":"missing"}}, "digest")):
            configure(self.state,self.ticket,self.registry,self.permanent)
    def test_absent_is_disabled(self):
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_explicit_opt_in(self):
        self.write()
        self.apply()
        self.assertEqual(self.registry["repair"],dict(max_attempts=2,assertion_checks=["feature"],expected_assertions={"feature":"missing"}))
        self.assertEqual(self.registry["inference"],self.config["inference"])
    def test_disabled(self):
        self.config["enabled"]=False
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_attempt_cap(self):
        self.permanent.max_attempts=1
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_unapproved(self):
        self.config["assertion_checks"]=["regression"]
        self.write()
        self.apply()
        self.assertNotIn("repair",self.registry)
    def test_invalid_budget(self):
        self.config["inference"]["tokens"]=1024
        self.write()
        with self.assertRaises(ValueError):
            self.apply()
    def test_public_file(self):
        self.write()
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.apply()
    def test_non_python(self):
        self.registry["checks"]["feature"]["runtime"]="node"
        self.write()
        with self.assertRaises(ValueError):
            self.apply()
    def test_exact_message(self):
        log=self.state/"log"
        log.write_text("AssertionError: missing\n")
        self.assertTrue(matches_assertion(log,"missing"))
        self.assertFalse(matches_assertion(log,"other"))
