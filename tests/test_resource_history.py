from pathlib import Path
import tempfile
import unittest
from contextlib import closing
from devpilot import resource_history as h

class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.now=1800000000
    def sample(self,cpu=20):
        return {"cpu":{"cpu":cpu},"ram":{"percent":30},"gpu":[{"utilization":40,"used_mib":1024,"total_mib":8192}],"disk":{"sda":[1048576,0]}}
    def test_extract(self):
        v=h.extract(self.sample())
        self.assertEqual(v["vram"],12.5)
        self.assertEqual(v["disk_read"],1)
        self.assertIsNone(v["swap"])
    def test_persist_deduplicate(self):
        self.assertTrue(h.persist(self.root,self.sample(),self.now))
        self.assertFalse(h.persist(self.root,self.sample(99),self.now+1))
        self.assertEqual(h.summary(h.series(self.root,self.now,self.now+10,"cpu",10))["mean"],20)
    def test_reopen(self):
        h.persist(self.root,self.sample(),self.now)
        with closing(h.connect(self.root)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],1)
    def test_aggregate(self):
        h.persist(self.root,self.sample(20),self.now)
        h.persist(self.root,self.sample(60),self.now+10)
        v=h.summary(h.series(self.root,self.now,self.now+300,"cpu",300))
        self.assertEqual(v,{"n":2,"mean":40,"min":20,"max":60})
    def test_missing_not_zero(self):
        h.persist(self.root,self.sample(),self.now)
        self.assertEqual(h.summary(h.series(self.root,self.now,self.now+10,"swap",10))["n"],0)
    def test_retention(self):
        h.persist(self.root,self.sample(),self.now)
        h.persist(self.root,self.sample(),self.now+86410)
        with closing(h.connect(self.root)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM rollups WHERE metric='cpu'").fetchone()[0],2)
        h.persist(self.root,self.sample(),self.now+2592300)
        with closing(h.connect(self.root)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM rollups WHERE metric='cpu'").fetchone()[0],2)
    def test_partial_rollup_excluded(self):
        h.persist(self.root,self.sample(),self.now)
        self.assertEqual(h.series(self.root,self.now+1,self.now+300,"cpu",300),[])
    def test_range_validation(self):
        for metric,bucket in (("cpu; DROP TABLE samples",10),("cpu",2)):
            with self.assertRaises(ValueError):
                h.series(self.root,self.now,self.now+100,metric,bucket)
        with self.assertRaises(ValueError):
            h.window("bad")
    def test_empty(self):
        self.assertEqual(h.series(self.root,self.now,self.now+100,"cpu"),[])
        self.assertFalse((self.root/h.FILE).exists())
        self.assertIsNone(h.summary([])["mean"])
    def test_symlink(self):
        target=self.root/"other"
        target.write_text("unchanged")
        (self.root/h.FILE).symlink_to(target)
        with self.assertRaises(OSError):
            h.persist(self.root,self.sample(),self.now)
        self.assertEqual(target.read_text(),"unchanged")
    def test_chart(self):
        self.assertIn("Aucune mesure",h.chart([],self.now,self.now+100))
        self.assertIn("<svg",h.chart([{"t":self.now,"n":1,"total":30,"hi":30}],self.now,self.now+100))
    def test_render_empty(self):
        html=h.render(self.root)
        self.assertIn("Historique des ressources",html)
        self.assertIn("Aucune mesure",html)
