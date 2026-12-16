
"""Host-owned permanent project trust policy."""

import hashlib
import json
import os
import re
import stat

from dataclasses import dataclass
from pathlib import Path

from .registry import unique_object
from .ticket import path_valid
from .candidate import approved_path


MAX_SIZE = 128000

FIELDS = {
    "version",
    "project",
    "remote",
    "repo",
    "branch",
    "enabled",
    "authors",
    "editable",
    "required_checks",
    "max_attempts",
}

LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
CHECK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")


@dataclass(frozen=True)
class TrustPolicy:
    project: str
    remote: str
    repo: str
    branch: str
    enabled: bool
    authors: tuple
    editable: tuple
    required_checks: tuple
    max_attempts: int
    digest: str


def private_directory(path):
    info = path.lstat()

    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("private trust directory required")


def read_private(path):
    private_directory(path.parent)

    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("private trust file required")

        raw = stream.read(MAX_SIZE + 1)

    if len(raw) > MAX_SIZE:
        raise ValueError("trust policy too large")

    return raw


def string_list(value, name):
    if (
        not isinstance(value, list)
        or not value
        or len(value) > 200
        or any(not isinstance(item, str) for item in value)
        or len(set(value)) != len(value)
    ):
        raise ValueError("invalid trust list: " + name)

    return tuple(value)


def load(state):
    """Return None when permanent trust has not been configured."""

    directory = Path(state) / "trust"

    try:
        private_directory(directory)
    except FileNotFoundError:
        return None

    path = directory / "archipel.json"

    try:
        raw = read_private(path)
    except FileNotFoundError:
        return None

    data = json.loads(raw, object_pairs_hook=unique_object)

    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("invalid trust policy schema")

    if type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("invalid trust policy version")

    # DA-01 deliberately retains the legacy Archipel boundary.
    if (
        data["project"] != "archipel"
        or data["remote"] != "Ryxeuf/archipel"
        or data["branch"] != "main"
    ):
        raise ValueError("unsupported trust project")

    if type(data["enabled"]) is not bool:
        raise ValueError("invalid enabled flag")

    repo = data["repo"]

    if not isinstance(repo, str) or not Path(repo).is_absolute():
        raise ValueError("absolute repository path required")

    if str(Path(repo).resolve(strict=True)) != repo:
        raise ValueError("canonical repository path required")

    if not Path(repo).is_dir():
        raise ValueError("repository directory required")

    authors = string_list(data["authors"], "authors")
    editable = string_list(data["editable"], "editable")
    checks = string_list(data["required_checks"], "required_checks")

    if any(not LOGIN.fullmatch(author) for author in authors):
        raise ValueError("invalid trusted author")

    if len({author.casefold() for author in authors}) != len(authors):
        raise ValueError("duplicate trusted author")

    if any(
        not path_valid(path) or not approved_path(path)
        for path in editable
    ):
        raise ValueError("unsafe trusted editable path")

    if any(not CHECK.fullmatch(check) for check in checks):
        raise ValueError("invalid mandatory check")

    attempts = data["max_attempts"]

    if type(attempts) is not int or not 1 <= attempts <= 3:
        raise ValueError("invalid attempt limit")

    return TrustPolicy(
        project=data["project"],
        remote=data["remote"],
        repo=repo,
        branch=data["branch"],
        enabled=data["enabled"],
        authors=authors,
        editable=editable,
        required_checks=checks,
        max_attempts=attempts,
        digest=hashlib.sha256(raw).hexdigest(),
    )


def permits(policy, author, ticket):
    """Pure scope check; not an execution authorization."""

    return bool(
        policy
        and policy.enabled
        and isinstance(author, str)
        and author.casefold() in {
            item.casefold() for item in policy.authors
        }
        and ticket.get("profile") == "local-registry"
        and ticket.get("allowed_paths")
        and set(ticket["allowed_paths"]) <= set(policy.editable)
        and set(policy.required_checks) <= set(
            ticket.get("targeted_checks", [])
            + ticket.get("global_checks", [])
        )
        and type(ticket.get("max_attempts")) is int
        and 1 <= ticket["max_attempts"] <= policy.max_attempts
    )
