"""Recompute adaptive evidence from private, terminal runs. Never replay tool text."""
from contextlib import closing
import hashlib
import json
import re
import sqlite3

from . import budget_recovery as history, candidate, registry, trust
from . import generation_recovery as generation, memory_recovery, agent_diagnostics


def sha(value):
    return hashlib.sha256(value).hexdigest()


def inspect(root,row,record):
    run = row["run_id"]
    ticket = json.loads(row["payload"])["ticket"]
    policy = record["proposal"]["policy"]
    if ("inference" in policy or not re.fullmatch("[0-9a-f]{32}",run)
            or row["reservation"] != run or row["status"] not in ("failed","rejected")):
        raise ValueError("unapproved adaptive origin")
    with closing(sqlite3.connect((root/"runs.sqlite3").as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory = sqlite3.Row
        worker = db.execute("SELECT * FROM runs WHERE id=? AND finished_at IS NOT NULL",(run,)).fetchone()
        if (not worker or worker["status"]!=row["status"] or worker["repo"]!=row["repo"]
                or worker["base_sha"]!=row["base"] or worker["ticket_id"]!=ticket["id"]
                or json.loads(worker["ticket_json"])!=ticket):
            raise ValueError("adaptive worker mismatch")
    directory = root/"runs"/run
    attempt = directory/"attempt-01"
    if directory.parent.is_symlink() or list(directory.glob("attempt-*")) != [attempt]:
        raise ValueError("ambiguous adaptive attempt")
    for folder in (directory,attempt):
        trust.private_directory(folder)
    hashes = {}
    def read(file):
        raw = history.read_evidence(file)
        hashes[str(file.relative_to(directory))] = sha(raw)
        return raw
    def lines(file):
        return [json.loads(line,object_pairs_hook=registry.unique_object) for line in read(file).splitlines()]
    events = lines(directory/"events.jsonl")
    budgets = [e for e in events if e.get("event")=="inference_budget"]
    if len(budgets)!=1 or budgets[0]["context"]!=32768:
        raise ValueError("missing inference budget")
    b = budgets[0]
    from .adaptive import LEVELS
    if tuple(b[k] for k in ("calls","tokens","seconds","output")) not in (
            *LEVELS.values(),(8,16384,900,2048),(16,32768,900,2048)):
        raise ValueError("unrecognized historical budget")
    before = registry.Policy(policy,row["policy_sha256"]).projection(
        candidate.manifest(directory/"worktree",skip_git=True))
    after = candidate.manifest(attempt/"workspace")
    allowed = candidate.selection(ticket,before)
    changed = candidate.changes(before,after,allowed) if before!=after else []
    hashes["workspace"] = sha(json.dumps(after,sort_keys=True).encode())
    paths = ticket["allowed_paths"]
    proof = dict(tokens=b["tokens"],seconds=b["seconds"],output=b["output"],hashes=hashes)
    if row["status"] == "rejected":
        from . import repair_diagnostics, contract_qualification
        data = json.loads(read(directory/"validation.json"))
        digest = sha(read(directory/"candidate.diff"))
        checks = data["check_results"]
        if (not changed or data.get("status")!="rejected" or data.get("acceptance_verified") is not False
                or data.get("checks_executed") is not True or data.get("diff_check") is not True
                or data.get("validation_profile")!="local-registry" or data.get("candidate_sha256")!=digest
                or data.get("policy_sha256")!=row["policy_sha256"]
                or len(checks)!=len(policy["required"]) or {c["id"] for c in checks}!=set(policy["required"])
                or any(type(c["passed"]) is not bool for c in checks)):
            raise ValueError("invalid rejected proof")
        rules,_ = contract_qualification.load_rules(root)
        failed = [c["id"] for c in checks if not c["passed"]]
        if not failed or not set(failed)<=set(ticket["targeted_checks"])-set(ticket["global_checks"]):
            raise ValueError("global or ambiguous failure")
        for name in failed:
            rule = rules[name]
            log = attempt/("check-"+name+".log")
            raw_log = read(log)
            if (rule["expected"]!="assertion" or policy["checks"][name]["runtime"]!="python3"
                    or not repair_diagnostics.matches_assertion(log,rule["assertion"])):
                raise ValueError("unqualified assertion")
        if len(failed)==1 and len(paths) in (1,2):
            from .observations import measure
            script = policy["checks"][name]["script"]
            source = (attempt/"workspace"/script).read_bytes()
            if sha(source)!=before[script][2]:
                raise ValueError("diagnostic script mismatch")
            report = measure(source, raw_log, allowed)
            if report:
                proof["measurement"] = dict(report,contract=[row["base"],sha(source)])
        return dict(proof,reason="assertion",signature=digest,checks=failed)
    error = worker["error"]
    if row["error"]!=f"Run {run} failed: {error}" or error not in (history.ERROR,generation.LENGTH,memory_recovery.STALL):
        raise ValueError("nonrecoverable failure")
    stages = sorted(attempt.glob("stage-*"))
    resumed = stages == [attempt/"stage-02"]
    if resumed:
        marker = json.loads(read(attempt/"restored.json"))
        if len(paths)!=2 or marker != {"path":paths[0],"sha":after[paths[0]][2]} or paths[0] not in changed:
            raise ValueError("restored file changed")
        proof.update(restored=marker,checkpoint=marker)
    elif stages and (len(paths)!=2 or stages not in ([attempt/"stage-01"],[attempt/"stage-01",attempt/"stage-02"])):
        raise ValueError("unexpected stages")
    for folder in [directory,attempt]+stages:
        trust.private_directory(folder)
        for name in ("validation.json","candidate.diff"):
            if (folder/name).exists() or (folder/name).is_symlink():
                raise ValueError("unexpected candidate")
    last = stages[-1] if stages else attempt
    diag = json.loads(read(last/"agent-diagnostic.json"),object_pairs_hook=registry.unique_object)
    queries = []
    for index,folder in enumerate(stages or [attempt],start=int(resumed)):
        edits = set()
        raw = read(folder/"agent-events.jsonl")
        for line in raw.splitlines():
            event = json.loads(line,object_pairs_hook=registry.unique_object)
            if event["type"] not in ("step_start","step_finish","tool_use","text"):
                raise ValueError("ambiguous agent event")
            if event["type"]!="tool_use":
                continue
            part = event["part"]
            name = part["tool"]
            state = part["state"]
            if state["status"]!="completed" or name not in ("read","grep","glob","edit","write"):
                raise ValueError("unauthorized or incomplete tool")
            if name in ("edit","write"):
                path = state["input"]["filePath"].removeprefix("/workspace/")
                if path not in allowed or (stages and path!=paths[index]):
                    raise ValueError("stage edit outside scope")
                edits.add(path)
            else:
                queries.append(sha(json.dumps([name,state.get("input")],sort_keys=True).encode()))
        if edits != set(changed).intersection([paths[index]] if stages else paths):
            raise ValueError("edit evidence mismatch")
        if folder != last:
            first = json.loads(read(folder/"agent-diagnostic.json"))
            if (edits!={paths[0]} or first!=agent_diagnostics.classify(raw.decode(),0,True)
                    or first["category"]!="completed" or first["finish_reason"]!="stop"):
                raise ValueError("incomplete checkpoint")
            stamp = folder/"checkpoint.json"
            if stamp.exists() or stamp.is_symlink():
                marker = json.loads(read(stamp))
                if marker != {"path":paths[0],"sha":after[paths[0]][2]}:
                    raise ValueError("first stage modified after completion")
                proof["checkpoint"] = marker
            read(folder/"metrics.jsonl")
    if not resumed and set(changed)-set(paths[:len(stages)] if stages else paths):
        raise ValueError("unstaged change")
    if error==history.ERROR:
        metrics = lines(last/"metrics.jsonl")
        if (not metrics or metrics[-1].get("status")!="budget_refused"
                or not metrics[-1].get("reasons") or diag!={"category":"budget_exhausted","verified_edit":False}):
            raise ValueError("unproven quota refusal")
        reason = "budget"
    elif error==generation.LENGTH:
        if diag!=agent_diagnostics.classify(raw.decode(),0,bool(edits)) or diag["category"]!="generation_limit":
            raise ValueError("unproven generation limit")
        reason = "length"
    else:
        generation.validate_diagnostic(last,error,diag)
        read(last/"memory.jsonl")
        reason = "memory"
    signature = sha(json.dumps([reason,sorted(set(queries)),[after[p][2] for p in changed]]).encode())
    return dict(proof,reason=reason,signature=signature,repetitions=len(queries)-len(set(queries)))


def restore(root, plan, workspace, name):
    checkpoint = plan["checkpoint"]
    if checkpoint["path"]!=name:
        raise ValueError("wrong checkpoint target")
    source = root/"runs"/plan["prior"]/"attempt-01"/"workspace"/name
    if source.resolve()!=source or source.is_symlink():
        raise ValueError("unsafe checkpoint")
    if source.stat().st_size>candidate.MAX_FILE:
        raise ValueError("oversized checkpoint")
    content = source.read_bytes()
    if len(content)>candidate.MAX_FILE or sha(content)!=checkpoint["sha"]:
        raise ValueError("checkpoint changed")
    (workspace/name).write_bytes(content)
