"""Owner-controlled automatic admission; never grant model publication rights."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from . import trust, provenance, contract_builder as builder, contract_qualification as qualification
from . import catalog, contracts, queue


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    trust.private_directory(path)
    return path


def atomic_file(path, raw):
    # Creation only; a crash before admission leaves harmless immutable evidence.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            if trust.read_private(path) != raw:
                raise ValueError("automatic contract collision")
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        os.unlink(tmp)


def pending(row):
    return dict(row, status="pending")


def verify_origin(repo):
    from .publisher import ORIGINS
    for args in (("remote", "get-url", "--all", "origin"),
                 ("remote", "get-url", "--push", "--all", "origin")):
        if builder.git(repo, *args).splitlines() not in [[url] for url in ORIGINS]:
            raise ValueError("automatic checkout origin mismatch")


def refresh_base(repo, base):
    verify_origin(repo)
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo),
                    "fetch", "--no-tags", "--no-recurse-submodules", "origin",
                    "+refs/heads/main:refs/remotes/origin/main"],
                   check=True, timeout=120, capture_output=True)
    builder.verify_base(repo, base)


def proof_manifest(state, evidence):
    # Bind the actual persisted DA-03 directory, including logs, not just its summary.
    path = Path(state) / "qualifications" / "archipel" / str(evidence["number"]) / evidence["evidence_sha256"]
    for directory in (path.parent.parent.parent, path.parent.parent, path.parent, path):
        trust.private_directory(directory)
    result = {}
    for entry in sorted(path.iterdir()):
        if entry.is_symlink():
            raise ValueError("qualification symlink")
        if entry.is_dir():
            trust.private_directory(entry)
            entries = sorted(entry.iterdir())
        else:
            entries = [entry]
        for file in entries:
            if file.is_symlink() or not file.is_file():
                raise ValueError("invalid qualification artifact")
            info = file.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 8*1024*1024:
                raise ValueError("unsafe qualification artifact")
            result[str(file.relative_to(path))] = digest(file.read_bytes())
    if not result or len(result)>205:
        raise ValueError("invalid qualification manifest")
    return result


def guard(state, row, *, isolation_base=None):
    """Called by the actual dispatcher and publisher, including CLI paths."""
    from .rejected_requalification import verify_archive
    if not row.get("policy_path"):
        verify_archive(state,row,None)
        return
    state = Path(state).resolve()
    root = state / "automatic-contracts"
    path = Path(row["policy_path"])
    if not path.is_relative_to(root) and not path.resolve().is_relative_to(root):
        verify_archive(state,row,None)
        return  # Existing explicit manual authorization.
    if path != path.resolve() or path.name != "policy.json" or path.parent.parent != root:
        raise ValueError("invalid automatic policy location")
    trust.private_directory(root)
    trust.private_directory(path.parent)
    record = json.loads(trust.read_private(path.parent / "binding.json"))
    if digest(builder.canonical(record).encode()) != path.parent.name:
        raise ValueError("automatic record digest mismatch")
    proposal = record["proposal"]
    evidence = record["evidence"]
    previous = record["provenance"]
    verify_archive(state,row,previous)
    if (proposal["number"] != row["number"] or proposal["ticket_sha256"] != row["digest"]
            or proposal["base"] != row["base"] or proposal["repo"] != row["repo"]
            or proposal["policy_sha256"] != row["policy_sha256"]
            or digest(trust.read_private(path)) != row["policy_sha256"]):
        raise ValueError("automatic binding mismatch")
    if isolation_base is None:
        provenance.revalidate(state, pending(row), previous)
    else:
        provenance.revalidate_stale(state, pending(row), previous, isolation_base)
    verify_origin(row["repo"])
    if builder.prepare(state, pending(row), previous["author"], row["base"], **({"historical":True} if isolation_base is not None else {})) != proposal:
        raise ValueError("automatic proposal changed")
    if (evidence["status"] != "qualified" or not evidence["checks"]
            or not all(c["accepted"] is True for c in evidence["checks"].values())
            or evidence["policy_sha256"] != proposal["policy_sha256"]
            or evidence["ticket_sha256"] != row["digest"]
            or evidence["base"] != row["base"] or evidence["repo"] != row["repo"]
            or evidence["trust_sha256"] != proposal["trust_sha256"]
            or evidence["rules_sha256"] != qualification.load_rules(state)[1]
            or evidence["catalog_sha256"] != digest(builder.canonical(catalog.load(state)).encode())):
        raise ValueError("automatic qualification stale")
    raw = dict(evidence)
    if raw.pop("evidence_sha256") != digest(builder.canonical(raw).encode()):
        raise ValueError("qualification digest mismatch")
    from .qualification_evidence import verify_bundle
    bundle = state / "qualifications" / "archipel" / str(row["number"]) / evidence["evidence_sha256"]
    verify_bundle(bundle, evidence, proposal["policy"])
    if set(evidence["checks"]) != set(proposal["policy"]["required"]):
        raise ValueError("qualification checks mismatch")
    if proof_manifest(state, evidence) != record["artifacts"]:
        raise ValueError("qualification artifacts changed")


def admit(state, rows, stop):
    state = Path(state).resolve()
    policy = trust.load(state)
    if not policy or not policy.enabled or stop.is_set():
        return None
    trust.private_directory(state)
    if any(row["status"] in ("ready", "running", "validated") for row in rows):
        return None
    done = {row["number"] for row in rows if row["status"] == "done"}
    blocked = []
    for row in rows:
        if stop.is_set():
            return None
        if row["status"] != "pending" or not set(json.loads(row["deps"])) <= done:
            continue
        if contracts.binding(state, row["number"]) is not None:
            continue
        if json.loads(row["payload"])["ticket"].get("profile") != "local-registry":
            continue
        try:
            previous = provenance.inspect(state, row)
            refresh_base(policy.repo, previous["base"])
            proposal = builder.prepare(state, row, previous["author"], previous["base"])
            evidence = qualification.qualify(state, row, previous["author"], proposal, persist_evidence=True)
            if evidence["status"] != "qualified":
                blocked.append({"status": "qualification_rejected", "number": row["number"]})
                continue
            if stop.is_set():
                return None
            record = {"proposal": proposal, "provenance": previous, "evidence": evidence,
                      "artifacts": proof_manifest(state, evidence)}
            root = private_dir(state / "automatic-contracts")
            key = digest(builder.canonical(record).encode())
            directory = private_dir(root / key)
            path = directory / "policy.json"
            atomic_file(path, (builder.canonical(proposal["policy"]) + "\n").encode())
            atomic_file(directory / "binding.json", builder.canonical(record).encode())
            bound = dict(row, repo=proposal["repo"], base=proposal["base"],
                         policy_path=str(path), policy_sha256=proposal["policy_sha256"])
            guard(state, bound)
            if stop.is_set() or contracts.binding(state, row["number"]) is not None:
                return None
            return queue.authorize(state, row["number"], row["digest"], proposal["repo"],
                                   proposal["base"], path, expected_policy=proposal["policy_sha256"])
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            blocked.append({"status": "admission_blocked", "number": row["number"], "reason": str(exc)[:500]})
    return {"status": "admission_blocked", "tickets": blocked} if blocked else None
