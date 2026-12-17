"""Conservative classification of locally opted-in Python assertion checks."""
import re

def classify(outcome,log,script,allowed):
    if outcome["passed"]:
        return "passed"
    if outcome["timed_out"]:
        return "timeout"
    if outcome["exit_code"]!=1 or not allowed:
        return "unknown"
    # Output is untrusted: never pass arbitrary log text into agent prompts.
    # Require the final traceback to name the approved test script and its
    # final exception to be AssertionError. This is a heuristic, not attestation.
    with log.open("rb") as stream:
        stream.seek(0,2)
        stream.seek(max(0,stream.tell()-16384))
        lines=stream.read().decode("utf-8",errors="replace").splitlines()
    if not lines or not re.fullmatch(r"AssertionError(?::.*)?",lines[-1]):
        return "unknown"
    frames=[line for line in lines if line.startswith('  File "')]
    if not frames or not frames[-1].startswith('  File "/workspace/'+script+'", line '):
        return "unknown"
    return "assertion"

def feedback(results):
    return tuple("Trusted check "+item["id"]+" ended with an assertion failure in its approved test script. Inspect the protected test and correct the implementation; do not edit the test." + (" "+DUPLICATE if item.get("hint")=="duplicate_declaration" else "")
                 for item in results if not item["passed"])


DUPLICATE = "Use distinct names for internal storage and public functions. Avoid duplicate JavaScript declarations."


def syntax_hint(log):
    """Fixed guidance only, no identifiers, expressions or source from logs."""
    with log.open("rb") as stream:
        raw = stream.read(16384)
    if re.search(rb"(?m)^SyntaxError: Identifier '[a-zA-Z_$][a-zA-Z0-9_$]{0,127}' has already been declared\r?$",raw):
        return DUPLICATE
    return None


def duplicate_evidence(directory,validation,ticket):
    from .ticket import IDENT
    allowed=set(ticket["targeted_checks"]+ticket["global_checks"])
    for item in validation.get("check_results",[]):
        name=item.get("id")
        if (item.get("category")!="assertion" or name not in allowed
                or not IDENT.fullmatch(name) or item.get("passed") is not False):
            continue
        if item.get("hint")=="duplicate_declaration":
            return True
        log=directory/("check-"+name+".log")
        if not log.is_symlink() and log.is_file() and syntax_hint(log):
            return True
    return False


def matches_assertion(log, expected):
    """Match the pinned oracle message; never replay arbitrary output."""
    with log.open("rb") as stream:
        stream.seek(0, 2)
        stream.seek(max(0, stream.tell()-16384))
        lines = stream.read().decode("utf-8", errors="replace").splitlines()
    return bool(lines and lines[-1] == "AssertionError: " + expected)
