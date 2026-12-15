"""Strict local ticket contract; validation does not execute anything."""
import re
from pathlib import PurePosixPath

FIELDS = {"schema_version", "id", "objective", "context_paths", "allowed_paths",
          "acceptance_criteria", "targeted_checks", "global_checks", "max_attempts"}
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
PROTECTED = {".git", ".github", "tools", "tests", "agents.md"}

def path_valid(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        return False
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", value):
        return False
    parts = value.split("/")
    return all(p not in ("", ".", "..") for p in parts) and not PurePosixPath(value).is_absolute()

def strings(value, name):
    if not isinstance(value, list) or not value or len(value) > 100:
        raise ValueError(f"{name}: nonempty list required")
    if any(not isinstance(x, str) or not x.strip() or len(x) > 4000 for x in value):
        raise ValueError(f"{name}: invalid string")
    if len(set(value)) != len(value):
        raise ValueError(f"{name}: duplicates")
    return value

def validate(data):
    if not isinstance(data, dict) or set(data)-{"profile"} != FIELDS:
        raise ValueError("unexpected or missing ticket fields")
    if "profile" in data and data["profile"] not in ("archipel-m2","fixture","local-registry"):
        raise ValueError("unknown profile")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("unsupported schema version")
    if not isinstance(data["id"], str) or not IDENT.fullmatch(data["id"]):
        raise ValueError("invalid ticket id")
    if not isinstance(data["objective"], str) or not data["objective"].strip() or len(data["objective"]) > 12000:
        raise ValueError("invalid objective")
    for key in ("context_paths", "allowed_paths"):
        for path in strings(data[key], key):
            if not path_valid(path):
                raise ValueError(f"unsafe path: {path}")
            parts = [p.casefold() for p in path.split("/")]
            if ".git" in parts or (key == "allowed_paths" and any(p in PROTECTED for p in parts)):
                raise ValueError(f"protected path: {path}")
    strings(data["acceptance_criteria"], "acceptance_criteria")
    for key in ("targeted_checks", "global_checks"):
        for check in strings(data[key], key):
            if not IDENT.fullmatch(check):
                raise ValueError(f"invalid check identifier: {check}")
    if type(data["max_attempts"]) is not int or not 1 <= data["max_attempts"] <= 3:
        raise ValueError("max_attempts must be between 1 and 3")
    return data
