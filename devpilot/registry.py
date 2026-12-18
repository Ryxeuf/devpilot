"""Explicit local check policy, not a ticket-controlled configuration."""
import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path
from .ticket import IDENT, path_valid

MAX_POLICY = 128000
EXECUTABLES = {"python3": "/usr/bin/python3", "node": "/usr/bin/node"}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate policy key")
        result[key] = value
    return result


def load(path, repo, base, ticket):
    from .candidate import approved_path
    repo = Path(repo).resolve(strict=True)
    path = Path(path)
    if path.is_symlink():
        raise ValueError("policy symlink forbidden")
    path = path.resolve(strict=True)
    if path.is_relative_to(repo):
        raise ValueError("policy must be outside target repository")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
            raise ValueError("policy must be a regular locally owned non-group/world-writable file")
        raw = stream.read(MAX_POLICY + 1)
    if len(raw) > MAX_POLICY:
        raise ValueError("policy too large")
    p = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(p, dict) or (set(p)-{"inference"}) not in ({"version","repo","base","files","editable","checks","required"},{"version","repo","base","files","editable","checks","required","repair"}) or type(p["version"]) is not int or p["version"] != 1:
        raise ValueError("invalid policy schema")
    if "inference" in p:
        from .budget import Budget
        Budget.from_policy(p["inference"])
    if p["repo"] != str(repo) or p["base"] != base or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base):
        raise ValueError("policy repository/base mismatch")
    if ticket.get("profile") != "local-registry":
        raise ValueError("explicit local-registry profile required")
    for key in ("files","editable","required"):
        values = p[key]
        if not isinstance(values,list) or not values or len(values)>200 or any(not isinstance(v,str) for v in values) or len(set(values))!=len(values):
            raise ValueError("invalid policy list: "+key)
    if any(not path_valid(v) or any(part.startswith(".") for part in v.split("/")) for v in p["files"]):
        raise ValueError("unsafe projection path")
    if not set(p["editable"]) <= set(p["files"]) or any(not approved_path(v) for v in p["editable"]):
        raise ValueError("unsafe editable path")
    if not set(ticket["allowed_paths"]) <= set(p["editable"]):
        raise ValueError("ticket exceeds editable scope")
    checks = p["checks"]
    if not isinstance(checks,dict) or not checks or len(checks)>100:
        raise ValueError("invalid checks map")
    for name, spec in checks.items():
        if not IDENT.fullmatch(name) or not isinstance(spec,dict) or set(spec)!={"runtime","script","timeout"}:
            raise ValueError("invalid check definition")
        if not isinstance(spec["runtime"],str) or spec["runtime"] not in EXECUTABLES or not isinstance(spec["script"],str) or spec["script"] not in p["files"] or spec["script"] in p["editable"]:
            raise ValueError("check script must be projected and protected")
        if type(spec["timeout"]) is not int or not 1<=spec["timeout"]<=120:
            raise ValueError("invalid check timeout")
    requested = set(ticket["targeted_checks"]+ticket["global_checks"])
    if not requested <= checks.keys() or not set(p["required"]) <= requested:
        raise ValueError("unknown or missing mandatory check")
    if "repair" in p:
        repair=p["repair"]
        if (not isinstance(repair,dict) or set(repair)-{"reserve_percent"} not in ({"max_attempts","assertion_checks"},{"max_attempts","assertion_checks","expected_assertions"})
                or type(repair["max_attempts"]) is not int or not 2<=repair["max_attempts"]<=3
                or not isinstance(repair["assertion_checks"],list) or not repair["assertion_checks"]
                or any(not isinstance(x,str) or x not in requested or checks[x]["runtime"]!="python3" for x in repair["assertion_checks"])
                or len(set(repair["assertion_checks"]))!=len(repair["assertion_checks"])):
            raise ValueError("invalid local repair policy")
        if "reserve_percent" in repair:
            percent=repair["reserve_percent"]
            if type(percent) is not int or not 1<=percent<=75 or "inference" not in p:
                raise ValueError("invalid repair reserve")
            budget=Budget.from_policy(p["inference"])
            if budget.calls*(100-percent)//100<1 or budget.calls*percent//100<repair["max_attempts"]-1:
                raise ValueError("insufficient repair reserve")
        if "expected_assertions" in repair:
            expected = repair["expected_assertions"]
            if (not isinstance(expected, dict) or set(expected) != set(repair["assertion_checks"])
                    or any(not isinstance(v, str) or not v.strip() or len(v)>500 or "\n" in v or "\r" in v for v in expected.values())):
                raise ValueError("invalid expected repair assertions")
    return Policy(p, hashlib.sha256(raw).hexdigest())


class Policy:
    def __init__(self, data, digest):
        self.data = data
        self.digest = digest

    def projection(self, before):
        files = set(self.data["files"])
        if any(before.get(name, ("missing",))[0] != "file" for name in files):
            raise ValueError("missing regular policy file")
        dirs = {str(parent) for name in files for parent in Path(name).parents if str(parent)!="."}
        return {k:v for k,v in before.items() if k in files | dirs}

    def validate(self, ticket, worktree, workspace, result, evidence):
        from .m2_profile import run_check
        from .candidate import manifest
        original = self.projection(manifest(worktree, skip_git=True))
        before = manifest(workspace)
        if set(original)!=set(before) or any(original[k]!=before[k] for k in original if k not in ticket["allowed_paths"]):
            raise ValueError("protected validation input changed")
        ids = list(dict.fromkeys(ticket["targeted_checks"]+ticket["global_checks"]))
        results = []
        for name in ids:
            spec = self.data["checks"][name]
            cmd = (EXECUTABLES[spec["runtime"]], "/workspace/"+spec["script"])
            start = time.monotonic()
            log=evidence/("check-"+name+".log")
            if "repair" in self.data:
                outcome=run_check(workspace,cmd,log,timeout=spec["timeout"],cwd="/workspace",detailed=True)
                from .repair_diagnostics import classify
                category=classify(outcome,log,spec["script"],name in self.data["repair"]["assertion_checks"])
                expected = self.data["repair"].get("expected_assertions", {}).get(name)
                if category == "assertion" and expected is not None:
                    from .repair_diagnostics import matches_assertion
                    if not matches_assertion(log, expected):
                        category = "unknown"
                results.append({"id":name,**outcome,"category":category,"duration_seconds":round(time.monotonic()-start,6)})
                if category=="assertion":
                    from .repair_diagnostics import syntax_hint
                    if syntax_hint(log):
                        results[-1]["hint"]="duplicate_declaration"
            else:
                passed=run_check(workspace,cmd,log,timeout=spec["timeout"],cwd="/workspace")
                results.append({"id":name,"passed":passed,"duration_seconds":round(time.monotonic()-start,6)})
        if manifest(workspace)!=before:
            raise ValueError("validation workspace changed")
        accepted = all(item["passed"] for item in results)
        result = dict(result,status="validated" if accepted else "rejected",
                      checks_executed=True,acceptance_verified=accepted,check_results=results,
                      validation_profile="local-registry",policy_sha256=self.digest,
                      automatic_repair_eligible=bool(not accepted and "repair" in self.data and all(i["passed"] or i.get("category")=="assertion" for i in results)))
        (evidence/"validation.json").write_text(json.dumps(result,indent=2)+"\n")
        (evidence/"report.md").write_text("# Local registry validation\n\nPolicy SHA256: "+self.digest+"\n\n"+"\n".join("- "+i["id"]+": "+("PASS" if i["passed"] else "FAIL") for i in results)+"\n\nPublication is gated by a separate local decision and protected CI.\n")
        return result
