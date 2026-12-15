"""Local human decision tied to the exact candidate and base. No Git writes."""
from contextlib import closing
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from datetime import datetime,timezone

def connect(state):
    db=sqlite3.connect(Path(state)/"runs.sqlite3")
    db.row_factory=sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        run_id TEXT PRIMARY KEY, decision TEXT NOT NULL, candidate_sha256 TEXT NOT NULL,
        base_sha TEXT NOT NULL, at TEXT NOT NULL, note TEXT NOT NULL)""")
    return db

def list_runs(state):
    with closing(connect(state)) as db, db:
        return [dict(row) for row in db.execute("""SELECT r.id,r.ticket_id,r.status,r.base_sha,
            r.started_at, v.decision AS review FROM runs r LEFT JOIN reviews v ON r.id=v.run_id
            ORDER BY r.started_at DESC LIMIT 50""")]

def decide(state,run_id,digest,decision,note):
    if not re.fullmatch(r"[a-f0-9]{32}",run_id) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise ValueError("invalid run ID or digest")
    if decision not in ("approved","rejected") or not note.strip() or len(note)>2000:
        raise ValueError("decision and nonempty note required")
    root=Path(state)/"runs"/run_id
    with closing(connect(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT status,base_sha FROM runs WHERE id=?",(run_id,)).fetchone()
        if row is None or row["status"]!="validated":
            raise ValueError("run not eligible for human review")
        data=json.loads((root/"validation.json").read_text())
        actual=hashlib.sha256((root/"candidate.diff").read_bytes()).hexdigest()
        if data.get("status")!="validated" or data.get("acceptance_verified") is not True or digest!=actual or digest!=data.get("candidate_sha256"):
            raise ValueError("candidate digest or validation mismatch")
        if db.execute("SELECT 1 FROM reviews WHERE run_id=?",(run_id,)).fetchone():
            raise ValueError("run already reviewed; create a new run")
        at=datetime.now(timezone.utc).isoformat()
        db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?)",(run_id,decision,digest,row["base_sha"],at,note))
    return {"run_id":run_id,"decision":decision,"candidate_sha256":digest,"base_sha":row["base_sha"],"at":at,"publication":False}
