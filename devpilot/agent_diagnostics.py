"""Classify bounded OpenCode events without replaying agent output."""
import json

def classify(raw,exit_code,verified):
    reason=None
    textual_tool=False
    for line in raw.splitlines():
        try:
            event=json.loads(line)
        except ValueError:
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
