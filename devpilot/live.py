"""Progressive SSE laboratory, with a single inert tool and bounded transport."""
import json
import os
import selectors
import subprocess
import sys
import time

from .inference import unique_object, MAX_REQUEST, MODEL
from .streaming import MAX_WIRE, Session

TOOL = {"type":"function","function":{"name":"lab_echo","description":"Echo a string",
        "parameters":{"type":"object","properties":{"text":{"type":"string"}},
                      "required":["text"],"additionalProperties":False}}}


def request(raw):
    if len(raw) > MAX_REQUEST:
        raise ValueError("body too large")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(obj, dict) or set(obj) - {"model","messages","stream","max_tokens","tools"}:
        raise ValueError("invalid fields")
    if obj.get("model") != MODEL or obj.get("stream") is not True:
        raise ValueError("invalid model or mode")
    n = obj.get("max_tokens")
    if type(n) is not int or not 1 <= n <= 256:
        raise ValueError("invalid token limit")
    if "tools" in obj and obj["tools"] != [TOOL]:
        raise ValueError("only lab_echo is supported")
    messages = obj.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 16:
        raise ValueError("invalid messages")
    pending = None
    for m in messages:
        if not isinstance(m, dict):
            raise ValueError("invalid message")
        role = m.get("role")
        if pending is not None:
            if set(m) != {"role","tool_call_id","content"} or role != "tool" or m["tool_call_id"] != pending or not isinstance(m["content"], str):
                raise ValueError("invalid tool result")
            pending = None
        elif role == "assistant" and "tool_calls" in m:
            if obj.get("tools") != [TOOL] or set(m) != {"role","content","tool_calls"} or m["content"] not in (None, ""):
                raise ValueError("invalid tool history")
            calls = m["tool_calls"]
            if not isinstance(calls, list) or len(calls) != 1:
                raise ValueError("invalid calls")
            call = calls[0]
            if not isinstance(call, dict) or set(call) != {"id","type","function"} or call["type"] != "function":
                raise ValueError("invalid call")
            if not isinstance(call["id"], str) or not 1 <= len(call["id"]) <= 128:
                raise ValueError("invalid id")
            validate_function(call["function"])
            pending = call["id"]
        elif role not in ("system","user","assistant") or set(m) != {"role","content"} or not isinstance(m["content"], str):
            raise ValueError("invalid text message")
    if pending is not None:
        raise ValueError("missing tool result")
    return obj


def validate_function(fn):
    if not isinstance(fn, dict) or set(fn) != {"name","arguments"} or fn["name"] != "lab_echo" or not isinstance(fn["arguments"], str):
        raise ValueError("invalid function")
    args = json.loads(fn["arguments"], object_pairs_hook=unique_object)
    if not isinstance(args, dict) or set(args) != {"text"} or not isinstance(args["text"], str) or len(args["text"]) > 1024:
        raise ValueError("invalid arguments")


