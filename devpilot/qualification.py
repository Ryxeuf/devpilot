"""Opt-in disposable OpenCode benchmark. Never execute generated source."""
import json
from pathlib import Path
import tempfile
import time
import subprocess
from .agent_diagnostics import summarize
from .resources import Monitor
from .budget import Budget
from .candidate import run_agent
from .state_path import state_path


def fixture(task):
    source = "def increment(n):\n    return n - 1\n"
    target = source.replace("-", "+")
    if task == "multiple":
        source += "def double(n):\n    return n * 3\n"
        target += "def double(n):\n    return n * 2\n"
    elif task == "large":
        prefix = "".join(f"# row {i}\n" for i in range(6000))
        source, target = prefix + source, prefix + target
    elif task == "feature":
        source = target
        target += "\ndef square(n):\n    return n * n\n"
    elif task == "long":
        source = "VALUES = []\n"
        target = "VALUES = " + str(list(range(400))) + "\n"
    elif task != "simple":
        raise ValueError("unknown fixture")
    return source, target


def trial(root, task, output):
    budget = Budget(6, 6 * output, 300, output)
    evidence = Path(tempfile.mkdtemp(dir=root, prefix=f"{task}-{output}-"))
    source, target = fixture(task)
    prompt = "In sample.py change only the relevant functions to match this exact suffix:\n"
    prompt += target[-len("def increment(n):\n    return n + 1\n"):] if task == "large" else target
    ticket = dict(allowed_paths=["sample.py"], objective=prompt,
                  acceptance_criteria=["Exact bytes including final newline. Preserve all comments."])
    started = time.monotonic()
    failure = None
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        path = workspace / "sample.py"
        path.write_text(source)
        monitor = Monitor(root)
        monitor.start()
        try:
            run_agent(workspace, evidence, ticket, budget=budget)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            failure = type(exc).__name__
        finally:
            monitor.close()
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != len(target)
                or path.read_bytes() != target.encode() or list(workspace.iterdir()) != [path]):
            failure = failure or "oracle"
    result = dict(task=task, output=output, seconds=round(time.monotonic()-started, 2),
                  passed=failure is None, failure=failure)
    samples, error = monitor.snapshot()
    result.update(samples=len(samples), monitor_error=error)
    for key in ("ram", "swap"):
        result[key] = max((s[key]["used"] for s in samples if s[key]), default=None)
    for key in ("temperature", "used_mib", "utilization"):
        result[key] = max((g[key] for s in samples for g in (s["gpu"] or []) if g[key] is not None), default=None)
    events = evidence / "agent-events.jsonl"
    if events.exists():
        result.update(summarize(events.read_text(errors="replace")))
    diagnostic = evidence / "agent-diagnostic.json"
    if diagnostic.exists():
        result["category"] = json.loads(diagnostic.read_text())["category"]
    metrics = evidence / "metrics.jsonl"
    calls = [json.loads(line) for line in metrics.read_text().splitlines()] if metrics.exists() else []
    result.update(calls=len(calls), reserved=sum(c.get("reserved", 0) for c in calls),
                  first_frames=[c.get("first_frame_seconds") for c in calls],
                  usage=[c.get("usage") or None for c in calls])
    (evidence / "result.json").write_text(json.dumps(result))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=state_path)
    parser.add_argument("task", choices=["simple","multiple","large","feature","long"])
    args = parser.parse_args()
    args.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for output in (1024, 2048, 4096):
        from .admission import reason
        gate = reason(args.root, Budget(6,6*output,300,output))
        if gate:
            raise SystemExit("lab deferred: "+gate)
        result = trial(args.root,args.task,output)
        print(json.dumps(result),flush=True)
        if result.get("category") == "resource_pressure":
            raise SystemExit("lab stopped on memory pressure")
