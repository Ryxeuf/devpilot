"""Read-only remote reconciliation; no automatic push, merge or issue mutation."""
from contextlib import closing
import fcntl
from pathlib import Path
import json
import re
import subprocess
from .publication import approved, ledger, git, _observe_locked as observe
from .queue import REPO, db_open

def remote_main():
    value=subprocess.check_output(["gh","api","repos/"+REPO+"/git/ref/heads/main","--jq",".object.sha"],timeout=30).decode().strip()
    if not re.fullmatch(r"[a-f0-9]{40}",value):
        raise ValueError("invalid remote main SHA")
    return value

def plan(state,run_id):
    row,repo,patch,paths=approved(state,run_id)
    with closing(ledger(state)) as db, db:
        p=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
    if not p or p["status"]!="prepared":
        raise ValueError("prepared unpublished run required")
    branch="devpilot/"+run_id
    if p["branch"]!=branch or git(repo,"rev-parse","refs/heads/"+branch)!=p["commit_sha"]:
        raise ValueError("prepared branch changed")
    if row["base_sha"]!=p["base_sha"] or remote_main()!=p["base_sha"]:
        raise ValueError("remote main advanced; new validation and approval required")
    if git(repo,"remote","get-url","--push","origin") not in ("https://github.com/"+REPO+".git","https://github.com/"+REPO,"git@github.com:"+REPO+".git","ssh://git@github.com/"+REPO+".git"):
        raise ValueError("push destination mismatch")
    policy=protection()
    return {"run_id":run_id,"repo":str(repo),"base":p["base_sha"],"branch":branch,
            "commit":p["commit_sha"],"policy":policy,"automatic_publication":False,
            "manual_push_argv":["git","-C",str(repo),"push","origin",p["commit_sha"]+":refs/heads/"+branch],
            "manual_pr_argv":["gh","pr","create","--repo",REPO,"--base","main","--head",branch,
                              "--draft","--title","DevPilot: "+row["ticket_id"],
                              "--body","Approved local run: "+run_id]}

def reconcile(state,run_id,number):
    with (Path(state)/"publication.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _reconcile_locked(state,run_id,number)

def _reconcile_locked(state,run_id,number):
    result=observe(state,run_id,number)
    if result["status"]!="merged":
        return dict(result,queue_done=False)
    with closing(ledger(state)) as db, db:
        p=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
        pr=json.loads(p["observation"])
    from .merge_intent import require
    require(state,dict(p))
    merge=(pr.get("mergeCommit") or {}).get("oid")
    if not isinstance(merge,str) or not re.fullmatch(r"[a-f0-9]{40}",merge):
        raise ValueError("missing merge commit evidence")
    # Check that GitHub currently considers the merged commit an ancestor of main.
    main=remote_main()
    comparison=json.loads(subprocess.check_output(["gh","api","repos/"+REPO+"/compare/"+merge+"..."+main],timeout=30))
    if comparison.get("status") not in ("ahead","identical") or (comparison.get("merge_base_commit") or {}).get("sha")!=merge:
        raise ValueError("merge commit not confirmed on current main")
    with closing(db_open(state)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows=db.execute("SELECT number,status,base FROM queue WHERE run_id=?",(run_id,)).fetchall()
        if not rows:
            return dict(result,queue_done=False,reason="no queue association")
        if len(rows)!=1 or rows[0]["status"] not in ("validated","done") or rows[0]["base"]!=p["base_sha"]:
            raise ValueError("queue association inconsistent")
        db.execute("UPDATE queue SET status='done' WHERE number=?",(rows[0]["number"],))
    return dict(result,queue_done=True,issue=rows[0]["number"],merge_commit=merge)

def protection():
    """Read-only diagnostic of effective rules; never authorizes publication."""
    def read(path):
        return json.loads(subprocess.check_output(
            ["gh","api","repos/"+REPO+"/"+path],timeout=30,stderr=subprocess.PIPE))
    errors=(subprocess.SubprocessError,OSError,ValueError,KeyError,AttributeError,TypeError)
    result={"readable":False,"strict":False,"required_checks":[],"enforce_admins":False,
            "rulesets_readable":False,"rulesets":[],"bypass_verified":False,
            "pull_request_required":False,"automatic_publication":False}
    try:
        classic=read("branches/main/protection")
        checks=classic.get("required_status_checks") or {}
        result.update(readable=True,strict=checks.get("strict") is True,
            required_checks=sorted(set(checks.get("contexts",[])+[c["context"] for c in checks.get("checks",[])])),
            enforce_admins=(classic.get("enforce_admins") or {}).get("enabled") is True)
    except errors:
        pass
    try:
        rules=read("rules/branches/main")
        if not isinstance(rules,list) or any(not isinstance(rule,dict) for rule in rules):
            raise ValueError("invalid effective rules")
        ids=sorted({rule["ruleset_id"] for rule in rules})
        if any(type(i) is not int or i<1 for i in ids):
            raise ValueError("invalid ruleset identity")
        details=[]
        for i in ids:
            detail=read("rulesets/"+str(i))
            if detail.get("id")!=i or detail.get("enforcement")!="active":
                raise ValueError("ruleset identity or enforcement mismatch")
            details.append({"id":i,"name":detail.get("name"),
                "bypass_known":isinstance(detail.get("bypass_actors"),list),
                "bypass_actors":detail.get("bypass_actors")})
        required=[rule["parameters"] for rule in rules if rule["type"]=="required_status_checks"]
        contexts={c["context"] for params in required for c in params["required_status_checks"]}
        result.update(rulesets_readable=True,rulesets=details,
            required_checks=sorted(set(result["required_checks"])|contexts),
            strict=result["strict"] or any(params.get("strict_required_status_checks_policy") is True for params in required),
            pull_request_required=any(rule["type"]=="pull_request" for rule in rules),
            bypass_verified=bool(details) and all(x["bypass_known"] and not x["bypass_actors"] for x in details),
            ruleset_checks=[c for params in required for c in params["required_status_checks"]],
            deletion_blocked=any(rule["type"]=="deletion" for rule in rules),
            force_push_blocked=any(rule["type"]=="non_fast_forward" for rule in rules))
    except errors:
        pass
    return result
