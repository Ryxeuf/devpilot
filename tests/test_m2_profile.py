import unittest
from pathlib import Path
from devpilot import m2_profile
from devpilot.candidate import approved_path

class M2Tests(unittest.TestCase):
    def test_scope(self):
        for name in ("test_motion.cjs","test_atlas.py"):
            self.assertFalse(approved_path(m2_profile.PREFIX+name))
        self.assertTrue(approved_path(m2_profile.TARGET))

    def test_profile(self):
        t={"id":m2_profile.TICKET,"allowed_paths":[m2_profile.TARGET,m2_profile.TRACE],
           "targeted_checks":list(m2_profile.IDS),"global_checks":[]}
        self.assertEqual(set(m2_profile.approved(t)),m2_profile.IDS)
        t["targeted_checks"].append("arbitrary")
        with self.assertRaises(ValueError):
            m2_profile.approved(t)

    def test_projection(self):
        files=set(m2_profile.FILES)|{m2_profile.TRACE}
        dirs={str(p) for n in files for p in Path(n).parents if str(p)!="."}
        before={n:("file",420,"") for n in files|dirs|{"backend/.env",".git"}}
        self.assertEqual(set(m2_profile.projection(before)),files|dirs)

    def test_missing(self):
        with self.assertRaises(ValueError):
            m2_profile.projection({})

    def test_sandbox(self):
        args=m2_profile.sandbox(Path("/tmp/example"))
        self.assertIn("--unshare-all",args)
        self.assertNotIn("--bind",args)
        self.assertNotIn("/relay",args)
