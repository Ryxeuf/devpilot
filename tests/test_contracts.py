import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from devpilot import contracts


class ContractTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.directory=self.root/"authorizations"
        self.directory.mkdir(mode=0o700)
        self.path=self.directory/"archipel-22.json"
        self.data=dict(number=22,ticket_sha256="a"*64,policy_sha256="b"*64,
                       repo="/repo",base="c"*40,policy_path="/policy")
        self.path.write_text(json.dumps(self.data))
        self.path.chmod(0o600)
        self.row=dict(number=22,status="pending",digest="a"*64,deps="[21]",
                      payload=json.dumps(dict(ticket=dict(profile="local-registry"))))

    def test_exact_binding(self):
        with patch("devpilot.lifecycle.remote_main",return_value="c"*40),patch("devpilot.queue.authorize") as auth:
            contracts.admit(self.root,[self.row])
            done=dict(number=21,status="done")
            for override in (dict(status="failed"),dict(status="rejected"),dict(digest="f"*64)):
                contracts.admit(self.root,[done,dict(self.row,**override)])
            auth.assert_not_called()
            contracts.admit(self.root,[done,self.row])
            auth.assert_called_once_with(self.root,22,"a"*64,"/repo","c"*40,"/policy",expected_policy="b"*64)

    def test_stale(self):
        with patch("devpilot.lifecycle.remote_main",return_value="d"*40),patch("devpilot.queue.authorize") as auth:
            contracts.admit(self.root,[dict(self.row,deps="[]")])
            auth.assert_not_called()

    def test_private_regular_only(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            contracts.binding(self.root,22)
        other=self.path.rename(self.root/"elsewhere")
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            contracts.binding(self.root,22)

    def test_no_extra_keys(self):
        self.path.write_text(json.dumps(dict(self.data,command="ignored")))
        with self.assertRaises(ValueError):
            contracts.binding(self.root,22)
