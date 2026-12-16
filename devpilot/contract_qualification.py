
"""DA-03: independent baseline qualification.

No LLM, queue authorization, publication or repository writes.
"""

import hashlib
import json
import re
import subprocess
import tempfile

from pathlib import Path

from . import candidate, catalog, trust, registry
from . import contract_builder as builder
from . import m2_profile
from .repair_diagnostics import classify


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def load_rules(state):
    path = Path(state) / "trust" / "archipel-qualification.json"
    raw = trust.read_private(path)
    data = json.loads(raw, object_pairs_hook=registry.unique_object)

    if (
        not isinstance(data, dict)
        or set(data) != {"version", "checks"}
        or type(data["version"]) is not int
        or data["version"] != 1
        or not isinstance(data["checks"], dict)
        or not 1 <= len(data["checks"]) <= 100
    ):
        raise ValueError("invalid qualification rules")

    from .ticket import IDENT, path_valid

    for name, rule in data["checks"].items():
        if (
            not IDENT.fullmatch(name)
            or not isinstance(rule, dict)
            or set(rule) != {"protected", "expected", "assertion"}
        ):
            raise ValueError("invalid qualification rule")

        protected = rule["protected"]

        if (
            not isinstance(protected, dict)
            or not 1 <= len(protected) <= 200
        ):
            raise ValueError("invalid protected files")

        for file, digest in protected.items():
            if (
                not path_valid(file)
                or not isinstance(digest, str)
                or not re.fullmatch(r"[a-f0-9]{64}", digest)
            ):
                raise ValueError("invalid protected file binding")

        if rule["expected"] == "pass":
            if rule["assertion"] is not None:
                raise ValueError("unexpected assertion")

        elif rule["expected"] == "assertion":
            message = rule["assertion"]
            if (
                not isinstance(message, str)
                or not message.strip()
                or len(message) > 500
                or "\n" in message
                or "\r" in message
            ):
                raise ValueError("invalid expected assertion")

        else:
            raise ValueError("unsupported baseline expectation")

    from .reception import load as reception_load
    _, extra = reception_load(state)
    if data["checks"].keys() & extra.keys() or len(data["checks"]) + len(extra) > 100:
        raise ValueError("reception rule collision or limit")
    if not extra:
        return data["checks"], sha256(raw)
    merged = dict(data["checks"], **extra)
    return merged, sha256(builder.canonical({"local": sha256(raw), "remote": extra}).encode())


def verify_rules(policy, ticket, rules, checks):
    editable = set(policy["editable"])
    targeted = set(ticket["targeted_checks"])
    global_checks = set(ticket["global_checks"])

    for name in policy["required"]:
        if name not in rules or name not in checks:
            raise ValueError("missing qualification rule: " + name)

        rule = rules[name]
        spec = checks[name]
        protected = set(rule["protected"])

        if spec["script"] not in protected:
            raise ValueError("unprotected test script")

        if not protected <= set(spec["files"]):
            raise ValueError("unprojected test dependency")

        if protected & editable:
            raise ValueError("editable test dependency")

        if name in global_checks and rule["expected"] != "pass":
            raise ValueError("regression must pass on baseline")

        if name in targeted and rule["expected"] != "assertion":
            raise ValueError("targeted check must detect missing behavior")

        if rule["expected"] == "assertion" and spec["runtime"] != "python3":
            raise ValueError("negative qualification requires Python oracle")

    # Protect dependencies of all configured checks, including checks
    # not requested by the current ticket.
    for rule in rules.values():
        if editable & set(rule["protected"]):
            raise ValueError("editable catalog test dependency")


def read_blob(repo, base, path):
    builder.verify_files(repo, base, [path])

    ref = base + ":" + path
    size = int(builder.git(repo, "cat-file", "-s", ref))

    if not 0 <= size <= candidate.MAX_FILE:
        raise ValueError("projected blob exceeds size limit")

    raw = subprocess.check_output(
        ["git", "-C", str(repo), "cat-file", "blob", ref],
        timeout=30,
    )

    if len(raw) != size:
        raise ValueError("blob size mismatch")

    return raw


def project(repo, base, files, workspace):
    workspace.mkdir(mode=0o700)
    total = 0

    for name in files:
        raw = read_blob(repo, base, name)
        total += len(raw)

        if total > candidate.MAX_TOTAL:
            raise ValueError("projection exceeds size limit")

        dest = workspace / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)

        entry = builder.git(repo, "ls-tree", base, "--", name)
        dest.chmod(0o755 if entry.startswith("100755 ") else 0o644)

    return candidate.manifest(workspace)


