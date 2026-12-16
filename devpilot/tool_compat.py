"""Bounded OpenCode tool protocol for disposable fixtures only."""
import json
from .opencode_compat import ALLOWED
from .inference import MODEL, MAX_REQUEST, unique_object

READ = frozenset(("read","glob","grep"))
WRITE = READ | {"edit","write"}


def text_content(value):
    if isinstance(value,str):
        return value
    if isinstance(value,list) and all(isinstance(p,dict) and set(p)=={"type","text"}
            and p["type"]=="text" and isinstance(p["text"],str) for p in value):
        return "".join(p["text"] for p in value)
    raise ValueError("unsupported text content")


def arguments(value):
    if not isinstance(value,str) or len(value)>65536:
        raise ValueError("invalid arguments")
    obj=json.loads(value,object_pairs_hook=unique_object)
    if not isinstance(obj,dict):
        raise ValueError("arguments must be object")
    return obj


def normalize_tools(raw, allowed, budget=None):
    from .budget import Budget
    budget = budget or Budget()
    if len(raw)>MAX_REQUEST:
        raise ValueError("body too large")
    obj=json.loads(raw,object_pairs_hook=unique_object)
    if not isinstance(obj,dict) or set(obj)-ALLOWED or obj.get("model")!=MODEL or obj.get("stream") is not True:
        raise ValueError("invalid provider request")
    tools=obj.get("tools",[])
    if not isinstance(tools,list) or len(tools)>64:
        raise ValueError("invalid tools")
    approved={}
    for t in tools:
        if not isinstance(t,dict) or t.get("type")!="function" or not isinstance(t.get("function"),dict):
            raise ValueError("invalid tool declaration")
        f=t["function"]
        name=f.get("name")
        if not isinstance(name,str):
            raise ValueError("invalid tool name")
        if name not in allowed:
            continue
        if name in approved or not isinstance(f.get("parameters"),dict):
            raise ValueError("invalid schema")
        approved[name]={"type":"function","function":{"name":name,
                         "description":str(f.get("description",""))[:16000],"parameters":f["parameters"]}}
    messages=obj.get("messages")
    if not isinstance(messages,list) or not 1<=len(messages)<=128:
        raise ValueError("invalid history")
    clean=[]
    pending=set()
    seen=set()
    for m in messages:
        if not isinstance(m,dict):
            raise ValueError("invalid message")
        role=m.get("role")
        if role=="tool":
            ident=m.get("tool_call_id")
            if not isinstance(ident,str) or ident not in pending:
                raise ValueError("unexpected tool result")
            pending.remove(ident)
            clean.append({"role":"tool","tool_call_id":ident,"content":text_content(m.get("content"))})
            continue
        if pending or role not in ("system","user","assistant"):
            raise ValueError("invalid history order")
        if role=="assistant" and m.get("tool_calls"):
            calls=m["tool_calls"]
            if not isinstance(calls,list) or len(calls)>8:
                raise ValueError("invalid calls")
            out=[]
            for c in calls:
                if not isinstance(c,dict) or c.get("type")!="function" or not isinstance(c.get("function"),dict):
                    raise ValueError("invalid call")
                ident=c.get("id")
                f=c["function"]
                if not isinstance(ident,str) or not 1<=len(ident)<=128 or ident in seen or f.get("name") not in allowed:
                    raise ValueError("forbidden call")
                arguments(f.get("arguments"))
                seen.add(ident)
                pending.add(ident)
                out.append({"id":ident,"type":"function","function":{"name":f["name"],"arguments":f["arguments"]}})
            clean.append({"role":role,"content":text_content(m["content"]) if m.get("content") is not None else None,"tool_calls":out})
        else:
            clean.append({"role":role,"content":text_content(m.get("content"))})
    if pending:
        raise ValueError("missing tool results")
    result={"model":MODEL,"stream":True,"max_tokens":budget.output,"messages":clean}
    if approved:
        result["tools"]=list(approved.values())
    if len(json.dumps(result,ensure_ascii=True).encode())>MAX_REQUEST:
        raise ValueError("normalized body too large")
    return result


