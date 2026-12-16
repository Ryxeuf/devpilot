
import json
import tempfile
import unittest

from pathlib import Path

from devpilot.trust import load, permits


class TrustTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name).resolve()
        self.directory = self.root / "trust"
        self.directory.mkdir(mode=0o700)

        self.repo = self.root / "repo"
        self.repo.mkdir()

        self.path = self.directory / "archipel.json"

        self.policy = {
            "version": 1,
            "project": "archipel",
            "remote": "Ryxeuf/archipel",
            "repo": str(self.repo),
            "branch": "main",
            "enabled": True,
            "authors": ["Ryxeuf"],
            "editable": [
                "archipel-m2/multiplayer/navigation.cjs"
            ],
            "required_checks": ["m2-regressions"],
            "max_attempts": 2,
        }

        self.ticket = {
            "profile": "local-registry",
            "allowed_paths": self.policy["editable"].copy(),
            "targeted_checks": ["feature"],
            "global_checks": ["m2-regressions"],
            "max_attempts": 2,
        }

    def write(self):
        self.path.write_text(json.dumps(self.policy))
        self.path.chmod(0o600)

    def test_missing_policy(self):
        self.assertIsNone(load(self.root))

    def test_valid_policy(self):
        self.write()
        policy = load(self.root)

        self.assertTrue(policy.enabled)
        self.assertEqual(len(policy.digest), 64)
        self.assertTrue(permits(policy, "Ryxeuf", self.ticket))

    def test_disabled_policy(self):
        self.policy["enabled"] = False
        self.write()
        self.assertFalse(
            permits(load(self.root), "Ryxeuf", self.ticket)
        )

    def test_untrusted_author(self):
        self.write()
        self.assertFalse(
            permits(load(self.root), "stranger", self.ticket)
        )

    def test_author_case(self):
        self.write()
        self.assertTrue(
            permits(load(self.root), "ryxeuf", self.ticket)
        )

    def test_wrong_repository(self):
        self.policy["remote"] = "other/repo"
        self.write()

        with self.assertRaises(ValueError):
            load(self.root)

    def test_wrong_branch(self):
        self.policy["branch"] = "development"
        self.write()

        with self.assertRaises(ValueError):
            load(self.root)

    def test_public_file(self):
        self.write()
        self.path.chmod(0o644)

        with self.assertRaises(ValueError):
            load(self.root)

    def test_public_directory(self):
        self.write()
        self.directory.chmod(0o755)

        with self.assertRaises(ValueError):
            load(self.root)

    def test_symlink(self):
        self.write()
        target = self.root / "external.json"
        self.path.rename(target)
        self.path.symlink_to(target)

        with self.assertRaises(OSError):
            load(self.root)

    def test_protected_path(self):
        self.policy["editable"] = [
            ".github/workflows/tests.yml"
        ]
        self.write()

        with self.assertRaises(ValueError):
            load(self.root)

    def test_scope_exceeded(self):
        self.write()
        self.ticket["allowed_paths"].append("other.js")

        self.assertFalse(
            permits(load(self.root), "Ryxeuf", self.ticket)
        )

    def test_missing_mandatory_check(self):
        self.write()
        self.ticket["global_checks"] = []

        self.assertFalse(
            permits(load(self.root), "Ryxeuf", self.ticket)
        )

    def test_attempt_limit(self):
        self.write()
        self.ticket["max_attempts"] = 3

        self.assertFalse(
            permits(load(self.root), "Ryxeuf", self.ticket)
        )

    def test_wrong_profile(self):
        self.write()
        self.ticket["profile"] = "experimental"

        self.assertFalse(
            permits(load(self.root), "Ryxeuf", self.ticket)
        )

    def test_unknown_field(self):
        self.policy["unexpected"] = True
        self.write()

        with self.assertRaises(ValueError):
            load(self.root)

    def test_duplicate_key(self):
        self.path.write_text('{"version":1,"version":2}')
        self.path.chmod(0o600)

        with self.assertRaises(ValueError):
            load(self.root)


if __name__ == "__main__":
    unittest.main()
