import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from devpilot import adaptive, stage_focus


class Isolation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ticket = {"allowed_paths":["src/play.html"], "targeted_checks":["scenario"]}
        (self.root/"src").mkdir()
        for name in ("play.html","navigation.cjs"):
            (self.root/"src"/name).write_text("original")

    def test_scoped_bind(self):
        args = stage_focus.mounts(self.root,self.ticket,True)
        self.assertEqual(args,["--ro-bind",str(self.root),"/workspace","--bind",
                               str(self.root/"src/play.html"),"/workspace/src/play.html"])
        self.assertEqual(stage_focus.mounts(self.root,self.ticket,False)[0],"--bind")
        for path in ("../escape","/tmp/escape","missing"):
            with self.assertRaises(ValueError):
                stage_focus.mounts(self.root,dict(allowed_paths=[path]),True)
        file=self.root/"src/play.html"
        file.unlink()
        file.symlink_to("navigation.cjs")
        with self.assertRaises(ValueError):
            stage_focus.mounts(self.root,self.ticket,True)

    @unittest.skipUnless(shutil.which("bwrap"),"Bubblewrap required")
    def test_actual_stage_mount(self):
        script = """
from pathlib import Path
a=Path('/workspace/src/play.html')
b=a.with_name('navigation.cjs')
assert b.read_text()=='original'
a.write_text('edited')
for op in (lambda:b.write_text('wrong'), b.unlink, lambda:b.with_name('extra').touch()):
    try:
        op()
    except OSError:
        continue
    raise AssertionError('read-only projection modified')
"""
        subprocess.run(["bwrap","--unshare-user","--ro-bind","/usr","/usr","--symlink","usr/lib","/lib",
                        "--symlink","usr/lib64" if Path("/usr/lib64").is_dir() else "usr/lib","/lib64",
                        *stage_focus.mounts(self.root,self.ticket,True),
                        "--","/usr/bin/python3","-B","-c",script],timeout=10,check=True)
        self.assertEqual((self.root/"src/play.html").read_text(),"edited")
        self.assertEqual((self.root/"src/navigation.cjs").read_text(),"original")

    def test_pinned_scenario(self):
        name="archipel-m2/multiplayer/test_reception_demo.py"
        file=self.root/name
        file.parent.mkdir(parents=True)
        file.write_text("manual=true\nhas('Trajet 25 %')\n"+"x"*5000)
        policy=SimpleNamespace(data=dict(checks={"scenario":dict(script=name)},files=[name]))
        def sample(selected=()):
            return stage_focus.scenarios(self.root,self.ticket,policy,selected)
        self.assertIn("Trajet 25 %",sample())
        self.assertIn("manual=true",sample())
        self.assertLess(len(sample()),2500)
        self.assertEqual(sample(["other"]),"")
        policy.data["editable"]=[name]
        self.assertEqual(sample(),"")

    def test_retry_slots(self):
        two=dict(technical=2,functional=0)
        adaptive.check_retry_class("assertion",two)
        with self.assertRaisesRegex(ValueError,"technical_retry_limit"):
            adaptive.check_retry_class("budget",two)
        adaptive.check_retry_class("assertion",dict(technical=0,functional=1))
        with self.assertRaisesRegex(ValueError,"functional_retry_limit"):
            adaptive.check_retry_class("assertion",dict(technical=0,functional=2))
        with self.assertRaisesRegex(ValueError,"retry_limit"):
            adaptive.check_retry_class("assertion",dict(technical=3,functional=0),legacy_only=True)
