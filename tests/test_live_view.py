import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from devpilot import live_view

class LiveViewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.run="a"*32
        self.folder=self.root/"runs"/self.run
        self.folder.mkdir(parents=True)
        with closing(sqlite3.connect(self.root/"runs.sqlite3")) as db,db:
            db.execute("CREATE TABLE runs(id,ticket_id,status,started_at,finished_at)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",(self.run,"<script>test</script>","running","2026-12-15T10:00:00+00:00",None))
    def event(self,**kwargs):
        return json.dumps(dict(at="2026-12-15T10:00:00+00:00",event="attempt_started",attempt=1,**kwargs)).encode()+b"\n"
    def test_partial_record(self):
        self.assertEqual(len(live_view.parse_events(self.event()+b'{"event":')),1)
    def test_allowlisted_fields(self):
        event=live_view.parse_events(self.event(error="SECRET",path="/private"))[0]
        self.assertNotIn("error",event)
        self.assertNotIn("path",event)
    def test_invalid_records(self):
        self.assertEqual(live_view.parse_events(b'null\n{}\nnot-json\n'),[])
    def test_event_limit(self):
        self.assertEqual(len(live_view.parse_events(self.event()*80)),50)
    def test_missing_file(self):
        self.assertEqual(live_view.tail(self.root,self.run),[])
    def test_tail_limit(self):
        (self.folder/"events.jsonl").write_bytes(b"x"*100000+b"\n"+self.event())
        self.assertEqual(len(live_view.tail(self.root,self.run)),1)
    def test_symlink(self):
        secret=self.root/"secret"
        secret.write_bytes(self.event())
        (self.folder/"events.jsonl").symlink_to(secret)
        with self.assertRaises(OSError):
            live_view.tail(self.root,self.run)
    def test_observe(self):
        (self.folder/"events.jsonl").write_bytes(self.event())
        data=live_view.observe(self.root)
        self.assertEqual(len(data["runs"]),1)
        self.assertEqual(data["runs"][0]["events"][0]["attempt"],1)
        self.assertIsNone(live_view.observe(self.root,"b"*32))
    def test_render_escaping_and_refresh(self):
        html=live_view.render(live_view.observe(self.root),self.run)
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertIn('http-equiv="refresh"',html)
    def test_terminal_stops_refresh(self):
        with closing(sqlite3.connect(self.root/"runs.sqlite3")) as db,db:
            db.execute("UPDATE runs SET status='validated'")
        self.assertEqual(live_view.observe(self.root)["runs"],[])
        html=live_view.render(live_view.observe(self.root,self.run),self.run)
        self.assertNotIn('http-equiv="refresh"',html)
