"""Authenticated read-only dashboard. Loopback default, explicit private LAN opt-in."""
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from html import escape
import base64
import hashlib
import hmac
import ipaddress
import ssl
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import subprocess
from urllib.parse import urlsplit

LIMIT=200
MAX_FILE=262144
ID=re.compile(r"[a-f0-9]{32}")
CSS="""*{box-sizing:border-box}body{margin:0;background:#101722;color:#e4e9f1;font:15px system-ui,sans-serif}main{max-width:1200px;margin:auto;padding:24px}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;border-bottom:1px solid #344255;padding-bottom:16px}h1{font-size:25px;margin:0}h2{font-size:19px;margin-top:30px}h3{font-size:16px}a{color:#8ed4ff}small,.muted{color:#a7b6c8}nav{display:flex;flex-wrap:wrap;gap:16px;margin:18px 0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}.card{background:#1b2635;border:1px solid #344255;border-radius:10px;padding:16px}.number{font-size:26px;font-weight:650}.scroll{overflow:auto;border:1px solid #344255;border-radius:8px}table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:10px 12px;border-bottom:1px solid #344255;vertical-align:top}th{background:#1b2635}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b111a;padding:14px;border:1px solid #344255;border-radius:8px;font-size:12px}.pill{display:inline-block;padding:3px 8px;border:1px solid #52647a;border-radius:20px}.good{color:#8ee1b3}.bad{color:#ffb4a9}.warn{color:#f5d17c}footer{margin-top:30px;color:#a7b6c8}@media(max-width:600px){main{padding:14px}td,th{padding:8px}h1{font-size:22px}}"""

CSS += """ .timeline{border-left:2px solid #52647a;padding-left:22px;list-style:disc}.timeline li{padding:5px 0}.timeline p{margin:4px 0}.kanban{display:grid;grid-template-columns:repeat(5,minmax(180px,1fr));gap:10px;overflow-x:auto}.lane{background:#1b2635;border-radius:10px;padding:12px;min-width:0}.lane h3{margin:0 0 12px}.ticket{border:1px solid #344255;background:#101722;border-radius:8px;padding:10px;margin-bottom:8px;overflow-wrap:anywhere}.ticket p{margin:7px 0}.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin:16px 0}.filters label{display:grid;gap:5px}.filters input,.filters select,button{background:#1b2635;color:#e4e9f1;border:1px solid #52647a;padding:8px;border-radius:6px;max-width:100%}.activity{display:grid;grid-template-columns:minmax(100px,160px) 1fr;gap:8px;margin:9px 0}meter{width:100%;height:18px}@media(max-width:600px){.kanban{grid-template-columns:repeat(2,minmax(0,1fr));overflow:visible}.filters label{width:100%}.lane{padding:9px}}"""

from .dashboard_layout import CSS as LAYOUT_CSS
CSS += LAYOUT_CSS

def e(value):
    return escape(str(value if value is not None else "—"),quote=True)

