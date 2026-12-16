
import hashlib
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from devpilot import contract_builder as builder
from devpilot import catalog


class BuilderTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.state = Path(temp.name).resolve()
        self.directory = self.state / "trust"
        self.directory.mkdir(mode=0o700)

        self.repo = self.state / "repo"
        self.repo.mkdir()

        self.base = "a" * 40
        self.source = "src/game.js"
        self.test = "src/test_game.py"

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

        self.checks = {
            "version": 1,
            "checks": {
                name: {
                    "runtime": "python3",
                    "script": self.test,
                    "timeout": 30,
                    "files": [self.source, self.test],
                }
                for name in ("feature", "regression")
            },
        }

        self.payload = {
            "priority": 50,
            "depends_on": [],
            "ticket": {
                "schema_version": 1,
                "id": "DA-02-TEST",
                "profile": "local-registry",
                "objective": "Implement feature",
                "context_paths": [self.test],
                "allowed_paths": [self.source],
                "acceptance_criteria": ["Feature works"],
                "targeted_checks": ["feature"],
                "global_checks": ["regression"],
                "max_attempts": 2,
            },
        }

        self.write_config()

    def write_config(self):
        for name, value in (
            ("archipel.json", self.policy),
            ("archipel-checks.json", self.checks),
        ):
            path = self.directory / name
            path.write_text(json.dumps(value))
            path.chmod(0o600)

    def row(self):
        payload = builder.canonical(self.payload)

        return {
            "number": 42,
            "status": "pending",
            "payload": payload,
            "digest": hashlib.sha256(
                payload.encode()
            ).hexdigest(),
        }

    def prepare(self, author="Ryxeuf", row=None):
        with patch.object(builder, "verify_base"), \
             patch.object(builder, "verify_files"):
            return builder.prepare(
                self.state,
                self.row() if row is None else row,
                author,
                self.base,
            )

    def test_valid_proposal(self):
        result = self.prepare()

        self.assertEqual(result["status"], "prepared")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["number"], 42)
        self.assertEqual(result["base"], self.base)
        self.assertEqual(
            result["policy"]["editable"], [self.source]
        )

    def test_deterministic(self):
        self.assertEqual(self.prepare(), self.prepare())

    def test_policy_digest(self):
        result = self.prepare()

        raw = (
            builder.canonical(result["policy"]) + "\n"
        ).encode()

        self.assertEqual(
            result["policy_sha256"],
            hashlib.sha256(raw).hexdigest(),
        )

    def test_no_authorization_created(self):
        self.prepare()

        self.assertFalse(
            (self.state / "authorizations").exists()
        )
        self.assertFalse(
            (self.state / "queue.sqlite3").exists()
        )

    def test_untrusted_author(self):
        with self.assertRaises(ValueError):
            self.prepare("unknown")

    def test_digest_mismatch(self):
        row = self.row()
        row["digest"] = "b" * 64

        with self.assertRaises(ValueError):
            self.prepare(row=row)

    def test_terminal_ticket(self):
        row = self.row()
        row["status"] = "done"

        with self.assertRaises(ValueError):
            self.prepare(row=row)

    def test_unknown_check(self):
        self.payload["ticket"]["targeted_checks"] = [
            "unknown"
        ]

        with self.assertRaises(ValueError):
            self.prepare()

    def test_missing_regression(self):
        self.payload["ticket"]["global_checks"] = [
            "feature"
        ]

        with self.assertRaises(ValueError):
            self.prepare()

    def test_disabled_trust(self):
        self.policy["enabled"] = False
        self.write_config()

        with self.assertRaises(ValueError):
            self.prepare()

    def test_untrusted_runtime(self):
        self.checks["checks"]["feature"]["runtime"] = "sh"
        self.write_config()

        with self.assertRaises(ValueError):
            catalog.load(self.state)

    def test_catalog_extra_command(self):
        self.checks["checks"]["feature"]["command"] = "echo"
        self.write_config()

        with self.assertRaises(ValueError):
            catalog.load(self.state)

    def test_catalog_public_file(self):
        path = self.directory / "archipel-checks.json"
        path.chmod(0o644)

        with self.assertRaises(ValueError):
            catalog.load(self.state)

    def test_catalog_missing_script(self):
        self.checks["checks"]["feature"]["files"] = [
            self.source
        ]
        self.write_config()

        with self.assertRaises(ValueError):
            catalog.load(self.state)

    def test_editable_check_script(self):
        self.checks["checks"]["feature"]["script"] = self.source
        self.write_config()

        with self.assertRaises(ValueError):
            self.prepare()

    def test_stale_base(self):
        with patch.object(
            builder, "git",
            side_effect=[
                str(self.repo),
                self.base,
                "b" * 40,
            ],
        ):
            with self.assertRaises(ValueError):
                builder.verify_base(self.repo, self.base)

    def test_missing_projected_file(self):
        with patch.object(builder, "git", return_value=""):
            with self.assertRaises(ValueError):
                builder.verify_files(
                    self.repo, self.base, [self.source]
                )

    def test_symlink_projected_file(self):
        with patch.object(
            builder, "git",
            return_value="120000 blob abc\t" + self.source,
        ):
            with self.assertRaises(ValueError):
                builder.verify_files(
                    self.repo, self.base, [self.source]
                )


if __name__ == "__main__":
    unittest.main()