class Frames:
    def __init__(self, obj):
        self.obj = obj
        self.finished = False
        self.done = False
        self.name = ""
        self.arguments = ""
        self.call_id = ""
        self.tool_seen = False
        self.usage = {}

    def accept(self, value):
        if self.done:
            raise ValueError("after DONE")
        if value == b"[DONE]":
            if not self.finished:
                raise ValueError("missing finish")
            self.done = True
            return b"data: [DONE]\n\n"
        x = json.loads(value.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(x, dict) or not isinstance(x.get("choices"), list):
            raise ValueError("invalid chunk")
        choices = x["choices"]
        usage = x.get("usage")
        clean = {"object":"chat.completion.chunk","model":MODEL,"choices":[]}
        for key in ("id","created"):
            if isinstance(x.get(key), (str,int)):
                clean[key] = x[key]
        if usage is not None:
            if not isinstance(usage, dict):
                raise ValueError("invalid usage")
            self.usage = {k:v for k,v in usage.items() if k in ("prompt_tokens","completion_tokens","total_tokens") and type(v) is int and v >= 0}
            if self.usage.get("completion_tokens",0) > self.obj["max_tokens"]:
                raise ValueError("token limit exceeded")
            clean["usage"] = self.usage
        if not choices:
            if not self.finished or usage is None:
                raise ValueError("unexpected empty choices")
        else:
            if self.finished or len(choices) != 1:
                raise ValueError("invalid choices")
            c = choices[0]
            if not isinstance(c, dict) or c.get("index") != 0:
                raise ValueError("invalid choice")
            d = c.get("delta")
            if not isinstance(d, dict) or set(d) - {"role","content","tool_calls"}:
                raise ValueError("invalid delta")
            if d.get("role","assistant") != "assistant" or (d.get("content") is not None and not isinstance(d["content"],str)):
                raise ValueError("invalid text")
            if "tool_calls" in d:
                if self.obj.get("tools") != [TOOL] or not isinstance(d["tool_calls"],list) or len(d["tool_calls"]) != 1:
                    raise ValueError("unexpected tool")
                t = d["tool_calls"][0]
                if not isinstance(t,dict) or set(t)-{"index","id","type","function"} or t.get("index") != 0 or t.get("type","function") != "function":
                    raise ValueError("invalid tool fragment")
                fn = t.get("function",{})
                if not isinstance(fn,dict) or set(fn)-{"name","arguments"}:
                    raise ValueError("invalid function fragment")
                for key in ("name","arguments"):
                    if not isinstance(fn.get(key,""),str):
                        raise ValueError("invalid function string")
                if "id" in t:
                    if not isinstance(t["id"],str) or not t["id"] or len(t["id"]) > 128 or (self.call_id and self.call_id != t["id"]):
                        raise ValueError("invalid call id")
                    self.call_id = t["id"]
                self.name += fn.get("name","")
                self.arguments += fn.get("arguments","")
                self.tool_seen = True
                if not "lab_echo".startswith(self.name) or len(self.arguments) > 8192:
                    raise ValueError("invalid tool accumulation")
            reason = c.get("finish_reason")
            if reason not in (None,"stop","length","tool_calls"):
                raise ValueError("invalid finish")
            if reason is not None:
                if self.tool_seen:
                    if reason != "tool_calls" or not self.call_id:
                        raise ValueError("incomplete tool call")
                    validate_function({"name":self.name,"arguments":self.arguments})
                elif reason == "tool_calls":
                    raise ValueError("missing tool call")
                self.finished = True
            clean["choices"] = [{"index":0,"delta":d,"finish_reason":reason}]
        return ("data: "+json.dumps(clean,ensure_ascii=True)+"\n\n").encode()


_HELPER = """
import http.client, sys
conn = http.client.HTTPConnection('127.0.0.1', int(sys.argv[1]), timeout=300)
try:
    conn.request('POST','/v1/chat/completions',sys.stdin.buffer.read(),
                 {'Content-Type':'application/json','Accept':'text/event-stream'})
    res=conn.getresponse()
    if res.status != 200 or res.getheader('Content-Type','').split(';')[0].strip() != 'text/event-stream':
        raise ValueError('invalid upstream')
    while True:
        data=res.read1(8192)
        if not data:
            break
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
finally:
    conn.close()
"""


def progressive(obj, port, timeout, emit, metrics, frame_factory=Frames):
    """Emit validated frames as available. Withhold DONE until clean upstream EOF."""
    start = time.monotonic()
    deadline = start + timeout
    state = frame_factory(obj)
    buf = b""
    total = sent = 0
    first = None
    # Temporary input file avoids blocking on a full stdin pipe.
    import tempfile
    with tempfile.TemporaryFile() as body:
        body.write(json.dumps(obj,ensure_ascii=True).encode())
        body.seek(0)
        proc = subprocess.Popen([sys.executable,"-I","-c",_HELPER,str(port)],
                                stdin=body,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                close_fds=True)
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while True:
                    remain = deadline-time.monotonic()
                    if remain <= 0 or not sel.select(remain):
                        raise TimeoutError("upstream deadline")
                    chunk = os.read(proc.stdout.fileno(),8192)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_WIRE:
                        raise ValueError("wire limit")
                    buf += chunk
                    while b"\n" in buf:
                        line,buf=buf.split(b"\n",1)
                        line=line.rstrip(b"\r")
                        if not line:
                            continue
                        if not line.startswith(b"data: "):
                            raise ValueError("invalid SSE line")
                        frame=state.accept(line[6:])
                        sent += len(frame)
                        if sent > MAX_WIRE:
                            raise ValueError("projected wire limit")
                        if not state.done and frame:
                            if first is None:
                                first=time.monotonic()-start
                            emit(frame,deadline)
            if buf.strip() or not state.done or proc.wait(timeout=max(.001,deadline-time.monotonic())) != 0:
                raise ValueError("incomplete upstream")
            if hasattr(state,"final_frames"):
                final=state.final_frames()
                if final:
                    if first is None:
                        first=time.monotonic()-start
                    emit(final,deadline)
            emit(b"data: [DONE]\n\n",deadline)
            metrics.update(first_frame_seconds=first, elapsed_seconds=time.monotonic()-start,
                           upstream_bytes=total, usage=state.usage, status="complete")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            if "status" not in metrics:
                metrics.update(status="interrupted",elapsed_seconds=time.monotonic()-start,
                               upstream_bytes=total,first_frame_seconds=first)
