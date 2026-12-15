from contextlib import closing
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot.worker import run_once

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'ticket.json'


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.state = self.root / 'state'
        self.git('init', '-q')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'user.name', 'Test')
        (self.repo / 'file.txt').write_text('base')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD')
        self.ticket = json.loads(EXAMPLE.read_text())

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def run_ticket(self, **kwargs):
        return run_once(self.ticket, self.repo, self.base, self.state, **kwargs)

    def test_simulation_retains_evidence_and_preserves_dirty_checkout(self):
        (self.repo / 'file.txt').write_text('local edit')
        result = self.run_ticket()
        self.assertEqual(result['status'], 'simulated')
        self.assertFalse(result['acceptance_verified'])
        worktree = Path(result['worktree'])
        self.assertEqual((worktree / 'file.txt').read_text(), 'base')
        self.assertEqual((self.repo / 'file.txt').read_text(), 'local edit')
        self.assertEqual(self.git('rev-parse', 'HEAD'), self.base)
        with closing(sqlite3.connect(self.state / 'runs.sqlite3')) as db, db:
            self.assertEqual(db.execute('SELECT status, base_sha FROM runs').fetchone(),
                             ('simulated', self.base))
        events = [json.loads(line)['event'] for line in (worktree.parent / 'events.jsonl').read_text().splitlines()]
        self.assertEqual(events, ['started', 'worktree_created', 'agent_finished', 'simulation_complete'])

    def test_real_agent_blocked(self):
        with self.assertRaises(ValueError):
            self.run_ticket(agent='opencode')
        self.assertFalse(self.state.exists())

    def test_unpinned_base_blocked(self):
        with self.assertRaises(ValueError):
            run_once(self.ticket, self.repo, 'HEAD', self.state)

    def test_nested_state_blocked(self):
        with self.assertRaises(ValueError):
            run_once(self.ticket, self.repo, self.base, self.repo / 'state')

    def test_failure_logged(self):
        with patch('devpilot.worker.SimulatedAgent.run', side_effect=RuntimeError('test failure')):
            with self.assertRaisesRegex(RuntimeError, 'test failure'):
                self.run_ticket()
        with closing(sqlite3.connect(self.state / 'runs.sqlite3')) as db, db:
            self.assertEqual(db.execute('SELECT status, error FROM runs').fetchone(), ('failed', 'test failure'))

    def test_unreconciled_run_blocks(self):
        self.run_ticket()
        with closing(sqlite3.connect(self.state / 'runs.sqlite3')) as db, db:
            db.execute("UPDATE runs SET status='running'")
        with self.assertRaisesRegex(ValueError, 'Unreconciled'):
            self.run_ticket()
