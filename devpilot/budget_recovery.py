"""Host-only recovery of terminal inference exhaustion; never reuse code."""
from contextlib import closing, ExitStack
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from . import queue, trust, provenance, auto_admission, publication, prepublication, publisher, contracts
from .registry import load

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS budget_recoveries (
        number INTEGER PRIMARY KEY, previous_run TEXT UNIQUE NOT NULL,
        snapshot TEXT NOT NULL, evidence TEXT NOT NULL, provenance TEXT NOT NULL,
        policy_sha256 TEXT NOT NULL)""")

def manifest(root):
    trust.private_directory(root)
    result={}
    for file in sorted(root.glob("attempt-*/*")) + [root/"events.jsonl"]:
        if file.name=="events.jsonl" and not file.exists():
            continue
        if file.parent.is_symlink() or file.is_symlink():
            raise ValueError("unsafe attempt evidence")
        if file.name not in ("validation.json","candidate.diff","report.md","metrics.jsonl","agent-diagnostic.json","agent-events.jsonl","stderr.log","events.jsonl") and not re.fullmatch(r"check-[a-zA-Z0-9_-]+\.log",file.name):
            continue
        if not file.is_file() or file.stat().st_size>8*1024*1024:
            raise ValueError("unsafe evidence file")
        result[str(file.relative_to(root))]=hashlib.sha256(file.read_bytes()).hexdigest()
    if not result or len(result)>100:
        raise ValueError("missing or excessive attempt evidence")
    return result

def authorize(state,number,previous_run,digest):
    if type(number) is not int or number<1 or not re.fullmatch("[a-f0-9]{32}",previous_run or "") or not re.fullmatch("[a-f0-9]{64}",digest or ""):
        raise ValueError("exact issue, run and digest required")
    root=Path(state).resolve()
    trust.private_directory(root)
    with ExitStack() as stack:
        pub=stack.enter_context((root/"publication.lock").open("a"))
        fcntl.flock(pub,fcntl.LOCK_EX|fcntl.LOCK_NB)
        stack.enter_context(queue.queue_lock(root))
        worker=stack.enter_context((root/"worker.lock").open("a"))
        fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db=stack.enter_context(closing(queue.db_open(root)))
        stack.enter_context(db)
        tables(db)
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM queue WHERE number=?",(number,)).fetchone()
        if not row or row["status"]!="failed" or row["run_id"]!=previous_run or row["reservation"]!=previous_run or row["digest"]!=digest or row["error"]!=f"Run {previous_run} failed: relay refused additional inference: budget exhausted":
            raise ValueError("terminal budget failure required")
        row=dict(row)
        if db.execute("SELECT 1 FROM budget_recoveries WHERE number=?",(number,)).fetchone() or db.execute("SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone():
            raise ValueError("recovery already used or queue busy")
        if contracts.binding(root,number) is not None or hashlib.sha256(row["payload"].encode()).hexdigest()!=digest:
            raise ValueError("automatic immutable contract required")
        ticket=json.loads(row["payload"])["ticket"]
        path=Path(row["policy_path"])
        if path!=path.resolve() or path.parent.parent!=root/"automatic-contracts" or path.name!="policy.json":
            raise ValueError("automatic policy required")
        record=json.loads(trust.read_private(path.parent/"binding.json"))
        from .contract_builder import canonical,prepare
        if hashlib.sha256(canonical(record).encode()).hexdigest()!=path.parent.name:
            raise ValueError("historical binding changed")
        if any(record["proposal"][k]!=row[v] for k,v in (("number","number"),("ticket_sha256","digest"),("base","base"),("repo","repo"),("policy_sha256","policy_sha256"))):
            raise ValueError("historical proposal mismatch")
        if load(path,row["repo"],row["base"],ticket).digest!=row["policy_sha256"]:
            raise ValueError("old policy changed")
        with closing(sqlite3.connect((root/"runs.sqlite3").as_uri()+"?mode=ro",uri=True)) as runs:
            runs.row_factory=sqlite3.Row
            run=runs.execute("SELECT * FROM runs WHERE id=? AND status='failed' AND finished_at IS NOT NULL",(previous_run,)).fetchone()
            if not run or run["repo"]!=row["repo"] or run["base_sha"]!=row["base"] or json.loads(run["ticket_json"])!=ticket:
                raise ValueError("worker identity mismatch")
        directory=root/"runs"/previous_run
        if (directory/"validation.json").exists() or (directory/"candidate.diff").exists():
            raise ValueError("ambiguous terminal evidence")
        hashes=manifest(directory)
        diagnostics=[json.loads((directory/name).read_text()) for name in hashes if name.endswith("/agent-diagnostic.json")]
        if not diagnostics or diagnostics[-1].get("category")!="budget_exhausted" or diagnostics[-1].get("verified_edit") is not False:
            raise ValueError("budget exhaustion diagnostic required")
        from .rejected_requalification import verify_archive as verify_rejected
        verify_rejected(root,row,record["provenance"])
        if auto_admission.proof_manifest(root,record["evidence"])!=record["artifacts"]:
            raise ValueError("historical qualification artifacts changed")
        base=publisher.remote_main()
        current=provenance.revalidate_stale(root,auto_admission.pending(row),record["provenance"],base) if base!=row["base"] else provenance.revalidate(root,auto_admission.pending(row),record["provenance"])
        if base==row["base"]:
            current=record["provenance"]
        auto_admission.refresh_base(row["repo"],base)
        proposal=prepare(root,auto_admission.pending(row),current["author"],base)
        if proposal["policy_sha256"]==row["policy_sha256"] or proposal["policy"].get("repair",{}).get("reserve_percent")!=50 or proposal["policy"].get("inference")!={"calls":24,"tokens":24576,"seconds":900,"output":1024,"context":32768}:
            raise ValueError("explicit renewed budget policy required")
        with closing(publication.ledger(root)) as ledger:
            if ledger.execute("SELECT 1 FROM publications WHERE run_id=?",(previous_run,)).fetchone():
                raise ValueError("old publication exists")
        if prepublication.snapshot(row["repo"],"devpilot/"+previous_run)!=(None,None) or publisher.remote_main()!=base:
            raise ValueError("remote state changed")
        provenance.revalidate(root,auto_admission.pending(row),current)
        db.execute("INSERT INTO budget_recoveries VALUES(?,?,?,?,?,?)",(number,previous_run,json.dumps(row,sort_keys=True),json.dumps(hashes,sort_keys=True),json.dumps(current,sort_keys=True),proposal["policy_sha256"]))
        db.execute("""UPDATE queue SET status='pending',base=NULL,repo=NULL,run_id=NULL,reservation=NULL,policy_path=NULL,policy_sha256=NULL,error=NULL WHERE number=?""",(number,))
    return {"number":number,"status":"pending","previous_run":previous_run,"execution_enabled":False}

def verify_archive(state,row,previous):
    root=Path(state).resolve()
    with closing(sqlite3.connect((root/"queue.sqlite3").as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='budget_recoveries'").fetchone():
            return
        saved=db.execute("SELECT * FROM budget_recoveries WHERE number=?",(row["number"],)).fetchone()
    if not saved:
        return
    old=json.loads(saved["snapshot"])
    if previous is None or previous!=json.loads(saved["provenance"]) or row["digest"]!=old["digest"] or row["policy_sha256"]!=saved["policy_sha256"]:
        raise ValueError("budget recovery binding changed")
    if manifest(root/"runs"/saved["previous_run"])!=json.loads(saved["evidence"]):
        raise ValueError("budget recovery evidence changed")
    if prepublication.snapshot(old["repo"],"devpilot/"+saved["previous_run"])!=(None,None):
        raise ValueError("old budget candidate published")
