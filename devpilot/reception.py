"""Opt-in reception tests from the trusted, pinned Archipel main tree."""
import hashlib
import json
from pathlib import Path
from . import trust
from .registry import unique_object
from .ticket import IDENT

MANIFEST = "docs/devpilot/reception.json"
PREFIX = "archipel-m2/multiplayer/"
TEST_PREFIX = PREFIX + "test_reception_"


def load(state):
    # Local opt-in is separate from the remote manifest; no remote privilege expansion.
    flag = Path(state) / "trust" / "archipel-reception.json"
    try:
        raw = trust.read_private(flag)
    except FileNotFoundError:
        return {}, {}
    if json.loads(raw, object_pairs_hook=unique_object) != {"version": 1, "enabled": True}:
        raise ValueError("invalid reception opt-in")
    policy = trust.load(state)
    if not policy or not policy.enabled:
        return {}, {}
    from . import contract_builder as builder, contract_qualification as q
    repo = Path(policy.repo)
    base = builder.git(repo, "rev-parse", "refs/remotes/origin/main")
    builder.verify_base(repo, base)
    if MANIFEST in policy.editable:
        raise ValueError("editable reception manifest")
    entry = builder.git(repo, "ls-tree", base, "--", MANIFEST)
    if not entry:
        return {}, {}
    raw = q.read_blob(repo, base, MANIFEST)
    if len(raw) > 128000:
        raise ValueError("reception manifest too large")
    data = json.loads(raw, object_pairs_hook=unique_object)
    checks, rules = parse(data, policy.editable, lambda path: q.read_blob(repo, base, path))
    builder.verify_base(repo, base)
    return checks, rules


def parse(data, editable, read_blob):
    if not isinstance(data, dict) or set(data) != {"version", "checks"} or type(data["version"]) is not int or data["version"] != 1 or not isinstance(data["checks"], dict) or len(data["checks"]) > 32:
        raise ValueError("invalid reception manifest")
    checks, rules = {}, {}
    for name, spec in data["checks"].items():
        if not IDENT.fullmatch(name) or not name.startswith("reception-") or not isinstance(spec, dict) or set(spec) != {"script", "assertion"}:
            raise ValueError("invalid reception entry")
        script, assertion = spec["script"], spec["assertion"]
        if not isinstance(script, str) or not script.startswith(TEST_PREFIX) or not script.endswith(".py") or not IDENT.fullmatch(Path(script).name) or script != PREFIX + Path(script).name or script in editable:
            raise ValueError("unsafe reception script")
        if not isinstance(assertion, str) or not assertion.strip() or len(assertion) > 500 or "\n" in assertion or "\r" in assertion:
            raise ValueError("invalid reception assertion")
        protected = {p: hashlib.sha256(read_blob(p)).hexdigest() for p in (script, MANIFEST)}
        checks[name] = {"runtime": "python3", "script": script, "timeout": 60, "files": [script, MANIFEST]}
        rules[name] = {"protected": protected, "expected": "assertion", "assertion": assertion}
    return checks, rules
