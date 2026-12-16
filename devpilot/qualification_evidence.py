
"""Private, atomic qualification evidence storage."""

import hashlib
import json
import os
import re
import shutil
import tempfile

from pathlib import Path

from . import trust
from .contract_builder import canonical
from .ticket import IDENT


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def private_child(parent, name):
    path = parent / name
    path.mkdir(mode=0o700, exist_ok=True)
    trust.private_directory(path)
    return path


def write_private(path, raw):
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | os.O_NOFOLLOW
    )

    with os.fdopen(os.open(path, flags, 0o600), "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def verify_digest(evidence):
    payload = dict(evidence)
    expected = payload.pop("evidence_sha256", None)

    if expected != digest(canonical(payload).encode()):
        raise ValueError("invalid evidence digest")

    return expected


def verify_bundle(directory, evidence, policy):
    trust.private_directory(directory)
    verify_digest(evidence)

    policy_raw = (canonical(policy) + "\n").encode()

    if digest(policy_raw) != evidence["policy_sha256"]:
        raise ValueError("invalid evidence policy")

    expected = {
        "evidence.json": (
            canonical(evidence) + "\n"
        ).encode(),
        "policy.json": policy_raw,
    }

    for name in evidence["checks"]:
        if not IDENT.fullmatch(name):
            raise ValueError("invalid evidence check name")

    names = set(expected) | {
        "check-" + name + ".log"
        for name in evidence["checks"]
    }

    if {p.name for p in directory.iterdir()} != names:
        raise ValueError("unexpected evidence files")

    for name, raw in expected.items():
        if trust.read_private(directory / name) != raw:
            raise ValueError("evidence file mismatch")

    for name, result in evidence["checks"].items():
        path = directory / ("check-" + name + ".log")

        if digest(read_log(path)) != result["log_sha256"]:
            raise ValueError("evidence log mismatch")


def read_log(path):
    import stat

    trust.private_directory(path.parent)

    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("invalid private evidence log")

        raw = stream.read(8388609)

    if len(raw) > 8388608:
        raise ValueError("evidence log too large")

    return raw


def persist(state, evidence, policy, logs):
    state = Path(state).resolve(strict=True)
    trust.private_directory(state)

    fingerprint = verify_digest(evidence)
    number = evidence["number"]

    if type(number) is not int or number < 1:
        raise ValueError("invalid issue number")

    if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        raise ValueError("invalid evidence fingerprint")

    if evidence["status"] not in ("qualified", "rejected"):
        raise ValueError("invalid qualification status")

    if evidence["execution_enabled"] is not False:
        raise ValueError("qualification cannot enable execution")

    if set(logs) != set(evidence["checks"]):
        raise ValueError("incomplete qualification logs")

    policy_raw = (canonical(policy) + "\n").encode()

    if digest(policy_raw) != evidence["policy_sha256"]:
        raise ValueError("invalid evidence policy")

    for name, raw in logs.items():
        if not IDENT.fullmatch(name):
            raise ValueError("invalid evidence check name")

        if (
            not isinstance(raw, bytes)
            or len(raw) > 8388608
            or digest(raw) != evidence["checks"][name]["log_sha256"]
        ):
            raise ValueError("invalid evidence log")

    root = private_child(state, "qualifications")
    project = private_child(root, "archipel")
    issue = private_child(project, str(number))
    destination = issue / fingerprint

    if destination.exists() or destination.is_symlink():
        verify_bundle(destination, evidence, policy)
        return destination

    staging = Path(tempfile.mkdtemp(
        prefix=".pending-", dir=issue
    ))

    try:
        write_private(
            staging / "evidence.json",
            (canonical(evidence) + "\n").encode(),
        )

        write_private(staging / "policy.json", policy_raw)

        for name, raw in logs.items():
            write_private(
                staging / ("check-" + name + ".log"),
                raw,
            )

        verify_bundle(staging, evidence, policy)
        sync_directory(staging)

        try:
            staging.rename(destination)
        except OSError:
            if not destination.exists():
                raise

            verify_bundle(destination, evidence, policy)

        sync_directory(issue)

        return destination

    finally:
        if staging.exists():
            shutil.rmtree(staging)
