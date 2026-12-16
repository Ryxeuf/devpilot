"""DA-05B: real local Git, SQLite and bwrap, simulated GitHub transport."""
import json
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import test_da05_integration as fixture
from devpilot import reception, queue, publisher, catalog
from devpilot import auto_admission as a


class DA05BIntegration(fixture.DA05Integration):
    # Reuse fixture setup, not the seven DA-05 test cases.
    def setUp(self):
        super().setUp()
        self.script = reception.TEST_PREFIX + 'demo.py'
        self.manifest = {'version': 1, 'checks': {'reception-demo': {
            'script': self.script, 'assertion': 'feature missing'}}}
        self.write_repo(reception.MANIFEST, json.dumps(self.manifest))
        # Read the projected application file without depending on sys.path.
        self.write_repo(self.script, 'from pathlib import Path\n'
                        'assert Path("/workspace/game.py").read_text() == "VALUE = 2\\n", "feature missing"\n')
        self.advance_base()
        self.write('archipel-reception.json', {'version': 1, 'enabled': True})
        path = self.config / 'archipel-checks.json'
        local = json.loads(path.read_text()); del local['checks']['feature']
        self.write(path.name, local)
        del self.rules['feature']
        self.write('archipel-qualification.json', dict(version=1, checks=self.rules))
        payload = json.loads(self.issue['body'].split('```devpilot\n')[1].split('\n```')[0])
        payload['ticket']['targeted_checks'] = ['reception-demo']
        self.issue['body'] = '```devpilot\n' + json.dumps(payload) + '\n```'
        self.remote['issue']['body'] = self.issue['body']
        self.assertEqual(queue.sync(self.state, [self.issue])['errors'], [])

    def write_repo(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def advance_base(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'reception fixture')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.remote['defaultBranchRef']['target']['oid'] = self.base

    def test_remote_reception_admission(self):
        row = self.ready()
        policy = json.loads(Path(row['policy_path']).read_text())
        self.assertEqual(set(policy['required']), {'regression', 'reception-demo'})
        self.assertIn(self.script, policy['files'])
        self.assertIn(reception.MANIFEST, policy['files'])
        self.assertNotIn(self.script, policy['editable'])
        self.assertIsNone(self.admit())

    def test_remote_opt_in_revoked(self):
        row = self.ready()
        (self.config / 'archipel-reception.json').unlink()
        with self.assertRaises(ValueError):
            a.guard(self.state, row)

    def test_remote_wrong_assertion(self):
        self.manifest['checks']['reception-demo']['assertion'] = 'wrong reason'
        self.write_repo(reception.MANIFEST, json.dumps(self.manifest))
        self.advance_base()
        self.assertEqual(self.admit()['status'], 'admission_blocked')
        self.assertEqual(self.row()['status'], 'pending')

    def test_remote_already_passing(self):
        self.write_repo('game.py', 'VALUE = 2\n')
        self.advance_base()
        self.assertEqual(self.admit()['status'], 'admission_blocked')
        self.assertEqual(self.row()['status'], 'pending')

    def test_remote_manifest_changed(self):
        row = self.ready()
        self.manifest['checks']['reception-demo']['assertion'] = 'different reason'
        self.write_repo(reception.MANIFEST, json.dumps(self.manifest))
        self.advance_base()
        with self.assertRaises(ValueError):
            a.guard(self.state, row)

    def test_remote_publication_revoked(self):
        self.ready()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='validated',run_id='fixture' WHERE number=42")
        with patch.object(publisher, 'fetch_issues', return_value=[self.issue]):
            publisher.verify_ticket(self.state, 'fixture')
            (self.config / 'archipel-reception.json').unlink()
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state, 'fixture')

    def test_remote_uncommitted_manifest_ignored(self):
        self.write_repo(reception.MANIFEST, '{}')
        self.assertIn('reception-demo', catalog.load(self.state))
        self.assertEqual(self.admit()['status'], 'ready')


# unittest ignores shadowed inherited test methods that are not callable.
for name in fixture.DA05Integration.__dict__:
    if name.startswith('test_'):
        setattr(DA05BIntegration, name, None)
