"""One operator-authorized retry of a read-only DA10 first-stage exhaustion."""
from contextlib import closing, ExitStack
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from . import budget_recovery as recovery, candidate, generation_recovery as generation
from . import auto_admission, publisher, provenance, queue, registry, trust


def evidence(root, row):
    run = row["run_id"]
    ticket = json.loads(row["payload"])["ticket"]
    if (not re.fullmatch("[0-9a-f]{32}", run) or row["reservation"] != run
            or row["status"] != "failed" or row["error"] != f"Run {run} failed: {recovery.ERROR}"
            or len(ticket["allowed_paths"]) != 2):
        raise ValueError("two-file failed reservation required")
    with closing(sqlite3.connect((root/"runs.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        worker = db.execute("SELECT * FROM runs WHERE id=? AND status='failed' AND finished_at IS NOT NULL", (run,)).fetchone()
        if (not worker or worker["error"] != recovery.ERROR or worker["repo"] != row["repo"]
                or worker["base_sha"] != row["base"] or worker["ticket_id"] != ticket["id"]
                or json.loads(worker["ticket_json"]) != ticket):
            raise ValueError("stage worker mismatch")
    directory = root/"runs"/run
    attempt = directory/"attempt-01"
    stage = attempt/"stage-01"
    if directory.parent.is_symlink():
        raise ValueError("unsafe runs directory")
    for folder in (directory, attempt, stage):
        trust.private_directory(folder)
        for name in ("validation.json", "candidate.diff"):
            if (folder/name).exists() or (folder/name).is_symlink():
                raise ValueError("unexpected staged candidate")
    if list(directory.glob("attempt-*")) != [attempt] or list(attempt.glob("stage-*")) != [stage]:
        raise ValueError("only one interrupted first stage supported")
    policy = registry.load(row["policy_path"],row["repo"],row["base"],ticket)
    if policy.digest != row["policy_sha256"] or "inference" in policy.data:
        raise ValueError("implicit stage budget required")
    original = policy.projection(candidate.manifest(directory/"worktree", skip_git=True))
    if original != candidate.manifest(attempt/"workspace"):
        raise ValueError("interrupted workspace changed")
    hashes = {"projection": hashlib.sha256(json.dumps(original,sort_keys=True).encode()).hexdigest()}

    def read(file):
        raw = recovery.read_evidence(file)
        hashes[str(file.relative_to(directory))] = hashlib.sha256(raw).hexdigest()
        return [json.loads(line,object_pairs_hook=registry.unique_object) for line in raw.splitlines()]

    read(directory/"events.jsonl")
    diagnostic = recovery.read_evidence(stage/"agent-diagnostic.json")
    hashes["diagnostic"] = hashlib.sha256(diagnostic).hexdigest()
    diag = json.loads(diagnostic,object_pairs_hook=registry.unique_object)
    if diag != {"category":"budget_exhausted","verified_edit":False} or diag["verified_edit"] is not False:
        raise ValueError("stage diagnostic mismatch")
    metrics = read(stage/"metrics.jsonl")
    if (len(metrics) != 5 or not all(isinstance(m,dict) for m in metrics)
            or any(m.get("call") != n or m.get("reserved") != 2048 or m.get("status") != "complete"
                   for n,m in enumerate(metrics[:-1],1))
            or metrics[-1] != dict(status="budget_refused", reasons=["attempt_calls","attempt_tokens"],
                                   calls=4, reserved=8192)):
        raise ValueError("expected DA10 first-stage quota refusal")
    generation.validate_truncated_text(read(stage/"agent-events.jsonl"), completed_only=True)
    return hashes


def check_link(root, row, prior, link):
    snapshot = json.loads(link["previous_snapshot"])
    expected = snapshot.pop("stage_evidence")
    if (link["diagnostic"] != generation.GUIDANCE or prior["next_run"] != snapshot["run_id"]
            or any(link[k] != row[k] or snapshot[k] != row[k] for k in ("number","digest","base","policy_sha256"))
            or any(snapshot[k] != row[k] for k in ("repo","policy_path","payload"))
            or evidence(root,snapshot) != expected):
        raise ValueError("stage recovery evidence changed")
    recovery.unpublished(root,row["repo"],snapshot["run_id"])


def authorize(state, number, run, digest):
    root = Path(state).resolve()
    trust.private_directory(root)
    with ExitStack() as stack:
        for name in ("publication.lock","worker.lock"):
            lock = stack.enter_context((root/name).open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if name == "publication.lock":
                stack.enter_context(queue.queue_lock(root))
        db = stack.enter_context(closing(queue.db_open(root)))
        stack.enter_context(db)
        db.execute("BEGIN IMMEDIATE")
        from .adaptive import exclude_overlap
        exclude_overlap(db,number)
        row = db.execute("SELECT * FROM queue WHERE number=? AND run_id=? AND digest=?", (number,run,digest)).fetchone()
        saved = recovery.saved_for(db,number)
        if (not row or not saved or json.loads(saved["evidence"]).get("automatic_error") != generation.LENGTH
                or db.execute("SELECT 1 FROM queue WHERE status IN ('ready','running','validated')").fetchone()
                or db.execute("SELECT COUNT(*) FROM queue_retries WHERE number=?", (number,)).fetchone()[0] != 1):
            raise ValueError("single generation retry and idle queue required")
        row = dict(row)
        record = recovery.historical(root,row)
        proof = evidence(root,row)
        recovery.verify_archive(root,row,record["provenance"],stage_review=True)
        recovery.unpublished(root,row["repo"],run)
        provenance.revalidate(root,auto_admission.pending(row),record["provenance"])
        if publisher.remote_main() != row["base"] or evidence(root,row) != proof:
            raise ValueError("stage recovery requires unchanged base and evidence")
        db.execute("INSERT INTO queue_retries VALUES(?,?,?,?,?,?,?,?,NULL)",
                   (run,number,digest,row["base"],row["policy_sha256"],
                    json.dumps(dict(row,stage_evidence=proof),sort_keys=True),
                    generation.GUIDANCE,datetime.now(timezone.utc).isoformat()))
        db.execute("UPDATE queue SET status='ready',run_id=NULL,reservation=NULL,error=NULL WHERE number=?", (number,))
    return {"number":number,"status":"ready","previous_run":run}
