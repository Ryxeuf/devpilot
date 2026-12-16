
"""DA-03 integration: real Git projection and Bubblewrap checks."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest

from pathlib import Path

from devpilot import contract_builder as builder
from devpilot import contract_qualification as qualification


@unittest.skipUnless(
    shutil.which("git") and shutil.which("bwrap"),
    "Git and Bubblewrap required",
)
class QualificationIntegrationTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "repo"
        self.state = self.root / "state"

        self.repo.mkdir()
        self.state.mkdir(mode=0o700)

        self.trust = self.state / "trust"
        self.trust.mkdir(mode=0o700)

        self.git("init", "-b", "main")
        self.git("config", "user.name", "DevPilot Test")
        self.git("config", "user.email", "test@example.invalid")

        self.source = "src/game.py"
        self.feature = "src/test_feature.py"
        self.regression = "src/test_regression.py"
        self.helper = "src/oracle.py"

        self.write_source(
            self.source,
            "def increment(n):\n    return n - 1\n",
        )

        self.write_source(
            self.helper,
            "def expected(n):\n    return n + 1\n",
        )

        self.write_source(
            self.feature,
            "from game import increment\n"
            "from oracle import expected\n"
            "assert increment(2) == expected(2), 'feature missing'\n",
        )

        self.write_source(
            self.regression,
            "from game import increment\n"
            "assert isinstance(increment(2), int)\n",
        )

        self.commit()

        self.policy = {
            "version": 1,
            "project": "archipel",
            "remote": "Ryxeuf/archipel",
            "repo": str(self.repo),
            "branch": "main",
            "enabled": True,
            "authors": ["Ryxeuf"],
            "editable": [self.source],
            "required_checks": ["regression"],
            "max_attempts": 2,
        }

        self.catalog = {
            "version": 1,
            "checks": {
                "feature": {
                    "runtime": "python3",
                    "script": self.feature,
                    "timeout": 30,
                    "files": [
                        self.source,
                        self.feature,
                        self.helper,
                    ],
                },
                "regression": {
                    "runtime": "python3",
                    "script": self.regression,
                    "timeout": 30,
                    "files": [
                        self.source,
                        self.regression,
                    ],
                },
            },
        }

        self.rules = {
            "version": 1,
            "checks": {
                "feature": {
                    "protected": {
                        self.feature: self.digest(self.feature),
                        self.helper: self.digest(self.helper),
                    },
                    "expected": "assertion",
                    "assertion": "feature missing",
                },
                "regression": {
                    "protected": {
                        self.regression: self.digest(
                            self.regression
                        ),
                    },
                    "expected": "pass",
                    "assertion": None,
                },
            },
        }

        self.payload = {
            "priority": 50,
            "depends_on": [],
            "ticket": {
                "schema_version": 1,
                "id": "DA-03-INTEGRATION",
                "profile": "local-registry",
                "objective": "Correct increment",
                "context_paths": [self.feature],
                "allowed_paths": [self.source],
                "acceptance_criteria": [
                    "Increment returns n + 1"
                ],
                "targeted_checks": ["feature"],
                "global_checks": ["regression"],
                "max_attempts": 2,
            },
        }

        self.write_config()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *args],
            text=True,
            stderr=subprocess.PIPE,
            timeout=30,
        ).strip()

    def write_source(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-m", "Fixture")
        self.base = self.git("rev-parse", "HEAD")
        self.git(
            "update-ref",
            "refs/remotes/origin/main",
            self.base,
        )

    def digest(self, name):
        return hashlib.sha256(
            (self.repo / name).read_bytes()
        ).hexdigest()

    def write_config(self):
        for name, value in (
            ("archipel.json", self.policy),
            ("archipel-checks.json", self.catalog),
            ("archipel-qualification.json", self.rules),
        ):
            path = self.trust / name
            path.write_text(json.dumps(value))
            path.chmod(0o600)

    def row(self):
        raw = builder.canonical(self.payload)

        return {
            "number": 42,
            "status": "pending",
            "payload": raw,
            "digest": hashlib.sha256(
                raw.encode()
            ).hexdigest(),
        }

    def prepare(self):
        return builder.prepare(
            self.state,
            self.row(),
            "Ryxeuf",
            self.base,
        )

    def qualify(self, proposal=None):
        return qualification.qualify(
            self.state,
            self.row(),
            "Ryxeuf",
            self.prepare() if proposal is None else proposal,
        )

    def test_real_baseline(self):
        result = self.qualify()

        self.assertEqual(result["status"], "qualified")
        self.assertTrue(
            result["checks"]["feature"]["accepted"]
        )
        self.assertTrue(
            result["checks"]["regression"]["accepted"]
        )
        self.assertEqual(
            result["checks"]["feature"]["category"],
            "assertion",
        )
        self.assertFalse(result["execution_enabled"])

        evidence = dict(result)
        digest = evidence.pop("evidence_sha256")

        self.assertEqual(
            digest,
            hashlib.sha256(
                builder.canonical(evidence).encode()
            ).hexdigest(),
        )

        self.assertEqual(self.git("status", "--short"), "")
        self.assertFalse(
            (self.state / "authorizations").exists()
        )
        self.assertFalse(
            (self.state / "queue.sqlite3").exists()
        )
        self.assertEqual(
            list(self.state.glob("qualification-*")),
            [],
        )

    def test_real_persisted_evidence(self):
        proposal = self.prepare()

        result = qualification.qualify(
            self.state,
            self.row(),
            "Ryxeuf",
            proposal,
            persist_evidence=True,
        )

        self.assertEqual(result["status"], "qualified")

        directory = (
            self.state
            / "qualifications"
            / "archipel"
            / "42"
            / result["evidence_sha256"]
        )

        from devpilot.qualification_evidence import verify_bundle

        verify_bundle(
            directory,
            result,
            proposal["policy"],
        )

        self.assertFalse(
            (self.state / "authorizations").exists()
        )

    def test_dirty_checkout_ignored(self):
        self.write_source(
            self.source,
            "def increment(n):\n    return n + 1\n",
        )

        result = self.qualify()

        self.assertEqual(result["status"], "qualified")
        self.assertEqual(
            self.git("status", "--short"),
            "M " + self.source,
        )

    def test_already_fixed_baseline(self):
        self.write_source(
            self.source,
            "def increment(n):\n    return n + 1\n",
        )

        self.commit()

        result = self.qualify()

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(
            result["checks"]["feature"]["category"],
            "passed",
        )

    def test_regression_failure(self):
        self.write_source(
            self.regression,
            "assert False, 'regression broken'\n",
        )

        self.commit()

        self.rules["checks"]["regression"]["protected"][
            self.regression
        ] = self.digest(self.regression)

        self.write_config()

        result = self.qualify()

        self.assertEqual(result["status"], "rejected")
        self.assertFalse(
            result["checks"]["regression"]["accepted"]
        )

    def test_modified_protected_dependency(self):
        self.write_source(
            self.helper,
            "def expected(n):\n    return n - 1\n",
        )

        self.commit()

        with self.assertRaisesRegex(
            ValueError, "protected test digest mismatch"
        ):
            self.qualify()

    def test_stale_proposal(self):
        proposal = self.prepare()

        self.write_source(
            self.source,
            "def increment(n):\n    return n + 1\n",
        )

        self.commit()

        with self.assertRaises(ValueError):
            self.qualify(proposal)

    def test_modified_proposal(self):
        proposal = self.prepare()
        proposal["policy_sha256"] = "0" * 64

        with self.assertRaisesRegex(
            ValueError, "stale or modified proposal"
        ):
            self.qualify(proposal)


if __name__ == "__main__":
    unittest.main()
