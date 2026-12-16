"""Generate a locally reviewed policy for the prepared PERF-01 qualification.

Explicit repository/base required. No network, no execution, no authorization.
Print policy to stdout; save privately outside the target repository.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

PREFIX="archipel-m2/multiplayer/"
FILES=("navigation.cjs","sailing.js","crew.js","play.html","ocean.py","passage.py",
       "server.py","test_spawn.cjs","test_motion.cjs","test_client.cjs","test_atlas.py",
       "test_positions.py","test_navigation_http.py","test_atlas_requests.py",
       "test_course_guard.py","test_m2_regressions.py","test_crew_orders.py","test_perf_probe.cjs","test_perf_probe.py")
SPECS={"perf-probe":("test_perf_probe.py",120),"crew-orders":("test_crew_orders.py",60),"atlas-requests":("test_atlas_requests.py",60),
       "m2-course-guard":("test_course_guard.py",60),"m2-regressions":("test_m2_regressions.py",120)}
QUALIFIED_BASE="40451993c0de0fde125d9d42871b535c6f30f673"

def policy(repo,base):
    repo=Path(repo).resolve(strict=True)
    if base!=QUALIFIED_BASE:
        raise ValueError("base differs from the negatively qualified PERF-01 preparation")
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],text=True,timeout=30).strip()
    if Path(git("rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("repository root required")
    if git("rev-parse","--verify",base+"^{commit}")!=base:
        raise ValueError("base does not identify a commit")
    if git("rev-parse","refs/remotes/origin/main")!=base:
        raise ValueError("fetch origin and pin exact origin/main")
    files=[PREFIX+x for x in FILES]+["docs/PROJECT_STATUS.md"]
    for path in files:
        row=git("ls-tree",base,"--",path)
        if not row.startswith("100644 blob ") and not row.startswith("100755 blob "):
            raise ValueError("missing regular file: "+path)
    return {"version":1,"repo":str(repo),"base":base,"files":files,
            "editable":[PREFIX+"play.html","docs/PROJECT_STATUS.md"],
            "checks":{k:{"runtime":"python3","script":PREFIX+v[0],"timeout":v[1]} for k,v in SPECS.items()},
            "required":list(SPECS),"repair":{"max_attempts":2,"assertion_checks":["perf-probe"]}}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",required=True,type=Path)
    p.add_argument("--base",required=True)
    args=p.parse_args()
    print(json.dumps(policy(args.repo,args.base),indent=2))

if __name__=="__main__":
    main()
