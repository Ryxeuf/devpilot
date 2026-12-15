"""Pinned maintainer recipe; never infer or publish. Run from DevPilot root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from devpilot.candidate import manifest, copy_workspace
from devpilot.registry import load
from devpilot.worker import git

BASE="6a6fcb2b815c7f416b6d30e8723706d7f47a7401"
PREFIX="archipel-m2/multiplayer/"
FILES=[PREFIX+n for n in ("navigation.cjs","sailing.js","crew.js","play.html",
    "ocean.py","passage.py","server.py","test_spawn.cjs","test_motion.cjs",
    "test_client.cjs","test_atlas.py","test_positions.py","test_navigation_http.py",
    "test_course_guard.py","test_m2_regressions.py","test_atlas_requests.py")]+["docs/PROJECT_STATUS.md"]
EDITABLE=[PREFIX+"navigation.cjs","docs/PROJECT_STATUS.md"]
CHECKS={"atlas-requests":{"runtime":"python3","script":PREFIX+"test_atlas_requests.py","timeout":90},
        "m2-course-guard":{"runtime":"python3","script":PREFIX+"test_course_guard.py","timeout":90},
        "m2-regressions":{"runtime":"python3","script":PREFIX+"test_m2_regressions.py","timeout":120}}
TICKET={"profile":"local-registry","allowed_paths":EDITABLE,
        "targeted_checks":["atlas-requests"],"global_checks":["m2-course-guard","m2-regressions"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--policy",type=Path,required=True)
    parser.add_argument("--evidence-root",type=Path,required=True)
    args=parser.parse_args()
    repo=args.repo.resolve(strict=True)
    if Path(git(repo,"rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("repository root required")
    if git(repo,"rev-parse","HEAD")!=BASE or git(repo,"rev-parse","origin/main")!=BASE:
        raise ValueError("checkout and origin/main must match the pinned atlas preparation")
    if git(repo,"status","--porcelain=v1","--untracked-files=all"):
        raise ValueError("clean checkout required")
    if git(repo,"remote","get-url","origin") not in ("https://github.com/Ryxeuf/archipel.git",
            "https://github.com/Ryxeuf/archipel","git@github.com:Ryxeuf/archipel.git",
            "ssh://git@github.com/Ryxeuf/archipel.git"):
        raise ValueError("unexpected origin")
    target=args.policy.absolute()
    evidence_root=args.evidence_root.resolve()
    if target.resolve().is_relative_to(repo) or evidence_root.is_relative_to(repo):
        raise ValueError("policy and evidence must be outside target repository")
    if target.is_symlink():
        raise ValueError("policy symlink forbidden")
    evidence_root.mkdir(parents=True,mode=0o700,exist_ok=True)
    evidence=Path(tempfile.mkdtemp(prefix="baseline-",dir=evidence_root))
    print("Evidence:",evidence,flush=True)
    raw=(json.dumps({"version":1,"repo":str(repo),"base":BASE,
        "files":FILES,"editable":EDITABLE,"checks":CHECKS,"required":list(CHECKS)},
        indent=2,sort_keys=True)+"\n").encode()
    with tempfile.TemporaryDirectory(prefix="devpilot-b03-") as directory:
        root=Path(directory)
        policy_path=root/"policy.json"
        policy_path.write_bytes(raw)
        policy=load(policy_path,repo,BASE,TICKET)
        worktree=root/"worktree"
        git(repo,"worktree","add","--detach","--",str(worktree),BASE)
        try:
            workspace=root/"workspace"
            copy_workspace(worktree,workspace,policy.projection(manifest(worktree,skip_git=True)))
            result=policy.validate(TICKET,worktree,workspace,{},evidence)
        finally:
            git(repo,"worktree","remove","--force","--",str(worktree))
    print(json.dumps(result,indent=2))
    results={item["id"]:item["passed"] for item in result["check_results"]}
    guard_log=(evidence/"check-atlas-requests.log").read_text(errors="replace")
    print("Guard:",guard_log[-2000:])
    print("Regressions:",(evidence/"check-m2-regressions.log").read_text(errors="replace")[-3000:])
    if (results!={"atlas-requests":False,"m2-course-guard":True,"m2-regressions":True}
            or "AssertionError: ('malformed'," not in guard_log):
        raise ValueError("unexpected baseline: do not authorize or run the ticket")
    if git(repo,"rev-parse","HEAD")!=BASE or git(repo,"status","--porcelain=v1","--untracked-files=all"):
        raise ValueError("source checkout changed")
    target.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if target.exists():
        if load(target,repo,BASE,TICKET).digest!=hashlib.sha256(raw).hexdigest():
            raise ValueError("existing policy differs; select a fresh path")
    else:
        with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as stream:
            stream.write(raw)
    print("Policy:",target)
    print("Policy SHA256:",policy.digest)
    print("ATLAS REQUESTS BASELINE SUCCESS")

if __name__=="__main__":
    main()