def read_file(root,parts,limit=MAX_FILE):
    # Every component is opened relative to its parent, without following
    # symlinks. No candidate-controlled path is accepted from HTTP.
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd)
            fd=nxt
        leaf=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(leaf,"rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("not a regular evidence file")
            raw=stream.read(limit+1)
        if len(raw)>limit:
            return raw[:limit].decode("utf-8",errors="replace")+"\n[truncated]"
        return raw.decode("utf-8",errors="replace")
    finally:
        os.close(fd)

def optional_file(root,parts):
    try:
        return read_file(root,parts)
    except FileNotFoundError:
        return None

def rows(root,filename,table,sql,args=()):
    path=root/filename
    if not path.exists():
        return []
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid database path")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            return []
        return [dict(row) for row in db.execute(sql,args)]

def snapshot(root):
    root=Path(root).resolve()
    service=optional_file(root,["service-status.json"])
    service=json.loads(service) if service else {"status":"never_run"}
    backlog=rows(root,"queue.sqlite3","queue","SELECT number,priority,deps,status,COALESCE(run_id,CASE WHEN status='running' THEN reservation END) AS run_id,base,payload FROM queue ORDER BY priority DESC,number LIMIT ?",(LIMIT,))
    plans=rows(root,"queue.sqlite3","adaptive_targets","SELECT number,status,enabled FROM adaptive_targets LIMIT ?",(LIMIT,))
    levels=rows(root,"queue.sqlite3","adaptive_steps","SELECT number,ordinal,level FROM adaptive_steps ORDER BY ordinal DESC LIMIT ?",(LIMIT*3,))
    legacy=rows(root,"queue.sqlite3","queue_retries","SELECT number,count(*) AS total FROM queue_retries GROUP BY number LIMIT ?",(LIMIT,))
    for row in backlog:
        target=next((x for x in plans if x["number"]==row["number"]),None)
        if target:
            row["adaptive"]=dict(target,legacy=next((x["total"] for x in legacy if x["number"]==row["number"]),0),**next((x for x in levels if x["number"]==row["number"]),{}))
    runs=rows(root,"runs.sqlite3","runs","SELECT id,ticket_id,status,started_at,finished_at FROM runs ORDER BY started_at DESC LIMIT ?",(LIMIT,))
    reviews=rows(root,"runs.sqlite3","reviews","SELECT run_id,decision FROM reviews LIMIT ?",(LIMIT,))
    decisions={row["run_id"]:row["decision"] for row in reviews}
    for run in runs:
        run["review"]=decisions.get(run["id"])
    publications=rows(root,"runs.sqlite3","publications","SELECT run_id,pr_number,commit_sha,status FROM publications ORDER BY pr_number DESC LIMIT ?",(LIMIT,))
    observations=rows(root,"runs.sqlite3","ci_observations","SELECT run_id,status,observed_at FROM ci_observations ORDER BY observed_at DESC LIMIT ?",(LIMIT,))
    observed={row["run_id"]:row for row in observations}
    for pub in publications:
        pub["ci"]=observed.get(pub["run_id"],{}).get("status")
        pub["observed_at"]=observed.get(pub["run_id"],{}).get("observed_at")
    # Only expose selected supervisor fields, not arbitrary local paths/errors.
    service={k:service.get(k) for k in ("status","started_at","finished_at","execution_enabled","automatic_delivery","remote_writes")}
    planning=json.loads(optional_file(root,["planning.json"]) or "[]")
    return {"planning":planning,"service":service,"queue":backlog,"runs":runs,"publications":publications}

def run_detail(root,run_id):
    root=Path(root).resolve()
    if not ID.fullmatch(run_id):
        raise ValueError("invalid run ID")
    found=rows(root,"runs.sqlite3","runs","SELECT id,ticket_id,status,started_at,finished_at FROM runs WHERE id=?",(run_id,))
    if not found:
        return None
    data={"run":found[0],"evidence":{}}
    from .live_view import tail
    events=tail(root,run_id)
    if events:
        data["evidence"]["Chronologie"]=json.dumps(events,indent=2)
    for name in ("validation.json","candidate.diff","report.md"):
        value=optional_file(root,["runs",run_id,name])
        if value is not None:
            data["evidence"][name]=value
    from .agent_diagnostics import summarize, classify, transport_summary
    for attempt in range(1,4):
        parts=["runs",run_id,f"attempt-{attempt:02d}"]
        for stage in ("stage-01","stage-02","stage-repair"):
            stage_events=optional_file(root,parts+[stage,"agent-events.jsonl"])
            if stage_events is not None:
                counts=summarize(stage_events)
                counts.update(transport_summary(optional_file(root,parts+[stage,"metrics.jsonl"]) or ""))
                data["evidence"][f"Tentative {attempt} · {stage}"]=json.dumps(counts,indent=2)
        focus=optional_file(root,parts+["functional.json"])
        if focus is not None:
            data["evidence"][f"Tentative {attempt} · réparation ciblée"]=focus
        if optional_file(root,parts+["restored.json"]) is not None:
            data["evidence"][f"Tentative {attempt} · reprise"]="Premier fichier restauré, validation globale requise."
        raw=optional_file(root,parts+["agent-events.jsonl"])
        if raw is None:
            continue
        summary=summarize(raw)
        summary.update(transport_summary(optional_file(root,parts+["metrics.jsonl"]) or ""))
        summary["validation"]="unavailable"
        try:
            validation=json.loads(optional_file(root,parts+["validation.json"]) or "{}")
            if validation.get("status") in ("validated","rejected","candidate"):
                summary["validation"]=validation["status"]
        except (AttributeError,ValueError,RecursionError):
            pass
        diagnostic=optional_file(root,parts+["agent-diagnostic.json"])
        category=classify(raw,0,summary["edits"]>0)["category"]
        if diagnostic:
            try:
                stored=json.loads(diagnostic)["category"]
                if stored in ("budget_exhausted","resource_pressure","generation_limit","textual_tool_call","no_verified_edit","agent_exit_nonzero","completed"):
                    category=stored
            except (TypeError,KeyError,ValueError,RecursionError):
                pass
        summary.update(category=category,estimated=not diagnostic,truncated=raw.endswith("[truncated]"))
        data["evidence"][f"Synthèse agent · tentative {attempt}"]=json.dumps(summary,indent=2)
    return data

def pill(value):
    kind="good" if value in ("ok","done","validated","approved","merged","passed","ci_passed") else "bad" if value in ("failed","rejected","blocked","ci_failed","delivery_isolated") else "warn"
    return '<span class="pill '+kind+'">'+e(value)+"</span>"

def link_run(value):
    return '<a href="/runs/'+e(value)+'">'+e(value[:12])+"</a>" if isinstance(value,str) and ID.fullmatch(value) else e(value)

def table(headers,body):
    return '<div class="scroll"><table><thead><tr>'+''.join("<th>"+e(h)+"</th>" for h in headers)+"</tr></thead><tbody>"+("".join("<tr>"+"".join("<td>"+cell+"</td>" for cell in row)+"</tr>" for row in body) or '<tr><td colspan="'+str(len(headers))+'">Aucune donnée</td></tr>')+"</tbody></table></div>"

def page(title,body,active="home",project="archipel"):
    from .dashboard_layout import shell
    return shell(title,body,active,project)

def render(data,extra="",filters=None):
    # Legacy helper retained for project backlog and any existing direct callers.
    from .dashboard_views import board
    filters=filters or {"q":"","status":"","priority":""}
    planning=data.get("planning",[])
    panel=""
    if planning:
        panel="<h2>Cadrage · hors file</h2>"+table(["Ticket","Sujet"],[
            [e(i["number"]),e(i["title"])] for i in planning])
    return page("Backlog",extra+board(data["queue"],filters)+panel,"backlog")

def render_detail(data,extra=""):
    r=data["run"]
    body='<p><a href="/live/'+e(r["id"])+'">Suivre la chronologie</a> · <a href="/resource-history/'+e(r["id"])+'">Ressources pendant ce run</a></p>'
    body+="<h2>"+e(r["ticket_id"])+"</h2><p>"+e(r["id"])+" · "+pill(r["status"])+"</p>"
    body+="<p>Début : "+e(r["started_at"])+" · Fin : "+e(r["finished_at"])+"</p>"
    from .dashboard_views import budget_panel
    body+=budget_panel(data["evidence"])
    for name,value in data["evidence"].items():
        body+='<details class="evidence"'+(' open' if name=="candidate.diff" else '')+'> <summary>'+e(name)+"</summary><pre>"+e(value)+"</pre></details>"
    return page("Run",body+extra,"runs")

def token(root):
    path=root/"dashboard.token"
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd,"w") as stream:
            stream.write(secrets.token_urlsafe(32)+"\n")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"r") as stream:
        s=os.fstat(stream.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
            raise ValueError("dashboard token must be private")
        value=stream.read(129).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}",value):
        raise ValueError("invalid dashboard token")
    return value

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)
    def log_message(self,*args):
        pass
    def send(self,status,body,content_type="text/plain; charset=utf-8",challenge=False):
        data=body.encode()
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if challenge:
            self.send_header("WWW-Authenticate",'Basic realm="DevPilot", charset="UTF-8"')
        self.end_headers()
        if self.command!="HEAD":
            self.wfile.write(data)
    def authorized(self):
        raw=self.headers.get("Authorization","")
        if not raw.startswith("Basic ") or len(raw)>256:
            return False
        try:
            actual=base64.b64decode(raw[6:],validate=True)
        except ValueError:
            return False
        return hmac.compare_digest(actual,b"devpilot:"+self.server.password.encode())
    def do_GET(self):
        # Exact Host and Origin checks prevent DNS rebinding and cross-origin
        # browser reads. Authentication is also mandatory on every route.
        if ipaddress.ip_address(self.client_address[0]) not in self.server.network:
            return self.send(403,"Forbidden client network")
        hosts=self.headers.get_all("Host")
        if not hosts or len(hosts)!=1 or hosts[0] not in self.server.allowed_hosts:
            return self.send(403,"Forbidden host")
        origin=self.headers.get("Origin")
        if origin and origin not in {self.server.scheme+"://"+host for host in self.server.allowed_hosts}:
            return self.send(403,"Forbidden origin")
        if not self.authorized():
            return self.send(401,"Authentication required",challenge=True)
        try:
            from .dashboard_views import filters
            parsed=urlsplit(self.path)
            if parsed.scheme or parsed.netloc or parsed.fragment:
                return self.send(400,"Invalid request target")
            path=parsed.path
            if path=="/resource-history":
                from .resource_history import render as render_history,PERIODS
                from urllib.parse import parse_qs
                if len(parsed.query)>128:
                    return self.send(400,"Invalid history query")
                try:
                    params=parse_qs(parsed.query,strict_parsing=True,max_num_fields=1,keep_blank_values=True)
                    if set(params)-{"period"} or any(len(v)!=1 for v in params.values()):
                        raise ValueError("invalid period")
                    period=params.get("period",["1h"])[0]
                    if period not in PERIODS:
                        raise ValueError("invalid period")
                except ValueError:
                    return self.send(400,"Invalid history query")
                return self.send(200,render_history(self.server.root,period),"text/html; charset=utf-8")
            history_run=re.fullmatch(r"/resource-history/([a-f0-9]{32})",path)
            if history_run and not parsed.query:
                from .resource_history import render as render_history
                html=render_history(self.server.root,run_id=history_run[1])
                return self.send(200,html,"text/html; charset=utf-8") if html is not None else self.send(404,"Not found")
            try:
                selected=filters(parsed.query)
            except ValueError:
                return self.send(400,"Invalid filters")
            if path=="/style.css" and not parsed.query:
                return self.send(200,CSS,"text/css; charset=utf-8")
            live=re.fullmatch(r"/live(?:/([a-f0-9]{32}))?",path)
            if live and not parsed.query:
                from . import live_view
                observed=live_view.observe(self.server.root,live[1])
                if observed is not None:
                    return self.send(200,live_view.render(observed,live[1]),"text/html; charset=utf-8")
                return self.send(404,"Not found")
            if path=="/":
                from .dashboard_layout import overview
                if parsed.query:
                    from .web_admin import project_page
                    return self.send(200,project_page(self.server.root,"archipel",self.server.csrf,selected),"text/html; charset=utf-8")
                return self.send(200,overview(snapshot(self.server.root)),"text/html; charset=utf-8")
            if path=="/resources" and not parsed.query:
                from .resources import render as render_resources
                history,error=self.server.monitor.snapshot()
                return self.send(200,render_resources(history,error),"text/html; charset=utf-8")
            views={"/runs":"runs","/publications":"publications","/statistics":"stats"}
            if path in views and not parsed.query:
                from .dashboard_layout import screen
                return self.send(200,screen(snapshot(self.server.root),views[path]),"text/html; charset=utf-8")
            if path=="/administration" and not parsed.query:
                from .web_admin import projects_panel, incidents_panel
                mode="Administration activée" if self.server.csrf else "Lecture seule"
                body="<p>"+e(mode)+"</p>"+projects_panel(self.server.root,self.server.csrf)
                body+=incidents_panel(self.server.root,self.server.csrf)
                body+='<p class="muted">Les projets supplémentaires sont en observation uniquement. Autorisation et déclenchement via CLI.</p>'
                return self.send(200,page("Projets et administration",body,"admin"),"text/html; charset=utf-8")
            project=re.fullmatch(r"/projects/([a-z][a-z0-9-]{0,39})",path)
            if project:
                from .web_admin import project_page
                content=project_page(self.server.root,project[1],self.server.csrf,selected)
                if content is not None:
                    return self.send(200,content,"text/html; charset=utf-8")
            match=re.fullmatch(r"/runs/([a-f0-9]{32})",path)
            if match:
                detail=run_detail(self.server.root,match[1])
                if detail:
                    from .web_admin import review_form
                    extra=review_form(self.server.root,detail,self.server.csrf) if self.server.csrf else ""
                    return self.send(200,render_detail(detail,extra),"text/html; charset=utf-8")
            return self.send(404,"Not found")
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            return self.send(503,"Local snapshot unavailable")
    def deny(self):
        return self.send(405,"Read-only dashboard")
    def do_POST(self):
        if not self.server.csrf:
            return self.deny()
        hosts=self.headers.get_all("Host")
        origins=self.headers.get_all("Origin")
        if (ipaddress.ip_address(self.client_address[0]) not in self.server.network
                or not hosts or len(hosts)!=1 or hosts[0] not in self.server.allowed_hosts
                or origins!=[self.server.scheme+"://"+hosts[0]]):
            return self.send(403,"Forbidden origin or host")
        if not self.authorized():
            return self.send(401,"Authentication required",challenge=True)
        if self.path!="/admin":
            return self.send(404,"Not found")
        lengths=self.headers.get_all("Content-Length")
        if (self.headers.get_all("Transfer-Encoding") or not lengths or len(lengths)!=1
                or not re.fullmatch(r"[0-9]{1,4}",lengths[0]) or not 1<=int(lengths[0])<=8192
                or self.headers.get_all("Content-Type")!=["application/x-www-form-urlencoded"]):
            return self.send(400,"Invalid form framing")
        try:
            from .web_admin import parse_form,action
            raw=self.rfile.read(int(lengths[0]))
            if len(raw)!=int(lengths[0]):
                raise ValueError("incomplete body")
            result=action(self.server.root,parse_form(raw),self.server.csrf)
            return self.send(200,page("Action enregistrée","<h2>Action traitée</h2><pre>"+e(json.dumps(result,indent=2))+"</pre>"),"text/html; charset=utf-8")
        except PermissionError:
            return self.send(403,"Forbidden action")
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,subprocess.SubprocessError):
            return self.send(409,"Action refusée ou indisponible; vérifier le statut avant de réessayer.")
    do_PUT=do_DELETE=do_PATCH=do_OPTIONS=do_CONNECT=do_TRACE=do_HEAD=deny

