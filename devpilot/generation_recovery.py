"""One automatic requalification after a confirmed truncated first edit."""
from contextlib import closing
import json
from pathlib import Path

from . import queue, memory_recovery

LENGTH = "agent did not complete an edit: generation_limit; inspect evidence"
GUIDANCE = ("The last generation reached its length limit. Use a short targeted read, "
            "then one minimal edit tool call. Do not print a patch or rewrite the file.")
STALL_GUIDANCE = "Fresh admission after memory cooldown. Use focused reads and minimal edits."


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS generation_events(
        number INTEGER PRIMARY KEY, run TEXT UNIQUE NOT NULL, digest TEXT NOT NULL,
        consumed INTEGER NOT NULL DEFAULT 0)""")


def record(db, row, run):
    schema(db)
    db.execute("INSERT OR IGNORE INTO generation_events(number,run,digest) VALUES(?,?,?)",
               (row["number"],run,row["digest"]))


def advance(state):
    from .budget_recovery import authorize
    root = Path(state).resolve()
    with closing(queue.db_open(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        schema(db)
        if memory_recovery.pending(db) or db.execute(
                "SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone():
            return None
        row = db.execute("""SELECT q.* FROM queue q JOIN generation_events g
            ON q.number=g.number AND q.digest=g.digest AND q.run_id=g.run
            WHERE g.consumed=0 AND q.status='failed' AND q.reservation=g.run
            ORDER BY q.priority DESC,q.number LIMIT 1""").fetchone()
        if not row:
            return None
        # A refusal or crash must not keep the service in a hot retry loop.
        db.execute("UPDATE generation_events SET consumed=1 WHERE number=?", (row["number"],))
    return authorize(root,row["number"],row["run_id"],row["digest"],automatic_error=LENGTH)


def validate_truncated_text(events):
    """Only completed read-only steps followed by a truncated text step."""
    phase = "start"
    reads = 0
    for event in events:
        kind = event.get("type")
        part = event.get("part", {})
        if not isinstance(part, dict):
            raise ValueError("invalid event part")
        if phase == "start" and kind == "step_start":
            phase = "open"
        elif phase in ("open", "reading") and kind == "tool_use":
            state = part.get("state")
            if (part.get("tool") not in ("read", "grep", "glob")
                    or not isinstance(state, dict) or state.get("status") != "completed"):
                raise ValueError("unconfirmed read-only tool")
            reads += 1
            phase = "reading"
        elif phase == "reading" and kind == "step_finish" and part.get("reason") == "tool-calls":
            phase = "start"
        elif (reads and phase in ("open", "text") and kind == "text"
              and isinstance(part.get("text"), str)):
            phase = "text"
        elif phase == "text" and kind == "step_finish" and part.get("reason") == "length":
            phase = "done"
        else:
            raise ValueError("ambiguous truncated tool text")
    if phase != "done":
        raise ValueError("incomplete truncated tool text")


def validate_diagnostic(root, error, diagnostic):
    if error == memory_recovery.STALL:
        if diagnostic != dict(category="resource_pressure",reason="memory_stall",verified_edit=False):
            raise ValueError("invalid pressure evidence")
        return
    from .budget_recovery import read_evidence
    from .agent_diagnostics import classify
    from .inference import unique_object
    marker = diagnostic.get("textual_tool_marker") if isinstance(diagnostic, dict) else None
    if (error != LENGTH or type(marker) is not bool
            or type(diagnostic.get("exit_code")) is not int or diagnostic.get("verified_edit") is not False
            or diagnostic != dict(category="generation_limit", exit_code=0,
                                  finish_reason="length", verified_edit=False, textual_tool_marker=marker)):
        raise ValueError("invalid generation evidence")
    raw = read_evidence(root/"agent-events.jsonl").decode()
    events = []
    for line in raw.splitlines():
        event = json.loads(line, object_pairs_hook=unique_object)
        if marker:
            events.append(event)
        if not isinstance(event,dict) or event.get("type")=="error":
            raise ValueError("ambiguous OpenCode event")
        if event.get("type")=="tool_use":
            part=event.get("part")
            if not isinstance(part,dict) or part.get("tool") not in ("read","grep","glob"):
                raise ValueError("potential previous edit")
    if marker:
        validate_truncated_text(events)
    if classify(raw,0,False)!=diagnostic:
        raise ValueError("generation event mismatch")


def compare(record, proposal, state):
    from . import catalog, contract_builder, contract_qualification
    import hashlib
    old=record["proposal"]
    if (dict(old["policy"],base=proposal["base"])!=proposal["policy"]
            or any(old[k]!=proposal[k] for k in ("trust_sha256","repo","number","ticket_sha256"))
            or record["evidence"]["rules_sha256"]!=contract_qualification.load_rules(state)[1]
            or record["evidence"]["catalog_sha256"]!=hashlib.sha256(
                contract_builder.canonical(catalog.load(state)).encode()).hexdigest()):
        raise ValueError("automatic retry must preserve policy and checks")
