"""Diagnostic-only scoring of frozen candidates. Never launch an agent."""
import json
from pathlib import Path
import re

from . import candidate, lab_cases as cases, lab_profiles, observations, trust
from .budget_recovery import read_evidence
from .registry import unique_object


def load(path):
    return json.loads(read_evidence(path), object_pairs_hook=unique_object)


def archive(root):
    root = Path(root).expanduser().absolute()
    if root.resolve()!=root or not re.fullmatch(r"benchmark-[a-zA-Z0-9_-]+",root.name):
        raise ValueError("expected an original benchmark directory")
    trust.private_directory(root)
    plan = load(root/"plan.json")
    keys, names = list(plan["profiles"]), list(plan["commits"])
    if (not keys or not names or not set(keys)<=lab_profiles.PROFILES.keys()
            or not set(names)<=cases.CASES.keys()
            or any(plan["commits"][k]!=cases.CASES[k][0] for k in names)
            or type(plan["repeats"])!=int or not 1<=plan["repeats"]<=5):
        raise ValueError("unsupported campaign")
    rows = load(root/"results.json") if (root/"results.json").exists() else []
    if not isinstance(rows,list) or len(rows)>5*6*4*4:
        raise ValueError("invalid results")
    seen = set()
    for r in rows:
        rep,case,key = r["repeat"],r["case"],r["profile"]
        if (type(rep)!=int or not 1<=rep<=plan["repeats"] or key not in keys or case not in names
                or type(r.get("budget",12))!=int or r.get("budget",12) not in (12,24,48)
                or type(r["edits"])!=int or not re.fullmatch("[a-z_]{1,48}",r["status"])):
            raise ValueError("invalid trial key")
        name = r.get("folder",f"{rep}-{case}-{key}")
        if name in seen or not re.fullmatch(f"{rep}-{case}-{key}(-b(12|24|48)-[a-z0-9_]+)?",name):
            raise ValueError("invalid trial directory")
        seen.add(name)
        r["folder"]=name
    return root, plan, rows


def score(case, inputs, outcome, log):
    """Use only the pinned oracle's field names, expected values and labels."""
    files, _, script = inputs
    assertion = {"108":"DA12-001","119":"DA09-009"}.get(case,"DA09-010")
    ok = outcome["passed"]
    raw = log.read_bytes() if log.exists() else b""
    if not ok and (outcome["exit_code"]!=1 or outcome["timed_out"] or
                   raw.splitlines()[-1:]!=[("AssertionError: "+assertion+" missing behavior").encode()]):
        raise ValueError("oracle did not finish normally")
    if case=="108":
        return dict(correct=int(ok),total=1,failed=[] if ok else ["agreement"])
    source = files[script]
    header, = [line for line in source.splitlines() if line.startswith(observations.DECL)]
    specs = json.loads(header[len(observations.DECL):])
    if ok:
        expected = observations.RESULT+json.dumps([spec[2] for spec in specs]).encode()
        if raw.splitlines()!=[expected]:
            raise ValueError("success without complete observations")
        return dict(correct=len(specs),total=len(specs),failed=[])
    detail = observations.measure(source,raw,{cases.UI,cases.SERVER})
    return dict(correct=len(detail["passed"]),total=len(specs),
                failed=[x[0] for x in detail["errors"]],
                differences=[dict(case=k,expected=e,observed=a) for k,_,e,a,_ in detail["errors"]])


def evaluate(folder, case, inputs, workspace):
    """Never bind an archived directory. Copy only edits into a pristine projection."""
    files,ticket,script = inputs
    fresh = folder/"review"
    cases.materialize(files,fresh)
    original = candidate.manifest(fresh)
    snapshot = candidate.manifest(workspace)
    changed = candidate.changes(original,snapshot,set(ticket["allowed_paths"]))
    for name in changed:
        (fresh/name).write_bytes(read_evidence(workspace/name))
    if candidate.manifest(fresh)!=snapshot:
        raise ValueError("workspace changed during review")
    base = folder/"reference"
    cases.materialize(files,base)
    (folder/"review.diff").write_text(candidate.candidate_diff(base,fresh,changed))
    log = folder/"review.log"
    return score(case, inputs, cases.check(fresh,script,log), log)


def rescore(source, dest, fixtures, rows):
    results = []
    lines = ["# DA-15.1 — Diagnostic hors ligne", "",
             "Aucune inférence. Les statuts initiaux restent inchangés. Aucune publication.", "",
             "| Essai | Statut initial | Score | Échecs |","|---|---|---|---|"]
    for row in rows:
        name = row["folder"]
        item = dict(folder=name,status=row["status"],publishable=False)
        if row["edits"]<=0:
            item["reason"]="sans édition"
        else:
            folder = dest/name
            folder.mkdir(mode=0o700)
            try:
                trust.private_directory(source/name)
                item["score"]=evaluate(folder,row["case"],fixtures[row["case"]],source/name/"workspace")
            except (OSError,ValueError,TypeError,KeyError,RecursionError):
                item["reason"]="preuve ou contrôle invalide"
        results.append(item)
        s=item.get("score")
        value=f'{s["correct"]}/{s["total"]}' if s else "—"
        note=", ".join(s["failed"]) if s else item["reason"]
        lines.append(f'| {name} | {item["status"]} | {value} | {note} |')
        (dest/"review.json").write_text(json.dumps(results,indent=2)+"\n")
        (dest/"report.md").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))
