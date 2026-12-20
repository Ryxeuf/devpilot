"""Conservative admission for sequential local NVIDIA jobs, before reservation."""
from pathlib import Path
import shutil
from .resources import memory, read, gpu


def reason(state, budget):
    host = memory(read(Path("/proc/meminfo")))
    device = (gpu() or [{}])[0]
    if not host["ram"] or device.get("temperature") is None or device.get("utilization") is None:
        return "missing_telemetry"
    required = 10 if budget.output >= 4096 or budget.calls > 16 else 8
    if host["ram"]["available"] < required * 1024**3:
        return "low_memory"
    if host["swap"] and (host["swap"]["percent"] or 0) >= 55:
        return "swap_pressure"
    if (pressure() or 0) >= 2:
        return "memory_stall"
    if shutil.disk_usage(state).free < 8 * 1024**3:
        return "low_disk"
    if device["temperature"] >= 80:
        return "gpu_temperature"
    if device["utilization"] >= 90:
        return "gpu_busy"
    return None


def pressure(path=Path("/proc/pressure/memory")):
    """Fraction of wall time for which all runnable tasks stalled on memory."""
    from .resources import number
    for line in read(path).splitlines():
        if line.startswith("full "):
            for field in line.split():
                if field.startswith("avg10="):
                    return number(field[6:])
    return None


_UNSET = object()


def runtime_limit(psi=_UNSET, host=None):
    if host is None:
        host = memory(read(Path("/proc/meminfo")))
    if not host["ram"] or host["ram"]["available"] < 4 * 1024**3:
        return "low_memory"
    if host["swap"] and (host["swap"]["percent"] or 0) >= 60:
        return "swap_pressure"
    if ((pressure() if psi is _UNSET else psi) or 0) >= 5:
        return "memory_stall"
    return None


def wait_agent(proc, timeout, evidence, quota_refused=None, *, lab=False):
    import json
    import subprocess
    import time
    from .adaptive import active
    next_gpu = 0
    streak = 0
    end = time.monotonic() + timeout
    while True:
        remaining = end - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("OpenCode", timeout)
        try:
            code=proc.wait(timeout=min(2, remaining))
        except subprocess.TimeoutExpired:
            psi = pressure()
            host = memory(read(Path("/proc/meminfo")))
            cause = runtime_limit(psi, host)
            if active.get() or lab:
                if host.get("ram") and host["ram"]["available"] < 6*1024**3:
                    cause = "low_memory"
                if time.monotonic() >= next_gpu:
                    next_gpu = time.monotonic()+10
                    device = (gpu() or [{}])[0]
                    if (device.get("temperature") or 0)>=82:
                        cause = "gpu_temperature"
            streak = streak + 1 if cause == "memory_stall" else 0
            with (evidence/"memory.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(dict(ts=time.time(), psi_full_avg10=psi,
                                          ram=host["ram"], swap=host["swap"],
                                          streak=streak, reason=cause))+"\n")
            if streak and streak < 3 and (psi or 0) < 20:
                cause = None
            if cause:
                (evidence/"agent-diagnostic.json").write_text(json.dumps(
                    dict(category="resource_pressure",reason=cause,verified_edit=False)))
                raise ValueError("agent stopped on resource pressure: "+cause)
            code=None
        if quota_refused is not None and quota_refused.is_set():
            (evidence/"agent-diagnostic.json").write_text(json.dumps(
                dict(category="budget_exhausted",verified_edit=False)))
            raise ValueError("relay refused additional inference: budget exhausted")
        if code is not None:
            return code
