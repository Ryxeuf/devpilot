from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from devpilot import service

class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)
        for name,value in [("queue.fetch_issues",[]),("queue.sync",{"imported":0,"errors":[]}),
                           ("queue.listing",[]),("queue.dispatch",{"status":"validated"}),
                           ("active_publications",[])]:
            p=patch("devpilot.service."+name,return_value=value)
            self.addCleanup(p.stop)
            setattr(self,name.split(".")[-1],p.start())
    def test_default_observe_only(self):
        result=service.once(self.state)
        self.assertEqual(result["queue"]["status"],"observe_only")
        self.dispatch.assert_not_called()
        self.assertEqual(service.status(self.state),result)
        self.assertFalse(result["remote_writes"])
    def test_explicit_work(self):
        self.assertEqual(service.once(self.state,execute_work=True)["queue"]["status"],"validated")
        self.dispatch.assert_called_once_with(self.state)
    def test_running_blocks_restart(self):
        self.listing.return_value=[{"status":"running"}]
        result=service.once(self.state,execute_work=True)
        self.assertEqual(result["queue"]["status"],"manual_recovery_required")
        self.dispatch.assert_not_called()
    def test_invalid_snapshot_blocks_dispatch(self):
        self.sync.return_value={"imported":0,"errors":[{"number":1}]}
        self.assertEqual(service.once(self.state,execute_work=True)["status"],"attention")
        self.dispatch.assert_not_called()
    def test_remote_failure_persisted(self):
        self.fetch_issues.side_effect=OSError("offline")
        self.assertEqual(service.once(self.state,execute_work=True)["status"],"blocked")
        self.assertEqual(service.status(self.state)["errors"][0]["stage"],"queue")
        self.dispatch.assert_not_called()
    def test_monitoring(self):
        self.active_publications.return_value=[{"run_id":"a"*32,"pr_number":6}]
        with patch("devpilot.service.ci.watch",return_value={"status":"passed"}) as watch:
            result=service.once(self.state)
        self.assertEqual(result["ci"],[{"status":"passed"}])
        watch.assert_called_once_with(self.state,"a"*32)
    def test_stop_prevents_new_dispatch(self):
        stop=threading.Event()
        stop.set()
        service.tick(self.state,execute_work=True,stop=stop)
        self.dispatch.assert_not_called()
    def test_singleton(self):
        with service.lock(self.state):
            with self.assertRaisesRegex(ValueError,"supervisor active"):
                service.once(self.state)
    def test_never_run(self):
        self.assertEqual(service.status(self.state)["status"],"never_run")
    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            service.serve(self.state,interval=1)

    def test_automatic_delivery_requires_opt_in(self):
        for options in ({},{"execute_work":True},{"adaptive":True}):
            with self.assertRaises(ValueError):
                service.once(self.state,auto_deliver=True,**options)

    def test_delivery_precedes_next_dispatch(self):
        self.listing.return_value=[dict(number=20,status="validated")]
        with patch("devpilot.planning.refresh"),patch("devpilot.delivery.advance",return_value=dict(status="merged",remote_writes=True)):
            result=service.once(self.state,auto_deliver=True,adaptive=True,execute_work=True)
        self.dispatch.assert_not_called()
        self.assertTrue(result["remote_writes"])
