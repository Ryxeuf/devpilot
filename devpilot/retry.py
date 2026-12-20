"""Explicit human-authorized retry of a rejected generic run, without editing evidence."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3

def history_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS queue_retries (
        previous_run TEXT PRIMARY KEY, number INTEGER NOT NULL,
        digest TEXT NOT NULL, base TEXT NOT NULL, policy_sha256 TEXT NOT NULL,
        previous_snapshot TEXT NOT NULL, diagnostic TEXT NOT NULL,
        authorized_at TEXT NOT NULL, next_run TEXT UNIQUE)""")

def retry(state, number, previous_run, digest, diagnostic):
    from . import queue
    from .lifecycle import remote_main
    from .registry import load
    if type(number) is not int or number<1 or not re.fullmatch(r"[a-f0-9]{32}",previous_run or "") or not re.fullmatch(r"[a-f0-9]{64}",digest or ""):
        raise ValueError("number, previous run and full ticket digest required")
    # Only the local human supplies the diagnostic. Never promote raw check logs
    # or candidate-controlled text to instructions automatically.
    if not isinstance(diagnostic,str) or not diagnostic.strip() or len(diagnostic.encode())>2000:
        raise ValueError("nonempty human-reviewed diagnostic (max 2000 bytes) required")
    root=Path(state)
    with queue.queue_lock(root):
        matches=[queue.parse_issue(i) for i in queue.fetch_issues() if i["number"]==number]
        if len(matches)!=1 or matches[0][1]!=digest:
            raise ValueError("remote ticket withdrawn or changed")
        with closing(queue.db_open(root)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            from .adaptive import exclude_overlap
            exclude_overlap(db,number)
            history_table(db)
            from .budget_recovery import saved_for
            if saved_for(db, number):
                raise ValueError("budget recovery already authorized; manual inspection required")
            row=db.execute("SELECT * FROM queue WHERE number=?",(number,)).fetchone()
            if (not row or row["status"]!="rejected" or row["run_id"]!=previous_run
                    or row["reservation"]!=previous_run or row["digest"]!=digest):
                raise ValueError("rejected run or ticket identity mismatch")
            if db.execute("SELECT 1 FROM queue_retries WHERE previous_run=?",(previous_run,)).fetchone():
                raise ValueError("retry already authorized for this run")
            if hashlib.sha256(row["payload"].encode()).hexdigest()!=digest:
                raise ValueError("stored ticket digest mismatch")
            ticket=json.loads(row["payload"])["ticket"]
            if ticket.get("profile")!="local-registry":
                raise ValueError("retry requires generic local registry")
            if remote_main()!=row["base"]:
                raise ValueError("remote main advanced; new ticket and validation required")
            if load(row["policy_path"],row["repo"],row["base"],ticket).digest!=row["policy_sha256"]:
                raise ValueError("local policy changed")
            with closing(sqlite3.connect(root/"runs.sqlite3")) as runs:
                runs.row_factory=sqlite3.Row
                run=runs.execute("SELECT * FROM runs WHERE id=?",(previous_run,)).fetchone()
                if (not run or run["status"]!="rejected" or run["repo"]!=row["repo"]
                        or run["base_sha"]!=row["base"] or json.loads(run["ticket_json"])!=ticket):
                    raise ValueError("rejected worker identity mismatch")
            evidence=root/"runs"/previous_run
            data=json.loads((evidence/"validation.json").read_text())
            patch=(evidence/"candidate.diff").read_bytes()
            if (data.get("status")!="rejected" or data.get("acceptance_verified") is not False
                    or data.get("checks_executed") is not True
                    or data.get("validation_profile")!="local-registry"
                    or data.get("policy_sha256")!=row["policy_sha256"]
                    or data.get("candidate_sha256")!=hashlib.sha256(patch).hexdigest()):
                raise ValueError("rejected evidence mismatch")
            checks=data.get("check_results",[])
            expected=set(ticket["targeted_checks"]+ticket["global_checks"])
            if (not isinstance(checks,list) or len(checks)!=len(expected)
                    or any(not isinstance(c,dict) or type(c.get("passed")) is not bool for c in checks)
                    or {c.get("id") for c in checks}!=expected or all(c["passed"] for c in checks)):
                raise ValueError("failed check evidence required")
            failed=sorted(c["id"] for c in checks if not c["passed"])
            feedback="Previous rejected run "+previous_run+"; failed checks: "+", ".join(failed)+". Local diagnostic: "+diagnostic
            db.execute("INSERT INTO queue_retries VALUES(?,?,?,?,?,?,?,?,NULL)",
                       (previous_run,number,digest,row["base"],row["policy_sha256"],
                        json.dumps(dict(row),sort_keys=True),feedback,datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE queue SET status='ready',run_id=NULL,reservation=NULL,error=NULL WHERE number=?",(number,))
    return {"number":number,"status":"ready","previous_run":previous_run,
            "failed_checks":failed,"execution_enabled":False}

def reserve_feedback(db,row,reservation):
    history_table(db)
    pending=db.execute("SELECT * FROM queue_retries WHERE number=? AND next_run IS NULL",(row["number"],)).fetchall()
    if not pending:
        return None
    if len(pending)!=1:
        raise ValueError("ambiguous pending retry")
    retry=pending[0]
    if (retry["digest"]!=row["digest"] or retry["base"]!=row["base"]
            or retry["policy_sha256"]!=row["policy_sha256"]):
        raise ValueError("retry authorization changed; manual inspection required")
    db.execute("UPDATE queue_retries SET next_run=? WHERE previous_run=?",(reservation,retry["previous_run"]))
    return {"previous_run":retry["previous_run"],"diagnostic":retry["diagnostic"]}

def history(state):
    from .queue import db_open
    with closing(db_open(state)) as db, db:
        history_table(db)
        return [dict(r) for r in db.execute("SELECT * FROM queue_retries ORDER BY authorized_at")]


def restart_failed(state, number, previous_run, digest, *, guidance=None):
    """Authorize exactly one new reservation after a terminal infrastructure failure."""
    if guidance is not None and (not isinstance(guidance,str) or not guidance.strip()
            or len(guidance.encode())>1000 or any(not c.isprintable() for c in guidance)):
        raise ValueError("local guidance must be one printable line up to 1000 bytes")
    import fcntl
    from . import queue
    from .lifecycle import remote_main
    from .registry import load
    if (type(number) is not int or number < 1 or not re.fullmatch("[a-f0-9]{32}",previous_run or "")
            or not re.fullmatch("[a-f0-9]{64}",digest or "")):
        raise ValueError("number, run and digest required")
    root = Path(state)
    with queue.queue_lock(root), (root/"worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = [queue.parse_issue(i) for i in queue.fetch_issues() if i["number"] == number]
        if len(current) != 1 or current[0][1] != digest:
            raise ValueError("remote contract changed")
        base = remote_main()
        with closing(queue.db_open(root)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            from .adaptive import exclude_overlap
            exclude_overlap(db,number)
            history_table(db)
            from .budget_recovery import saved_for
            if saved_for(db, number):
                raise ValueError("budget recovery already authorized; manual inspection required")
            row = db.execute("""SELECT * FROM queue WHERE number=? AND status='failed'
                AND run_id=? AND reservation=? AND digest=? AND base=?""",
                (number,previous_run,previous_run,digest,base)).fetchone()
            if not row or hashlib.sha256(row["payload"].encode()).hexdigest() != digest:
                raise ValueError("failed reservation mismatch")
            ticket = json.loads(row["payload"])["ticket"]
            if (ticket.get("profile") != "local-registry" or not row["policy_path"]
                    or load(row["policy_path"],row["repo"],base,ticket).digest != row["policy_sha256"]):
                raise ValueError("local authorization changed")
            with closing(sqlite3.connect((root/"runs.sqlite3").resolve().as_uri()+"?mode=ro",uri=True)) as runs:
                runs.row_factory = sqlite3.Row
                run = runs.execute("""SELECT * FROM runs WHERE id=? AND status='failed'
                    AND finished_at IS NOT NULL AND ticket_id=?""",(previous_run,ticket["id"])).fetchone()
                if (not run or run["repo"] != row["repo"] or run["base_sha"] != base
                        or json.loads(run["ticket_json"]) != ticket):
                    raise ValueError("worker identity mismatch")
            evidence = root/"runs"/previous_run
            if (not evidence.is_dir() or evidence.is_symlink() or (evidence/"validation.json").exists()
                    or (evidence/"candidate.diff").exists()):
                raise ValueError("missing or ambiguous evidence")
            feedback="Fresh attempt after terminal failure. Use the original contract."
            if guidance:
                feedback+=" Local diagnostic: "+guidance
            from .repair_diagnostics import DUPLICATE, duplicate_evidence
            for index in range(1,4):
                result=evidence/f"attempt-{index:02d}"/"validation.json"
                if result.parent.is_symlink() or not result.is_file() or result.is_symlink() or result.stat().st_size>256000:
                    continue
                validation=json.loads(result.read_text())
                if (validation.get("status")=="rejected" and validation.get("policy_sha256")==row["policy_sha256"]
                        and duplicate_evidence(result.parent,validation,ticket)):
                    feedback+=" "+DUPLICATE
                    break
            if db.execute("SELECT 1 FROM queue_retries WHERE number=? AND next_run IS NULL",(number,)).fetchone():
                raise ValueError("pending authorization")
            db.execute("INSERT INTO queue_retries VALUES(?,?,?,?,?,?,?,?,NULL)",
                       (previous_run,number,digest,base,row["policy_sha256"],json.dumps(dict(row)),
                        feedback,
                        datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE queue SET status='ready',run_id=NULL,reservation=NULL,error=NULL WHERE number=?",(number,))
    return {"number":number,"status":"ready","previous_run":previous_run}
