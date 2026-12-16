"""Prepare an approved patch locally; observe remote PRs. Never push or merge."""
from contextlib import closing
import hashlib
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from .review import connect
from .queue import REPO, db_open
from .ticket import validate
from .candidate import approved_path, MAX_DIFF

def git(repo,*args,env=None,input=None):
    return subprocess.check_output(["git","-c","core.hooksPath=/dev/null",
        "-c","core.fsmonitor=false","-C",str(repo),*args],env=env,input=input,timeout=60).decode().strip()

def approved(state,run_id):
    if not re.fullmatch(r"[a-f0-9]{32}",run_id):
        raise ValueError("invalid run ID")
    with closing(connect(state)) as db, db:
        row=db.execute("""SELECT r.*,v.decision,v.candidate_sha256 AS approved_digest,
            v.base_sha AS approved_base FROM runs r JOIN reviews v ON r.id=v.run_id
            WHERE r.id=?""",(run_id,)).fetchone()
    if not row or row["status"]!="validated" or row["decision"]!="approved" or row["base_sha"]!=row["approved_base"]:
        raise ValueError("approved validated run required")
    return checked_evidence(state,run_id,row,row["approved_digest"])

def checked_evidence(state,run_id,row,expected_digest):
    root=Path(state)/"runs"/run_id
    patch=(root/"candidate.diff").read_bytes()
    data=json.loads((root/"validation.json").read_text())
    digest=hashlib.sha256(patch).hexdigest()
    if not 0<len(patch)<=MAX_DIFF or digest!=expected_digest or digest!=data.get("candidate_sha256") or data.get("acceptance_verified") is not True:
        raise ValueError("approval evidence mismatch")
    ticket=validate(json.loads(row["ticket_json"]))
    if ticket.get("profile")=="local-registry":
        # The generic publication path is deliberately limited to queue-authorized runs.
        with closing(db_open(state)) as db, db:
            bindings=db.execute("SELECT * FROM queue WHERE run_id=?",(run_id,)).fetchall()
        if len(bindings)!=1:
            raise ValueError("unique generic queue binding required")
        binding=bindings[0]
        if (binding["status"] not in ("validated","done") or binding["reservation"]!=run_id
                or binding["repo"]!=row["repo"] or binding["base"]!=row["base_sha"]
                or not binding["policy_path"] or not isinstance(binding["policy_sha256"],str)
                or not re.fullmatch(r"[a-f0-9]{64}",binding["policy_sha256"])
                or data.get("policy_sha256")!=binding["policy_sha256"]
                or data.get("validation_profile")!="local-registry"
                or data.get("status")!="validated" or data.get("checks_executed") is not True):
            raise ValueError("generic authorization evidence mismatch")
        if (hashlib.sha256(binding["payload"].encode()).hexdigest()!=binding["digest"]
                or json.loads(binding["payload"])["ticket"]!=ticket):
            raise ValueError("generic ticket digest mismatch")
        checks=data.get("check_results")
        expected=set(ticket["targeted_checks"]+ticket["global_checks"])
        if (not isinstance(checks,list) or len(checks)!=len(expected)
                or any(not isinstance(c,dict) or not isinstance(c.get("id"),str)
                       or c.get("passed") is not True for c in checks)
                or {c["id"] for c in checks}!=expected):
            raise ValueError("generic check evidence mismatch")
    paths=data.get("changed_paths")
    if not isinstance(paths,list) or not paths or any(p not in ticket["allowed_paths"] or not approved_path(p) for p in paths):
        raise ValueError("invalid approved path scope")
    repo=Path(row["repo"]).resolve(strict=True)
    if Path(git(repo,"rev-parse","--show-toplevel")).resolve()!=repo:
        raise ValueError("repository root mismatch")
    if git(repo,"remote","get-url","origin") not in ("https://github.com/"+REPO+".git","https://github.com/"+REPO,"git@github.com:"+REPO+".git","ssh://git@github.com/"+REPO+".git"):
        raise ValueError("origin is not the approved Archipel repository")
    return dict(row),repo,patch,paths

