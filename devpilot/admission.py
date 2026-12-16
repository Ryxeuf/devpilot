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
    if host["swap"] and (host["swap"]["percent"] or 0) >= 85:
        return "swap_pressure"
    if shutil.disk_usage(state).free < 8 * 1024**3:
        return "low_disk"
    if device["temperature"] >= 80:
        return "gpu_temperature"
    if device["utilization"] >= 90:
        return "gpu_busy"
    return None