PRIVATE_NETWORKS=tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))

def network_config(host,lan_cidr=None,*,allow_insecure_lan=False,tls=False):
    address=ipaddress.IPv4Address(host)
    if address==ipaddress.IPv4Address("127.0.0.1"):
        if lan_cidr or allow_insecure_lan:
            raise ValueError("LAN options require a private LAN bind address")
        return ipaddress.ip_network("127.0.0.0/8")
    if not any(address in n for n in PRIVATE_NETWORKS):
        raise ValueError("bind address must be loopback or a specific RFC1918 IPv4 address")
    if not lan_cidr:
        raise ValueError("private LAN bind requires --lan-cidr")
    network=ipaddress.IPv4Network(lan_cidr,strict=True)
    if not any(network.subnet_of(n) for n in PRIVATE_NETWORKS) or address not in network or network.prefixlen<24:
        raise ValueError("LAN CIDR must contain bind address and be a private /24 or narrower")
    if not tls and not allow_insecure_lan:
        raise ValueError("LAN requires TLS or explicit --allow-insecure-lan (plaintext risk)")
    return network

def server(state,port=8765,*,host="127.0.0.1",lan_cidr=None,allow_insecure_lan=False,tls_cert=None,tls_key=None,enable_admin=False):
    if type(port) is not int or not 0<=port<=65535:
        raise ValueError("invalid dashboard port")
    if bool(tls_cert)!=bool(tls_key):
        raise ValueError("both TLS certificate and key required")
    network=network_config(host,lan_cidr,allow_insecure_lan=allow_insecure_lan,tls=bool(tls_cert))
    context=None
    if tls_cert:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(tls_cert,tls_key)
    if enable_admin and host!="127.0.0.1" and context is None:
        raise ValueError("administration requires HTTPS on LAN or loopback with SSH tunnel")
    root=Path(state).resolve(strict=True)
    password=token(root)
    http=HTTPServer((host,port),Handler)
    try:
        from .resources import Monitor
        http.monitor=Monitor(root)
        http.root=root
        http.password=password
        http.csrf=secrets.token_urlsafe(32) if enable_admin else None
        http.network=network
        http.scheme="https" if context else "http"
        http.allowed_hosts={f"{host}:{http.server_port}"}
        if host=="127.0.0.1":
            http.allowed_hosts.add(f"localhost:{http.server_port}")
        if context:
            http.socket=context.wrap_socket(http.socket,server_side=True,do_handshake_on_connect=False)
            # Accepted sockets inherit deferred handshake; handler timeout bounds I/O.
        return http
    except BaseException:
        http.server_close()
        raise

def serve(state,port=8765,**kwargs):
    with server(state,port,**kwargs) as http:
        print("DevPilot dashboard: "+http.scheme+"://"+http.server_address[0]+":"+str(http.server_port),flush=True)
        if http.scheme=="http" and not http.server_address[0].startswith("127."):
            print("WARNING: LAN HTTP is unencrypted; use only a trusted private network.",flush=True)
        print("Username: devpilot; password in dashboard.token",flush=True)
        http.monitor.start()
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            http.monitor.close()
    return 0
