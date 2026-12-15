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
    return tuple("Trusted check "+item["id"]+" ended with an assertion failure in its approved test script. Inspect the protected test and correct the implementation; do not edit the test."
                 for item in results if not item["passed"])
