from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from devpilot import admission, memory_recovery as recovery, queue, resource_history as history


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.host = dict(ram=dict(available=12*1024**3), swap=dict(percent=5))

    def monitor(self, samples):
        proc = Mock()
        proc.wait.side_effect = [subprocess.TimeoutExpired('fixture', 2) for _ in samples]+[0]
        with patch.object(admission, 'pressure', side_effect=samples), patch.object(
                admission, 'memory', return_value=self.host):
            return admission.wait_agent(proc, 60, self.root)

    def test_short_spikes_reset(self):
        self.assertEqual(self.monitor([5, 6, 0, 7, 8]), 0)
        data = (self.root/'memory.jsonl').read_text().splitlines()
        self.assertEqual([json.loads(s)['streak'] for s in data], [1,2,0,1,2])

    def test_persistent_or_severe(self):
        for series in ([5,5,5],[20]):
            with self.assertRaisesRegex(ValueError, 'memory_stall'):
                self.monitor(series)

    def test_hard_limits(self):
        self.host['swap']['percent'] = 60
        with self.assertRaisesRegex(ValueError, 'swap_pressure'):
            self.monitor([6])
        self.host['ram']['available'] = 0
        with self.assertRaisesRegex(ValueError, 'low_memory'):
            self.monitor([6])

    def test_migration(self):
        with closing(sqlite3.connect(self.root/history.FILE)) as db, db:
            cols = ','.join(k+' REAL' for k in history.METRICS[:-1])
            db.execute('CREATE TABLE samples(ts INTEGER PRIMARY KEY,'+cols+')')
            db.execute('INSERT INTO samples(ts,cpu) VALUES(100,33)')
        self.assertEqual(history.series(self.root,100,130,'psi_full_avg10',10), [])
        history.persist(self.root, dict(cpu={},psi_full_avg10=6), 120)
        for key, value in [('cpu',33),('psi_full_avg10',6)]:
            self.assertEqual(history.series(self.root,100,130,key,10)[0]['hi'],value)

    def test_backoff_persists(self):
        with closing(queue.db_open(self.root)) as db, db:
            row = dict(number=60,digest='abc',base='main')
            recovery.record(db,row,'run1',100)
            event = recovery.pending(db)
            self.assertFalse(recovery.stable(db,event,160,1))
        with closing(queue.db_open(self.root)) as db, db:
            for now,psi in [(220,None),(280,1),(340,2),(400,1),(600,1)]:
                self.assertFalse(recovery.stable(db,recovery.pending(db),now,psi))
            self.assertTrue(recovery.stable(db,recovery.pending(db),660,1))
            db.execute('UPDATE pressure_events SET released=1')
            recovery.record(db,row,'run2',700)
            event = recovery.pending(db)
            self.assertEqual((event['resume'],event['retry']), (1600,0))
            db.execute('UPDATE pressure_events SET released=1')
            recovery.record(db,row,'run3',4000)
            self.assertFalse(recovery.pending(db)['retry'])

    def test_compact_is_local(self):
        token = recovery.recovering.set(True)
        self.addCleanup(recovery.recovering.reset,token)
        with patch.dict('os.environ',{},clear=True):
            self.assertFalse(recovery.compact_context())
        with patch.dict('os.environ',DEVPILOT_OLLAMA_ADAPTIVE='1'):
            self.assertTrue(recovery.compact_context())
