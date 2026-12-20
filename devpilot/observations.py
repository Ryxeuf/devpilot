"""Bounded project diagnostics. Only a protected script can name cases and files."""
import json
import re
from .ticket import path_valid

DECL = b"# devpilot-cases-v1 "
RESULT = b"DEVPILOT_VALUES_V1 "


def number(value):
    return type(value) in (float, int) and -1e12 <= value <= 1e12


def measure(source, log, allowed):
    if len(source) > 65536 or len(log) > 16384:
        return None
    headers = [x[len(DECL):] for x in source.splitlines() if x.startswith(DECL)]
    lines = log.splitlines()
    if not headers:
        return None
    if (len(headers) != 1 or not lines or not lines[0].startswith(RESULT)
            or sum(line.startswith(RESULT) for line in lines) != 1):
        raise ValueError("ambiguous diagnostic")
    cases = json.loads(headers[0].decode("utf-8"))
    values = json.loads(lines[0][len(RESULT):].decode("ascii"))
    if (not isinstance(cases,list) or not 1 <= len(cases) <= 32
            or not isinstance(values,list) or len(values) != len(cases)):
        raise ValueError("incomplete diagnostic")
    seen, passed, errors = set(), [], []
    for case, actual in zip(cases, values):
        if not isinstance(case,list) or len(case) != 4:
            raise ValueError("invalid project case")
        key, path, expected, hint = case
        if (not isinstance(key,str) or not re.fullmatch(r"[a-z0-9_-]{1,48}",key)
                or key in seen or not isinstance(path,str) or not path_valid(path)
                or path not in allowed or not number(expected)
                or not isinstance(hint,str) or not hint.isprintable() or not 1 <= len(hint) <= 220
                or (actual is not None and not number(actual))):
            raise ValueError("invalid project observation")
        seen.add(key)
        if actual == expected:
            passed.append(key)
        else:
            errors.append([key,path,expected,actual,hint])
    if not errors:
        raise ValueError("diagnostic contradicts rejection")
    return dict(passed=passed,errors=errors)


def guidance(report):
    key, path, expected, actual, hint = report["errors"][0]
    value = "missing" if actual is None else str(actual)
    return path, f"Case {key}: expected {expected}, observed {value}. {hint}"


def improved(previous, current):
    a, b = previous.get("measurement"), current.get("measurement")
    return bool(a and b and previous["checks"] == current["checks"]
                and a["contract"] == b["contract"]
                and set(a["passed"]) < set(b["passed"]))
