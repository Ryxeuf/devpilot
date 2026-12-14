"""Normalize only the text subset of the OpenCode OpenAI-compatible provider."""
import json
from .inference import MODEL, MAX_REQUEST, unique_object
from .live import request

ALLOWED = {"model","messages","stream","max_tokens","max_completion_tokens",
           "temperature","top_p","stream_options","tools","tool_choice",
           "parallel_tool_calls","frequency_penalty","presence_penalty","stop",
           "seed","user","response_format","reasoning_effort","store"}


def normalize(raw):
    if len(raw)>MAX_REQUEST:
        raise ValueError("request too large")
    obj=json.loads(raw.decode("utf-8"),object_pairs_hook=unique_object)
    if not isinstance(obj,dict):
        raise ValueError("expected object")
    if set(obj)-ALLOWED:
        raise ValueError("unsupported provider fields")
    if obj.get("model")!=MODEL or obj.get("stream") is not True:
        raise ValueError("unsupported model or mode")
    # Optional provider controls are not forwarded, including tools.
    messages=obj.get("messages")
    if not isinstance(messages,list) or not 1<=len(messages)<=16:
        raise ValueError("invalid message count")
    result=[]
    for msg in messages:
        if not isinstance(msg,dict) or set(msg)-{"role","content","name"}:
            raise ValueError("unsupported message fields")
        if msg.get("role") not in ("system","user","assistant"):
            raise ValueError("unsupported message role")
        content=msg.get("content")
        if isinstance(content,list):
            parts=[]
            for part in content:
                if (not isinstance(part,dict) or set(part)!={"type","text"}
                        or part["type"]!="text" or not isinstance(part["text"],str)):
                    raise ValueError("unsupported content part")
                parts.append(part["text"])
            content="".join(parts)
        if not isinstance(content,str):
            raise ValueError("invalid message content")
        result.append({"role":msg["role"],"content":content})
    return request(json.dumps({"model":MODEL,"stream":True,"max_tokens":128,
                               "messages":result},ensure_ascii=True).encode())


def diagnostic(raw):
    """Describe structure, never values, prompts, tool arguments or headers."""
    try:
        obj=json.loads(raw)
    except (ValueError,RecursionError):
        return {"shape":"invalid_json"}
    if not isinstance(obj,dict):
        return {"shape":"not_object"}
    # Only known vocabulary is emitted; arbitrary key names may contain secrets.
    def keys(value, allowed):
        if not isinstance(value,dict):
            return {"type":type(value).__name__}
        return {"known":sorted(set(value)&allowed),"unknown_count":len(set(value)-allowed)}
    out={"fields":keys(obj,ALLOWED),"model_matches":obj.get("model")==MODEL,
         "stream_true":obj.get("stream") is True}
    messages=obj.get("messages")
    if isinstance(messages,list):
        out["message_count"]=len(messages)
        out["messages"]=[]
        for m in messages[:16]:
            d=keys(m,{"role","content","name","tool_calls","tool_call_id","reasoning_content"})
            if isinstance(m,dict):
                role=m.get("role")
                d["role"]=role if role in ("system","user","assistant","tool","developer") else "other"
                c=m.get("content")
                d["content_type"]=type(c).__name__
                if isinstance(c,list):
                    d["parts"]=[keys(p,{"type","text","image_url","cache_control"}) for p in c[:16]]
            out["messages"].append(d)
    return out
