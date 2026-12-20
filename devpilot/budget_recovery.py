"""One-shot, local recovery of terminal inference exhaustion; never reuse code."""
from contextlib import closing, ExitStack
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from . import (queue, trust, provenance, auto_admission, publication, prepublication,
               publisher, contracts, catalog, contract_builder as builder,
               contract_qualification as qualification, qualification_evidence, retry)
from .registry import load

ERROR = "relay refused additional inference: budget exhausted"
TARGET = {"calls": 24, "tokens": 24576, "seconds": 900, "output": 1024, "context": 32768}
GUIDANCE = ("Fresh run after terminal inference exhaustion. Start from the approved original base, "
            "not a previous candidate. Inspect the protected test and relevant source. "
            "Trace both sides of each enclosing conditional; avoid unreachable guards. "
            "Use focused reads and minimal edits. Do not edit tests.")
FILES = {"validation.json", "candidate.diff", "report.md", "metrics.jsonl",
         "agent-diagnostic.json", "agent-events.jsonl", "stderr.log"}
MAX_ARTIFACT = 16 * 1024 * 1024


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS budget_recoveries (
        number INTEGER PRIMARY KEY, previous_run TEXT UNIQUE NOT NULL,
        snapshot TEXT NOT NULL, evidence TEXT NOT NULL, provenance TEXT NOT NULL,
        policy_sha256 TEXT NOT NULL)""")


def saved_for(db, number):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='budget_recoveries' AND type='table'").fetchone():
        return None
    return db.execute("SELECT * FROM budget_recoveries WHERE number=?", (number,)).fetchone()


def read_evidence(file):
    # Legacy worker logs need not be mode 0600, but must be inside private run dirs.
    with os.fdopen(os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022 or info.st_size > MAX_ARTIFACT):
            raise ValueError("unsafe evidence file")
        raw = stream.read(MAX_ARTIFACT + 1)
    if len(raw) > MAX_ARTIFACT:
        raise ValueError("excessive evidence file")
    return raw


def manifest(root, *, exhausted=True, automatic_error=None, partial_row=None):
    if root.parent.is_symlink():
        raise ValueError("unsafe runs directory")
    trust.private_directory(root)
    result = {}
    attempts = sorted(root.glob("attempt-*"))
    if not attempts or [d.name for d in attempts] != [f"attempt-{i:02d}" for i in range(1, len(attempts)+1)] or len(attempts) > 3:
        raise ValueError("missing or ambiguous attempt directories")
    for directory in attempts:
        trust.private_directory(directory)
        for file in sorted(directory.iterdir()):
            if file.name not in FILES and not re.fullmatch(r"check-[a-zA-Z0-9_.-]+\.log", file.name):
                continue
            result[str(file.relative_to(root))] = hashlib.sha256(read_evidence(file)).hexdigest()
    result["events.jsonl"] = hashlib.sha256(read_evidence(root/"events.jsonl")).hexdigest()
    if len(result) > 350:
        raise ValueError("excessive attempt evidence")
    if not exhausted:
        for name in ("validation.json", "candidate.diff", "report.md", "metrics.jsonl"):
            file = root/name
            if name != "metrics.jsonl" or file.exists() or file.is_symlink():
                result[name] = hashlib.sha256(read_evidence(file)).hexdigest()
        return result
    last = attempts[-1]
    diagnostic = json.loads(read_evidence(last/"agent-diagnostic.json"))
    from .generation_recovery import LENGTH, verify_partial
    partial = (automatic_error == LENGTH and partial_row is not None
               and isinstance(diagnostic,dict) and diagnostic.get("verified_edit") is True)
    if automatic_error:
        from .generation_recovery import validate_diagnostic
        if len(attempts)!=1:
            raise ValueError("only a clean first attempt can be recovered automatically")
        if partial:
            result["partial_manifest"] = verify_partial(last, diagnostic, partial_row)
        else:
            validate_diagnostic(last,automatic_error,diagnostic)
        for file in (last/"memory.jsonl",):
            if file.exists() or file.is_symlink():
                result[str(file.relative_to(root))]=hashlib.sha256(read_evidence(file)).hexdigest()
    if ((not automatic_error and diagnostic.get("category") != "budget_exhausted") or (not partial and diagnostic.get("verified_edit") is not False)
            or any((root/name).exists() or (root/name).is_symlink() for name in ("validation.json", "candidate.diff"))):
        raise ValueError("unambiguous terminal budget exhaustion required")
    if any((last/name).exists() or (last/name).is_symlink() for name in ("validation.json", "candidate.diff")):
        raise ValueError("terminal attempt has candidate evidence")
    return result


def historical(state, row):
    """Check the old binding without regenerating it from the *new* opt-in."""
    ticket = json.loads(row["payload"])["ticket"]
    if hashlib.sha256(row["payload"].encode()).hexdigest() != row["digest"]:
        raise ValueError("stored ticket changed")
    path = Path(row["policy_path"])
    if path != path.resolve() or path.parent.parent != state/"automatic-contracts" or path.name != "policy.json":
        raise ValueError("automatic policy required")
    trust.private_directory(path.parent.parent)
    record = json.loads(trust.read_private(path.parent/"binding.json"))
    if not isinstance(record, dict) or set(record) != {"proposal", "provenance", "evidence", "artifacts"}:
        raise ValueError("invalid historical binding")
    if hashlib.sha256(builder.canonical(record).encode()).hexdigest() != path.parent.name:
        raise ValueError("historical binding changed")
    proposal, evidence = record["proposal"], record["evidence"]
    for key, column in (("number", "number"), ("ticket_sha256", "digest"), ("base", "base"),
                        ("repo", "repo"), ("policy_sha256", "policy_sha256")):
        if proposal[key] != row[column] or evidence[key] != row[column]:
            raise ValueError("historical binding mismatch")
    if (load(path, row["repo"], row["base"], ticket).digest != row["policy_sha256"]
            or trust.read_private(path) != (builder.canonical(proposal["policy"])+"\n").encode()):
        raise ValueError("old policy changed")
    if (evidence["status"] != "qualified" or evidence["execution_enabled"] is not False
            or evidence["trust_sha256"] != proposal["trust_sha256"]
            or set(evidence["checks"]) != set(proposal["policy"]["required"])
            or not all(c["accepted"] is True for c in evidence["checks"].values())):
        raise ValueError("historical qualification mismatch")
    if auto_admission.proof_manifest(state, evidence) != record["artifacts"]:
        raise ValueError("historical qualification artifacts changed")
    bundle = state/"qualifications"/"archipel"/str(row["number"])/evidence["evidence_sha256"]
    qualification_evidence.verify_bundle(bundle, evidence, proposal["policy"])
    return record


def terminal(state, row, automatic_error=None):
    run_id = row["run_id"]
    ticket = json.loads(row["payload"])["ticket"]
    with closing(sqlite3.connect((state/"runs.sqlite3").as_uri()+"?mode=ro", uri=True)) as runs:
        runs.row_factory = sqlite3.Row
        run = runs.execute("SELECT * FROM runs WHERE id=? AND status='failed' AND finished_at IS NOT NULL", (run_id,)).fetchone()
        if (not run or run["repo"] != row["repo"] or run["base_sha"] != row["base"]
                or run["ticket_id"] != ticket["id"] or json.loads(run["ticket_json"]) != ticket
                or run["error"] != (automatic_error or ERROR)):
            raise ValueError("worker identity or terminal error mismatch")
    return manifest(state/"runs"/run_id, automatic_error=automatic_error, partial_row=row)


def unpublished(state, repo, run):
    with closing(publication.ledger(state)) as ledger:
        if ledger.execute("SELECT 1 FROM publications WHERE run_id=?", (run,)).fetchone():
            raise ValueError("old publication exists")
    if prepublication.snapshot(repo, "devpilot/"+run) != (None, None):
        raise ValueError("old candidate published")


def prior_rejected(state, number):
    with closing(sqlite3.connect((state/"queue.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='rejected_requalifications' AND type='table'").fetchone():
            return None
        saved = db.execute("SELECT * FROM rejected_requalifications WHERE number=?", (number,)).fetchone()
    if not saved:
        return None
    old = json.loads(saved["snapshot"])
    run = saved["previous_run"]
    if not re.fullmatch("[a-f0-9]{32}", run) or run != old["run_id"] or old["status"] != "rejected":
        raise ValueError("invalid rejected archive identity")
    unpublished(state, old["repo"], run)
    return {"run": run, "archive": dict(saved),
            "artifacts": manifest(state/"runs"/run, exhausted=False)}


def compare_policy(record, proposal, state):
    old = record["proposal"]
    before, after = dict(old["policy"]), dict(proposal["policy"])
    before_repair, after_repair = dict(before.pop("repair", {})), dict(after.pop("repair", {}))
    before_repair.pop("reserve_percent", None)
    if (after_repair.pop("reserve_percent", None) != 50 or not before_repair
            or before_repair != after_repair or after.pop("inference", None) != TARGET):
        raise ValueError("explicit renewed budget policy required")
    before.pop("inference", None)
    before.pop("base")
    after.pop("base")
    if (before != after or old["trust_sha256"] != proposal["trust_sha256"]
            or old["repo"] != proposal["repo"] or old["number"] != proposal["number"]
            or old["ticket_sha256"] != proposal["ticket_sha256"]
            or old["policy_sha256"] == proposal["policy_sha256"]
            or record["evidence"]["rules_sha256"] != qualification.load_rules(state)[1]
            or record["evidence"]["catalog_sha256"] != hashlib.sha256(builder.canonical(catalog.load(state)).encode()).hexdigest()):
        raise ValueError("renewal changes scope, trust or checks")


def authorize(state, number, previous_run, digest, *, guidance=None, automatic_error=None):
    from . import generation_recovery as generation, memory_recovery
    if automatic_error is not None and (automatic_error not in (generation.LENGTH, memory_recovery.STALL)
                                        or guidance is not None):
        raise ValueError("unsupported automatic recovery")
    if type(number) is not int or number < 1 or not re.fullmatch("[a-f0-9]{32}", previous_run or "") or not re.fullmatch("[a-f0-9]{64}", digest or ""):
        raise ValueError("exact issue, run and digest required")
    if guidance is not None and (not isinstance(guidance, str) or not guidance.strip()
            or len(guidance.encode()) > 1000 or any(not c.isprintable() for c in guidance)):
        raise ValueError("local guidance must be one printable line up to 1000 bytes")
    root = Path(state).resolve()
    trust.private_directory(root)
    with ExitStack() as stack:
        pub = stack.enter_context((root/"publication.lock").open("a"))
        fcntl.flock(pub, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stack.enter_context(queue.queue_lock(root))
        worker = stack.enter_context((root/"worker.lock").open("a"))
        fcntl.flock(worker, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db = stack.enter_context(closing(queue.db_open(root)))
        stack.enter_context(db)
        tables(db)
        retry.history_table(db)
        db.execute("BEGIN IMMEDIATE")
        from .adaptive import exclude_overlap
        exclude_overlap(db,number)
        row = db.execute("SELECT * FROM queue WHERE number=?", (number,)).fetchone()
        if (not row or row["status"] != "failed" or row["run_id"] != previous_run
                or row["reservation"] != previous_run or row["digest"] != digest
                or row["error"] != f"Run {previous_run} failed: {automatic_error or ERROR}"):
            raise ValueError("terminal budget failure required")
        row = dict(row)
        if (saved_for(db, number) or db.execute("SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone()
                or db.execute("SELECT 1 FROM queue_retries WHERE previous_run=? OR (number=? AND next_run IS NULL)", (previous_run, number)).fetchone()):
            raise ValueError("recovery already used or queue busy")
        if contracts.binding(root, number) is not None:
            raise ValueError("automatic immutable contract required")
        record = historical(root, row)
        if automatic_error and db.execute("SELECT 1 FROM queue_retries WHERE number=?", (number,)).fetchone():
            raise ValueError("prior retry requires manual review")
        hashes = archive(root,row,automatic_error)
        from .rejected_requalification import verify_archive as verify_rejected
        verify_rejected(root, row, record["provenance"])
        base = publisher.remote_main()
        current = (provenance.revalidate_stale(root, auto_admission.pending(row), record["provenance"], base)
                   if base != row["base"] else provenance.revalidate(root, auto_admission.pending(row), record["provenance"]))
        auto_admission.refresh_base(row["repo"], base)
        proposal = builder.prepare(root, auto_admission.pending(row), current["author"], base)
        if automatic_error:
            generation.compare(record,proposal,root)
        else:
            compare_policy(record, proposal, root)
        unpublished(root, row["repo"], previous_run)
        if publisher.remote_main() != base:
            raise ValueError("remote state changed")
        provenance.revalidate(root, auto_admission.pending(row), current)
        if archive(root,row,automatic_error) != hashes:
            raise ValueError("terminal evidence changed")
        feedback = GUIDANCE + (" Local diagnostic: "+guidance if guidance else "")
        if automatic_error:
            feedback = generation.GUIDANCE if automatic_error==generation.LENGTH else generation.STALL_GUIDANCE
        db.execute("INSERT INTO budget_recoveries VALUES(?,?,?,?,?,?)",
                   (number, previous_run, json.dumps(row, sort_keys=True), json.dumps(hashes, sort_keys=True),
                    json.dumps(current, sort_keys=True), proposal["policy_sha256"]))
        db.execute("INSERT INTO queue_retries VALUES(?,?,?,?,?,?,?,?,NULL)",
                   (previous_run, number, digest, base, proposal["policy_sha256"], json.dumps(row, sort_keys=True),
                    feedback, datetime.now(timezone.utc).isoformat()))
        db.execute("""UPDATE queue SET status='pending',base=NULL,repo=NULL,run_id=NULL,reservation=NULL,
                   policy_path=NULL,policy_sha256=NULL,error=NULL WHERE number=?""", (number,))
    return {"number": number, "status": "pending", "previous_run": previous_run, "base": base,
            "policy_sha256": proposal["policy_sha256"], "execution_enabled": False}


def archive(root,row,automatic_error):
    data = {"budget": terminal(root,row,automatic_error), "rejected": prior_rejected(root,row["number"])}
    if automatic_error:
        data["automatic_error"] = automatic_error
    return data


def verify_archive(state, row, previous, *, stage_review=False, adaptive_review=False):
    root = Path(state).resolve()
    with closing(sqlite3.connect((root/"queue.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        saved = saved_for(db, row["number"])
        if not saved:
            return
        authorization = db.execute("SELECT * FROM queue_retries WHERE previous_run=?", (saved["previous_run"],)).fetchone()
        link = db.execute("SELECT * FROM queue_retries WHERE previous_run=?", (authorization["next_run"],)).fetchone() if authorization else None
    old = json.loads(saved["snapshot"])
    pinned = json.loads(saved["provenance"])
    if (previous != pinned or row["digest"] != old["digest"] or row["repo"] != old["repo"]
            or row["base"] != pinned["base"] or row["policy_sha256"] != saved["policy_sha256"]
            or not authorization or authorization["number"] != row["number"]
            or authorization["digest"] != row["digest"] or authorization["base"] != row["base"]
            or authorization["policy_sha256"] != row["policy_sha256"]
            or authorization["previous_snapshot"] != saved["snapshot"]):
        raise ValueError("budget recovery binding changed")
    reserved = authorization["next_run"]
    if link:
        from .stage_recovery import check_link
        check_link(root,row,authorization,link)
        reserved = link["next_run"]
    if stage_review and (link or not reserved or row["status"] != "failed"):
        raise ValueError("stage review requires one failed recovery")
    if reserved is not None and (row.get("reservation") != reserved or row.get("run_id") != reserved
                                or (not (adaptive_review and row["status"] in ("failed","rejected")) and not stage_review and row["status"] not in ("validated", "delivery_isolated", "done"))):
        raise ValueError("budget recovery reservation already consumed")
    if reserved is None and (row.get("reservation") or row.get("run_id")):
        raise ValueError("unreserved budget recovery")
    record = historical(root, old)
    stored = json.loads(saved["evidence"])
    error = stored.get("automatic_error")
    if error:
        from . import generation_recovery as generation, memory_recovery
        if (error not in (generation.LENGTH,memory_recovery.STALL)
                or authorization["diagnostic"] != (generation.GUIDANCE if error==generation.LENGTH else generation.STALL_GUIDANCE)):
            raise ValueError("invalid recovery guidance")
    if archive(root,old,error) != stored:
        raise ValueError("budget recovery evidence changed")
    # Reread the immutable old policy/rules even after admission.
    if (record["evidence"]["rules_sha256"] != qualification.load_rules(root)[1]
            or record["evidence"]["catalog_sha256"] != hashlib.sha256(builder.canonical(catalog.load(root)).encode()).hexdigest()):
        raise ValueError("historical qualification rules changed")
    unpublished(root, old["repo"], saved["previous_run"])
