"""Strict non-streaming inference rehearsal, not an agent-facing API."""
import json
import subprocess
import sys
import time

from .relay import MODEL

MAX_REQUEST = 512 * 1024
MAX_TOKENS = 4096
MAX_RESPONSE = 256 * 1024
DEADLINE = 300


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def validate_request(raw):
    if len(raw) > MAX_REQUEST:
        raise ValueError("request too large")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(obj, dict) or set(obj) != {"model", "messages", "stream", "max_tokens"}:
        raise ValueError("unexpected fields")
    if obj["model"] != MODEL or obj["stream"] is not False:
        raise ValueError("model or streaming forbidden")
    n = obj["max_tokens"]
    if type(n) is not int or not 1 <= n <= MAX_TOKENS:
        raise ValueError("invalid token limit")
    messages = obj["messages"]
    if not isinstance(messages, list) or not 1 <= len(messages) <= 64:
        raise ValueError("invalid messages")
    for message in messages:
        if (not isinstance(message, dict) or set(message) != {"role", "content"}
                or message["role"] not in ("system", "user", "assistant")
                or not isinstance(message["content"], str)):
            raise ValueError("invalid message")
    return obj


# The helper has no client-controlled destination, headers or command options.
# A subprocess timeout bounds the entire upstream transaction, including reads.
_HELPER = """
import http.client, sys
conn = http.client.HTTPConnection('127.0.0.1', int(sys.argv[1]), timeout=300)
try:
    conn.request('POST', '/v1/chat/completions', body=sys.stdin.buffer.read(),
                 headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
    response = conn.getresponse()
    if response.status != 200:
        raise ValueError('upstream status')
    data = response.read(262145)
    if len(data) > 262144:
        raise ValueError('response too large')
    sys.stdout.buffer.write(data)
finally:
    conn.close()
"""


def infer(obj, port=11434, timeout=DEADLINE):
    started = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-I", "-c", _HELPER, str(port)],
        input=json.dumps(obj, ensure_ascii=True).encode(),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=timeout, check=True, close_fds=True,
    )
    data = json.loads(result.stdout)
    choices = data["choices"]
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError("invalid choices")
    choice = choices[0]
    message = choice["message"]
    if message.get("role") != "assistant" or not isinstance(message.get("content"), str):
        raise ValueError("invalid assistant response")
    if message.get("tool_calls") or message.get("function_call"):
        raise ValueError("tools forbidden")
    if choice.get("finish_reason") not in ("stop", "length"):
        raise ValueError("unexpected finish reason")
    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    counts = {k: v for k, v in usage.items()
              if k in ("prompt_tokens", "completion_tokens", "total_tokens")
              and type(v) is int and v >= 0}
    if counts.get("completion_tokens", 0) > obj["max_tokens"]:
        raise ValueError("upstream exceeded token limit")
    return {"model": MODEL, "choices": [{"message": {"role": "assistant", "content": message["content"]},
            "finish_reason": choice["finish_reason"]}], "usage": counts,
            "elapsed_seconds": round(time.monotonic() - started, 3)}
