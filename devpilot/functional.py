"""Repair a verified two-file rejection in a fresh, single-writer sandbox."""
import json
import re
import shutil

from . import candidate
from .adaptive_proof import sha, restore
from .budget_recovery import read_evidence

PREFIX = "archipel-m2/multiplayer/"
UI = PREFIX + "play.html"
SERVER = PREFIX + "navigation.cjs"
# Only fixed messages selected by an approved oracle and frame. No log text
# or dynamic paths from candidate output ever enter the prompt.
ORACLES = {
    "a70db5844ee6722211e3ff9d15f8f8d916a098ab9650ffac97a508436ffb2a4a": {
        29: (SERVER, "Check initialDistance for every accepted course. A 3/4 offset gives 5, "
             "a manual request of 600 gives 240 after clipping, and named p0 gives 100. "
             "Measure the final target in the common accepted path, ignoring client fields."),
        53: (UI, "Keep destination and ETA. A manual course with 75 remaining of 100 "
             "shows Trajet 25 % and 75 s. Clamp and round progress, hide invalid values."),
    },
    "a401e442846a4855748a670a4f46fd30b463a4d2d38abef22679ea1fd4b527a3": {
        29: (SERVER, "Every accepted course starts at absolute world time 31 in this fixture. "
             "Ignore client departureHour 9999. Store exact world time, including zero."),
        53: (UI, "Append elapsed time to the ordinary destination and ETA, never return it alone. "
             "At time 30 departure 23 must show both En route depuis 7 h and 75 s. "
             "Floor the difference, clamp at zero, preserve combat and legacy displays."),
    },
}


def focus(script, digest, raw):
    frames = [line for line in raw.decode(errors="replace").splitlines()
              if line.startswith('  File "')]
    if len(frames) != 1:
        return None
    match = re.fullmatch(r'  File "/workspace/' + re.escape(script) +
                         r'", line ([1-9][0-9]{0,5}), in <module>', frames[0])
    return ORACLES.get(digest, {}).get(int(match[1])) if match else None


def prepare(plan, policy, ticket, worktree, workspace, evidence):
    proof = plan.get("rejection")
    if not proof or len(plan["checks"]) != 1 or set(ticket["allowed_paths"]) != {UI, SERVER}:
        return None
    name, = plan["checks"]
    script = policy.data["checks"][name]["script"]
    root = evidence.parents[2]
    prior = root/"runs"/plan["prior"]/"attempt-01"
    log = "check-"+name+".log"
    raw = read_evidence(prior/log)
    if sha(raw) != proof["hashes"]["attempt-01/"+log]:
        raise ValueError("functional evidence changed")
    target = focus(script, sha((workspace/script).read_bytes()), raw)
    if not target:
        return None
    old = candidate.manifest(prior/"workspace")
    if sha(json.dumps(old, sort_keys=True).encode()) != proof["hashes"]["workspace"]:
        raise ValueError("functional workspace changed")
    base = candidate.manifest(workspace)
    changed = candidate.changes(base, old, {UI, SERVER})
    if len(changed) != 2:
        return None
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
