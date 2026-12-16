"""Classify bounded OpenCode events without replaying agent output."""
import json

def classify(raw,exit_code,verified):
    reason=None
    textual_tool=False
    for line in raw.splitlines():
        try:
            event=json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event,dict):
            continue
        part=event.get("part")
        if not isinstance(part,dict):
            continue
        if event.get("type")=="step_finish":
            reason=part.get("reason")
        if event.get("type")=="text" and isinstance(part.get("text"),str):
            textual_tool |= "<tool_call>" in part["text"] or "<function=edit>" in part["text"]
    if exit_code!=0:
        category="agent_exit_nonzero"
    elif reason=="length":
        category="generation_limit"
    elif not verified and textual_tool:
        category="textual_tool_call"
    elif not verified:
        category="no_verified_edit"
    else:
        category="completed"
    return {"category":category,"exit_code":exit_code,"finish_reason":reason if reason in ("length","stop","tool-calls","error") else None,"verified_edit":bool(verified),"textual_tool_marker":textual_tool}


def summarize(raw):
    """Only numeric aggregates and fixed categories may leave the evidence store."""
    counts = dict(reads=0, read_bytes=0, edits=0, tool_errors=0)
    for line in raw.splitlines():
        try:
            event = json.loads(line)
            if event["type"] != "tool_use":
                continue
            part = event["part"]
            state = part["state"]
            if state["status"] == "error":
                counts["tool_errors"] += 1
            elif state["status"] == "completed":
                if part["tool"] in ("read", "grep", "glob"):
                    counts["reads"] += 1
                    output = state.get("output")
                    if isinstance(output, str):
                        counts["read_bytes"] += len(output.encode("utf-8", "replace"))
                elif part["tool"] in ("edit", "write"):
                    counts["edits"] += 1
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return counts


def transport_summary(raw):
    count=reserved=failures=0
    for line in raw.splitlines():
        try:
            item=json.loads(line)
        except (ValueError,RecursionError):
            continue
        if not isinstance(item,dict):
            continue
        if item.get("status") in ("interrupted","rejected"):
            failures+=1
        tokens=item.get("reserved")
        if type(tokens) is int and 0<tokens<=4096:
            count+=1
            reserved+=tokens
    return dict(calls=count,reserved=reserved,transport_failures=failures)
