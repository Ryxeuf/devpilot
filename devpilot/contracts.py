"""Host-issued bindings for unattended admission, outside the agent projection."""
import json
import os
from pathlib import Path
import re
import stat

from . import queue
from .registry import unique_object


def binding(state, number):
    directory=Path(state)/"authorizations"
    try:
        info=directory.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise ValueError("private authorization directory required")
    path=directory/f"archipel-{number}.json"
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise ValueError("private authorization file required")
        raw=stream.read(8193)
    if len(raw)>8192:
        raise ValueError("authorization too large")
    obj=json.loads(raw,object_pairs_hook=unique_object)
    fields={"number","ticket_sha256","repo","base","policy_path","policy_sha256"}
    if (not isinstance(obj,dict) or set(obj)!=fields or type(obj["number"]) is not int
            or obj["number"]!=number or any(not isinstance(obj[k],str) for k in fields-{"number"})
            or any(not re.fullmatch("[a-f0-9]{64}",obj[k]) for k in ("ticket_sha256","policy_sha256"))
            or not re.fullmatch("[a-f0-9]{40}",obj["base"])
            or any(not Path(obj[k]).is_absolute() for k in ("repo","policy_path"))):
        raise ValueError("invalid local authorization")
    return obj


def admit(state, rows):
    done={row["number"] for row in rows if row["status"]=="done"}
    for row in rows:
        if row["status"]!="pending" or not set(json.loads(row["deps"]))<=done:
            continue
        number=row["number"]
        auth=binding(state,number)
        if not auth or auth["ticket_sha256"]!=row["digest"]:
            continue
        if json.loads(row["payload"])["ticket"].get("profile")!="local-registry":
            raise ValueError("local registry required for unattended admission")
        from .lifecycle import remote_main
        if auth["base"]!=remote_main():
            continue
        return queue.authorize(state,number,row["digest"],auth["repo"],auth["base"],
                               auth["policy_path"],expected_policy=auth["policy_sha256"])
    return None
