"""Normalize the text-only subset of the OpenCode OpenAI-compatible provider."""
import json
from .inference import MODEL, MAX_REQUEST, unique_object
from .live import request


def normalize(raw):
    if len(raw)>MAX_REQUEST:
        raise ValueError("request too large")
    obj=json.loads(raw.decode("utf-8"),object_pairs_hook=unique_object)
    if not isinstance(obj,dict) or set(obj)-{"model","messages","stream","max_tokens",
        "max_completion_tokens","temperature","top_p","stream_options","tools","tool_choice"}:
        raise ValueError("unsupported provider fields")
    if obj.get("model")!=MODEL or obj.get("stream") is not True:
        raise ValueError("unsupported model or mode")
    # OpenCode may advertise tools despite deny permissions. Never forward them.
    # This is deliberately a text-only compatibility probe.
    messages=obj.get("messages")
    clean={"model":MODEL,"stream":True,"max_tokens":128,"messages":messages}
    return request(json.dumps(clean,ensure_ascii=True).encode())
