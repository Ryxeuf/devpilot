"""Bounded repair orchestration. Only failed trusted checks trigger retry."""
import hashlib
import json
import shutil
import time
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
    session=None
    if policy is not None:
        repair=policy.data.get("repair")
        limit=min(limit,repair["max_attempts"]) if repair and budget is not None else 1
        if limit>1:
            from .streaming import Session
            session=Session(budget.calls,budget.tokens,budget.seconds)
    feedback=tuple(initial_feedback)
    history=[]
    for number in range(1,limit+1):
        evidence=root/("attempt-%02d"%number)
        evidence.mkdir(mode=0o700)
        if session is not None and repair.get("reserve_percent"):
            session.partition(number,limit,repair["reserve_percent"])
        event("attempt_started",attempt=number)
        try:
            result=run_candidate(ticket,worktree,validate_checks=validate_checks,
                                 evidence=evidence,feedback=feedback,**({'budget':budget} if budget is not None else {}), **({'policy':policy} if policy is not None else {}), **({'session':session} if session is not None else {}))
        except (Exception,KeyboardInterrupt):
            if session is not None:
                event("attempt_budget",attempt=number,calls=session.calls,reserved=session.reserved,refusal=list(session.refusal))
            event("attempt_aborted",attempt=number)
            raise
        if session is not None:
            event("attempt_budget",attempt=number,calls=session.calls,reserved=session.reserved,refusal=list(session.refusal))
        event("attempt_finished",attempt=number,status=result["status"])
        history.append({"attempt":number,"status":result["status"],"directory":evidence.name})
        # Scope errors, infrastructure failure and missing trace are not automatically retried.
        feedback=tuple(item["id"] for item in result.get("check_results",[]) if not item["passed"])
        if result["status"]!="rejected" or not feedback or result.get("isolation_preflight") is False :
            break
        if policy is not None:
            if session is None or result.get("automatic_repair_eligible") is not True:
                break
            if session.calls>=session.max_calls or session.reserved+budget.output>session.token_budget or time.monotonic()>=session.deadline:
                event("repair_budget_exhausted",attempt=number)
                break
            from .repair_diagnostics import feedback as safe_feedback
            feedback=tuple(initial_feedback)+safe_feedback(result["check_results"])
            for item in result["check_results"]:
                if not item["passed"] and item["id"] in repair["assertion_checks"]:
                    check = policy.data.get("checks", {}).get(item["id"])
                    if check:
                        feedback += ("Read the protected scenarios in "+check["script"]+
                                     ". Derive values from inputs, including zero and empty cases. "
                                     "Keep existing output and verify the exact requested labels.",)
            if repair.get("reserve_percent"):
                feedback+=("Trace both sides of each enclosing conditional. Do not repeat an unreachable guard. Inspect the approved test and relevant source before editing.",)
    if session is not None:
        result=dict(result,shared_budget={"calls":session.calls,"reserved":session.reserved,"max_calls":session.max_calls,"token_budget":session.token_budget})
    result=dict(result,attempts=history,approval_status="pending" if result["status"]=="validated" else "not_eligible",
                candidate_sha256=hashlib.sha256((evidence/"candidate.diff").read_bytes()).hexdigest())
    # Only the final candidate is exported at the run root; earlier evidence remains intact.
    for name in ("candidate.diff","report.md","metrics.jsonl"):
        if (evidence/name).is_file():
            shutil.copyfile(evidence/name,root/name)
    (root/"validation.json").write_text(json.dumps(result,indent=2)+"\n")
    return result
