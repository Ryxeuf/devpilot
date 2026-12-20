"""Local operator authorization for fresh admission; never reuse rejected code."""
from contextlib import closing
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from . import queue, trust, provenance, auto_admission, publication, prepublication, publisher, contracts
from .registry import load

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS rejected_requalifications (
        previous_run TEXT PRIMARY KEY, number INTEGER UNIQUE NOT NULL,
        digest TEXT NOT NULL, snapshot TEXT NOT NULL, evidence TEXT NOT NULL,
        new_base TEXT NOT NULL, provenance TEXT NOT NULL)""")

def authorize(state, number, previous_run, digest):
    if type(number) is not int or number < 1 or not re.fullmatch(r"[a-f0-9]{32}",previous_run or "") or not re.fullmatch(r"[a-f0-9]{64}",digest or ""):
        raise ValueError("exact issue, run and digest required")
    root=Path(state).resolve()
    trust.private_directory(root)
    with (root/"publication.lock").open("a") as pub, queue.queue_lock(root), (root/"worker.lock").open("a") as worker:
        for lock in (pub,worker):
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(queue.db_open(root)) as db,db:
            tables(db)
            db.execute("BEGIN IMMEDIATE")
            from .adaptive import exclude_overlap
            exclude_overlap(db,number)
            row=db.execute("SELECT * FROM queue WHERE number=?",(number,)).fetchone()
            if not row or row["status"]!="rejected" or row["run_id"]!=previous_run or row["reservation"]!=previous_run or row["digest"]!=digest:
                raise ValueError("rejected reservation mismatch")
            row=dict(row)
            if db.execute("SELECT 1 FROM rejected_requalifications WHERE number=?",(number,)).fetchone():
                raise ValueError("fresh requalification already used")
            if db.execute("SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone():
                raise ValueError("queue must be idle")
            if contracts.binding(root,number) is not None:
                raise ValueError("manual contract not supported")
            path=Path(row["policy_path"])
            if path!=path.resolve() or path.parent.parent!=root/"automatic-contracts" or path.name!="policy.json":
                raise ValueError("automatic contract required")
            trust.private_directory(path.parent.parent)
            trust.private_directory(path.parent)
            record=json.loads(trust.read_private(path.parent/"binding.json"))
            from .contract_builder import canonical
            if hashlib.sha256(canonical(record).encode()).hexdigest()!=path.parent.name:
                raise ValueError("historical binding changed")
            proposal=record["proposal"]
            if any(proposal[k]!=row[v] for k,v in (("number","number"),("ticket_sha256","digest"),("base","base"),("repo","repo"),("policy_sha256","policy_sha256"))):
                raise ValueError("historical proposal mismatch")
            if hashlib.sha256(row["payload"].encode()).hexdigest()!=digest:
                raise ValueError("stored ticket changed")
            ticket=json.loads(row["payload"])["ticket"]
            if load(path,row["repo"],row["base"],ticket).digest!=row["policy_sha256"]:
                raise ValueError("historical policy changed")
            with closing(sqlite3.connect((root/"runs.sqlite3").as_uri()+"?mode=ro",uri=True)) as runs:
                runs.row_factory=sqlite3.Row
                run=runs.execute("SELECT * FROM runs WHERE id=? AND status='rejected' AND finished_at IS NOT NULL",(previous_run,)).fetchone()
                if not run or run["repo"]!=row["repo"] or run["base_sha"]!=row["base"] or json.loads(run["ticket_json"])!=ticket:
                    raise ValueError("worker identity mismatch")
            evidence=root/"runs"/previous_run
            if evidence.is_symlink() or not evidence.is_dir():
                raise ValueError("invalid run directory")
            hashes={}
            for name in ("validation.json","candidate.diff","report.md"):
                file=evidence/name
                if file.is_symlink() or not file.is_file() or file.stat().st_size>8*1024*1024:
                    raise ValueError("invalid rejected evidence")
                hashes[name]=hashlib.sha256(file.read_bytes()).hexdigest()
            data=json.loads((evidence/"validation.json").read_text())
            checks=data.get("check_results",[])
            expected=set(ticket["targeted_checks"]+ticket["global_checks"])
            if (data.get("status")!="rejected" or data.get("acceptance_verified") is not False
                or data.get("checks_executed") is not True or data.get("diff_check") is not True
                or data.get("validation_profile")!="local-registry"
                or data.get("policy_sha256")!=row["policy_sha256"] or data.get("candidate_sha256")!=hashes["candidate.diff"]
                or len(checks)!=len(expected) or {c["id"] for c in checks}!=expected
                or any(type(c["passed"]) is not bool for c in checks) or all(c["passed"] for c in checks)):
                raise ValueError("rejected evidence mismatch")
            base=publisher.remote_main()
            if base==row["base"]:
                raise ValueError("new base required")
            current=provenance.revalidate_stale(root,auto_admission.pending(row),record["provenance"],base)
            auto_admission.verify_origin(row["repo"])
            with closing(publication.ledger(root)) as ledger:
                if ledger.execute("SELECT 1 FROM publications WHERE run_id=?",(previous_run,)).fetchone():
                    raise ValueError("old publication exists")
            if prepublication.snapshot(row["repo"],"devpilot/"+previous_run)!=(None,None) or publisher.remote_main()!=base:
                raise ValueError("remote state changed or old candidate published")
            provenance.revalidate(root,auto_admission.pending(row),current)
            db.execute("INSERT INTO rejected_requalifications VALUES(?,?,?,?,?,?,?)",(previous_run,number,digest,json.dumps(row,sort_keys=True),json.dumps(hashes,sort_keys=True),base,json.dumps(current,sort_keys=True)))
            db.execute("""UPDATE queue SET status='pending',base=NULL,repo=NULL,run_id=NULL,
                reservation=NULL,policy_path=NULL,policy_sha256=NULL,error=NULL WHERE number=?""",(number,))
    return {"number":number,"previous_run":previous_run,"base":base,"status":"pending","execution_enabled":False}

def guard(db,row):
    tables(db)
    saved=db.execute("SELECT * FROM rejected_requalifications WHERE number=?",(row["number"],)).fetchone()
    if saved and (row.get("base")==json.loads(saved["snapshot"])["base"] or saved["digest"]!=row["digest"] or not row["policy_path"] or Path(row["policy_path"]).resolve().parent.parent != Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent/"automatic-contracts"):
        raise ValueError("fresh automatic qualification required")

def verify_archive(state,row,previous):
    """Read-only check, including when caller holds the queue write transaction."""
    root=Path(state).resolve()
    path=root/"queue.sqlite3"
    if not path.is_file():
        return
    from .budget_recovery import verify_archive as verify_budget_archive
    from .adaptive import verify
    origin = verify(root,row,previous)
    if origin:
        verify_budget_archive(state,*origin,adaptive_review=True)
    else:
        verify_budget_archive(state,row,previous)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='rejected_requalifications' AND type='table'").fetchone():
            return
        saved=db.execute("SELECT * FROM rejected_requalifications WHERE number=?",(row["number"],)).fetchone()
    if not saved:
        return
    old=json.loads(saved["snapshot"])
    pinned=json.loads(saved["provenance"])
    if (row["digest"]!=saved["digest"] or row["base"]==old["base"] or previous is None
            or any(previous.get(k)!=pinned.get(k) for k in pinned if k not in ("base","provenance_sha256"))):
        raise ValueError("fresh provenance required for rejected run")
    evidence=root/"runs"/saved["previous_run"]
    if evidence.is_symlink():
        raise ValueError("archived run symlink")
    for name,digest in json.loads(saved["evidence"]).items():
        file=evidence/name
        if file.is_symlink() or not file.is_file() or file.stat().st_size>8*1024*1024 or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
            raise ValueError("archived rejected evidence changed")
    if prepublication.snapshot(old["repo"],"devpilot/"+saved["previous_run"])!=(None,None):
        raise ValueError("archived candidate unexpectedly published")
