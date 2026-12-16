
import hashlib
import json
import tempfile
import unittest

from pathlib import Path

from devpilot import contract_qualification as q


class QualificationTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.root = Path(tmp.name)
        self.directory = self.root / "trust"
        self.directory.mkdir(mode=0o700)

        self.script = "src/test_feature.py"
        self.source = "src/game.py"
        self.helper = "src/oracle.py"

        self.spec = {
            "runtime": "python3",
            "script": self.script,
            "timeout": 30,
            "files": [
                self.script,
                self.source,
                self.helper,
            ],
        }

        self.rule = {
            "protected": {
                self.script: "a" * 64,
                self.helper: "b" * 64,
            },
            "expected": "assertion",
            "assertion": "feature missing",
        }

        self.policy = {
            "editable": [self.source],
            "required": ["feature"],
        }

        self.ticket = {
            "targeted_checks": ["feature"],
            "global_checks": [],
        }

        self.log = self.root / "check.log"

    def verify(self):
        q.verify_rules(
            self.policy,
            self.ticket,
            {"feature": self.rule},
            {"feature": self.spec},
        )

    def outcome(self, code=1, timeout=False):
        return {
            "passed": code == 0 and not timeout,
            "exit_code": code,
            "timed_out": timeout,
        }

    def assertion(self, message="feature missing"):
        self.log.write_text(
            "Traceback (most recent call last):\n"
            '  File "/workspace/src/test_feature.py", line 7, in <module>\n'
            "    assert False\n"
            "AssertionError: " + message + "\n"
        )

    def test_valid_rules(self):
        self.verify()

    def test_editable_test(self):
        self.policy["editable"].append(self.script)

        with self.assertRaises(ValueError):
            self.verify()

    def test_editable_helper(self):
        self.policy["editable"].append(self.helper)

        with self.assertRaises(ValueError):
            self.verify()

    def test_unprojected_helper(self):
        self.spec["files"].remove(self.helper)

        with self.assertRaises(ValueError):
            self.verify()

    def test_unprotected_entrypoint(self):
        del self.rule["protected"][self.script]

        with self.assertRaises(ValueError):
            self.verify()

    def test_negative_global_check(self):
        self.ticket["global_checks"] = ["feature"]

        with self.assertRaises(ValueError):
            self.verify()

    def test_negative_node_check(self):
        self.spec["runtime"] = "node"

        with self.assertRaises(ValueError):
            self.verify()

    def test_positive_targeted_check(self):
        self.rule["expected"] = "pass"
        self.rule["assertion"] = None

        with self.assertRaises(ValueError):
            self.verify()

    def test_expected_assertion(self):
        self.assertion()

        result = q.check_result(
            self.outcome(),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertTrue(result["accepted"])

    def test_wrong_assertion(self):
        self.assertion("unrelated failure")

        result = q.check_result(
            self.outcome(),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertFalse(result["accepted"])

    def test_timeout(self):
        self.assertion()

        result = q.check_result(
            self.outcome(None, True),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertFalse(result["accepted"])
        self.assertEqual(result["category"], "timeout")

    def test_infrastructure_failure(self):
        self.log.write_text("ModuleNotFoundError: missing\n")

        result = q.check_result(
            self.outcome(),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertFalse(result["accepted"])

    def test_unexpected_success(self):
        self.log.write_text("PASS\n")

        result = q.check_result(
            self.outcome(0),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertFalse(result["accepted"])

    def test_regression_success(self):
        self.log.write_text("PASS\n")
        self.rule["expected"] = "pass"
        self.rule["assertion"] = None

        result = q.check_result(
            self.outcome(0),
            self.log,
            self.spec,
            self.rule,
        )

        self.assertTrue(result["accepted"])

    def test_protected_hash(self):
        file = self.root / self.script
        file.parent.mkdir()
        file.write_text("trusted test\n")

        digest = hashlib.sha256(
            file.read_bytes()
        ).hexdigest()

        rules = {
            "feature": {
                "protected": {self.script: digest}
            }
        }

        q.verify_protected(
            self.root, rules, ["feature"]
        )

        file.write_text("modified test\n")

        with self.assertRaises(ValueError):
            q.verify_protected(
                self.root, rules, ["feature"]
            )

    def test_private_rules(self):
        path = self.directory / "archipel-qualification.json"

        path.write_text(json.dumps({
            "version": 1,
            "checks": {"feature": self.rule},
        }))

        path.chmod(0o600)
        rules, digest = q.load_rules(self.root)

        self.assertEqual(rules["feature"], self.rule)
        self.assertEqual(len(digest), 64)

        path.chmod(0o644)

        with self.assertRaises(ValueError):
            q.load_rules(self.root)


if __name__ == "__main__":
    unittest.main()