class ToolFrames:
    """Hold tool deltas until fully validated; text frames may stream immediately."""
    def __init__(self,obj):
        self.obj=obj
        self.names={t["function"]["name"] for t in obj.get("tools",[])}
        self.done=self.finished=False
        self.usage={}
        self.calls={}
        self.held=[]
        self.held_size=0

    def accept(self,value):
        if self.done:
            raise ValueError("after DONE")
        if value==b"[DONE]":
            if not self.finished:
                raise ValueError("missing finish")
            self.done=True
            return b"data: [DONE]\n\n"
        x=json.loads(value,object_pairs_hook=unique_object)
        if not isinstance(x,dict) or not isinstance(x.get("choices"),list):
            raise ValueError("invalid frame")
        out={"object":"chat.completion.chunk","model":MODEL,"choices":[]}
        for key in ("id","created"):
            if isinstance(x.get(key),(str,int)):
                out[key]=x[key]
        if x.get("usage") is not None:
            if not isinstance(x["usage"],dict):
                raise ValueError("invalid usage")
            self.usage={k:v for k,v in x["usage"].items() if k in ("prompt_tokens","completion_tokens","total_tokens") and type(v) is int and v>=0}
            if self.usage.get("completion_tokens",0)>self.obj["max_tokens"]:
                raise ValueError("token limit")
            out["usage"]=self.usage
        choices=x["choices"]
        if not choices:
            if not self.finished or "usage" not in out:
                raise ValueError("unexpected empty choices")
        else:
            if self.finished or len(choices)!=1 or not isinstance(choices[0],dict):
                raise ValueError("invalid choices")
            c=choices[0]
            d=c.get("delta")
            if c.get("index")!=0 or not isinstance(d,dict) or set(d)-{"role","content","tool_calls"}:
                raise ValueError("invalid delta")
            if d.get("role","assistant")!="assistant" or (d.get("content") is not None and not isinstance(d["content"],str)):
                raise ValueError("invalid content")
            if "tool_calls" in d:
                if not isinstance(d["tool_calls"],list) or not 1<=len(d["tool_calls"])<=8:
                    raise ValueError("invalid tool deltas")
                for t in d["tool_calls"]:
                    if not isinstance(t,dict) or set(t)-{"index","id","type","function"} or type(t.get("index")) is not int or not 0<=t["index"]<8 or t.get("type","function")!="function":
                        raise ValueError("invalid tool delta")
                    a=self.calls.setdefault(t["index"],{"id":"","name":"","arguments":""})
                    if "id" in t:
                        if not isinstance(t["id"],str) or not 1<=len(t["id"])<=128 or (a["id"] and a["id"]!=t["id"]):
                            raise ValueError("invalid tool id")
                        a["id"]=t["id"]
                    f=t.get("function",{})
                    if not isinstance(f,dict) or set(f)-{"name","arguments"}:
                        raise ValueError("invalid function")
                    for key in ("name","arguments"):
                        if not isinstance(f.get(key,""),str):
                            raise ValueError("invalid fragment")
                        a[key]+=f.get(key,"")
                    if len(a["arguments"])>65536 or not any(n.startswith(a["name"]) for n in self.names):
                        raise ValueError("forbidden tool")
            reason=c.get("finish_reason")
            if reason not in (None,"stop","length","tool_calls"):
                raise ValueError("invalid finish")
            if reason is not None:
                if self.calls:
                    if reason!="tool_calls" or len({a["id"] for a in self.calls.values()})!=len(self.calls):
                        raise ValueError("invalid finish")
                    for a in self.calls.values():
                        if not a["id"] or a["name"] not in self.names:
                            raise ValueError("incomplete tool")
                        arguments(a["arguments"])
                elif reason=="tool_calls":
                    raise ValueError("missing tools")
                self.finished=True
            out["choices"]=[{"index":0,"delta":d,"finish_reason":reason}]
        frame=("data: "+json.dumps(out,ensure_ascii=True)+"\n\n").encode()
        if self.calls and not self.done:
            self.held.append(frame)
            self.held_size+=len(frame)
            if self.held_size>512*1024:
                raise ValueError("tool buffer too large")
            return b""
        return frame

    def final_frames(self):
        return b"".join(self.held)
