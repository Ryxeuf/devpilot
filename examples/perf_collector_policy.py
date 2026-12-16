"""Maintainer-reviewed scope for the inactive PERF-01A module."""
import json
from pathlib import Path
import subprocess
from perf_probe_policy import FILES, PREFIX, SPECS

BASE = "368e7f7a6a44726c3c22606bc0a373ad546cd864"


def policy(repo):
    repo = repo.resolve(strict=True)
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],text=True,timeout=20).strip()
    if git("rev-parse","--show-toplevel") != str(repo) or git("rev-parse","origin/main") != BASE:
        raise ValueError("unexpected repository root or base")
    files = [PREFIX + f for f in FILES if "perf_probe" not in f]
    files += [PREFIX + f for f in ("perf-probe.js","test_perf_collector.cjs","test_perf_collector.py")]
    files += ["docs/specs/MVP-PERF-01-SPLIT.md"]
    for path in files:
        if not git("ls-tree",BASE,"--",path).startswith(("100644 blob ","100755 blob ")):
            raise ValueError("expected regular file")
    checks = {name:dict(runtime="python3",script=PREFIX+file,timeout=timeout)
              for name,(file,timeout) in SPECS.items() if name!="perf-probe"}
    checks["collector"]=dict(runtime="python3",script=PREFIX+"test_perf_collector.py",timeout=30)
    return dict(version=1,repo=str(repo),base=BASE,files=files,
                editable=[PREFIX+"perf-probe.js","docs/specs/MVP-PERF-01-SPLIT.md"],
                checks=checks,required=list(checks),
                repair=dict(max_attempts=2,assertion_checks=["collector"]))


if __name__=="__main__":
    import sys
    print(json.dumps(policy(Path(sys.argv[1])),indent=2))
