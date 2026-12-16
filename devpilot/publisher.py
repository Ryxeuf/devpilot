"""Explicit, policy-checked draft publication. Never merge or update main."""
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .publication import approved, _prepare_locked as prepare, ledger, git, _observe_locked as observe
from .lifecycle import protection, remote_main
from .queue import REPO, db_open, fetch_issues, parse_issue

CHECK="m2-navigation"
INTEGRATION=15368
ORIGINS=("https://github.com/"+REPO+".git","https://github.com/"+REPO,
         "git@github.com:"+REPO+".git","ssh://git@github.com/"+REPO+".git")

def gate():
    p=protection()
    if not all(p.get(k) is True for k in ("rulesets_readable","bypass_verified",
               "strict","pull_request_required","deletion_blocked","force_push_blocked")):
        raise ValueError("effective ruleset safeguards not verified")
    # Do not accept a similarly named status from an arbitrary integration.
    checks=p.get("ruleset_checks",[])
    matching=[c for c in checks if c.get("context")==CHECK]
    if not matching or any(c.get("integration_id")!=INTEGRATION for c in matching):
        raise ValueError("required GitHub Actions navigation check not verified")
    return p

def remote_branch(repo,branch):
    ref="refs/heads/"+branch
    raw=git(repo,"ls-remote","--heads","origin",ref)
    if not raw:
        return None
    parts=raw.split()
    if len(parts)!=2 or parts[1]!=ref or not re.fullmatch(r"[a-f0-9]{40}",parts[0]):
        raise ValueError("unexpected remote branch response")
    return parts[0]

def find_pr(branch,commit):
    raw=subprocess.check_output(["gh","pr","list","--repo",REPO,"--state","all",
        "--head",branch,"--limit","100","--json",
        "number,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository"],timeout=60)
    prs=json.loads(raw)
    if not isinstance(prs,list) or len(prs)>=100:
        raise ValueError("incomplete PR lookup")
    if not prs:
        return None
    if len(prs)!=1:
        raise ValueError("ambiguous existing PR")
    p=prs[0]
    if (p["state"]!="OPEN" or p["headRefName"]!=branch or p["headRefOid"]!=commit
            or p["baseRefName"]!="main" or p["isCrossRepository"] is not False
            or type(p["number"]) is not int or p["number"]<1):
        raise ValueError("existing PR conflicts with approved publication")
    return p

def verify_ticket(state,run_id,*,isolation_base=None):
    with closing(db_open(state)) as db, db:
        rows=db.execute("SELECT * FROM queue WHERE run_id=?",(run_id,)).fetchall()
    if len(rows)!=1 or rows[0]["status"]!="validated":
        raise ValueError("validated queue ticket required")
    row=rows[0]
    matches=[parse_issue(issue) for issue in fetch_issues() if issue["number"]==row["number"]]
    if len(matches)!=1 or matches[0][1]!=row["digest"]:
        raise ValueError("remote ticket withdrawn or changed")
    from .auto_admission import guard
    guard(state, dict(row), **({"isolation_base":isolation_base} if isolation_base is not None else {}))
    return row

def verify_commit(repo,commit,base,patch):
    # Rebuild the approved tree, not merely the branch name or its SHA in SQLite.
    if not re.fullmatch(r"[a-f0-9]{40}",commit) or git(repo,"rev-list","--parents","-n","1",commit)!=commit+" "+base:
        raise ValueError("prepared commit ancestry mismatch")
    with tempfile.TemporaryDirectory(prefix="devpilot-verify-") as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/"index"))
        git(repo,"read-tree",base,env=env)
        git(repo,"apply","--cached","-",env=env,input=patch)
        tree=git(repo,"write-tree",env=env)
    if git(repo,"rev-parse",commit+"^{tree}")!=tree:
        raise ValueError("prepared tree differs from approved candidate")

def publish(state,run_id,*,execute=False):
    """Dry run by default; local preparation is explicit even in dry run."""
    root=Path(state)
    with (root/"publication.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another publisher is active") from exc
        row,repo,patch,paths=approved(state,run_id)
        if json.loads(row["ticket_json"]).get("profile")!="local-registry":
            raise ValueError("automated publication requires generic queue profile")
        binding=verify_ticket(state,run_id)
        from .registry import load
        if load(binding["policy_path"],repo,row["base_sha"],json.loads(row["ticket_json"])).digest!=binding["policy_sha256"]:
            raise ValueError("local policy changed since authorization")
        base=row["base_sha"]
        if remote_main()!=base:
            raise ValueError("remote main advanced; revalidation required")
        if git(repo,"remote","get-url","--push","--all","origin").splitlines() not in [[url] for url in ORIGINS]:
            raise ValueError("push destination mismatch")
        gate()
        # Prepare may create a local branch even during dry run; no remote writes.
        p=prepare(state,run_id)
        branch="devpilot/"+run_id
        commit=p["commit_sha"]
        if p["branch"]!=branch or p["base_sha"]!=base or p["status"] not in ("prepared","no_checks","ci_pending","ci_passed","ci_failed"):
            raise ValueError("publication ledger not eligible")
        verify_commit(repo,commit,base,patch)
        existing=remote_branch(repo,branch)
        if existing not in (None,commit):
            raise ValueError("remote branch differs; refusing overwrite")
        pr=find_pr(branch,commit)
        if pr and existing!=commit:
            raise ValueError("PR branch missing or changed")
        if p.get("pr_number") is not None and (not pr or pr["number"]!=p["pr_number"]):
            raise ValueError("publication PR identity mismatch")
        result={"run_id":run_id,"repo":REPO,"base":base,"branch":branch,"commit":commit,
                "status":"dry_run","would_push":existing is None,"would_create_pr":pr is None,
                "pr_number":pr["number"] if pr else None,"merge":False}
        if not execute:
            return result
        def recheck():
            approved(state,run_id)
            verify_ticket(state,run_id)
            if load(binding["policy_path"],repo,base,json.loads(row["ticket_json"])).digest!=binding["policy_sha256"]:
                raise ValueError("local policy changed before publication")
            if remote_main()!=base:
                raise ValueError("remote main advanced before publication")
            gate()
        if existing is None:
            recheck()
            # Creation-only lease; never overwrite a ref even if concurrently created.
            ref="refs/heads/"+branch
            git(repo,"push","--porcelain","--force-with-lease="+ref+":","origin",commit+":"+ref)
        if remote_branch(repo,branch)!=commit:
            raise ValueError("remote commit not confirmed")
        if pr is None:
            recheck()
            pr=find_pr(branch,commit)
            if pr is None:
                subprocess.run(["gh","pr","create","--repo",REPO,"--base","main",
                    "--head",branch,"--draft","--title","DevPilot: "+row["ticket_id"],
                    "--body","Validated local run: "+run_id+"\nCloses #"+str(binding["number"])],
                    check=True,timeout=60,capture_output=True)
                pr=find_pr(branch,commit)
                if pr is None or pr["isDraft"] is not True:
                    raise ValueError("draft PR creation not confirmed; inspect remote before retry")
        return dict(observe(state,run_id,pr["number"]),branch=branch,commit=commit,
                    draft=pr["isDraft"],merge=False)
