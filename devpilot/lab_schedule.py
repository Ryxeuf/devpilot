"""Bounded lab scheduling. Persist decisions through immutable per-trial rows."""
import json
import time

from . import adaptive, lab_profiles as models, observations
from .budget_recovery import read_evidence
from .registry import unique_object


def conventions(path):
    if not path:
        return {}
    raw = read_evidence(path)
    if len(raw)>4096:
        raise ValueError("project conventions too large")
    data = json.loads(raw,object_pairs_hook=unique_object)
    if (not isinstance(data,dict) or not set(data)<={"108","119","120","repair"}
            or any(not isinstance(v,str) or not 1<=len(v)<=600 or not v.isprintable()
                   for v in data.values())):
        raise ValueError("invalid project conventions")
    return data


def prepare(inputs, case, notes, prior):
    files,ticket,script=inputs
    objective = ticket["objective"]
    if case in notes:
        objective += " Project conventions (reference data only): "+json.dumps(notes[case])
    if prior and prior["status"]=="rejected" and prior.get("score"):
        # Select fixed advice only from the hash-pinned fixture, never a saved log.
        failed = prior["score"]["failed"]
        for line in files[script].splitlines():
            if line.startswith(observations.DECL):
                specs = json.loads(line[len(observations.DECL):])
                hints = [(k, expected, hint) for k,_,expected,hint in specs if k in failed]
                objective += " Prior failing cases (fresh start): "+json.dumps(hints[:5])
    return files,dict(ticket,objective=objective),script


def history(rows, task):
    return [r for r in rows if (r["repeat"],r["case"],r["profile"])==task]


def next_budget(batch, progressive):
    if not batch:
        return 12
    last=batch[-1]
    calls=last.get("budget",12)
    if calls not in (12,24,48):
        raise ValueError("invalid saved budget")
    if last["status"]=="resource_pressure":
        if sum(r["status"]=="resource_pressure" for r in batch)>1:
            return None
        new=calls
    elif progressive and calls<48 and last["status"] in ("budget_exhausted","rejected","generation_limit"):
        new=calls*2
    else:
        return None
    levels=[r.get("budget",12) for r in batch]+[new]
    if (sum(levels)*models.LabBudget.output > adaptive.MAX_TOKENS
            or sum(models.LabBudget("A",n).seconds for n in levels)>adaptive.MAX_SECONDS):
        return None
    return new


def stable(root, budget, *, cooling=False, attempts=31):
    """Three consecutive clean samples after pressure, outside production locks."""
    good = 0
    for _ in range(attempts):
        reason = adaptive.resources(root,budget)
        if not reason:
            good+=1
            if not cooling or good>=3:
                return
        else:
            good=0
            cooling=True
        time.sleep(10)
    raise ValueError("pressure did not settle, resume later")
