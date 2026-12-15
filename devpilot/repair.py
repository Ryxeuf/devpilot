"""Bounded repair orchestration. Only failed trusted checks trigger retry."""
import hashlib
import json
import shutil
from .candidate import run_candidate, manifest, copy_workspace
from . import m2_profile


def baseline(ticket,worktree,evidence):
    """Require the new M2 guard to fail specifically on an assertion, not infrastructure."""
    from .profiles import is_m2
    if not is_m2(ticket):
        return
    original=evidence/"baseline"
    copy_workspace(worktree,original,m2_profile.projection(manifest(worktree,skip_git=True)))
    if not m2_profile.run_check(original,("python3","-B","-c",m2_profile.PROBE),evidence/"baseline-preflight.log"):
        raise ValueError("baseline isolation preflight failed")
    log=evidence/"baseline-guard.log"
    passed=m2_profile.run_check(original,("python3","-B","-c",m2_profile.GUARD),log)
    diagnostic=log.read_text(errors="replace")
    if passed or "AssertionError: ('extreme'," not in diagnostic:
        raise ValueError("baseline did not fail the expected regression assertion")
    for name,cmd in m2_profile.COMMANDS.items():
        if not m2_profile.run_check(original,cmd,evidence/("baseline-"+name+".log")):
            raise ValueError("baseline regression suite failed: "+name)


def execute(ticket,worktree,validate_checks,event, *, budget=None, policy=None, initial_feedback=()):
    root=worktree.parent
    limit=ticket["max_attempts"] if validate_checks else 1
    if validate_checks and policy is None:
        baseline(ticket,worktree,root)
    feedback=tuple(initial_feedback)
    history=[]
    for number in range(1,limit+1):
        evidence=root/("attempt-%02d"%number)
        evidence.mkdir(mode=0o700)
        event("attempt_started",attempt=number)
        try:
            result=run_candidate(ticket,worktree,validate_checks=validate_checks,
                                 evidence=evidence,feedback=feedback,**({'budget':budget} if budget is not None else {}), **({'policy':policy} if policy is not None else {}))
        except (Exception,KeyboardInterrupt):
            event("attempt_aborted",attempt=number)
            raise
        event("attempt_finished",attempt=number,status=result["status"])
        history.append({"attempt":number,"status":result["status"],"directory":evidence.name})
        # Scope errors, infrastructure failure and missing trace are not automatically retried.
        feedback=tuple(item["id"] for item in result.get("check_results",[]) if not item["passed"])
        if result["status"]!="rejected" or not feedback or result.get("isolation_preflight") is False or policy is not None:
            break
    result=dict(result,attempts=history,approval_status="pending" if result["status"]=="validated" else "not_eligible",
                candidate_sha256=hashlib.sha256((evidence/"candidate.diff").read_bytes()).hexdigest())
    # Only the final candidate is exported at the run root; earlier evidence remains intact.
    for name in ("candidate.diff","report.md","metrics.jsonl"):
        if (evidence/name).is_file():
            shutil.copyfile(evidence/name,root/name)
    (root/"validation.json").write_text(json.dumps(result,indent=2)+"\n")
    return result
