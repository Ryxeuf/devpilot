"""Host-only pressure circuit. Never reread an agent log as authorization."""
from contextlib import closing
from contextvars import ContextVar
from pathlib import Path
import time

from . import admission, queue

STALL = "agent stopped on resource pressure: memory_stall"
recovering = ContextVar("recovering", default=False)


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS pressure_events(
        run TEXT PRIMARY KEY, number INTEGER, digest TEXT, base TEXT,
        stopped REAL, resume REAL, stable REAL, last_sample REAL,
        retry INTEGER, released INTEGER DEFAULT 0)""")


def record(db, row, run, now):
    schema(db)
    prior = db.execute("SELECT COUNT(*) FROM pressure_events WHERE stopped>=?",
                       (now - 1800,)).fetchone()[0]
    seen = db.execute("SELECT 1 FROM pressure_events WHERE number=? AND digest=?",
                      (row['number'], row['digest'])).fetchone()
    db.execute("""INSERT INTO pressure_events
        (run,number,digest,base,stopped,resume,retry) VALUES(?,?,?,?,?,?,?)""",
        (run, row['number'], row['digest'], row['base'], now,
         now + (900 if prior else 120), int(not seen and not prior)))


def pending(db):
    schema(db)
    return db.execute("SELECT * FROM pressure_events WHERE released=0 ORDER BY stopped LIMIT 1").fetchone()


def stable(db, event, now, psi):
    # Two distinct low readings, with no long gap after a service outage.
    start = event['stable']
    if psi is None or not 0 <= psi < 2:
        start = None
    elif start is None or not 0 <= now - event['last_sample'] <= 150:
        start = now
    db.execute("UPDATE pressure_events SET stable=?,last_sample=? WHERE run=?",
               (start, now, event['run']))
    return start is not None and now >= max(event['resume'], start + 60)


def advance(state, *, automatic):
    """Only newly recorded, automatic reservations may be restarted."""
    from .retry import restart_failed
    with closing(queue.db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        event = pending(db)
        if not event:
            return None
        if not stable(db, event, time.time(), admission.pressure()):
            return dict(status='deferred', reason='memory_cooldown',
                        number=event['number'], earliest=event['resume'])
        row = db.execute("SELECT * FROM queue WHERE number=?", (event['number'],)).fetchone()
        from .adaptive import enabled
        eligible = (automatic and not (row and enabled(db,row)) and event['retry'] and row and row['status']=='failed'
                    and row['run_id']==event['run'] and row['digest']==event['digest']
                    and row['base']==event['base'] and row['policy_path']
                    and Path(row['policy_path']).parent.parent ==
                    Path(state).resolve()/'automatic-contracts')
        # Consume before external calls. A crash or refusal requires manual recovery.
        db.execute("UPDATE pressure_events SET released=1 WHERE run=?", (event['run'],))
    if eligible:
        from .auto_admission import guard
        try:
            guard(state, dict(row))
        except ValueError:
            from . import publisher, budget_recovery
            if publisher.remote_main() == row["base"]:
                raise
            return budget_recovery.authorize(state,event['number'],event['run'],event['digest'],
                                             automatic_error=STALL)
        return restart_failed(state, event['number'], event['run'], event['digest'])
    return dict(status='cooldown_complete', number=event['number'], automatic_retry=False)


def compact_context():
    """Local opt-in for a separately provisioned Ollama alias."""
    import os
    if os.environ.get("DEVPILOT_OLLAMA_ADAPTIVE") != "1":
        return False
    host = admission.memory(admission.read(Path("/proc/meminfo")))
    free = (host.get("ram") or {}).get("available")
    return recovering.get() or (free is not None and free < 16 * 1024**3)
