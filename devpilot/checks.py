"""Independent, fixed fixture checks. No execution of candidate Python or ticket commands."""
import ast
import json
from pathlib import Path

CHECK_IDS=frozenset({"fixture","verify"})


def approve(ticket):
    from . import m2_profile
    from .profiles import is_m2
    if is_m2(ticket):
        return m2_profile.approved(ticket)
    ids=list(dict.fromkeys(ticket["targeted_checks"]+ticket["global_checks"]))
    if set(ids)!=CHECK_IDS or ticket["allowed_paths"]!=["sample.py"]:
        raise ValueError("only the approved B06 fixture check profile is supported")
    return ids


def check_fixture(worktree,workspace):
    original=(worktree/"sample.py").read_bytes()
    actual=(workspace/"sample.py").read_bytes()
    old=b"    return a - b\n"
    new=b"    return a + b\n"
    if original.count(old)!=1:
        return False
    return actual==original.replace(old,new,1)


def check_syntax(workspace):
    try:
        ast.parse((workspace/"sample.py").read_text(encoding="utf-8"))
    except (SyntaxError,UnicodeError,ValueError):
        return False
    return True


def validate_fixture(ticket,worktree,workspace,result, *, evidence=None):
    ids=approve(ticket)
    results={"fixture":check_fixture(worktree,workspace),"verify":check_syntax(workspace)}
    accepted=all(results[x] for x in ids)
    result=dict(result,status="validated" if accepted else "rejected",
                checks_executed=True,acceptance_verified=accepted,
                check_results=[{"id":x,"passed":results[x]} for x in ids],
                validation_profile="b06-static-fixture")
    evidence=worktree.parent if evidence is None else evidence
    (evidence/"validation.json").write_text(json.dumps(result,indent=2)+"\n")
    (evidence/"report.md").write_text("# Independent fixture validation\n\n"+
        "\n".join("- "+x+": "+("PASS" if results[x] else "FAIL") for x in ids)+
        "\n\nNo candidate code executed. Human review required.\n")
    return result
