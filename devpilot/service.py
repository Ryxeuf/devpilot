"""Persistent local supervisor: explicit opt-in for authorized work and delivery."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import threading
from . import queue, ci
from .publication import ledger

ERRORS=(OSError,ValueError,RuntimeError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError)

def now():
    return datetime.now(timezone.utc).isoformat()

def save(state,result):
    path=Path(state)/"service-status.json"
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as out:
        json.dump(result,out,indent=2)
        out.write("\n")
    os.replace(tmp,path)

@contextmanager
def lock(state):
    root=Path(state)
    root.mkdir(parents=True,mode=0o700,exist_ok=True)
    with (root/"service.lock").open("a") as stream:
        try:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another supervisor active") from exc
        yield

def active_publications(state,limit=10):
    with closing(ledger(state)) as db,db:
        rows=db.execute("""SELECT run_id,pr_number FROM publications
            WHERE pr_number IS NOT NULL AND status NOT IN ('merged','closed')
            ORDER BY run_id""").fetchall()
    from .requalification import archived
    isolated={row["run_id"] for row in queue.listing(state) if row["status"]=="delivery_isolated"} | archived(state)
    rows=[row for row in rows if row["run_id"] not in isolated]
    # Do not silently starve later publications.
    if len(rows)>limit:
        raise ValueError("publication monitoring limit exceeded; inspect backlog")
    return [dict(row) for row in rows]

def isolated_observations(state, limit=10):
    """Read-only audit, separate from normal CI and never reconcile isolated runs."""
    from .merger import identity
    from .requalification import archived
    isolated={row["run_id"] for row in queue.listing(state) if row["status"]=="delivery_isolated"} | archived(state)
    if not isolated:
        return []
    from .prepublication import audit
    results=audit(state,isolated)
    isolated-={p["run_id"] for p in results}
    retired=archived(state)
    # Archived PRs must remain closed; reopened PRs block new delivery.
    with closing(ledger(state)) as db:
        entries=[dict(p) for p in db.execute("SELECT * FROM publications ORDER BY run_id")
                 if p["run_id"] in isolated]
    if len(entries)!=len(isolated) or len(entries)+len(results)-len(retired)>limit:
        raise ValueError("isolated publication audit requires manual inspection")
    for p in entries:
        pr=ci.api("pulls/"+str(p["pr_number"]))
        identity(pr,p)
        if pr.get("merged") is True:
            status="external_merge"
        elif pr.get("state") in ("open","closed") and pr.get("merged") is False:
            status=pr["state"]
        else:
            raise ValueError("unknown isolated PR state")
        if p["run_id"] in retired and status!="closed":
            raise ValueError("retired PR reopened or merged")
        results.append({"run_id":p["run_id"],"pr_number":p["pr_number"],"status":status})
    return results


def tick(state,*,execute_work=False,stop=None,adaptive=False,auto_deliver=False,auto_admit=False):
    """Delivery takes precedence over starting a new job on a moving base."""
    if auto_admit and not auto_deliver:
        raise ValueError("automatic admission requires automatic delivery")
    if auto_deliver and not (execute_work and adaptive):
        raise ValueError("automatic delivery requires adaptive authorized execution")
    stop=stop or threading.Event()
    result={"automatic_delivery":auto_deliver,"started_at":now(),"status":"ok","execution_enabled":execute_work,
            "state_dir":str(Path(state).resolve()),"remote_writes":False,"queue":None,"ci":[],"errors":[]}
    def error(stage,exc):
        result["errors"].append({"stage":stage,"type":type(exc).__name__,"message":str(exc)[:500]})
        result["status"]="blocked"
    try:
        # Keep imported pending issues visible even in observation-only mode.
        snapshot=queue.sync(state,queue.fetch_issues())
        result["sync"]=snapshot
        rows=queue.listing(state)
        from .requalification import archived, advance as requalify
        if (any(row["status"]=="delivery_isolated" for row in rows) or archived(state)) and not stop.is_set():
            result["isolated_publications"]=isolated_observations(state)
            if any(p["status"]=="external_merge" for p in result["isolated_publications"]):
                raise ValueError("isolated PR merged externally; manual reconciliation required")
        waiting=[row for row in rows if row["status"]=="validated"]
        if any(row["status"]=="running" for row in rows):
            result["status"]="blocked"
            result["queue"]={"status":"manual_recovery_required"}
        elif auto_deliver and waiting and not snapshot["errors"] and not stop.is_set():
            from .delivery import advance
            result["queue"]={"status":"delivery","number":waiting[0]["number"]}
            result["remote_writes"]=None
            delivery=advance(state,waiting[0],stop)
            result["delivery"]=delivery
            result["remote_writes"]=delivery["remote_writes"]
            if delivery["status"] not in ("published","passed","pending","merged","already_merged"):
                result["status"]="attention"
        elif execute_work and not stop.is_set() and not snapshot["errors"]:
            if adaptive:
                from .memory_recovery import advance as recover_memory
                result["memory_recovery"]=recover_memory(state, automatic=auto_admit)
            if (result.get("memory_recovery") or {}).get("status") == "deferred":
                result["queue"] = result["memory_recovery"]
            else:
                if auto_admit:
                    result["remote_writes"]=None
                    from .generation_recovery import advance as recover_generation
                    if not stop.is_set():
                        if adaptive:
                            from .adaptive import advance as decide
                            result["adaptive_recovery"]=decide(state,rows)
                        result["generation_recovery"]=recover_generation(state)
                        rows=queue.listing(state)
                    result["requalification"]=requalify(state,rows,stop)
                    rows=queue.listing(state)
                if auto_deliver:
                    from .contracts import admit
                    result["admission"]=admit(state,rows)
                    if auto_admit and result["admission"] is None:
                        from .auto_admission import admit as automatic_admit
                        result["admission"]=automatic_admit(state,rows,stop)
                result["queue"]=queue.dispatch(state,adaptive=True) if adaptive else queue.dispatch(state)
                if result["queue"]["status"] in ("rejected","reauthorize","failed"):
                    result["status"]="attention"
        elif snapshot["errors"]:
            result["status"]="attention"
            result["queue"]={"status":"invalid_issue_snapshot"}
        else:
            result["queue"]={"status":"observe_only" if not execute_work else "stopping"}
    except ERRORS as exc:
        error("queue",exc)
    if not stop.is_set():
        try:
            for publication in active_publications(state):
                if stop.is_set():
                    break
                try:
                    observation=ci.watch(state,publication["run_id"])
                    result["ci"].append(observation)
                    if observation["status"] in ("failed","blocked","stale_base","merged","closed") and result["status"]=="ok":
                        result["status"]="attention"
                except ERRORS as exc:
                    error("ci:"+publication["run_id"],exc)
        except ERRORS as exc:
            error("publications",exc)
    if adaptive and not stop.is_set():
        from .planning import refresh
        try:
            refresh(state)
        except ERRORS:
            result["planning_unavailable"]=True
    result["finished_at"]=now()
    save(state,result)
    return result

def once(state,*,execute_work=False,adaptive=False,auto_deliver=False,auto_admit=False):
    with lock(state):
        return tick(state,execute_work=execute_work,adaptive=adaptive,auto_deliver=auto_deliver,auto_admit=auto_admit)

def status(state):
    path=Path(state)/"service-status.json"
    if not path.is_file():
        return {"status":"never_run","remote_writes":False}
    return json.loads(path.read_text())

def serve(state,*,interval=60,execute_work=False,adaptive=False,auto_deliver=False,auto_admit=False):
    if auto_admit and not auto_deliver:
        raise ValueError("automatic admission requires automatic delivery")
    if auto_deliver and not (execute_work and adaptive):
        raise ValueError("automatic delivery requires adaptive authorized execution")
    if type(interval) is not int or not 15<=interval<=3600:
        raise ValueError("interval must be 15..3600 seconds")
    stop=threading.Event()
    def halt(signum,frame):
        stop.set()
    previous={sig:signal.signal(sig,halt) for sig in (signal.SIGTERM,signal.SIGINT)}
    try:
        with lock(state):
            print(json.dumps({"event":"service_started","at":now(),"execution_enabled":execute_work,
                              "remote_writes":False,"state_dir":str(Path(state).resolve())}),flush=True)
            while not stop.is_set():
                result=tick(state,execute_work=execute_work,stop=stop,adaptive=adaptive,auto_deliver=auto_deliver,auto_admit=auto_admit)
                print(json.dumps(result),flush=True)
                # Bounded backoff; no busy loops after remote or local failures.
                stop.wait(max(interval,120) if result["status"]=="blocked" else interval)
            print(json.dumps({"event":"service_stopped","at":now()}),flush=True)
    finally:
        for sig,handler in previous.items():
            signal.signal(sig,handler)
    return 0
