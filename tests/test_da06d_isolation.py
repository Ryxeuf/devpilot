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
        with patch.object(queue,"fetch_issues",return_value=[]), patch.object(queue,"sync",return_value={"errors":[]}), patch("devpilot.contracts.admit",return_value=None), patch("devpilot.auto_admission.admit",return_value=None) as admit, patch.object(queue,"dispatch",return_value={"status":"idle"}) as dispatch, patch("devpilot.planning.refresh"):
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
