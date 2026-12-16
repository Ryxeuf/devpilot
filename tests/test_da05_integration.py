"""DA-05 local integration: real Git blobs, SQLite, registry and Bubblewrap.

GitHub responses and network fetch are substituted; no remote writes.
"""
import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from devpilot import auto_admission as a, queue, publisher


@unittest.skipUnless(shutil.which('bwrap') and shutil.which('git'), 'Git and Bubblewrap required')
class DA05Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = self.root / 'state'
        self.state.mkdir(mode=0o700)
        self.config = self.state / 'trust'
        self.config.mkdir(mode=0o700)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'DA05 fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('remote', 'add', 'origin', 'https://github.com/Ryxeuf/archipel.git')
        files = {'game.py': 'VALUE = 1\n',
                 'feature.py': 'from game import VALUE\nassert VALUE == 2, "feature missing"\n',
                 'regression.py': 'from game import VALUE\nassert VALUE > 0\n'}
        for name, content in files.items():
            (self.repo / name).write_text(content)
        self.git('add', '.')
        self.git('commit', '-qm', 'baseline')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.policy = dict(version=1, project='archipel', remote=queue.REPO, repo=str(self.repo),
                           branch='main', enabled=True, authors=['Ryxeuf'], editable=['game.py'],
                           required_checks=['regression'], max_attempts=2)
        self.write('archipel.json', self.policy)
        self.write('archipel-identity.json', dict(version=1, repository_id='repo-node', authors={'Ryxeuf':'owner-node'}))
        self.write('archipel-checks.json', dict(version=1, checks={name:dict(runtime='python3', script=name+'.py', timeout=10, files=[name+'.py','game.py']) for name in ('feature','regression')}))
        self.rules = {name:dict(protected={name+'.py':hashlib.sha256((self.repo/(name+'.py')).read_bytes()).hexdigest()}, expected='assertion' if name=='feature' else 'pass', assertion='feature missing' if name=='feature' else None) for name in ('feature','regression')}
        self.write('archipel-qualification.json', dict(version=1, checks=self.rules))
        ticket = dict(schema_version=1,id='DA05-FIXTURE',profile='local-registry',objective='Set VALUE to 2',context_paths=['game.py'],allowed_paths=['game.py'],acceptance_criteria=['VALUE equals 2'],targeted_checks=['feature'],global_checks=['regression'],max_attempts=2)
        body = '```devpilot\n'+json.dumps(dict(ticket=ticket,priority=50,depends_on=[]))+'\n```'
        self.issue = dict(number=42,state='OPEN',body=body,labels=[dict(name=queue.LABEL)])
        self.remote = dict(id='repo-node',nameWithOwner=queue.REPO,defaultBranchRef=dict(name='main',target=dict(oid=self.base)),issue=dict(self.issue,id='issue-node',createdAt='2026-12-16T12:00:00Z',lastEditedAt=None,includesCreatedEdit=False,authorAssociation='OWNER',author=dict(login='Ryxeuf',id='owner-node'),labels=dict(nodes=self.issue['labels'],totalCount=1,pageInfo=dict(hasNextPage=False))))
        self.assertEqual(queue.sync(self.state,[self.issue])['errors'],[])
        for target, kwargs in [(a.provenance,dict(fetch=lambda number:self.remote)), (a,dict(refresh_base=self.local_refresh))]:
            for name, fn in kwargs.items():
                p=patch.object(target,name,side_effect=fn); p.start(); self.addCleanup(p.stop)

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args],text=True,timeout=30).strip()

    def write(self,name,data):
        path=self.config/name
        path.write_text(json.dumps(data)); path.chmod(0o600)

    def local_refresh(self,repo,base):
        a.verify_origin(repo)
        a.builder.verify_base(repo,base)

    def row(self):
        return queue.listing(self.state)[0]

    def admit(self):
        return a.admit(self.state,queue.listing(self.state),threading.Event())

    def ready(self):
        result=self.admit()
        self.assertEqual(result['status'],'ready',result)
        row=self.row()
        self.assertEqual(row['status'],'ready')
        a.guard(self.state,row)
        return row

    def test_real_admission_and_restart(self):
        row=self.ready()
        self.assertIsNone(self.admit())
        self.assertEqual(row,self.row())
        self.assertEqual(self.git('status','--porcelain'),'')

    def test_revoke_before_dispatch(self):
        self.ready()
        self.policy['enabled']=False
        self.write('archipel.json',self.policy)
        with patch.object(queue,'fetch_issues',return_value=[self.issue]), patch('devpilot.lifecycle.remote_main',return_value=self.base), patch('devpilot.worker.run_once') as worker:
            result=queue._dispatch(self.state)
        self.assertEqual(result['status'],'reauthorize',result)
        worker.assert_not_called()

    def test_tampered_log(self):
        row=self.ready()
        log=next((self.state/'qualifications').rglob('check-feature.log'))
        log.write_text('tampered\n')
        with self.assertRaises(ValueError):
            a.guard(self.state,row)

    def test_edited_issue(self):
        row=self.ready()
        self.remote['issue']['lastEditedAt']='2026-12-16T13:00:00Z'
        with self.assertRaises(ValueError):
            a.guard(self.state,row)

    def test_publication_gate_revoked(self):
        self.ready()
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='validated',run_id='fixture' WHERE number=42")
        with patch.object(publisher,'fetch_issues',return_value=[self.issue]):
            publisher.verify_ticket(self.state,'fixture')
            self.policy['enabled']=False
            self.write('archipel.json',self.policy)
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture')

    def test_wrong_baseline_assertion(self):
        self.rules['feature']['assertion']='wrong assertion'
        self.write('archipel-qualification.json',dict(version=1,checks=self.rules))
        result=self.admit()
        self.assertEqual(result['status'],'admission_blocked',result)
        self.assertEqual(self.row()['status'],'pending')
        self.assertFalse((self.state/'automatic-contracts').exists())

    def test_resume_before_sqlite_commit(self):
        with patch.object(queue,'authorize',side_effect=OSError('interrupted')):
            self.assertEqual(self.admit()['status'],'admission_blocked')
        self.assertEqual(self.row()['status'],'pending')
        self.ready()
        self.assertEqual(len(list((self.state/'automatic-contracts').iterdir())),1)

    def test_stale_isolation_guard_real_contract(self):
        self.ready()
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("UPDATE queue SET status='validated',run_id='fixture' WHERE number=42")
        self.git('commit','--allow-empty','-qm','advanced main')
        advanced=self.git('rev-parse','HEAD')
        self.git('update-ref','refs/remotes/origin/main',advanced)
        self.remote['defaultBranchRef']['target']['oid']=advanced
        with patch.object(publisher,'fetch_issues',return_value=[self.issue]):
            publisher.verify_ticket(self.state,'fixture',isolation_base=advanced)
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture')
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture',isolation_base='f'*40)
            self.remote['issue']['lastEditedAt']='2026-12-16T13:00:00Z'
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture',isolation_base=advanced)
            self.remote['issue']['lastEditedAt']=None
            self.remote['issue']['labels']=dict(nodes=[],totalCount=0,pageInfo=dict(hasNextPage=False))
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture',isolation_base=advanced)
            self.remote['issue']['labels']=dict(nodes=self.issue['labels'],totalCount=1,pageInfo=dict(hasNextPage=False))
            log=next((self.state/'qualifications').rglob('check-feature.log'))
            log.write_text('tampered')
            with self.assertRaises(ValueError):
                publisher.verify_ticket(self.state,'fixture',isolation_base=advanced)

    def test_requalification_real_admission_and_reservation(self):
        from devpilot import requalification as rq, publication, prepublication
        old=self.ready()
        run="a"*32
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("UPDATE queue SET status='delivery_isolated',run_id=?,reservation=?,error='stale_base before publication'",(run,run))
        with closing(publication.ledger(self.state)) as db,db:
            prepublication.tables(db)
            db.execute("INSERT INTO prepublication_isolation VALUES(?,?)",(run,json.dumps(dict(run_id=run,base=self.base,repo=str(self.repo),branch="devpilot/"+run,ref=None,pr_number=None))))
        self.git("commit","--allow-empty","-qm","new base")
        base=self.git("rev-parse","HEAD")
        self.git("update-ref","refs/remotes/origin/main",base)
        self.remote["defaultBranchRef"]["target"]["oid"]=base
        with patch.object(publisher,"remote_main",return_value=base),patch.object(prepublication,"snapshot",return_value=(None,None)):
            self.assertEqual(rq.advance(self.state,queue.listing(self.state),threading.Event())["status"],"requalification_pending")
        new=self.ready()
        self.assertEqual(new["base"],base)
        self.assertNotEqual(new["policy_path"],old["policy_path"])
        self.assertTrue(Path(old["policy_path"]).exists())
        def worker(*args,**kwargs):
            self.assertNotEqual(kwargs["reserved_run_id"],run)
            return dict(status="validated",run_id=kwargs["reserved_run_id"])
        with patch.object(queue,"fetch_issues",return_value=[self.issue]),patch("devpilot.lifecycle.remote_main",return_value=base),patch("devpilot.worker.run_once",side_effect=worker):
            self.assertEqual(queue.dispatch(self.state)["status"],"validated")
        self.assertEqual(rq.archived(self.state),{run})


if __name__=='__main__':
    unittest.main()
