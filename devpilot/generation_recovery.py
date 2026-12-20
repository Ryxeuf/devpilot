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
            WHERE NOT EXISTS (SELECT 1 FROM adaptive_targets a WHERE a.number=q.number AND a.digest=q.digest AND a.enabled=1)
            AND g.consumed=0 AND q.status='failed' AND q.reservation=g.run
            ORDER BY q.priority DESC,q.number LIMIT 1""").fetchone()
        if not row:
            return None
        # A refusal or crash must not keep the service in a hot retry loop.
        db.execute("UPDATE generation_events SET consumed=1 WHERE number=?", (row["number"],))
    try:
        result = authorize(root,row["number"],row["run_id"],row["digest"],automatic_error=LENGTH)
    except Exception as exc:
        record_outcome(root, row, "refused", str(exc))
        raise
    record_outcome(root, row, "authorized", "")
    return result


def record_outcome(root, row, status, reason):
    with closing(queue.db_open(root)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS generation_outcomes(
            run TEXT PRIMARY KEY, status TEXT NOT NULL, reason TEXT NOT NULL)""")
        db.execute("INSERT INTO generation_outcomes VALUES(?,?,?)",
                   (row["run_id"], status, reason[:300]))


def report(state):
    import sqlite3
    path = Path(state).resolve()/"queue.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "generation_events" not in tables:
            return []
        outcomes = dict((run, (status, reason)) for run,status,reason in
                        db.execute("SELECT run,status,reason FROM generation_outcomes")) if "generation_outcomes" in tables else {}
        return [dict(number=n, previous_run=run, status=status, reason=reason)
                for n,run,used in db.execute("SELECT number,run,consumed FROM generation_events ORDER BY number")
                for status,reason in [outcomes.get(run, ("unknown" if used else "pending", ""))]]


def validate_truncated_text(events, *, scoped_edits=False, completed_only=False):
    """Allow inert text before completed tools, then a separate truncated text step."""
    tools = ("read", "grep", "glob") + (("edit", "write") if scoped_edits else ())
    phase = "start"
    completed = 0
    for event in events:
        kind = event.get("type")
        part = event.get("part", {})
        if not isinstance(part, dict):
            raise ValueError("invalid event part")
        if phase == "start" and kind == "step_start":
            phase = "open"
        elif phase in ("open", "text", "reading") and kind == "tool_use":
            state = part.get("state")
            if (part.get("tool") not in tools
                    or not isinstance(state, dict) or state.get("status") != "completed"):
                raise ValueError("unconfirmed tool")
            completed += 1
            phase = "reading"
        elif phase == "reading" and kind == "step_finish" and part.get("reason") == "tool-calls":
            phase = "start"
        elif (phase in ("open", "text") and kind == "text"
              and isinstance(part.get("text"), str)):
            phase = "text"
        elif completed and phase == "text" and kind == "step_finish" and part.get("reason") == "length":
            phase = "done"
        else:
            raise ValueError("ambiguous truncated tool text")
    if completed_only:
        if not completed or phase != "start" or scoped_edits:
            raise ValueError("expected only completed read steps")
        return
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


def verify_partial(directory, diagnostic, row):
    """Archive a scoped interrupted edit. Never copy or execute it."""
    import hashlib
    from . import candidate, registry, agent_diagnostics
    from .budget_recovery import read_evidence
    from .inference import unique_object
    ticket = json.loads(row["payload"])["ticket"]
    policy = registry.load(row["policy_path"], row["repo"], row["base"], ticket)
    if policy.digest != row["policy_sha256"]:
        raise ValueError("partial edit policy changed")
    original = policy.projection(candidate.manifest(directory.parent/"worktree", skip_git=True))
    allowed = candidate.selection(ticket, original)
    after = candidate.manifest(directory/"workspace")
    changed = set(candidate.changes(original, after, allowed))
    raw = read_evidence(directory/"agent-events.jsonl").decode()
    if (type(diagnostic.get("exit_code")) is not int or diagnostic.get("finish_reason") != "length"
            or type(diagnostic.get("textual_tool_marker")) is not bool
            or diagnostic != agent_diagnostics.classify(raw, 0, True)):
        raise ValueError("partial edit diagnostic mismatch")
    edits = set()
    events = []
    for line in raw.splitlines():
        event = json.loads(line, object_pairs_hook=unique_object)
        if not isinstance(event, dict) or not isinstance(event.get("part", {}), dict):
            raise ValueError("invalid partial event")
        part = event.get("part", {})
        if event.get("type") == "tool_use" and part.get("tool") in ("edit", "write"):
            state = part.get("state")
            args = state.get("input") if isinstance(state,dict) else None
            name = args.get("filePath") if isinstance(args,dict) else None
            if not isinstance(name,str) or name.removeprefix("/workspace/") not in allowed:
                raise ValueError("unapproved partial edit")
            edits.add(name.removeprefix("/workspace/"))
        events.append(event)
    validate_truncated_text(events, scoped_edits=True)
    if edits != changed:
        raise ValueError("partial edit trace mismatch")
    return hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest()
