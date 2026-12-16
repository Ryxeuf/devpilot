
"""Host-owned catalog of trusted validation checks."""

from .registry import unique_object
from .ticket import IDENT, path_valid
from .trust import read_private

import json
from pathlib import Path


def load(state):
    path = Path(state) / "trust" / "archipel-checks.json"
    data = json.loads(
        read_private(path),
        object_pairs_hook=unique_object,
    )

    if (
        not isinstance(data, dict)
        or set(data) != {"version", "checks"}
        or type(data["version"]) is not int
        or data["version"] != 1
    ):
        raise ValueError("invalid catalog schema")

    checks = data["checks"]

    if not isinstance(checks, dict) or not 1 <= len(checks) <= 100:
        raise ValueError("invalid catalog checks")

    for name, spec in checks.items():
        if (
            not IDENT.fullmatch(name)
            or not isinstance(spec, dict)
            or set(spec) != {
                "runtime", "script", "timeout", "files"
            }
        ):
            raise ValueError("invalid catalog entry")

        if spec["runtime"] not in ("python3", "node"):
            raise ValueError("unsupported runtime")

        if (
            type(spec["timeout"]) is not int
            or not 1 <= spec["timeout"] <= 120
        ):
            raise ValueError("invalid timeout")

        files = spec["files"]

        if (
            not isinstance(files, list)
            or not 1 <= len(files) <= 200
            or any(not path_valid(p) for p in files)
            or len(set(files)) != len(files)
            or spec["script"] not in files
        ):
            raise ValueError("invalid catalog projection")

        if any(
            part.startswith(".")
            for file in files
            for part in file.split("/")
        ):
            raise ValueError("unsafe catalog path")

    from .reception import load as reception_load
    extra, _ = reception_load(state)
    if checks.keys() & extra.keys() or len(checks) + len(extra) > 100:
        raise ValueError("reception catalog collision or limit")
    return dict(checks, **extra)
