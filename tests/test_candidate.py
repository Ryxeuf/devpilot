import tempfile
import unittest
from pathlib import Path
from devpilot.candidate import manifest,changes,selection,approved_path,candidate_diff,copy_workspace

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.src=self.root/"source"
        self.src.mkdir()
        (self.src/"a.py").write_text("x = 1\n")
        (self.src/"b.py").write_text("y = 1\n")
        self.before=manifest(self.src)
        self.dst=self.root/"workspace"
        copy_workspace(self.src,self.dst,self.before)

    def test_allowed(self):
        (self.dst/"a.py").write_text("x = 2\n")
        self.assertEqual(changes(self.before,manifest(self.dst),{"a.py"}),["a.py"])
        self.assertIn("+x = 2",candidate_diff(self.src,self.dst,["a.py"]))

    def test_unapproved(self):
        (self.dst/"b.py").write_text("y = 2\n")
        with self.assertRaises(ValueError):
            changes(self.before,manifest(self.dst),{"a.py"})

    def test_new(self):
        (self.dst/"new.py").write_text("x\n")
        with self.assertRaises(ValueError):
            changes(self.before,manifest(self.dst),{"a.py"})

    def test_symlink(self):
        (self.dst/"a.py").unlink()
        (self.dst/"a.py").symlink_to(self.src/"a.py")
        with self.assertRaises(ValueError):
            manifest(self.dst)

    def test_mode(self):
        (self.dst/"a.py").chmod(0o755)
        with self.assertRaises(ValueError):
            changes(self.before,manifest(self.dst),{"a.py"})

    def test_protected(self):
        for p in ("tests/a.py",".github/a.js","opencode.json","tools/a.py","../a.py","scripts/a.py"):
            self.assertFalse(approved_path(p))
        with self.assertRaises(ValueError):
            selection({"allowed_paths":["missing.py"]},self.before)

    def test_empty(self):
        with self.assertRaises(ValueError):
            changes(self.before,manifest(self.dst),{"a.py"})
