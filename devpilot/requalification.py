"""Requeue only verified, unpublished stale automatic candidates."""
from contextlib import closing
import fcntl
import json
from pathlib import Path
from . import queue, publication, prepublication, publisher, auto_admission, contracts, ci, merger

LIMIT = 2


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS requalifications (
        run_id TEXT PRIMARY KEY, number INTEGER NOT NULL, binding TEXT NOT NULL,
        evidence TEXT NOT NULL, new_base TEXT NOT NULL)""")


def archived(state):
    with closing(queue.db_open(state)) as db, db:
        tables(db)
        return {r[0] for r in db.execute("SELECT run_id FROM requalifications")}


def advance(state, rows, stop):
    if stop.is_set() or any(r["status"] in ("ready","running","validated") for r in rows):
        return None
    with (Path(state)/"publication.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with queue.queue_lock(state):
            for row in rows:
                if stop.is_set():
                    return None
                if row["status"]!="delivery_isolated" or not (row["error"]=="stale_base before publication" or (row["error"] or "").startswith("Delivery stale_base; isolated PR #")):
                    continue
                run=row["run_id"]
                if not run or row["reservation"]!=run or not row["policy_path"]:
                    continue
                root=Path(state).resolve()/"automatic-contracts"
                if Path(row["policy_path"]).resolve().parent.parent!=root:
                    continue
                if contracts.binding(state,row["number"]) is not None:
                    continue
                with closing(queue.db_open(state)) as db,db:
                    tables(db)
                    if db.execute("SELECT COUNT(*) FROM requalifications WHERE number=?",(row["number"],)).fetchone()[0]>=LIMIT:
                        continue
                with closing(publication.ledger(state)) as db,db:
                    prepublication.tables(db)
                    saved=db.execute("SELECT evidence FROM prepublication_isolation WHERE run_id=?",(run,)).fetchone()
                    p=db.execute("SELECT * FROM publications WHERE run_id=?",(run,)).fetchone()
                    if not saved:
                        ci.tables(db)
                        obs=db.execute("SELECT * FROM ci_observations WHERE run_id=?",(run,)).fetchone()
                if saved:
                    e=json.loads(saved[0])
                else:
                    if not p or not obs or obs["status"]!="stale_base" or obs["commit_sha"]!=p["commit_sha"] or obs["pr_number"]!=p["pr_number"]:
                        raise ValueError("missing isolation evidence")
                    e=dict(run_id=run,base=p["base_sha"],repo=row["repo"],branch=p["branch"],ref=p["commit_sha"],pr_number=p["pr_number"])
                def remote_safe():
                    ref,number=prepublication.snapshot(row["repo"],e["branch"])
                    if number!=e["pr_number"] or ref not in (None,e["ref"]):
                        raise ValueError("remote publication changed")
                    if number is None:
                        return ref is None and e["ref"] is None
                    if not p:
                        raise ValueError("missing publication ledger")
                    pr=ci.api("pulls/"+str(number))
                    merger.identity(pr,dict(p))
                    if pr.get("merged") is not False:
                        raise ValueError("old PR merged or uncertain")
                    return pr.get("state")=="closed"
                if (e["run_id"]!=run or e["base"]!=row["base"] or e["repo"]!=row["repo"]
                    or e["branch"]!="devpilot/"+run):
                    raise ValueError("isolation identity mismatch")
                # Published branches/PRs require explicit resolution, not automatic retry.
                if not remote_safe():
                    continue
                base=publisher.remote_main()
                if base==row["base"]:
                    continue
                auto_admission.guard(state,row,isolation_base=base)
                if not remote_safe() or publisher.remote_main()!=base:
                    raise ValueError("remote state changed before requalification")
                if stop.is_set():
                    return None
                with closing(queue.db_open(state)) as db,db:
                    tables(db)
                    db.execute("BEGIN IMMEDIATE")
                    current=db.execute("SELECT * FROM queue WHERE number=?",(row["number"],)).fetchone()
                    if not current or dict(current)!=row:
                        raise ValueError("requalification binding changed")
                    db.execute("INSERT INTO requalifications VALUES(?,?,?,?,?)",(run,row["number"],json.dumps(row),json.dumps(e),base))
                    db.execute("""UPDATE queue SET status='pending',base=NULL,repo=NULL,
                        run_id=NULL,reservation=NULL,policy_path=NULL,policy_sha256=NULL,error=NULL
                        WHERE number=?""",(row["number"],))
                return {"status":"requalification_pending","number":row["number"],"previous_run":run,"base":base}
    return None
