import tempfile
import unittest
from pathlib import Path
from devpilot.checks import approve,validate_fixture
from devpilot.candidate import manifest,changes

class CheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.ref=self.root/"worktree"
        self.ref.mkdir()
        self.ws=self.root/"workspace"
        self.ws.mkdir()
        (self.ref/"sample.py").write_text("def total(a, b):\n    return a - b\n")
        (self.ws/"sample.py").write_text("def total(a, b):\n    return a + b\n")
        self.ticket={"allowed_paths":["sample.py"],"targeted_checks":["fixture"],"global_checks":["verify"]}

    def test_accept(self):
        r=validate_fixture(self.ticket,self.ref,self.ws,{"diff_check":True})
        self.assertEqual(r["status"],"validated")
        self.assertTrue(r["acceptance_verified"])

    def test_reject_wrong(self):
        (self.ws/"sample.py").write_text("def total(a, b):\n    return a * b\n")
        r=validate_fixture(self.ticket,self.ref,self.ws,{})
        self.assertEqual(r["status"],"rejected")
        self.assertFalse(r["acceptance_verified"])

    def test_no_execution(self):
        marker=self.root/"marker"
        (self.ws/"sample.py").write_text(f"open({str(marker)!r},'w').write('bad')\n")
        self.assertEqual(validate_fixture(self.ticket,self.ref,self.ws,{})["status"],"rejected")
        self.assertFalse(marker.exists())

    def test_unknown_check(self):
        with self.assertRaises(ValueError):
            approve(dict(self.ticket,global_checks=["unknown"]))

    def test_other_path(self):
        with self.assertRaises(ValueError):
            approve(dict(self.ticket,allowed_paths=["other.py"]))

    def test_root_symlink(self):
        link=self.root/"link"
        link.symlink_to(self.ws,target_is_directory=True)
        with self.assertRaises(ValueError):
            manifest(link)

    def test_hardlink(self):
        (self.ws/"link.py").hardlink_to(self.ws/"sample.py")
        with self.assertRaises(ValueError):
            manifest(self.ws)

    def test_deleted(self):
        before=manifest(self.ws)
        (self.ws/"sample.py").unlink()
        with self.assertRaises(ValueError):
            changes(before,manifest(self.ws),{"sample.py"})
