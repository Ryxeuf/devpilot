import base64
from contextlib import closing
import http.client
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from devpilot import dashboard

class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.run="a"*32
        with closing(sqlite3.connect(self.root/"runs.sqlite3")) as db,db:
            db.execute("CREATE TABLE runs(id,ticket_id,status,started_at,finished_at)")
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",(self.run,"<script>alert(1)</script>","validated","start","end"))
        folder=self.root/"runs"/self.run
        folder.mkdir(parents=True)
        (folder/"candidate.diff").write_text("<script>bad()</script>")
        self.http=dashboard.server(self.root,0)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
    def close_server(self):
        self.http.shutdown()
        self.thread.join(5)
        self.http.server_close()
    def request(self,path="/",auth=True,method="GET",headers=None):
        h=dict(headers or {})
        if auth:
            h["Authorization"]="Basic "+base64.b64encode(("devpilot:"+self.http.password).encode()).decode()
        with closing(http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=5)) as c:
            c.request(method,path,headers=h)
            response=c.getresponse()
            return response.status,response.read().decode(),dict(response.getheaders())
    def test_requires_auth(self):
        code,_,h=self.request(auth=False)
        self.assertEqual(code,401)
        self.assertIn("WWW-Authenticate",h)
    def test_wrong_password(self):
        self.assertEqual(self.request(auth=False,headers={"Authorization":"Basic Zm9vOmJhcg=="})[0],401)
    def test_loopback(self):
        self.assertEqual(self.http.server_address[0],"127.0.0.1")
    def test_host_rebinding(self):
        self.assertEqual(self.request(headers={"Host":"evil.example"})[0],403)
    def test_cross_origin(self):
        self.assertEqual(self.request(headers={"Origin":"http://evil.example"})[0],403)
    def test_read_only_method(self):
        self.assertEqual(self.request(method="POST")[0],405)
    def test_dashboard_escaping(self):
        code,body,h=self.request()
        self.assertEqual(code,200)
        self.assertIn("&lt;script&gt;",body)
        self.assertNotIn("<script>",body)
        self.assertEqual(h["Cache-Control"],"no-store")
        self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
    def test_run_detail(self):
        code,body,_=self.request("/runs/"+self.run)
        self.assertEqual(code,200)
        self.assertIn("&lt;script&gt;bad()",body)
    def test_path_traversal(self):
        self.assertEqual(self.request("/runs/../dashboard.token")[0],404)
        self.assertEqual(self.request("/dashboard.token")[0],404)
    def test_symlink_evidence_blocked(self):
        p=self.root/"runs"/self.run/"candidate.diff"
        p.unlink()
        p.symlink_to(self.root/"dashboard.token")
        code,body,_=self.request("/runs/"+self.run)
        self.assertEqual(code,503)
        self.assertNotIn(self.http.password,body)
    def test_no_database_mutation(self):
        before=(self.root/"runs.sqlite3").read_bytes()
        self.request()
        self.request("/runs/"+self.run)
        self.assertEqual((self.root/"runs.sqlite3").read_bytes(),before)
        self.assertFalse((self.root/"queue.sqlite3").exists())
    def test_token_private(self):
        self.assertEqual((self.root/"dashboard.token").stat().st_mode&0o777,0o600)
        self.assertEqual(dashboard.token(self.root),self.http.password)

    def test_run_detail_hides_restart_guidance_and_transport_payloads(self):
        folder=self.root/"runs"/self.run
        (folder/"events.jsonl").write_text('{"at":"2026-12-16T11:00:00+00:00","event":"retry_context","diagnostic":"private-guidance"}\n')
        (folder/"metrics.jsonl").write_text('{"error":"private-payload"}\n')
        attempt=folder/"attempt-01"
        attempt.mkdir()
        (attempt/"agent-events.jsonl").write_text('{"type":"text","part":{"text":"private-output"}}\n')
        (attempt/"metrics.jsonl").write_text('{"status":"interrupted","error":"private-transport"}\n')
        code,body,_=self.request("/runs/"+self.run)
        self.assertEqual(code,200)
        self.assertNotIn("private-",body)
        self.assertIn("retry_context",body)
        self.assertIn("transport_failures",body)

class LANTests(unittest.TestCase):
    def test_explicit_private_subnet(self):
        self.assertEqual(str(dashboard.network_config("192.168.1.86","192.168.1.0/24",allow_insecure_lan=True)),"192.168.1.0/24")
    def test_tls_required_by_default(self):
        with self.assertRaisesRegex(ValueError,"TLS"):
            dashboard.network_config("192.168.1.86","192.168.1.0/24")
    def test_tls_opt_in(self):
        self.assertEqual(str(dashboard.network_config("192.168.1.86","192.168.1.0/24",tls=True)),"192.168.1.0/24")
    def test_unsafe_bind(self):
        for host in ("0.0.0.0","8.8.8.8","169.254.1.1"):
            with self.assertRaises(ValueError):
                dashboard.network_config(host,"192.168.1.0/24",allow_insecure_lan=True)
    def test_missing_or_wrong_network(self):
        for cidr in (None,"192.168.2.0/24","192.168.0.0/16"):
            with self.assertRaises(ValueError):
                dashboard.network_config("192.168.1.86",cidr,allow_insecure_lan=True)
