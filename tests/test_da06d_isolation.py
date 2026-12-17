import json
from contextlib import closing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from devpilot import ci, delivery, publication, queue, service


class IsolationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        self.run="a"*32
        with closing(queue.db_open(self.state)) as db, db:
            for n,status,deps in ((1,"validated","[]"),(2,"pending","[]"),(3,"pending","[1]")):
                db.execute("INSERT INTO queue(number,digest,payload,priority,deps,status,base,repo,run_id,reservation) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (n,"digest","{}",100-n,deps,status,"b"*40,"repo",self.run if n==1 else None,self.run if n==1 else None))
        self.row=next(r for r in queue.listing(self.state) if r["number"]==1)
        self.obs=dict(status="failed",run_id=self.run,pr_number=6,commit="c"*40,
                      checks=[dict(category="failed",conclusion="failure")])
        with closing(publication.ledger(self.state)) as db, db:
            db.execute("INSERT INTO publications VALUES(?,?,?,?,6,'ci_pending',NULL)",
                       (self.run,"devpilot/"+self.run,"c"*40,"b"*40))
            ci.tables(db)
            db.execute("INSERT INTO ci_observations VALUES(?,?,?,?,?,?)",
                       (self.run,6,"c"*40,"failed","now",json.dumps(self.obs)))

    def test_isolation_persists_and_next_cycle_dispatches(self):
        with patch.object(delivery,"approve"), patch.object(ci,"inspect",return_value=self.obs), patch.object(delivery.merger,"merge") as merge, patch.object(delivery.publisher,"publish") as publish:
            result=delivery.advance(self.state,self.row,threading.Event())
            self.assertEqual(result["status"],"delivery_isolated")
            self.assertFalse(result["remote_writes"])
            merge.assert_not_called()
            publish.assert_not_called()
        self.assertTrue(delivery.isolate_failed(self.state,self.row,self.obs))
        queue.sync(self.state,[])
        rows=queue.listing(self.state)
        self.assertEqual(rows[0]["status"],"delivery_isolated")
        self.assertEqual(rows[0]["run_id"],self.run)
        self.assertEqual(service.active_publications(self.state),[])
        with patch.object(service,"isolated_observations",return_value=[]), patch.object(queue,"fetch_issues",return_value=[]), patch.object(queue,"sync",return_value={"errors":[]}), patch("devpilot.contracts.admit",return_value=None), patch("devpilot.auto_admission.admit",return_value=None) as admit, patch.object(queue,"dispatch",return_value={"status":"idle"}) as dispatch, patch("devpilot.planning.refresh"):
            result=service.tick(self.state,execute_work=True,adaptive=True,auto_deliver=True,auto_admit=True)
            dispatch.assert_called_once()
            admit.assert_called_once()
            self.assertEqual(result["queue"]["status"],"idle")

    def test_uncertain_observations_do_not_isolate(self):
        for status in ("pending","blocked","stale_base","closed"):
            self.assertFalse(delivery.isolate_failed(self.state,self.row,dict(self.obs,status=status)))
        self.assertFalse(delivery.isolate_failed(self.state,self.row,dict(self.obs,checks=[{"category":"infrastructure_or_interruption"}])))
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_mismatched_evidence_rejected(self):
        for change in ({"commit":"d"*40},{"pr_number":7},{"run_id":"d"*32}):
            with self.assertRaises(ValueError):
                delivery.isolate_failed(self.state,self.row,dict(self.obs,**change))
        with self.assertRaises(ValueError):
            delivery.isolate_failed(self.state,dict(self.row,reservation="other"),self.obs)
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def remote_pr(self, merged=False):
        from devpilot.queue import REPO
        return dict(number=6, merged=merged, state="closed" if merged else "open",
                    head=dict(sha="c"*40,ref="devpilot/"+self.run,repo=dict(full_name=REPO)),
                    base=dict(ref="main",repo=dict(full_name=REPO)))

    def test_external_merge_blocks_new_dispatch_without_promotion(self):
        delivery.isolate_failed(self.state,self.row,self.obs)
        with patch.object(ci,"api",return_value=self.remote_pr(True)), patch.object(queue,"fetch_issues",return_value=[]), patch.object(queue,"dispatch") as dispatch, patch("devpilot.planning.refresh"):
            result=service.once(self.state,execute_work=True,adaptive=True,auto_deliver=True)
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["isolated_publications"][0]["status"],"external_merge")
        dispatch.assert_not_called()
        self.assertEqual(queue.listing(self.state)[0]["status"],"delivery_isolated")

    def test_real_dispatch_skips_dependent_and_runs_independent(self):
        from types import SimpleNamespace
        delivery.isolate_failed(self.state,self.row,self.obs)
        ticket=json.loads((Path(__file__).resolve().parents[1]/"examples/archipel-b03-001.json").read_text())
        ticket.update(id="GENERIC-1",profile="local-registry",allowed_paths=["app.py"],
                      targeted_checks=["verify"],global_checks=["verify"])
        issues=[]
        for number,priority,deps in ((2,10,[]),(3,100,[1])):
            payload=json.dumps(dict(ticket=ticket,priority=priority,depends_on=deps))
            issues.append(dict(number=number,state="OPEN",labels=[dict(name=queue.LABEL)],
                               body=chr(96)*3+"devpilot\n"+payload+"\n"+chr(96)*3))
        # Remove fixture placeholders; import real contracts through queue.sync.
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("DELETE FROM queue WHERE number IN (2,3)")
        self.assertFalse(queue.sync(self.state,issues)["errors"])
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='ready',base=?,repo='repo',policy_path='policy',policy_sha256='approved' WHERE number IN (2,3)",("b"*40,))
        with patch.object(ci,"api",return_value=self.remote_pr()), patch.object(queue,"fetch_issues",return_value=issues), patch("devpilot.contracts.admit",return_value=None), patch("devpilot.lifecycle.remote_main",return_value="b"*40), patch("devpilot.registry.load",return_value=SimpleNamespace(digest="approved",data={})), patch("devpilot.auto_admission.guard"), patch("devpilot.admission.reason",return_value=None), patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: dict(status="validated",run_id=kw["reserved_run_id"])) as worker, patch("devpilot.planning.refresh"):
            result=service.once(self.state,execute_work=True,adaptive=True,auto_deliver=True)
        self.assertEqual(result["queue"]["number"],2)
        worker.assert_called_once()
        rows={r["number"]:r for r in queue.listing(self.state)}
        self.assertEqual(rows[1]["status"],"delivery_isolated")
        self.assertEqual(rows[2]["status"],"validated")
        self.assertEqual(rows[3]["status"],"ready")
        self.assertIsNone(rows[3]["reservation"])

    def test_obsolete_published_candidates_are_isolated(self):
        for status in ("stale_base","closed"):
            with self.subTest(status=status):
                with closing(queue.db_open(self.state)) as db, db:
                    db.execute("UPDATE queue SET status='validated',error=NULL WHERE number=1")
                obs=dict(self.obs,status=status,checks=[])
                with closing(publication.ledger(self.state)) as db, db:
                    db.execute("UPDATE ci_observations SET status=?,snapshot=? WHERE run_id=?",
                               (status,json.dumps(obs),self.run))
                with patch.object(delivery,"approve"), patch.object(ci,"inspect",return_value=obs), patch.object(delivery.merger,"merge") as merge, patch.object(delivery.publisher,"publish") as publish:
                    result=delivery.advance(self.state,self.row,threading.Event())
                self.assertEqual(result["status"],"delivery_isolated")
                self.assertFalse(result["remote_writes"])
                merge.assert_not_called()
                publish.assert_not_called()
                queue.sync(self.state,[])
                row=queue.listing(self.state)[0]
                self.assertEqual(row["status"],"delivery_isolated")
                self.assertIn(status,row["error"])
                self.assertEqual(row["run_id"],self.run)

    def test_obsolete_observation_must_be_persisted(self):
        for status in ("stale_base","closed"):
            with self.assertRaises(ValueError):
                delivery.isolate_terminal(self.state,self.row,dict(self.obs,status=status))
        self.assertEqual(queue.listing(self.state)[0]["status"],"validated")

    def test_rejected_exhausted_run_does_not_block_independent(self):
        from types import SimpleNamespace
        with closing(queue.db_open(self.state)) as db,db:
            db.execute("UPDATE queue SET status='rejected' WHERE number=1")
        with closing(publication.ledger(self.state)) as db,db:
            db.execute("DELETE FROM publications")
            db.execute("DELETE FROM ci_observations")
        ticket=json.loads((Path(__file__).resolve().parents[1]/"examples/archipel-b03-001.json").read_text())
        ticket.update(id="GENERIC-1",profile="local-registry",allowed_paths=["app.py"],
                      targeted_checks=["verify"],global_checks=["verify"])
        issues=[]
        for number,priority,deps in ((2,10,[]),(3,100,[1])):
            payload=json.dumps(dict(ticket=ticket,priority=priority,depends_on=deps))
            issues.append(dict(number=number,state="OPEN",labels=[dict(name=queue.LABEL)],
                               body=chr(96)*3+"devpilot\n"+payload+"\n"+chr(96)*3))
        # Remove fixture placeholders; import real contracts through queue.sync.
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("DELETE FROM queue WHERE number IN (2,3)")
        self.assertFalse(queue.sync(self.state,issues)["errors"])
        with closing(queue.db_open(self.state)) as db, db:
            db.execute("UPDATE queue SET status='ready',base=?,repo='repo',policy_path='policy',policy_sha256='approved' WHERE number IN (2,3)",("b"*40,))
        with patch.object(ci,"api",return_value=self.remote_pr()), patch.object(queue,"fetch_issues",return_value=issues), patch("devpilot.contracts.admit",return_value=None), patch("devpilot.lifecycle.remote_main",return_value="b"*40), patch("devpilot.registry.load",return_value=SimpleNamespace(digest="approved",data={})), patch("devpilot.auto_admission.guard"), patch("devpilot.admission.reason",return_value=None), patch("devpilot.worker.run_once",side_effect=lambda *a,**kw: dict(status="validated",run_id=kw["reserved_run_id"])) as worker, patch("devpilot.planning.refresh"):
            result=service.once(self.state,execute_work=True,adaptive=True,auto_deliver=True)
        self.assertEqual(result["queue"]["number"],2)
        worker.assert_called_once()
        rows={r["number"]:r for r in queue.listing(self.state)}
        self.assertEqual(rows[1]["status"],"rejected")
        self.assertEqual(rows[2]["status"],"validated")
        self.assertEqual(rows[3]["status"],"ready")
        self.assertIsNone(rows[3]["reservation"])

