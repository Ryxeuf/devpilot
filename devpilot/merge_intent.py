"""Trusted supervisor intent, not evidence that GitHub performed the merge."""
from contextlib import closing
import json
from .publication import ledger


def identity(p):
    return {k:p[k] for k in ("run_id","branch","commit_sha","base_sha","pr_number")}


def tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS merge_intents (run_id TEXT PRIMARY KEY, evidence TEXT NOT NULL)")


def record(state,p):
    evidence=json.dumps(identity(p),sort_keys=True)
    with closing(ledger(state)) as db,db:
        tables(db)
        db.execute("INSERT OR IGNORE INTO merge_intents VALUES(?,?)",(p["run_id"],evidence))
        saved=db.execute("SELECT evidence FROM merge_intents WHERE run_id=?",(p["run_id"],)).fetchone()
        if saved[0]!=evidence:
            raise ValueError("merge intent identity mismatch")


def require(state,p):
    with closing(ledger(state)) as db,db:
        tables(db)
        saved=db.execute("SELECT evidence FROM merge_intents WHERE run_id=?",(p["run_id"],)).fetchone()
    if not saved or json.loads(saved[0])!=identity(p):
        raise ValueError("merged candidate lacks trusted merge intent; manual reconciliation required")
