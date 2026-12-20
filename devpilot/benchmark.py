"""DA15. Offline historical fixtures, local inference, no production dispatch."""
import argparse
from collections import Counter, deque
import fcntl
import json
from pathlib import Path
import statistics
import shutil
import subprocess
import tempfile
import time

from . import adaptive, agent_diagnostics, candidate, lab_cases as cases, lab_profiles as models
from . import m2_profile, queue, trust
from .resources import Monitor
from .state_path import state_path
from .streaming import Session


def order(profiles, scenarios, repeats):
    for iteration in range(repeats):
        for index, case in enumerate(scenarios):
            shift = (iteration+index) % len(profiles)
            for key in profiles[shift:]+profiles[:shift]:
                yield iteration+1, case, key


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data)
    tmp.replace(path)


def summary(root, rows):
    save(root/"results.json",json.dumps(rows,indent=2)+"\n")
    lines = ["# DA-15", "", "Pics de mémoire de la machine en Mio. Durée médiane en secondes, chargement inclus.",
             "Un tiret indique une mesure absente. Les essais techniques en erreur restent dans le total.",
             "", "| Profil | Cas | Réussis | Secondes | RAM | VRAM | Appels | Réservés | Erreurs outil | Appels textuels |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for key,case in sorted({(r["profile"],r["case"]) for r in rows}):
        group = [r for r in rows if (r["profile"],r["case"])==(key,case)]
        def stat(field, fn):
            values = [r[field] for r in group if r[field] is not None]
            return round(fn(values),2) if values else "—"
        cells = [key,case,str(sum(r["passed"] for r in group))+"/"+str(len(group)),
                 stat("seconds",statistics.median),stat("ram_mib",max),stat("vram_mib",max),
                 stat("calls",sum),stat("reserved",sum),stat("tool_errors",sum),stat("textual",sum)]
        lines.append("| "+" | ".join(map(str,cells))+" |")
    lines.extend(["","## Bilan par profil",""])
    for key in sorted({r["profile"] for r in rows}):
        batch = [r for r in rows if r["profile"]==key]
        statuses = Counter(r["status"] for r in batch)
        outcomes = ", ".join(f"{n} {status}" for status,n in sorted(statuses.items()))
        lines.append(f"- {key} — {statuses['pass']}/{len(batch)} réussis ({outcomes})")
    save(root/"report.md","\n".join(lines)+"\n")


def baseline(root, case, inputs):
    files, _, script = inputs
    ws = root/("baseline-"+case)
    cases.materialize(files,ws)
    if not m2_profile.run_check(ws,("python3","-B","-c",m2_profile.PROBE),root/(case+"-sandbox.log")):
        raise ValueError("sandbox preflight failed")
    log = root/(case+"-baseline.log")
    outcome = cases.check(ws,script,log)
    assertion = {"108":"DA12-001","119":"DA09-009"}.get(case,"DA09-010")
    lines = log.read_text(errors="replace").splitlines()
    if (outcome["exit_code"]!=1 or outcome["timed_out"] or not lines
            or lines[-1]!="AssertionError: "+assertion+" missing behavior"):
        raise ValueError("unexpected baseline for "+case)
    if case!="108":
        values = [31,31,31] if case=="repair" else [None]*3
        if lines[0]!="DEVPILOT_VALUES_V1 "+json.dumps(values+[0,1,0,0,1,1,1]):
            raise ValueError("baseline scenarios changed")


def metrics(folder, samples):
    fields = dict(reads=0,edits=0,tool_errors=0,textual=0)
    for parent in (folder,folder/"text-only"):
        events = parent/"agent-events.jsonl"
        if events.exists():
            counts = agent_diagnostics.summarize(events.read_text(errors="replace"))
            for k in ("reads","edits","tool_errors"):
                fields[k]+=counts[k]
        diag = parent/"agent-diagnostic.json"
        if diag.exists():
            fields["textual"]+=int(json.loads(diag.read_text())["category"]=="textual_tool_call")
    ram = [s["ram"]["used"] for s in samples if s.get("ram") and s["ram"].get("used") is not None]
    vram = [g["used_mib"] for s in samples for g in s.get("gpu") or [] if g.get("used_mib") is not None]
    log = folder/"metrics.jsonl"
    raw = log.read_text() if log.exists() else ""
    fields["transport_failures"] = agent_diagnostics.transport_summary(raw)["transport_failures"]
    fields.update(ram_mib=round(max(ram)/2**20,1) if ram else None,
                  vram_mib=max(vram,default=None),samples=len(samples))
    return fields


def trial(folder, case, inputs, budget):
    files, ticket, script = inputs
    ws = folder/"workspace"
    cases.materialize(files,ws)
    before = candidate.manifest(ws)
    session = Session(budget.calls,budget.tokens,budget.seconds)
    monitor = Monitor(folder,interval=2)
    # Cover the full 600 second window, including cold loading.
    monitor.history = deque(maxlen=320)
    monitor.start()
    start = time.monotonic()
    status = "agent_error"
    try:
        candidate.run_agent(ws,folder,ticket,budget=budget,session=session)
        status = "scope_error"
        changed = candidate.changes(before,candidate.manifest(ws),set(ticket["allowed_paths"]))
        base = folder/"original"
        cases.materialize(files,base)
        (folder/"candidate.diff").write_text(candidate.candidate_diff(base,ws,changed))
        status = "check_error"
        log = folder/"check.log"
        outcome = cases.check(ws,script,log)
        if outcome["passed"]:
            status = "pass"
        elif outcome["exit_code"]==1 and not outcome["timed_out"]:
            expected = {"108":"DA12-001","119":"DA09-009"}.get(case,"DA09-010")
            if log.read_bytes().rstrip().endswith(("AssertionError: "+expected+" missing behavior").encode()):
                status = "rejected"
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        (folder/"failure.txt").write_text(str(exc)[:500])
        diag = folder/"agent-diagnostic.json"
        if status=="agent_error" and diag.exists():
            category=json.loads(diag.read_text())["category"]
            if category!="completed":
                status=category
    finally:
        elapsed = round(time.monotonic()-start,2)
        monitor.close()
    samples,error = monitor.snapshot()
    return dict(case=case,profile=budget.profile,seconds=elapsed,status=status,
                passed=status=="pass",calls=session.calls,reserved=session.reserved,
                monitor_error=error,**metrics(folder,samples))


def run(args, root):
    fixtures = {case:cases.inputs(args.repo,case) for case in args.cases}
    for case, inputs in fixtures.items():
        baseline(root,case,inputs)
    if args.check:
        print("Baselines OK",*args.cases)
        return
    if models.api("ps")["models"]:
        raise ValueError("Ollama occupied, leaving loaded models intact")
    profiles = {key:models.prepare(models.LabBudget(key),args.prepare) for key in args.profiles}
    save(root/"plan.json",json.dumps(dict(profiles=profiles,version=models.api("version"),
         commits={k:cases.CASES[k][0] for k in fixtures},repeats=args.repeats,
         calls=models.LabBudget.calls,tokens=models.LabBudget.tokens,
         seconds=models.LabBudget.seconds,output=models.LabBudget.output),indent=2))
    rows = []
    for rep,case,key in order(args.profiles,args.cases,args.repeats):
        budget = models.LabBudget(key)
        with queue.queue_lock(args.state_dir), (args.state_dir/"worker.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            gate = adaptive.resources(root,budget)
            if gate:
                raise ValueError("deferred: "+gate)
            if models.api("ps")["models"]:
                raise ValueError("Ollama occupied, leaving loaded models intact")
            if models.prepare(budget,False)!=profiles[key]:
                raise ValueError("lab model changed")
            folder = root/f"{rep}-{case}-{key}"
            folder.mkdir(mode=0o700)
            print(folder.name,flush=True)
            try:
                row = trial(folder,case,fixtures[case],budget)
            finally:
                context = models.unload(budget)
        row.update(repeat=rep,observed_context=context)
        if context is not None and context!=budget.context:
            row.update(status="context_mismatch",passed=False)
        rows.append(row)
        summary(root,rows)
        print(json.dumps(row),flush=True)
        if row["status"] in ("resource_pressure","context_mismatch","check_error"):
            raise ValueError("campaign stopped: "+row["status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=Path.home()/"Sites/archipel")
    parser.add_argument("--state-dir",type=state_path,default=str(Path.home()/".local/state/devpilot"))
    parser.add_argument("--profiles",nargs="+",choices=models.PROFILES,default=list(models.PROFILES))
    parser.add_argument("--cases",nargs="+",choices=cases.CASES,default=list(cases.CASES))
    parser.add_argument("--repeats",type=int,choices=range(1,6),default=1)
    parser.add_argument("--prepare",action="store_true",help="Create missing lab aliases from local models")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true",help="Check fixtures and isolation without inference")
    mode.add_argument("--run",action="store_true",help="Run sequential cold trials")
    args = parser.parse_args()
    if any(len(set(seq))!=len(seq) for seq in (args.cases,args.profiles)):
        parser.error("duplicate selection")
    if args.run and not all(shutil.which(t) for t in ("opencode","bwrap")):
        parser.error("OpenCode and Bubblewrap required")
    trust.private_directory(args.state_dir)
    root = Path(tempfile.mkdtemp(dir=args.state_dir,prefix="benchmark-"))
    print(root,flush=True)
    try:
        run(args,root)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__=="__main__":
    main()
