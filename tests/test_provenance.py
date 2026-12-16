
"""DA-04: GitHub provenance and fail-closed verification."""

import hashlib
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from devpilot import provenance
from devpilot.contract_builder import canonical


class ProvenanceTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        self.root = Path(tmp.name).resolve()
        self.state = self.root / "state"
        self.repo = self.root / "repo"

        self.repo.mkdir()
        self.state.mkdir(mode=0o700)

        self.directory = self.state / "trust"
        self.directory.mkdir(mode=0o700)

        self.policy = {
            "version": 1,
            "project": "archipel",
            "remote": "Ryxeuf/archipel",
            "repo": str(self.repo),
            "branch": "main",
            "enabled": True,
            "authors": ["Ryxeuf"],
            "editable": ["src/game.py"],
            "required_checks": ["regression"],
            "max_attempts": 2,
        }

        self.identity = {
            "version": 1,
            "repository_id": "repository-node",
            "authors": {
                "Ryxeuf": "owner-node",
            },
        }

        self.payload = {
            "priority": 50,
            "depends_on": [],
            "ticket": {
                "schema_version": 1,
                "id": "DA-04-FIXTURE",
                "profile": "local-registry",
                "objective": "Correct game behavior",
                "context_paths": ["src/test_game.py"],
                "allowed_paths": ["src/game.py"],
                "acceptance_criteria": [
                    "Feature behaves correctly"
                ],
                "targeted_checks": ["feature"],
                "global_checks": ["regression"],
                "max_attempts": 2,
            },
        }

        self.row = {
            "number": 42,
            "status": "pending",
            "payload": canonical(self.payload),
            "digest": hashlib.sha256(
                canonical(self.payload).encode()
            ).hexdigest(),
        }

        self.remote = {
            "id": "repository-node",
            "nameWithOwner": "Ryxeuf/archipel",
            "defaultBranchRef": {
                "name": "main",
                "target": {
                    "oid": "a" * 40,
                },
            },
            "issue": {
                "id": "issue-node",
                "number": 42,
                "state": "OPEN",
                "body": self.body(),
                "createdAt": "2026-12-16T12:00:00Z",
                "lastEditedAt": None,
                "includesCreatedEdit": False,
                "authorAssociation": "OWNER",
                "author": {
                    "login": "Ryxeuf",
                    "id": "owner-node",
                },
                "labels": {
                    "totalCount": 1,
                    "nodes": [
                        {"name": "devpilot-ready"}
                    ],
                    "pageInfo": {
                        "hasNextPage": False,
                    },
                },
            },
        }

        self.write_config()

    def body(self):
        fence = chr(96) * 3

        return (
            "Development ticket\n\n"
            + fence
            + "devpilot\n"
            + json.dumps(self.payload)
            + "\n"
            + fence
            + "\n"
        )

    def write_config(self):
        for name, value in (
            ("archipel.json", self.policy),
            ("archipel-identity.json", self.identity),
        ):
            path = self.directory / name
            path.write_text(json.dumps(value))
            path.chmod(0o600)

    def verify(self):
        return provenance.verify(
            self.state,
            self.row,
            self.remote,
        )

    def test_valid_provenance(self):
        result = self.verify()

        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["author"], "Ryxeuf")
        self.assertEqual(result["base"], "a" * 40)
        self.assertEqual(
            result["ticket_sha256"],
            self.row["digest"],
        )
        self.assertFalse(result["execution_enabled"])

        evidence = dict(result)
        digest = evidence.pop("provenance_sha256")

        self.assertEqual(
            digest,
            hashlib.sha256(
                canonical(evidence).encode()
            ).hexdigest(),
        )

    def test_deterministic(self):
        self.assertEqual(self.verify(), self.verify())

    def test_wrong_repository_identity(self):
        self.remote["id"] = "other-repository"

        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_repository_name(self):
        self.remote["nameWithOwner"] = "Other/archipel"

        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_branch(self):
        self.remote["defaultBranchRef"]["name"] = "develop"

        with self.assertRaises(ValueError):
            self.verify()

    def test_invalid_base(self):
        self.remote["defaultBranchRef"]["target"]["oid"] = "bad"

        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_issue_number(self):
        self.remote["issue"]["number"] = 43

        with self.assertRaises(ValueError):
            self.verify()

    def test_closed_issue(self):
        self.remote["issue"]["state"] = "CLOSED"

        with self.assertRaises(ValueError):
            self.verify()

    def test_edited_issue(self):
        self.remote["issue"]["lastEditedAt"] = (
            "2026-12-16T12:05:00Z"
        )

        with self.assertRaises(ValueError):
            self.verify()

    def test_created_edit(self):
        self.remote["issue"]["includesCreatedEdit"] = True

        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_edit_metadata(self):
        del self.remote["issue"]["lastEditedAt"]

        with self.assertRaises(ValueError):
            self.verify()

    def test_untrusted_author(self):
        self.remote["issue"]["author"]["login"] = "Other"

        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_author_identity(self):
        self.remote["issue"]["author"]["id"] = "other-node"

        with self.assertRaises(ValueError):
            self.verify()

    def test_wrong_author_association(self):
        self.remote["issue"]["authorAssociation"] = "NONE"

        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_author(self):
        self.remote["issue"]["author"] = None

        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_label(self):
        self.remote["issue"]["labels"]["nodes"] = []
        self.remote["issue"]["labels"]["totalCount"] = 0

        with self.assertRaises(ValueError):
            self.verify()

    def test_incomplete_labels(self):
        self.remote["issue"]["labels"]["pageInfo"][
            "hasNextPage"
        ] = True

        with self.assertRaises(ValueError):
            self.verify()

    def test_modified_remote_payload(self):
        self.payload["ticket"]["objective"] = "Different task"
        self.remote["issue"]["body"] = self.body()

        with self.assertRaises(ValueError):
            self.verify()

    def test_modified_local_digest(self):
        self.row["digest"] = "0" * 64

        with self.assertRaises(ValueError):
            self.verify()

    def test_disabled_trust(self):
        self.policy["enabled"] = False
        self.write_config()

        with self.assertRaises(ValueError):
            self.verify()

    def test_scope_revoked(self):
        self.policy["editable"] = ["src/other.py"]
        self.write_config()

        with self.assertRaises(ValueError):
            self.verify()

    def test_public_identity_file(self):
        path = self.directory / "archipel-identity.json"
        path.chmod(0o644)

        with self.assertRaises(ValueError):
            self.verify()

    def test_non_pending_issue(self):
        self.row["status"] = "done"

        with self.assertRaises(ValueError):
            self.verify()

    def test_no_authorization_created(self):
        self.verify()

        self.assertFalse(
            (self.state / "authorizations").exists()
        )

    def test_revalidate_unchanged(self):
        previous = self.verify()

        with patch.object(
            provenance,
            "fetch",
            return_value=self.remote,
        ):
            current = provenance.revalidate(
                self.state,
                self.row,
                previous,
            )

        self.assertEqual(previous, current)

    def test_revalidate_changed_base(self):
        previous = self.verify()

        self.remote["defaultBranchRef"]["target"]["oid"] = (
            "b" * 40
        )

        with patch.object(
            provenance,
            "fetch",
            return_value=self.remote,
        ):
            with self.assertRaisesRegex(
                ValueError,
                "GitHub provenance changed",
            ):
                provenance.revalidate(
                    self.state,
                    self.row,
                    previous,
                )

    def test_revalidate_changed_body(self):
        previous = self.verify()

        self.remote["issue"]["body"] += "\nAdditional text\n"

        with patch.object(
            provenance,
            "fetch",
            return_value=self.remote,
        ):
            with self.assertRaisesRegex(
                ValueError,
                "GitHub provenance changed",
            ):
                provenance.revalidate(
                    self.state,
                    self.row,
                    previous,
                )

    def test_revalidate_unavailable_api(self):
        previous = self.verify()

        with patch.object(
            provenance,
            "fetch",
            side_effect=OSError("API unavailable"),
        ):
            with self.assertRaises(OSError):
                provenance.revalidate(
                    self.state,
                    self.row,
                    previous,
                )

    def test_stale_real_provenance_revocations(self):
        import copy
        previous=self.verify()
        self.row["base"]=previous["base"]
        self.remote["defaultBranchRef"]["target"]["oid"]="b"*40
        baseline=copy.deepcopy(self.remote)
        with patch.object(provenance,"fetch",side_effect=lambda n:self.remote):
            self.assertEqual(provenance.revalidate_stale(self.state,self.row,previous,"b"*40)["base"],"b"*40)
            for key,value in (("lastEditedAt","2026-12-16T13:00:00Z"),("includesCreatedEdit",True),("author",{"login":"Ryxeuf","id":"other"}),("labels",{"nodes":[],"totalCount":0,"pageInfo":{"hasNextPage":False}}),("body",self.body()+"changed")):
                with self.subTest(key=key):
                    self.remote=copy.deepcopy(baseline)
                    self.remote["issue"][key]=value
                    with self.assertRaises(ValueError):
                        provenance.revalidate_stale(self.state,self.row,previous,"b"*40)
            self.remote=baseline
            self.policy["enabled"]=False
            self.write_config()
            with self.assertRaises(ValueError):
                provenance.revalidate_stale(self.state,self.row,previous,"b"*40)


if __name__ == "__main__":
    unittest.main()
