
import hashlib
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from devpilot import qualification_evidence as qe
from devpilot.contract_builder import canonical


class EvidenceTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.state = Path(tmp.name).resolve()
        self.policy = {"version": 1}
        self.logs = {"feature": b"Expected assertion\n"}

        self.evidence = {
            "version": 1,
            "number": 42,
            "status": "qualified",
            "execution_enabled": False,
            "policy_sha256": self.hash(
                (canonical(self.policy) + "\n").encode()
            ),
            "checks": {
                "feature": {
                    "log_sha256": self.hash(
                        self.logs["feature"]
                    )
                }
            },
        }

        self.seal()

    def hash(self, raw):
        return hashlib.sha256(raw).hexdigest()

    def seal(self):
        self.evidence.pop("evidence_sha256", None)
        self.evidence["evidence_sha256"] = self.hash(
            canonical(self.evidence).encode()
        )

    def persist(self):
        return qe.persist(
            self.state,
            self.evidence,
            self.policy,
            self.logs,
        )

    def test_persistence(self):
        path = self.persist()

        self.assertTrue(path.is_dir())
        self.assertEqual(
            path.name,
            self.evidence["evidence_sha256"],
        )
        self.assertEqual(
            (path / "check-feature.log").read_bytes(),
            self.logs["feature"],
        )

        qe.verify_bundle(
            path, self.evidence, self.policy
        )

    def test_private_permissions(self):
        path = self.persist()

        self.assertEqual(path.stat().st_mode & 0o777, 0o700)

        for file in path.iterdir():
            self.assertEqual(
                file.stat().st_mode & 0o777,
                0o600,
            )

    def test_idempotent(self):
        first = self.persist()
        second = self.persist()

        self.assertEqual(first, second)
        self.assertEqual(list(first.parent.iterdir()), [first])

    def test_modified_evidence(self):
        self.evidence["number"] = 43

        with self.assertRaises(ValueError):
            self.persist()

    def test_modified_policy(self):
        self.policy["version"] = 2

        with self.assertRaises(ValueError):
            self.persist()

    def test_modified_log(self):
        self.logs["feature"] = b"unexpected"

        with self.assertRaises(ValueError):
            self.persist()

    def test_missing_log(self):
        self.logs.clear()

        with self.assertRaises(ValueError):
            self.persist()

    def test_corrupted_existing_bundle(self):
        path = self.persist()
        (path / "check-feature.log").write_bytes(b"modified")

        with self.assertRaises(ValueError):
            self.persist()

    def test_rejected_evidence(self):
        self.evidence["status"] = "rejected"
        self.seal()

        self.assertTrue(self.persist().is_dir())

    def test_execution_forbidden(self):
        self.evidence["execution_enabled"] = True
        self.seal()

        with self.assertRaises(ValueError):
            self.persist()

    def test_atomic_failure(self):
        with patch.object(
            qe,
            "write_private",
            side_effect=OSError("disk failure"),
        ):
            with self.assertRaises(OSError):
                self.persist()

        issue = (
            self.state
            / "qualifications"
            / "archipel"
            / "42"
        )

        self.assertEqual(list(issue.iterdir()), [])

    def test_symlink_directory(self):
        outside = self.state / "outside"
        outside.mkdir(mode=0o700)

        (self.state / "qualifications").symlink_to(
            outside, target_is_directory=True
        )

        with self.assertRaises(ValueError):
            self.persist()


if __name__ == "__main__":
    unittest.main()
