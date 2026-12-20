"""Read-only ingestion from the approved GitHub repository."""
from contextlib import closing
import hashlib
import fcntl
import uuid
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
    # Serialize schema upgrade for existing local queues.
    db.execute('BEGIN IMMEDIATE')
    columns={row[1] for row in db.execute('PRAGMA table_info(queue)')}
    for name in ('policy_path','policy_sha256','reservation'):
        if name not in columns:
            db.execute('ALTER TABLE queue ADD COLUMN '+name+' TEXT')
    from .adaptive import schema
    schema(db)
    db.commit()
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
    if ticket.get("profile")=="local-registry":
        if is_m2(ticket):
            raise ValueError("conflicting historical M2 identifier")
    elif is_m2(ticket):
        approve(ticket)
    else:
        raise ValueError("unsupported queue profile")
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
        from .requalification import tables
        tables(db)
        from .rejected_requalification import tables as rejected_tables
        rejected_tables(db)
        from .budget_recovery import tables as budget_tables
        budget_tables(db)
        for old in db.execute("SELECT * FROM queue").fetchall():
            new=rows.get(old["number"])
            if old["status"] in ("running","validated","rejected","failed","done","delivery_isolated"):
                continue
            retired=db.execute("SELECT binding FROM requalifications WHERE number=?",(old["number"],)).fetchall()
            retired += db.execute("SELECT snapshot FROM rejected_requalifications WHERE number=?",(old["number"],)).fetchall()
            retired += db.execute("SELECT snapshot FROM budget_recoveries WHERE number=?",(old["number"],)).fetchall()
            retired += db.execute("SELECT snapshot FROM adaptive_steps WHERE number=?",(old["number"],)).fetchall()
            if retired and (new is None or any(json.loads(r[0])["digest"]!=new[1] for r in retired)):
                db.execute("UPDATE queue SET status='withdrawn',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL,error='requalification contract withdrawn or changed' WHERE number=?",(old["number"],))
                continue
            if new is None:
                db.execute("UPDATE queue SET status='withdrawn',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL WHERE number=?",(old["number"],))
            elif new[1]!=old["digest"] or old["status"]=="withdrawn":
                db.execute("UPDATE queue SET digest=?,payload=?,priority=?,deps=?,status='pending',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL WHERE number=?",(*new[1:],old["number"]))
        for row in rows.values():
            created = db.execute("INSERT OR IGNORE INTO queue(number,digest,payload,priority,deps,status) VALUES(?,?,?,?,?,'pending')",row)
            if created.rowcount and db.execute("SELECT 1 FROM adaptive_settings WHERE id=1 AND future=1").fetchone():
                db.execute("INSERT OR IGNORE INTO adaptive_targets VALUES(?,?,1,'watching','')",row[:2])
    return {"imported":len(rows),"errors":errors,"execution_enabled":False}

def listing(state):
    with closing(db_open(state)) as db, db:
        return [dict(r) for r in db.execute("SELECT * FROM queue ORDER BY priority DESC,number")]