def ledger(state):
    db=sqlite3.connect(Path(state)/"runs.sqlite3")
    db.row_factory=sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS publications (
        run_id TEXT PRIMARY KEY, branch TEXT NOT NULL, commit_sha TEXT NOT NULL,
        base_sha TEXT NOT NULL, pr_number INTEGER UNIQUE, status TEXT NOT NULL,
        observation TEXT)""")
    return db

def prepare(state,run_id):
    with (Path(state)/"publication.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _prepare_locked(state,run_id)

def _prepare_locked(state,run_id):
    row,repo,patch,paths=approved(state,run_id)
    base=row["base_sha"]
    branch="devpilot/"+run_id
    with closing(ledger(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
        if old:
            if git(repo,"rev-parse","refs/heads/"+branch)!=old["commit_sha"]:
                raise ValueError("prepared branch changed")
            return dict(old)
        # Temporary index only; neither source checkout nor retained worktree is edited.
        with tempfile.TemporaryDirectory(prefix="devpilot-publish-") as tmp:
            env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/"index"))
            git(repo,"read-tree",base,env=env)
            git(repo,"apply","--cached","--check","-",env=env,input=patch)
            git(repo,"apply","--cached","-",env=env,input=patch)
            changed=git(repo,"diff","--cached","--name-only",base,env=env).splitlines()
            if sorted(changed)!=sorted(paths):
                raise ValueError("patch scope differs from approved evidence")
            summary=git(repo,"diff","--cached","--name-status","--no-renames",base,env=env)
            if any(not line.startswith("M\t") for line in summary.splitlines()):
                raise ValueError("only modifications to existing files allowed")
            if git(repo,"diff","--cached","--summary",base,env=env):
                raise ValueError("mode or structural changes forbidden")
            tree=git(repo,"write-tree",env=env)
            commit=git(repo,"commit-tree",tree,"-p",base,"-m","DevPilot: "+row["ticket_id"],env=env)
        git(repo,"update-ref","refs/heads/"+branch,commit,"0"*len(commit))
        db.execute("INSERT INTO publications VALUES(?,?,?,?,NULL,'prepared',NULL)",(run_id,branch,commit,base))
    return {"run_id":run_id,"branch":branch,"commit_sha":commit,"base_sha":base,"status":"prepared","push":False}

def classify(pr):
    if pr.get("state")=="MERGED":
        return "merged"
    if pr.get("state")=="CLOSED":
        return "closed"
    if pr.get("state")!="OPEN":
        raise ValueError("unexpected PR state")
    checks=pr.get("statusCheckRollup") or []
    if not checks:
        return "no_checks"
    states=[(c.get("status"),c.get("conclusion"),c.get("state")) for c in checks]
    if any(b in ("FAILURE","CANCELLED","TIMED_OUT","ACTION_REQUIRED","STARTUP_FAILURE","STALE") or c in ("FAILURE","ERROR") for a,b,c in states):
        return "ci_failed"
    if all((a=="COMPLETED" and b=="SUCCESS") or c=="SUCCESS" for a,b,c in states):
        return "ci_passed"
    return "ci_pending"

def observe(state,run_id,number):
    with (Path(state)/"publication.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _observe_locked(state,run_id,number)

def _observe_locked(state,run_id,number):
    if type(number) is not int or number<1:
        raise ValueError("positive PR number required")
    row,repo,patch,paths=approved(state,run_id)
    with closing(ledger(state)) as db, db:
        p=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
        if not p or (p["pr_number"] is not None and p["pr_number"]!=number):
            raise ValueError("prepared run or PR mismatch")
        raw=subprocess.check_output(["gh","pr","view",str(number),"--repo",REPO,"--json",
            "number,url,state,headRefName,headRefOid,baseRefName,isCrossRepository,statusCheckRollup,mergeCommit"],timeout=60)
        pr=json.loads(raw)
        if pr["number"]!=number or pr["headRefName"]!=p["branch"] or pr["headRefOid"]!=p["commit_sha"] or pr["baseRefName"]!="main" or pr["isCrossRepository"] is not False:
            raise ValueError("remote PR does not match approved commit")
        status=classify(pr)
        db.execute("UPDATE publications SET pr_number=?,status=?,observation=? WHERE run_id=?",
                   (number,status,json.dumps(pr),run_id))
    # Merged evidence is observational only: dependencies remain blocked until a separate policy is accepted.
    return {"run_id":run_id,"pr_number":number,"status":status,"url":pr["url"],"checks":pr["statusCheckRollup"]}
