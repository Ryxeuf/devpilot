
"""Deterministic, side-effect-free contract preparation.

This module does not authorize or execute work.
Remote provenance and baseline qualification are separate gates.
"""

import hashlib
import json
import re
import subprocess

from pathlib import Path

from . import catalog, trust
from .ticket import validate
from .registry import unique_object


def canonical(data):
    return json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
    )


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
        timeout=30,
    ).strip()


def verify_base(repo, base, *, historical=False):
    if not re.fullmatch(r"[a-f0-9]{40}", base):
        raise ValueError("full base SHA required")

    if git(repo, "rev-parse", "--show-toplevel") != str(repo):
        raise ValueError("repository root required")

    if git(repo, "rev-parse", "--verify", base + "^{commit}") != base:
        raise ValueError("invalid base commit")

    if not historical and git(repo, "rev-parse", "refs/remotes/origin/main") != base:
        raise ValueError("stale local base")


def verify_files(repo, base, files):
    for path in files:
        entry = git(repo, "ls-tree", base, "--", path)

        if not entry.startswith(("100644 blob ", "100755 blob ")):
            raise ValueError("missing regular file: " + path)

        if "\t" not in entry or entry.split("\t", 1)[1] != path:
            raise ValueError("unexpected tree entry")


def prepare(state, row, author, base, *, historical=False):
    """Build an in-memory proposal, never an authorization."""

    policy = trust.load(state)

    if not policy or not policy.enabled:
        raise ValueError("permanent trust disabled")

    if row["status"] != "pending":
        raise ValueError("pending ticket required")

    number = row["number"]

    if type(number) is not int or number < 1:
        raise ValueError("invalid issue number")

    payload = json.loads(
        row["payload"],
        object_pairs_hook=unique_object,
    )

    if not isinstance(payload, dict) or set(payload) != {
        "ticket", "priority", "depends_on"
    }:
        raise ValueError("invalid ticket envelope")

    digest = hashlib.sha256(
        canonical(payload).encode()
    ).hexdigest()

    if digest != row["digest"]:
        raise ValueError("ticket digest mismatch")

    ticket = validate(payload["ticket"])

    if not trust.permits(policy, author, ticket):
        raise ValueError("ticket exceeds permanent trust")

    checks = catalog.load(state)

    requested = sorted(set(
        ticket["targeted_checks"]
        + ticket["global_checks"]
    ))

    if not set(requested) <= checks.keys():
        raise ValueError("unknown catalog check")

    editable = set(ticket["allowed_paths"])
    protected = set()
    definitions = {}

    for name in requested:
        spec = checks[name]
        protected.add(spec["script"])

        definitions[name] = {
            "runtime": spec["runtime"],
            "script": spec["script"],
            "timeout": spec["timeout"],
        }

    # The catalog explicitly identifies executable test entry points.
    # Additional test dependencies must also be protected by the
    # permanent editable allowlist and later qualification.
    if editable & protected:
        raise ValueError("editable validation script")

    all_scripts = {
        spec["script"] for spec in checks.values()
    }

    if editable & all_scripts:
        raise ValueError("editable catalog script")

    files = editable | set(ticket["context_paths"])

    for name in requested:
        files.update(checks[name]["files"])

    if len(files) > 200:
        raise ValueError("projection limit exceeded")

    from .ticket import path_valid

    if any(
        not path_valid(path)
        or any(p.startswith(".") for p in path.split("/"))
        for path in files
    ):
        raise ValueError("unsafe projection path")

    repo = Path(policy.repo)

    verify_base(repo, base, **({"historical":True} if historical else {}))
    verify_files(repo, base, sorted(files))

    registry = {
        "version": 1,
        "repo": str(repo),
        "base": base,
        "files": sorted(files),
        "editable": sorted(editable),
        "checks": definitions,
        "required": requested,
    }

    from .automatic_repair import configure
    configure(state, ticket, registry, policy)

    raw = (canonical(registry) + "\n").encode()
    policy_digest = hashlib.sha256(raw).hexdigest()

    return {
        "status": "prepared",
        "execution_enabled": False,
        "number": number,
        "ticket_sha256": digest,
        "trust_sha256": policy.digest,
        "base": base,
        "repo": str(repo),
        "policy_sha256": policy_digest,
        "policy": registry,
    }