def authorize(state,number,digest,repo,base,policy_path=None,*,expected_policy=None):
    from .worker import git
    repo=Path(repo).resolve(strict=True)
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}",base) or git(repo,"rev-parse","--verify",base+"^{commit}")!=base:
        raise ValueError("full existing base SHA required")
    if Path(git(repo,"rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("repository root required")
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM queue WHERE number=? AND digest=? AND status='pending'",(number,digest)).fetchone()
        if row is None:
            raise ValueError("pending issue or digest mismatch")
        ticket=json.loads(row["payload"])["ticket"]
        policy_digest=None
        if ticket.get("profile")=="local-registry":
            from .registry import load
            if policy_path is None:
                raise ValueError("local-registry authorization requires --check-policy")
            policy_digest=load(policy_path,repo,base,ticket).digest
            policy_path=str(Path(policy_path).absolute())
        elif policy_path is not None:
            raise ValueError("policy requires local-registry profile")
        if expected_policy is not None and policy_digest!=expected_policy:
            raise ValueError("policy differs from local authorization")
        from .budget_recovery import saved_for
        if saved_for(db, number) or db.execute("SELECT 1 FROM adaptive_steps WHERE number=?",(number,)).fetchone():
            from .auto_admission import guard
            guard(state, dict(row, repo=str(repo), base=base, policy_path=policy_path,
                              policy_sha256=policy_digest))
        cur=db.execute("UPDATE queue SET status='ready',repo=?,base=?,policy_path=?,policy_sha256=?,reservation=NULL,error=NULL WHERE number=? AND digest=? AND status='pending'",
                       (str(repo),base,policy_path,policy_digest,number,digest))
        if cur.rowcount!=1:
            raise ValueError("pending issue or digest mismatch")
    return {"number":number,"status":"ready","base":base,"policy_sha256":policy_digest}

def _dispatch(state, *, adaptive=False):
    from .worker import run_once
    from .budget import Budget
    if sync(state,fetch_issues())["errors"]:
        raise ValueError("invalid dispatch snapshot")
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM queue WHERE status='running'").fetchone():
            raise ValueError("unreconciled queue run; inspect before retry")
        from .memory_recovery import pending
        if pending(db):
            return {"status":"deferred","reason":"memory_cooldown"}
        done={r[0] for r in db.execute("SELECT number FROM queue WHERE status='done'")}
        row=next((r for r in db.execute("SELECT * FROM queue WHERE status='ready' ORDER BY priority DESC,number")
                  if set(json.loads(r["deps"]))<=done),None)
        if row is None:
            return {"status":"idle"}
        if json.loads(row["deps"]):
            from .lifecycle import remote_main
            if row["base"]!=remote_main():
                db.execute("UPDATE queue SET status='pending',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL WHERE number=?",(row["number"],))
                return {"status":"reauthorize","number":row["number"]}
        ticket=json.loads(row["payload"])["ticket"]
        options={}
        budget=Budget(16,16384,900)
        if ticket.get("profile")=="local-registry":
            from .registry import load
            from .lifecycle import remote_main
            try:
                if row["base"]!=remote_main():
                    raise ValueError("remote main advanced")
                if not row["policy_path"] or not row["policy_sha256"]:
                    raise ValueError("missing policy approval")
                policy=load(row["policy_path"],row["repo"],row["base"],ticket)
                if policy.digest!=row["policy_sha256"]:
                    raise ValueError("policy digest changed")
                if "inference" in policy.data:
                    budget=Budget.from_policy(policy.data["inference"])
                from .auto_admission import guard
                guard(state, dict(row))
                options={"policy_path":row["policy_path"],"expected_policy_sha256":row["policy_sha256"]}
            except (OSError,ValueError) as exc:
                db.execute("UPDATE queue SET status='pending',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL,error=? WHERE number=?",(str(exc)[:2000],row["number"]))
                return {"status":"reauthorize","number":row["number"],"reason":str(exc)}
        from . import adaptive as plans
        chain = plans.steps(db,row["number"])
        if chain:
            if not plans.enabled(db,row):
                return {"number":row["number"],"status":"deferred","reason":"adaptive_paused"}
            budget = plans.PlanBudget(*plans.LEVELS[chain[-1]["level"]])
            delay = plans.resources(state,budget)
            if delay:
                db.execute("UPDATE adaptive_targets SET status='deferred',reason=? WHERE number=?",(delay,row["number"]))
                return {"number":row["number"],"status":"deferred","reason":delay}
        if adaptive:
            from .admission import reason
            if ticket.get("profile")!="local-registry":
                return {"status":"deferred","reason":"local_registry_required"}
            delay=reason(state,budget)
            if delay:
                return {"number":row["number"],"status":"deferred","reason":delay}
        from .rejected_requalification import guard as rejected_guard
        rejected_guard(db,dict(row))
        reservation=uuid.uuid4().hex
        from .retry import reserve_feedback
        retry_context=reserve_feedback(db,row,reservation)
        from .memory_recovery import recovering
        compact = False
        if retry_context is not None:
            from .memory_recovery import STALL
            previous = retry_context["previous_run"]
            snapshot = db.execute("SELECT previous_snapshot FROM queue_retries WHERE previous_run=?",
                                  (previous,)).fetchone()
            compact = json.loads(snapshot[0]).get("error") == f"Run {previous} failed: {STALL}"
            options["retry_context"]=retry_context
        plan = plans.reserve(db,row,reservation)
        if plan:
            if retry_context:
                raise ValueError("conflicting retry reservations")
            compact = plan["reason"] == "memory"
            options["retry_context"] = {"previous_run":plan["prior"],"diagnostic":
                "Use the protected acceptance scenarios. Preserve existing behavior. "
                "Make an early minimal edit and avoid repeated searches."}
            if plan["checks"]:
                scripts = [policy.data["checks"][name]["script"] for name in plan["checks"]]
                options["retry_context"]["diagnostic"] += " Read these protected assertion scenarios: "+json.dumps(scripts)
            if plan["repetitions"] or plan["reason"]=="budget":
                options["retry_context"]["diagnostic"] += " Skip broad exploration. Read only the indicated range, then edit."
            db.execute("UPDATE adaptive_targets SET status='reserved',reason='' WHERE number=?", (row["number"],))
        db.execute("UPDATE queue SET status='running',reservation=?,run_id=NULL,error=NULL WHERE number=?",(reservation,row["number"]))
    try:
        scope = plans.active.set(plan)
        token = recovering.set(compact)
        try:
            result=run_once(json.loads(row["payload"])["ticket"],row["repo"],row["base"],state,
                        "opencode",allow_experimental=True,validate_checks=True,
                        budget=budget,approved_base=row["base"],reserved_run_id=reservation,**options)
        finally:
            plans.active.reset(scope)
            recovering.reset(token)
        status=result["status"]
        if result.get("run_id")!=reservation:
            raise ValueError("worker reservation mismatch")
        if status not in ("validated","rejected"):
            raise ValueError("unexpected worker result")
    except (Exception,KeyboardInterrupt) as exc:
        # Keep reservation for explicit recovery: the worker may already have committed evidence.
        with closing(db_open(state)) as db, db:
            db.execute("UPDATE queue SET error=? WHERE number=? AND reservation=?",(str(exc)[:2000],row["number"],reservation))
        # Reconcile only an exactly matching terminal failed run. Ambiguous
        # interruptions and candidates still require explicit recovery.
        if not isinstance(exc,KeyboardInterrupt):
            try:
                root=Path(state)
                with (root/"worker.lock").open("a") as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    if (root/"runs.sqlite3").is_file():
                        with closing(sqlite3.connect(root/"runs.sqlite3")) as runs:
                            runs.row_factory=sqlite3.Row
                            failed=runs.execute("SELECT * FROM runs WHERE id=? AND status='failed' AND finished_at IS NOT NULL AND ticket_id=?",(reservation,ticket['id'])).fetchone()
                        if failed and json.loads(failed["ticket_json"])==ticket and failed["repo"]==row["repo"] and failed["base_sha"]==row["base"]:
                            with closing(db_open(state)) as db, db:
                                changed=db.execute("UPDATE queue SET status='failed',run_id=?,error=? WHERE number=? AND reservation=? AND status='running'",(reservation,str(exc)[:2000],row["number"],reservation)).rowcount
                                if changed and adaptive:
                                    from .memory_recovery import STALL, record
                                    import time
                                    from . import generation_recovery as generation
                                    if (not plans.enabled(db,row) and failed["error"] == generation.LENGTH and
                                            str(exc) == f"Run {reservation} failed: {generation.LENGTH}" and
                                            row["policy_path"] and Path(row["policy_path"]).parent.parent ==
                                            root.resolve()/"automatic-contracts"):
                                        generation.record(db,row,reservation)
                                    if failed["error"] == STALL and str(exc) == f"Run {reservation} failed: {STALL}":
                                        record(db, row, reservation, time.time())
                            if changed==1:
                                return {"number":row["number"],"status":"failed","run_id":reservation,"error":str(exc)[:2000]}
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                pass
        raise
    with closing(db_open(state)) as db, db:
        db.execute("UPDATE queue SET status=?,run_id=? WHERE number=? AND reservation=? AND status='running'",(status,result["run_id"],row["number"],reservation))
        db.execute("UPDATE adaptive_targets SET status=? WHERE number=? AND enabled=1",(status,row["number"]))
    return {"number":row["number"],**result}

def queue_lock(state):
    from contextlib import contextmanager
    @contextmanager
    def lock():
        root=Path(state)
        root.mkdir(parents=True,mode=0o700,exist_ok=True)
        with (root/"queue-dispatch.lock").open("a") as stream:
            try:
                fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("another queue dispatcher is active") from exc
            yield
    return lock()


def dispatch(state,*,adaptive=False):
    with queue_lock(state):
        return _dispatch(state,adaptive=adaptive)


def drain(state,limit=5):
    """Bounded sequential execution, never publish or promote dependencies."""
    if type(limit) is not int or not 1<=limit<=20:
        raise ValueError("drain limit must be 1..20")
    results=[]
    with queue_lock(state):
        for _ in range(limit):
            result=_dispatch(state)
            if result["status"] not in ("validated","rejected","reauthorize","failed"):
                return {"status":result["status"],"results":results}
            results.append(result)
            if result["status"] in ("rejected","failed"):
                return {"status":result["status"],"results":results}
    return {"status":"limit","results":results}


def recover(state,number,*,expected_run=None):
    """Manual recovery only; never retry automatically or infer a missing run."""
    root=Path(state)
    with queue_lock(root):
        with (root/"worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("worker still active") from exc
            with closing(db_open(root)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row=db.execute("SELECT * FROM queue WHERE number=? AND status='running'",(number,)).fetchone()
                if not row or not row["reservation"]:
                    raise ValueError("no recoverable reservation")
                reserved=row["reservation"]
                if expected_run is not None and reserved!=expected_run:
                    raise ValueError("stale recovery form")
                run=None
                if (root/"runs.sqlite3").is_file():
                    with closing(sqlite3.connect(root/"runs.sqlite3")) as runs:
                        runs.row_factory=sqlite3.Row
                        if runs.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone():
                            run=runs.execute("SELECT * FROM runs WHERE id=?",(reserved,)).fetchone()
                if run is None:
                    if (root/"runs"/reserved).exists():
                        raise ValueError("orphaned evidence requires manual inspection")
                    db.execute("UPDATE queue SET status='pending',base=NULL,repo=NULL,policy_path=NULL,policy_sha256=NULL,reservation=NULL,error='reservation interrupted before worker run' WHERE number=?",(number,))
                    return {"number":number,"status":"reauthorize"}
                if run["status"] not in ("validated","rejected","failed"):
                    raise ValueError("worker run not terminal; manual investigation required")
                ticket=json.loads(row["payload"])["ticket"]
                if json.loads(run["ticket_json"])!=ticket or run["repo"]!=row["repo"] or run["base_sha"]!=row["base"]:
                    raise ValueError("reservation identity mismatch")
                if run["status"] in ("validated","rejected"):
                    evidence=json.loads((root/"runs"/reserved/"validation.json").read_text())
                    if evidence.get("status")!=run["status"] or evidence.get("acceptance_verified") is not (run["status"]=="validated"):
                        raise ValueError("validation evidence mismatch")
                    if evidence.get("candidate_sha256")!=hashlib.sha256((root/"runs"/reserved/"candidate.diff").read_bytes()).hexdigest():
                        raise ValueError("candidate digest mismatch")
                    if row["policy_sha256"] and evidence.get("policy_sha256")!=row["policy_sha256"]:
                        raise ValueError("validation policy mismatch")
                db.execute("UPDATE queue SET status=?,run_id=?,error=? WHERE number=?",(run["status"],reserved,run["error"],number))
                return {"number":number,"status":run["status"],"run_id":reserved}
