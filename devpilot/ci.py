"""Bounded read-only CI monitoring. Never rerun workflows, edit PRs or merge."""
from contextlib import closing
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import re
import subprocess
import time
from .publication import approved, ledger
from .lifecycle import protection, remote_main
from .queue import REPO

MAX_RESPONSE=4*1024*1024
TERMINAL={"merged","closed","passed","failed","blocked","stale_base"}

def api(path):
    raw=subprocess.check_output(["gh","api","repos/"+REPO+"/"+path],timeout=30)
    if len(raw)>MAX_RESPONSE:
        raise ValueError("CI response too large")
    return json.loads(raw)

def classify(required,checks):
    """Match exact required context and app identity; ambiguous reruns fail closed."""
    results=[]
    for rule in required:
        name=rule["context"]
        app=rule["integration_id"]
        matches=[c for c in checks if c.get("name")==name and (c.get("app") or {}).get("id")==app]
        if len(matches)!=1:
            category="missing" if not matches else "ambiguous"
            results.append({"name":name,"integration_id":app,"category":category})
            continue
        c=matches[0]
        if c.get("status")!="completed":
            category="pending"
        elif c.get("conclusion")=="success":
            category="passed"
        elif c.get("conclusion")=="failure":
            category="failed"
        elif c.get("conclusion") in ("cancelled","timed_out","startup_failure","action_required","stale"):
            category="infrastructure_or_interruption"
        else:
            category="unknown"
        results.append({"name":name,"integration_id":app,"category":category,
                        "check_id":c.get("id"),"conclusion":c.get("conclusion")})
    categories={c["category"] for c in results}
    if not results or categories & {"ambiguous","unknown"}:
        status="blocked"
    elif categories & {"failed","infrastructure_or_interruption"}:
        status="failed"
    elif categories <= {"passed"}:
        status="passed"
    else:
        status="pending"
    return status,results

def required_checks():
    p=protection()
    if not all(p.get(k) is True for k in ("rulesets_readable","bypass_verified","strict","pull_request_required","deletion_blocked","force_push_blocked")):
        raise ValueError("required ruleset safeguards not verified")
    rules=p.get("ruleset_checks",[])
    required={}
    for rule in rules:
        name=rule.get("context")
        app=rule.get("integration_id")
        if not isinstance(name,str) or not name or type(app) is not int or app<=0:
            raise ValueError("required check lacks verified integration")
        if name in required and required[name]!=app:
            raise ValueError("conflicting required check integrations")
        required[name]=app
    if required.get("m2-navigation")!=15368 or set(required)!=set(p.get("required_checks",[])):
        raise ValueError("required check coverage incomplete")
    return [{"context":name,"integration_id":app} for name,app in sorted(required.items())]

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ci_observations (
        run_id TEXT PRIMARY KEY, pr_number INTEGER NOT NULL, commit_sha TEXT NOT NULL,
        status TEXT NOT NULL, observed_at TEXT NOT NULL, snapshot TEXT NOT NULL)""")

def inspect(state,run_id):
    row,repo,patch,paths=approved(state,run_id)
    with closing(ledger(state)) as db, db:
        p=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
    if not p or type(p["pr_number"]) is not int or p["pr_number"]<1:
        raise ValueError("published PR required")
    commit=p["commit_sha"]
    if not re.fullmatch(r"[a-f0-9]{40}",commit) or p["branch"]!="devpilot/"+run_id or p["base_sha"]!=row["base_sha"]:
        raise ValueError("publication identity mismatch")
    from .publisher import verify_commit
    verify_commit(repo,commit,p["base_sha"],patch)
    pr=api("pulls/"+str(p["pr_number"]))
    head=pr["head"]
    base=pr["base"]
    if (pr["number"]!=p["pr_number"] or head["sha"]!=commit or head["ref"]!=p["branch"]
            or head["repo"]["full_name"]!=REPO or base["repo"]["full_name"]!=REPO or base["ref"]!="main"):
        raise ValueError("remote PR identity mismatch")
    result={"run_id":run_id,"pr_number":p["pr_number"],"commit":commit,
            "remote_writes":False,"repair_authorized":False,"merge_authorized":False,"checks":[]}
    if pr.get("merged") is True:
        result["status"]="merged"
    elif pr.get("state")=="closed":
        result["status"]="closed"
    elif pr.get("state")!="open":
        raise ValueError("unexpected PR state")
    elif remote_main()!=p["base_sha"]:
        result["status"]="stale_base"
    else:
        required=required_checks()
        data=api("commits/"+commit+"/check-runs?filter=latest&per_page=100")
        checks=data.get("check_runs")
        if (not isinstance(checks,list) or type(data.get("total_count")) is not int
                or data["total_count"]!=len(checks) or len(checks)>=100
                or any(c.get("head_sha")!=commit for c in checks)):
            raise ValueError("incomplete or mismatched check snapshot")
        result["status"],result["checks"]=classify(required,checks)
        result["required_checks"]=required
        if result["status"]=="failed":
            result["next_action"]="human_review_ci"
        # Confirm main did not move while reading checks.
        if remote_main()!=p["base_sha"]:
            result["status"]="stale_base"
    result["observed_at"]=datetime.now(timezone.utc).isoformat()
    with closing(ledger(state)) as db, db:
        tables(db)
        db.execute("""INSERT INTO ci_observations VALUES(?,?,?,?,?,?)
            ON CONFLICT(run_id) DO UPDATE SET status=excluded.status,
            observed_at=excluded.observed_at,snapshot=excluded.snapshot""",
            (run_id,p["pr_number"],commit,result["status"],result["observed_at"],json.dumps(result)))
    return result

def watch(state,run_id,*,polls=1,interval=10):
    if type(polls) is not int or not 1<=polls<=20 or type(interval) is not int or not 5<=interval<=60:
        raise ValueError("polls must be 1..20 and interval 5..60 seconds")
    root=Path(state)
    with (root/"ci-monitor.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another CI monitor active") from exc
        for i in range(polls):
            result=inspect(state,run_id)
            if result["status"] in TERMINAL:
                return dict(result,polls=i+1,limit_reached=False)
            if i+1<polls:
                time.sleep(interval)
        return dict(result,polls=polls,limit_reached=True)

def listing(state):
    with closing(ledger(state)) as db, db:
        tables(db)
        return [json.loads(r["snapshot"]) for r in db.execute("SELECT snapshot FROM ci_observations ORDER BY observed_at DESC")]