def verify_protected(workspace, rules, requested):
    for name in requested:
        for path, digest in rules[name]["protected"].items():
            file = workspace / path

            if (
                file.is_symlink()
                or not file.is_file()
                or sha256(file.read_bytes()) != digest
            ):
                raise ValueError("protected test digest mismatch: " + path)


def check_result(outcome, log, spec, rule):
    category = classify(
        outcome,
        log,
        spec["script"],
        spec["runtime"] == "python3",
    )

    if rule["expected"] == "pass":
        accepted = category == "passed"

    else:
        accepted = False

        if category == "assertion":
            with log.open("rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 16384))
                lines = stream.read().decode(
                    "utf-8", errors="replace"
                ).splitlines()

            accepted = bool(
                lines
                and lines[-1] == "AssertionError: " + rule["assertion"]
            )

    return {
        "category": category,
        "expected": rule["expected"],
        "accepted": accepted,
        "exit_code": outcome["exit_code"],
        "timed_out": outcome["timed_out"],
        "log_sha256": sha256(log.read_bytes()),
    }


def qualify(state, row, author, proposal, *, persist_evidence=False):
    """Qualify a fresh proposal and return evidence.

    A successful result is not an authorization.
    """

    state = Path(state).resolve(strict=True)
    trust.private_directory(state)

    base = proposal["base"]

    fresh = builder.prepare(state, row, author, base)

    if fresh != proposal:
        raise ValueError("stale or modified proposal")

    repo = Path(fresh["repo"])

    if (
        state == repo
        or state.is_relative_to(repo)
        or repo.is_relative_to(state)
    ):
        raise ValueError("state and repository must be separate")

    ticket = json.loads(row["payload"])["ticket"]
    policy = fresh["policy"]

    rules, rules_digest = load_rules(state)
    checks = catalog.load(state)
    catalog_digest = sha256(
        builder.canonical(checks).encode()
    )

    verify_rules(policy, ticket, rules, checks)

    evidence = {
        "version": 1,
        "number": fresh["number"],
        "base": base,
        "repo": str(repo),
        "ticket_sha256": fresh["ticket_sha256"],
        "policy_sha256": fresh["policy_sha256"],
        "trust_sha256": fresh["trust_sha256"],
        "rules_sha256": rules_digest,
        "catalog_sha256": catalog_digest,
        "execution_enabled": False,
        "checks": {},
    }

    logs = {}

    with tempfile.TemporaryDirectory(
        prefix="qualification-", dir=state
    ) as tmp:
        root = Path(tmp)
        workspace = root / "workspace"
        policy_path = root / "policy.json"

        policy_path.write_bytes(
            (builder.canonical(policy) + "\n").encode()
        )
        policy_path.chmod(0o600)

        loaded = registry.load(
            policy_path, repo, base, ticket
        )

        if loaded.digest != fresh["policy_sha256"]:
            raise ValueError("registry digest mismatch")

        before = project(
            repo, base, policy["files"], workspace
        )

        if loaded.projection(before) != before:
            raise ValueError("registry projection mismatch")

        verify_protected(
            workspace, rules, policy["required"]
        )

        evidence["projection_sha256"] = sha256(
            builder.canonical(before).encode()
        )

        for name in policy["required"]:
            spec = policy["checks"][name]
            script = Path(spec["script"])

            cwd = "/workspace"
            if str(script.parent) != ".":
                cwd += "/" + script.parent.as_posix()

            runtime = {
                "python3": "/usr/bin/python3",
                "node": "/usr/bin/node",
            }[spec["runtime"]]

            command = (
                runtime, "-B", script.name
            ) if spec["runtime"] == "python3" else (
                runtime, script.name
            )

            log = root / ("check-" + name + ".log")

            outcome = m2_profile.run_check(
                workspace,
                command,
                log,
                timeout=spec["timeout"],
                cwd=cwd,
                detailed=True,
            )

            evidence["checks"][name] = check_result(
                outcome, log, spec, rules[name]
            )

            if persist_evidence:
                logs[name] = log.read_bytes()

        if candidate.manifest(workspace) != before:
            raise ValueError("baseline projection changed")

    if builder.prepare(state, row, author, base) != fresh:
        raise ValueError("proposal changed during qualification")

    if load_rules(state)[1] != rules_digest:
        raise ValueError("qualification rules changed")

    if sha256(builder.canonical(catalog.load(state)).encode()) != catalog_digest:
        raise ValueError("catalog changed")

    evidence["status"] = (
        "qualified"
        if all(
            item["accepted"]
            for item in evidence["checks"].values()
        )
        else "rejected"
    )

    evidence["evidence_sha256"] = sha256(
        builder.canonical(evidence).encode()
    )

    if persist_evidence:
        from .qualification_evidence import persist
        persist(state, evidence, policy, logs)

    return evidence
