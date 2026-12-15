"""Read-only ingestion from the approved GitHub repository."""
from contextlib import closing
import hashlib
import json
import re
import sqlite3
import subprocess
from pathlib import Path
from .ticket import validate
from .checks import approve
from .profiles import is_m2
from .inference import unique_object

REPO="Ryxeuf/archipel"
LABEL="devpilot-ready"

def db_open(state):
    state=Path(state)
    state.mkdir(parents=True,mode=0o700,exist_ok=True)
    db=sqlite3.connect(state/"queue.sqlite3")
    db.row_factory=sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS queue (
        number INTEGER PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL,
        priority INTEGER NOT NULL, deps TEXT NOT NULL, status TEXT NOT NULL,
        base TEXT, repo TEXT, run_id TEXT, error TEXT)""")
    return db

def parse_issue(issue):
    if issue.get("state")!="OPEN" or LABEL not in {x["name"] for x in issue["labels"]}:
        raise ValueError("issue not ready")
    number=issue["number"]
    if type(number) is not int or number<1:
        raise ValueError("invalid issue number")
    body=issue["body"]
    if not isinstance(body,str) or len(body.encode())>64000:
        raise ValueError("invalid issue body")
    fence=chr(96)*3
    blocks=re.findall(r"^"+fence+r"devpilot[ \t]*\r?\n(.*?)\r?\n"+fence+r"[ \t]*$",body,re.M|re.S)
    if len(blocks)!=1:
        raise ValueError("exactly one devpilot block required")
    obj=json.loads(blocks[0],object_pairs_hook=unique_object)
    if not isinstance(obj,dict) or set(obj)!={"ticket","priority","depends_on"}:
        raise ValueError("invalid envelope")
    ticket=validate(obj["ticket"])
    if not is_m2(ticket):
        raise ValueError("only the approved Archipel M2 profile is supported")
    approve(ticket)
    if type(obj["priority"]) is not int or not 0<=obj["priority"]<=100:
        raise ValueError("priority outside 0..100")
    deps=obj["depends_on"]
    if not isinstance(deps,list) or len(deps)>32 or any(type(d) is not int or d<1 or d==number for d in deps) or len(set(deps))!=len(deps):
        raise ValueError("invalid dependencies")
    payload=json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":"))
    return number,hashlib.sha256(payload.encode()).hexdigest(),payload,obj["priority"],json.dumps(deps)

def fetch_issues():
    raw=subprocess.check_output(["gh","issue","list","--repo",REPO,"--state","open","--label",LABEL,
                                 "--limit","100","--json","number,state,labels,body"],timeout=60)
    if len(raw)>8*1024*1024:
        raise ValueError("GitHub response too large")
    issues=json.loads(raw)
    if not isinstance(issues,list) or len(issues)>=100:
        raise ValueError("snapshot incomplete or invalid; narrow ready queue")
    return issues

def sync(state,issues):
    rows={}
    errors=[]
    for issue in issues:
        try:
            if not isinstance(issue,dict):
                raise ValueError("invalid issue")
            row=parse_issue(issue)
            if row[0] in rows:
                raise ValueError("duplicate issue")
            rows[row[0]]=row
        except (ValueError,TypeError,KeyError) as exc:
            errors.append({"number":issue.get("number") if isinstance(issue,dict) else None,"error":str(exc)[:200]})
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for old in db.execute("SELECT * FROM queue").fetchall():
            new=rows.get(old["number"])
            if old["status"] in ("running","validated","rejected","failed","done"):
                continue
            if new is None:
                db.execute("UPDATE queue SET status='withdrawn',base=NULL,repo=NULL WHERE number=?",(old["number"],))
            elif new[1]!=old["digest"] or old["status"]=="withdrawn":
                db.execute("UPDATE queue SET digest=?,payload=?,priority=?,deps=?,status='pending',base=NULL,repo=NULL WHERE number=?",(*new[1:],old["number"]))
        for row in rows.values():
            db.execute("INSERT OR IGNORE INTO queue(number,digest,payload,priority,deps,status) VALUES(?,?,?,?,?,'pending')",row)
    return {"imported":len(rows),"errors":errors,"execution_enabled":False}

def listing(state):
    with closing(db_open(state)) as db, db:
        return [dict(r) for r in db.execute("SELECT * FROM queue ORDER BY priority DESC,number")]

def authorize(state,number,digest,repo,base):
    from .worker import git
    repo=Path(repo).resolve(strict=True)
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}",base) or git(repo,"rev-parse","--verify",base+"^{commit}")!=base:
        raise ValueError("full existing base SHA required")
    if Path(git(repo,"rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("repository root required")
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        cur=db.execute("UPDATE queue SET status='ready',repo=?,base=? WHERE number=? AND digest=? AND status='pending'",
                       (str(repo),base,number,digest))
        if cur.rowcount!=1:
            raise ValueError("pending issue or digest mismatch")
    return {"number":number,"status":"ready","base":base}

def dispatch(state):
    from .worker import run_once
    from .budget import Budget
    sync(state,fetch_issues())
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM queue WHERE status='running'").fetchone():
            raise ValueError("unreconciled queue run; inspect before retry")
        done={r[0] for r in db.execute("SELECT number FROM queue WHERE status='done'")}
        row=next((r for r in db.execute("SELECT * FROM queue WHERE status='ready' ORDER BY priority DESC,number")
                  if set(json.loads(r["deps"]))<=done),None)
        if row is None:
            return {"status":"idle"}
        if json.loads(row["deps"]):
            from .lifecycle import remote_main
            if row["base"]!=remote_main():
                db.execute("UPDATE queue SET status='pending',base=NULL,repo=NULL WHERE number=?",(row["number"],))
                return {"status":"reauthorize","number":row["number"]}
        db.execute("UPDATE queue SET status='running' WHERE number=?",(row["number"],))
    try:
        result=run_once(json.loads(row["payload"])["ticket"],row["repo"],row["base"],state,
                        "opencode",allow_experimental=True,validate_checks=True,
                        budget=Budget(16,16384,900),approved_base=row["base"])
        status=result["status"]
        if status not in ("validated","rejected"):
            raise ValueError("unexpected worker result")
    except (Exception,KeyboardInterrupt) as exc:
        with closing(db_open(state)) as db, db:
            db.execute("UPDATE queue SET status='failed',error=? WHERE number=?",(str(exc)[:2000],row["number"]))
        raise
    with closing(db_open(state)) as db, db:
        db.execute("UPDATE queue SET status=?,run_id=? WHERE number=?",(status,result["run_id"],row["number"]))
    return {"number":row["number"],**result}
