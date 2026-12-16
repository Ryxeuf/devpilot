"""Requeue only verified, unpublished stale automatic candidates."""
from contextlib import closing
import fcntl
import json
from pathlib import Path
from . import queue, publication, prepublication, publisher, auto_admission, contracts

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
                if row["status"]!="delivery_isolated" or row["error"]!="stale_base before publication":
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
                if not saved:
                    raise ValueError("missing isolation evidence")
                e=json.loads(saved[0])
                if (e["run_id"]!=run or e["base"]!=row["base"] or e["repo"]!=row["repo"]
                    or e["branch"]!="devpilot/"+run):
                    raise ValueError("isolation identity mismatch")
                # Published branches/PRs require explicit resolution, not automatic retry.
                if e["ref"] is not None or e["pr_number"] is not None:
                    continue
                base=publisher.remote_main()
                if base==row["base"]:
                    continue
                auto_admission.guard(state,row,isolation_base=base)
                if prepublication.snapshot(row["repo"],e["branch"])!=(None,None) or publisher.remote_main()!=base:
                    raise ValueError("remote state changed before requalification")
                if stop.is_set():
                    return None
                with closing(queue.db_open(state)) as db,db:
                    tables(db)
                    db.execute("BEGIN IMMEDIATE")
                    current=db.execute("SELECT * FROM queue WHERE number=?",(row["number"],)).fetchone()
                    if not current or dict(current)!=row:
                        raise ValueError("requalification binding changed")
                    db.execute("INSERT INTO requalifications VALUES(?,?,?,?,?)",(run,row["number"],json.dumps(row),saved[0],base))
                    db.execute("""UPDATE queue SET status='pending',base=NULL,repo=NULL,
                        run_id=NULL,reservation=NULL,policy_path=NULL,policy_sha256=NULL,error=NULL
                        WHERE number=?""",(row["number"],))
                return {"status":"requalification_pending","number":row["number"],"previous_run":run,"base":base}
    return None
