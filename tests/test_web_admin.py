import base64
from contextlib import closing
import http.client
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from devpilot import dashboard,web_admin

class AdminTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.http=dashboard.server(self.root,0,enable_admin=True)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
    def close(self):
        self.http.shutdown()
        self.thread.join(5)
        self.http.server_close()
    def post(self,fields,origin=True,auth=True):
        h={"Content-Type":"application/x-www-form-urlencoded"}
        if origin:
            h["Origin"]="http://127.0.0.1:"+str(self.http.server_port)
        if auth:
            h["Authorization"]="Basic "+base64.b64encode(("devpilot:"+self.http.password).encode()).decode()
        with closing(http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=5)) as c:
            c.request("POST","/admin",urlencode(fields),h)
            res=c.getresponse()
            res.read()
            return res.status
    def fields(self):
        return {"action":"sync","slug":"archipel","csrf":self.http.csrf}
    def test_insecure_lan_blocked(self):
        with self.assertRaisesRegex(ValueError,"administration requires"):
            dashboard.server(self.root,0,host="192.168.1.86",lan_cidr="192.168.1.0/24",allow_insecure_lan=True,enable_admin=True)
    def test_missing_origin(self):
        self.assertEqual(self.post(self.fields(),origin=False),403)
    def test_missing_auth(self):
        self.assertEqual(self.post(self.fields(),auth=False),401)
    def test_csrf(self):
        self.assertEqual(self.post(dict(self.fields(),csrf="bad")),403)
    def test_sync(self):
        with patch("devpilot.queue.fetch_issues",return_value=[]),patch("devpilot.queue.sync",return_value={"imported":0}) as sync:
            self.assertEqual(self.post(self.fields()),200)
            sync.assert_called_once_with(self.root,[])
    def test_unsupported(self):
        self.assertEqual(self.post(dict(self.fields(),action="merge")),409)
    def test_review_requires_confirmation(self):
        fields={"action":"review","csrf":self.http.csrf,"run_id":"a"*32,"digest":"b"*64,"decision":"approved","note":"Reviewed","confirm":"no"}
        with patch("devpilot.review.decide") as decide:
            self.assertEqual(self.post(fields),409)
            decide.assert_not_called()
    def test_review_delegates(self):
        fields={"action":"review","csrf":self.http.csrf,"run_id":"a"*32,"digest":"b"*64,"decision":"approved","note":"Reviewed","confirm":"yes"}
        with patch("devpilot.review.decide",return_value={"decision":"approved"}) as decide:
            self.assertEqual(self.post(fields),200)
            decide.assert_called_once_with(self.root,"a"*32,"b"*64,"approved","Reviewed")
    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):
            web_admin.parse_form(b"action=sync&action=review")
    def test_readonly_projects_panel(self):
        self.assertIn("archipel",web_admin.projects_panel(self.root))
        self.assertNotIn("<form",web_admin.projects_panel(self.root))

    def test_incident_confirmation(self):
        fields=dict(action="recover",csrf=self.http.csrf,number="7",run="a"*32,digest="b"*64,confirm="no")
        with patch("devpilot.queue.recover",return_value={}) as recover:
            self.assertEqual(self.post(fields),409)
            recover.assert_not_called()
            self.assertEqual(self.post(dict(fields,confirm="yes")),200)
            recover.assert_called_once_with(self.root,7,expected_run="a"*32)
        with patch("devpilot.retry.restart_failed",return_value={}) as restart:
            self.assertEqual(self.post(dict(fields,action="restart-failed",confirm="yes")),200)
            restart.assert_called_once_with(self.root,7,"a"*32,"b"*64)
