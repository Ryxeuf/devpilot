"""Opt-in SSE transport rehearsal. No tool execution; trusted lab client only."""
import json
import subprocess
import sys
import time

from .inference import validate_request, MAX_REQUEST, MAX_TOKENS, unique_object

MAX_WIRE = 512 * 1024
MAX_CALLS = 2
TOKEN_BUDGET = 256
SESSION_SECONDS = 660

_HELPER = """
import http.client, sys
conn = http.client.HTTPConnection('127.0.0.1', int(sys.argv[1]), timeout=300)
try:
    conn.request('POST', '/v1/chat/completions', sys.stdin.buffer.read(),
                 {'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    res = conn.getresponse()
    if res.status != 200 or res.getheader('Content-Type', '').split(';')[0].strip() != 'text/event-stream':
        raise ValueError('invalid upstream status or content type')
    data = res.read(524289)
    if len(data) > 524288:
        raise ValueError('stream too large')
    sys.stdout.buffer.write(data)
finally:
    conn.close()
"""


def validate_stream_request(raw):
    if len(raw) > MAX_REQUEST:
        raise ValueError("request too large")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(obj, dict) or obj.get("stream") is not True:
        raise ValueError("stream required")
    # Reuse the previously accepted strict text-only contract.
    obj["stream"] = False
    checked = validate_request(json.dumps(obj, ensure_ascii=True).encode())
    checked["stream"] = True
    return checked


def validate_sse(raw, max_tokens):
    """Validate a bounded, complete text stream before releasing it to the client."""
    if len(raw) > MAX_WIRE:
        raise ValueError("stream too large")
    frames = []
    done = False
    finish = False
    for event in raw.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
        if not event.strip():
            continue
        if done:
            raise ValueError("data after DONE")
        lines = event.splitlines()
        if len(lines) != 1 or not lines[0].startswith("data: "):
            raise ValueError("unsupported SSE frame")
        value = lines[0][6:]
        if value == "[DONE]":
            if not finish:
                raise ValueError("missing finish")
            done = True
            frames.append(b"data: [DONE]\n\n")
            continue
        obj = json.loads(value, object_pairs_hook=unique_object)
        if not isinstance(obj, dict) or not isinstance(obj.get("choices"), list):
            raise ValueError("invalid chunk")
        choices = obj["choices"]
        usage = obj.get("usage")
        if usage is not None:
            if not isinstance(usage, dict):
                raise ValueError("invalid usage")
            count = usage.get("completion_tokens")
            if type(count) is not int or not 0 <= count <= max_tokens:
                raise ValueError("invalid completion count")
        if choices:
            if finish or len(choices) != 1:
                raise ValueError("invalid choices")
            choice = choices[0]
            if not isinstance(choice, dict) or choice.get("index") != 0:
                raise ValueError("invalid choice")
            delta = choice.get("delta")
            if not isinstance(delta, dict) or set(delta) - {"role", "content"}:
                raise ValueError("unsupported delta")
            if delta.get("role", "assistant") != "assistant":
                raise ValueError("invalid role")
            if "content" in delta and delta["content"] is not None and not isinstance(delta["content"], str):
                raise ValueError("invalid content")
            reason = choice.get("finish_reason")
            if reason not in (None, "stop", "length"):
                raise ValueError("unsupported finish reason")
            finish = reason is not None
            clean_choices = [{"index": 0, "delta": delta, "finish_reason": reason}]
        else:
            if not finish or usage is None:
                raise ValueError("unexpected empty choices")
            clean_choices = []
        clean = {"object": "chat.completion.chunk", "choices": clean_choices}
        for key in ("id", "model"):
            if isinstance(obj.get(key), str):
                clean[key] = obj[key][:256]
        if type(obj.get("created")) is int:
            clean["created"] = obj["created"]
        if usage is not None:
            clean["usage"] = {k: v for k, v in usage.items() if k in
                ("prompt_tokens", "completion_tokens", "total_tokens") and type(v) is int and v >= 0}
        frames.append(("data: " + json.dumps(clean, ensure_ascii=True) + "\n\n").encode())
    if not done:
        raise ValueError("incomplete stream")
    result = b"".join(frames)
    if len(result) > MAX_WIRE:
        raise ValueError("projected stream too large")
    return result


def stream(obj, port=11434, timeout=300):
    start = time.monotonic()
    proc = subprocess.run([sys.executable, "-I", "-c", _HELPER, str(port)],
                          input=json.dumps(obj, ensure_ascii=True).encode(),
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout, check=True, close_fds=True)
    return validate_sse(proc.stdout, obj["max_tokens"]), round(time.monotonic() - start, 3)


class Session:
    def __init__(self, max_calls=MAX_CALLS, token_budget=TOKEN_BUDGET, seconds=SESSION_SECONDS):
        self.max_calls=max_calls
        self.token_budget=token_budget
        self.attempt_call_limit = max_calls
        self.attempt_token_limit = token_budget
        self.refusal = ()
        self.calls = 0
        self.reserved = 0
        self.deadline = time.monotonic() + seconds

    def partition(self, attempt, limit, percent):
        """Absolute ceilings; unused capacity rolls forward, never backward."""
        if not 1 <= attempt <= limit or not 1 <= percent <= 75:
            raise ValueError("invalid budget partition")
        remaining = limit-attempt
        self.attempt_call_limit = self.max_calls - (self.max_calls*percent*remaining + 100*(limit-1)-1)//(100*(limit-1)) if remaining else self.max_calls
        self.attempt_token_limit = self.token_budget - (self.token_budget*percent*remaining + 100*(limit-1)-1)//(100*(limit-1)) if remaining else self.token_budget

    def reserve(self, tokens):
        if type(tokens) is not int or tokens <= 0:
            raise ValueError("invalid token reservation")
        remaining = self.deadline - time.monotonic()
        self.refusal = tuple(name for name, exhausted in (
            ("deadline", remaining <= 0),
            ("calls", self.calls >= self.max_calls),
            ("tokens", self.reserved + tokens > self.token_budget),
            ("attempt_calls", self.calls >= self.attempt_call_limit),
            ("attempt_tokens", self.reserved + tokens > self.attempt_token_limit),
        ) if exhausted)
        if self.refusal:
            return None
        self.calls += 1
        self.reserved += tokens
        return min(300, remaining)
