"""Host-owned adaptive plans. No budget or replay instruction comes from an issue."""
from contextlib import closing, ExitStack
from contextvars import ContextVar
from dataclasses import dataclass
import fcntl
import json
from pathlib import Path
import re
import sqlite3

from . import admission, auto_admission, budget_recovery as history, generation_recovery as generation
from . import memory_recovery, publisher, queue, registry, trust

active = ContextVar("adaptive_plan", default=None)
LEVELS = {1:(16,16384,900,1024), 2:(24,24576,1200,1024),
          3:(32,65536,1800,2048), 4:(48,98304,2700,2048)}
MAX_TOKENS = 204800
MAX_SECONDS = 6600


@dataclass(frozen=True)
class PlanBudget:
    calls: int
    tokens: int
    seconds: int
    output: int
    context: int = 32768

    def __post_init__(self):
        if (self.calls,self.tokens,self.seconds,self.output) not in LEVELS.values() or self.context != 32768:
            raise ValueError("invalid adaptive level")


def schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS adaptive_settings(id INTEGER PRIMARY KEY, future INTEGER NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS adaptive_targets(
        number INTEGER PRIMARY KEY,digest TEXT NOT NULL,enabled INTEGER NOT NULL,
        status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '')""")
    db.execute("""CREATE TABLE IF NOT EXISTS adaptive_steps(
        number INTEGER NOT NULL, ordinal INTEGER NOT NULL, prior TEXT UNIQUE NOT NULL,
        snapshot TEXT NOT NULL, proof TEXT NOT NULL, level INTEGER NOT NULL,
        base TEXT NOT NULL, policy TEXT NOT NULL, next_run TEXT UNIQUE,
        PRIMARY KEY(number,ordinal))""")


def enabled(db, row):
    return bool(db.execute("SELECT 1 FROM adaptive_targets WHERE number=? AND digest=? AND enabled=1",
                           (row["number"],row["digest"])).fetchone())


def configure(root, number, run, digest, enable):
    root = Path(root).resolve()
    trust.private_directory(root)
    with queue.queue_lock(root), closing(queue.db_open(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM queue WHERE number=?", (number,)).fetchone()
        if (not row or row["digest"] != digest or row["run_id"] != run
                or row["status"] not in ("failed","rejected","pending","ready")):
            raise ValueError("exact ticket, run and digest required")
        if enable and row["status"] in ("failed","rejected"):
            historical = history.historical(root,row)
            if "inference" in historical["proposal"]["policy"]:
                raise ValueError("explicit policy takes priority")
        db.execute("INSERT OR REPLACE INTO adaptive_targets VALUES(?,?,?,?,?)",
                   (number,digest,int(enable),"watching" if enable else "paused",""))
    return dict(number=number,enabled=enable)


def report(root):
    with closing(queue.db_open(root)) as db:
        from .retry import history_table
        history_table(db)
        result = [dict(r) for r in db.execute("""SELECT t.number,t.enabled,t.status,t.reason,
          q.status AS queue_status, q.run_id,
          (SELECT count(*) FROM queue_retries r WHERE r.number=t.number)+coalesce(s.ordinal,0) AS retries,s.level,s.prior,s.next_run
          FROM adaptive_targets t JOIN queue q USING(number)
          LEFT JOIN adaptive_steps s ON s.number=t.number AND s.ordinal=(
             SELECT max(ordinal) FROM adaptive_steps WHERE number=t.number)
          ORDER BY t.number""")]
        for item in result:
            counts = retry_counts(db,item["number"])
            item.update(counts)
            chain = steps(db,item["number"])
            if chain:
                report = json.loads(chain[-1]["proof"]).get("measurement")
                if report:
                    item["prior_cases"] = dict(passed=len(report["passed"]),
                                               failed=len(report["errors"]),
                                               first_failure=report["errors"][0][0])
        return result


def retry_counts(db,number):
    classes = [json.loads(row[0]).get("status")=="rejected" for row in
               db.execute("SELECT previous_snapshot FROM queue_retries WHERE number=?", (number,))]
    classes += [json.loads(step["proof"])["reason"]=="assertion" for step in steps(db,number)]
    return dict(technical=classes.count(False),functional=classes.count(True))


def check_retry_class(reason,counts, *, legacy_only=False, progress=False):
    if counts["technical"]+counts["functional"]>=3:
        raise ValueError("retry_limit")
    if reason=="assertion":
        if counts["functional"]>=2 and not progress:
            raise ValueError("functional_retry_limit")
    elif counts["technical"]>=2 and not legacy_only:
        raise ValueError("technical_retry_limit")


def steps(db, number):
    return [dict(r) for r in db.execute("SELECT * FROM adaptive_steps WHERE number=? ORDER BY ordinal",(number,))]


def resources(root, budget):
    reason = admission.reason(root,budget)
    if reason:
        return reason
    host = admission.memory(admission.read(Path("/proc/meminfo")))
    gpu = (admission.gpu() or [{}])[0]
    psi = admission.pressure()
    if psi is None or not host.get("ram") or gpu.get("temperature") is None:
        return "missing_telemetry"
    if budget.calls >= 32 and (host["ram"]["available"] < 12*1024**3 or psi >= 1
            or gpu["temperature"] >= 75 or ((host.get("swap") or {}).get("percent") or 0) >= 30):
        return "waiting_for_headroom"
    return None


def decision(proof, previous, legacy=(0,0,0)):
    count,tokens,seconds = legacy
    if count+len(previous) >= 3:
        raise ValueError("retry_limit")
    if any(proof["signature"] == p["signature"] for p in previous):
        raise ValueError("stagnation")
    level = 3 if proof["reason"] == "length" or proof["output"] >= 2048 else 2
    if proof["reason"] == "memory":
        level = 1
    elif previous:
        level = max(level,min(4,previous[-1]["level"]+1))
    if (tokens+sum(p["tokens"] for p in previous+[proof])+LEVELS[level][1] > MAX_TOKENS
            or seconds+sum(p["seconds"] for p in previous+[proof])+LEVELS[level][2] > MAX_SECONDS):
        raise ValueError("cumulative_limit")
    return level


def verify(root,row,previous):
    """Validate every archived terminal run, then let DA10 check its original chain."""
    with closing(sqlite3.connect((root/"queue.sqlite3").as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='adaptive_steps'").fetchone():
            return None
        chain = steps(db,row["number"])
    if not chain:
        return None
    from .adaptive_proof import inspect
    if not previous or len(chain)>3 or (chain[-1]["next_run"] is None and row["status"] not in ("pending","ready")):
        raise ValueError("invalid adaptive reservation")
    if chain[-1]["next_run"] is not None and row["status"] not in ("failed","rejected","validated","done","delivery_isolated"):
        raise ValueError("invalid adaptive authorization")
    records = []
    for i,step in enumerate(chain):
        old = json.loads(step["snapshot"])
        target = json.loads(chain[i+1]["snapshot"]) if i+1<len(chain) else row
        if (step["ordinal"] != i+1 or old["number"] != row["number"]
                or old["digest"] != row["digest"] or old["repo"] != row["repo"]
                or old["run_id"] != step["prior"] or step["base"] != target["base"]
                or step["policy"] != target["policy_sha256"]
                or target.get("reservation") != step["next_run"] or target.get("run_id") != step["next_run"]):
            raise ValueError("adaptive binding changed")
        record = history.historical(root,old)
        proof = inspect(root,old,record)
        if proof != json.loads(step["proof"]) or step["level"] != decision(proof,records,legacy_cost(root,row["number"])):
            raise ValueError("adaptive evidence changed")
        history.unpublished(root,old["repo"],old["run_id"])
        if proof.get("restored") and (not records or records[-1].get("checkpoint")!=proof["restored"]):
            raise ValueError("checkpoint chain mismatch")
        if proof["reason"]=="assertion" and sum(r["reason"]=="assertion" for r in records)>=2:
            from .observations import improved
            if old["base"]!=step["base"] or not improved(records[-1],proof):
                raise ValueError("unverified functional progress")
        records.append(dict(proof,level=step["level"]))
    first = json.loads(chain[0]["snapshot"])
    return first,history.historical(root,first)["provenance"]


def reserve(db,row,reservation):
    chain = steps(db,row["number"])
    if not chain:
        return None
    item = chain[-1]
    if item["next_run"] or not enabled(db,row):
        raise ValueError("adaptive retry unavailable")
    db.execute("UPDATE adaptive_steps SET next_run=? WHERE prior=?", (reservation,item["prior"]))
    proof = json.loads(item["proof"])
    same_base = json.loads(item["snapshot"])["base"] == row["base"]
    return dict(rejection=proof if same_base and proof["reason"] == "assertion" else None,
                level=item["level"], prior=item["prior"], reason=proof["reason"],
                checks=proof.get("checks",[]),repetitions=proof.get("repetitions",0),
                checkpoint=proof.get("checkpoint") if json.loads(item["snapshot"])["base"]==row["base"] else None)


def advance(root, rows):
    root = Path(root).resolve()
    if any(r["status"] in ("ready","running","validated") for r in rows):
        return None
    with closing(queue.db_open(root)) as db:
        targets = {r[0] for r in db.execute("SELECT number FROM adaptive_targets WHERE enabled=1 AND status!='blocked'")}
    for row in rows:
        if row["number"] not in targets or row["status"] not in ("failed","rejected"):
            continue
        try:
            return schedule(root,row)
        except (ValueError, KeyError, TypeError, OSError, IndexError, AttributeError, RecursionError) as exc:
            with closing(queue.db_open(root)) as db, db:
                db.execute("UPDATE adaptive_targets SET status='blocked',reason=? WHERE number=?",
                           (str(exc)[:180],row["number"]))
            return dict(number=row["number"],status="blocked",reason=str(exc)[:180])
    return None


def schedule(root,row):
    from . import provenance, contract_builder, contracts, retry
    from .adaptive_proof import inspect
    with ExitStack() as stack:
        for name in ("publication.lock","worker.lock"):
            lock = stack.enter_context((root/name).open("a"))
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
            if name == "publication.lock":
                stack.enter_context(queue.queue_lock(root))
        db = stack.enter_context(closing(queue.db_open(root)))
        stack.enter_context(db)
        db.execute("BEGIN IMMEDIATE")
        retry.history_table(db)
        n = row["number"]
        current = db.execute("SELECT * FROM queue WHERE number=?", (n,)).fetchone()
        if (not current or dict(current)!=row or not enabled(db,row) or contracts.binding(root,n)
                or db.execute("SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone()
                or db.execute("SELECT 1 FROM queue_retries WHERE number=? AND next_run IS NULL",(n,)).fetchone()):
            raise ValueError("adaptive reservation mismatch")
        if memory_recovery.pending(db):
            return dict(number=n,status="deferred",reason="cooldown")
        chain = steps(db,n)
        record = history.historical(root,row)
        prior = verify(root,row,record["provenance"]) or (row,record["provenance"])
        history.verify_archive(root,*prior,adaptive_review=True)
        proof = inspect(root,row,record)
        if proof.get("restored") and (not chain or json.loads(chain[-1]["proof"]).get("checkpoint")!=proof["restored"]):
            raise ValueError("checkpoint ancestry mismatch")
        from .observations import improved
        progress = bool(chain and improved(json.loads(chain[-1]["proof"]), proof))
        counts = retry_counts(db,n)
        check_retry_class(proof["reason"],counts,legacy_only=not chain,progress=progress)
        level = decision(proof,[dict(json.loads(s["proof"]),level=s["level"]) for s in chain],legacy_cost(root,n))
        reason = resources(root,PlanBudget(*LEVELS[level]))
        if reason:
            db.execute("UPDATE adaptive_targets SET status='deferred',reason=? WHERE number=?", (reason,n))
            return dict(number=n,status="deferred",reason=reason)
        base = publisher.remote_main()
        if counts["functional"] >= 2 and proof["reason"]=="assertion" and base!=row["base"]:
            raise ValueError("progress base changed")
        pending = auto_admission.pending(row)
        if base == row["base"]:
            current = provenance.revalidate(root,pending,record["provenance"])
        else:
            current = provenance.revalidate_stale(root,pending,record["provenance"],base)
        auto_admission.refresh_base(row["repo"],base)
        proposal = contract_builder.prepare(root,pending,current["author"],base)
        generation.compare(record,proposal,root)
        history.unpublished(root,row["repo"],row["run_id"])
        if publisher.remote_main()!=base or inspect(root,row,record)!=proof:
            raise ValueError("adaptive input changed")
        db.execute("INSERT INTO adaptive_steps VALUES(?,?,?,?,?,?,?,?,NULL)",
                   (n,len(chain)+1,row["run_id"],json.dumps(row,sort_keys=True),
                    json.dumps(proof,sort_keys=True),level,base,proposal["policy_sha256"]))
        db.execute("UPDATE queue SET status='pending',base=NULL,repo=NULL,run_id=NULL,reservation=NULL,policy_path=NULL,policy_sha256=NULL,error=NULL WHERE number=?",(n,))
        db.execute("UPDATE adaptive_targets SET status='scheduled',reason='' WHERE number=?", (n,))
        return dict(number=n,status="pending",level=level,retry=len(chain)+1)


def future(root,enable):
    root = Path(root).resolve()
    trust.private_directory(root)
    with queue.queue_lock(root), closing(queue.db_open(root)) as db, db:
        db.execute("INSERT OR REPLACE INTO adaptive_settings VALUES(1,?)",(int(enable),))
    return {"future_automatic_tickets":enable}


def legacy_cost(root, number):
    """Count even failed pre-DA11 retries and reserve their full historical limits."""
    with closing(sqlite3.connect((root/"queue.sqlite3").as_uri()+"?mode=ro",uri=True)) as db:
        ids = db.execute("SELECT previous_run FROM queue_retries WHERE number=?", (number,)).fetchall()
    tokens = seconds = 0
    for (run,) in ids:
        if not re.fullmatch("[a-f0-9]{32}",run):
            raise ValueError("invalid legacy id")
        folder = root/"runs"/run
        trust.private_directory(folder)
        events = history.read_evidence(folder/"events.jsonl").splitlines()
        budgets = [e for e in map(json.loads,events) if e.get("event")=="inference_budget"]
        if len(budgets)!=1 or not 0<budgets[0]["tokens"]<=32768 or not 0<budgets[0]["seconds"]<=1200:
            raise ValueError("ambiguous legacy budget")
        tokens += budgets[0]["tokens"]
        seconds += budgets[0]["seconds"]
    return len(ids),tokens,seconds


def exclude_overlap(db,number):
    if db.execute("SELECT 1 FROM adaptive_steps WHERE number=?",(number,)).fetchone():
        raise ValueError("adaptive history already bound")
