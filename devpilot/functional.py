"""Repair a verified rejection in a fresh, single-writer sandbox."""
import json
import shutil

from . import candidate
from .observations import measure, guidance
from .adaptive_proof import sha, restore
from .budget_recovery import read_evidence


def prepare(plan, policy, ticket, worktree, workspace, evidence):
    proof = plan.get("rejection")
    if not proof or len(plan["checks"]) != 1 or len(ticket["allowed_paths"]) not in (1, 2):
        return None
    name, = plan["checks"]
    script = policy.data["checks"][name]["script"]
    root = evidence.parents[2]
    prior = root/"runs"/plan["prior"]/"attempt-01"
    log = "check-"+name+".log"
    raw = read_evidence(prior/log)
    if sha(raw) != proof["hashes"]["attempt-01/"+log]:
        raise ValueError("functional evidence changed")
    report = measure((workspace/script).read_bytes(), raw, ticket["allowed_paths"])
    if report is None:
        return None
    target = guidance(report)
    old = candidate.manifest(prior/"workspace")
    if sha(json.dumps(old, sort_keys=True).encode()) != proof["hashes"]["workspace"]:
        raise ValueError("functional workspace changed")
    base = candidate.manifest(workspace)
    changed = candidate.changes(base, old, set(ticket["allowed_paths"]))
    for path in changed:
        marker = {"path": path, "sha": old[path][2]}
        restore(root, dict(plan, checkpoint=marker), workspace, path)
    patch = candidate.candidate_diff(worktree, workspace, changed)
    if sha(patch.encode()) != proof["signature"] or candidate.manifest(workspace) != old:
        raise ValueError("functional candidate mismatch")
    return target


def edit(target, workspace, evidence, ticket, feedback, budget, session):
    path, hint = target
    directory = evidence/"stage-repair"
    directory.mkdir(mode=0o700)
    before = candidate.manifest(workspace)
    stage = dict(ticket, allowed_paths=[path], objective=(
        "Repair the existing candidate only in "+path+". "+hint+" "+ticket["objective"]))
    (evidence/"functional.json").write_text(json.dumps({"path": path, "hint": hint}))
    try:
        candidate.run_agent(workspace, directory, stage, feedback, budget, session=session)
    finally:
        if (directory/"metrics.jsonl").is_file():
            shutil.copyfile(directory/"metrics.jsonl", evidence/"metrics.jsonl")
    candidate.changes(before, candidate.manifest(workspace), {path})
