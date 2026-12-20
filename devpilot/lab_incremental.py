"""DA-16. Lab-only, monotone repair with isolated replay on resume."""
import hashlib
import json
import tempfile
from pathlib import Path

from . import lab_review, observations, trust
from .budget_recovery import read_evidence


def next_budget(batch):
    if not batch:
        return 12
    if len(batch)>=4 or batch[-1]["status"]!="rejected":
        return None
    if any(r["monitor_error"] or r["transport_failures"] for r in batch):
        return None
    if len(batch)>=3 and not any(r["improved"] for r in batch[-2:]):
        return None
    return 24


def record(row, previous, parent):
    score = row.get("score")
    valid = (row["status"] in ("pass","rejected") and score
             and not row["monitor_error"] and not row["transport_failures"])
    failed = set(score["failed"]) if valid else None
    old = set(previous["failed"])
    improved = failed is not None and failed < old
    row.update(parent=parent, improved=improved,
               regressions=sorted(failed-old) if valid else [],
               best=row["folder"] if improved else parent,
               best_score=score if improved else previous)


def digest(folder):
    return hashlib.sha256(read_evidence(folder/"review.diff")).hexdigest()


def prepare(root, case, inputs, batch, baseline):
    files,ticket,script=inputs
    parent=batch[-1]["best"] if batch else None
    previous=baseline
    if parent:
        selected=next((r for r in batch if r["folder"]==parent),None)
        if not selected or selected["status"]!="rejected" or not selected["improved"]:
            raise ValueError("invalid repair parent")
        source=root/parent
        trust.private_directory(source)
        trust.private_directory(source/"workspace")
        replay=Path(tempfile.mkdtemp(dir=root,prefix="recheck-"))
        previous=lab_review.evaluate(replay,case,inputs,source/"workspace")
        if (previous!=selected["score"] or digest(replay)!=selected["digest"]
                or not set(previous["failed"]) < set(baseline["failed"])):
            raise ValueError("repair evidence changed")
        files=dict(files)
        for name in ticket["allowed_paths"]:
            files[name]=read_evidence(replay/"review"/name)
    if batch:
        failed=previous["failed"]
        hints=[]
        for line in files[script].splitlines():
            if line.startswith(observations.DECL):
                hints=[(key,path,expected,hint)
                       for key,path,expected,hint in json.loads(line[len(observations.DECL):])
                       if key in failed]
        objective=(ticket["objective"]+" Repair the current workspace in place. "
                   "Preserve passing behavior. Only address these failures: "
                   +json.dumps(hints or failed))
        ticket=dict(ticket,objective=objective)
    return (files,ticket,script),previous,parent
