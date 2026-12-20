import tempfile
import unittest
from pathlib import Path
from devpilot.stage_focus import excerpt, restrict
from devpilot.streaming import Session
from devpilot.tool_compat import WRITE, ToolFrames


class Focus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.objective = ("Stage 1/2. Only play.html. navigation.cjs is read-only. "
                          "play.html, fonction sailingStatus vers la ligne 1556 et "
                          "navigation.cjs, traitement de course vers les lignes 70 à 104.")

    def preview(self, name):
        return excerpt(self.root, {"allowed_paths":[name], "objective":self.objective})

    def test_scoped_context(self):
        for name, start in (("play.html",1551), ("navigation.cjs",65)):
            (self.root/name).write_text("".join(f"row-{i}!\n" for i in range(1,1800)))
            text = self.preview(name)
            self.assertIn(f"offset={start} limit=48",text)
            self.assertIn(f"row-{start}!",text)
            self.assertNotIn(f"row-{start+48}!",text)

    def test_no_fallback_to_full_file(self):
        path = self.root/"play.html"
        for content in ("private", "\n"*1555+"x"*8000):
            path.write_text(content)
            self.assertEqual(self.preview(path.name),"")
        path.unlink()
        path.symlink_to(self.root/"missing")
        with self.assertRaises(ValueError):
            self.preview(path.name)
        with self.assertRaises(ValueError):
            self.preview("../other")

    def tools(self, n, names, tokens=16384):
        session = Session(8,tokens,900)
        for _ in range(n):
            self.assertIsNotNone(session.reserve(2048))
        history = [{"function":{"name":name,"arguments":"{}"}} for name in names]
        obj = {"max_tokens":2048,"messages":[{"tool_calls":history}],
               "tools":[{"function":{"name":name}} for name in WRITE]}
        metrics = {}
        restrict(obj,session,metrics)
        self.assertEqual(len(history),len(names))
        return ToolFrames(obj).names,metrics

    def test_reserve(self):
        self.assertEqual(self.tools(5,["read"])[0],WRITE)
        for n in (6,7,8):
            names,metrics = self.tools(n,["read"])
            self.assertEqual(names,{"edit","write"})
            self.assertEqual(metrics["stage_remaining"],9-n)
        self.assertEqual(self.tools(2,["read"],8192)[0],{"edit","write"})
        self.assertIn("read",self.tools(1,[],6144)[0])
        self.assertEqual(self.tools(6,[])[0],{"edit","write"})

    def test_duplicates(self):
        names,metrics = self.tools(3,["grep","grep"])
        self.assertEqual(metrics["repeated_queries"],1)
        self.assertNotIn("grep",names)
        self.assertEqual(self.tools(4,["read","edit","read"])[1]["repeated_queries"],0)
