"""Explicit guarded merge of an already approved, published generic run."""
from contextlib import closing
import fcntl
import json
from pathlib import Path
import re
import subprocess
from .publication import approved, ledger
from .publisher import verify_ticket, verify_commit
from .registry import load
from .lifecycle import _reconcile_locked as reconcile, remote_main
from .ci import api, inspect
from .queue import REPO

def identity(pr,p):
    head=pr["head"]
    base=pr["base"]
    if (pr["number"]!=p["pr_number"] or head["sha"]!=p["commit_sha"]
            or head["ref"]!=p["branch"] or head["repo"]["full_name"]!=REPO
            or base["repo"]["full_name"]!=REPO or base["ref"]!="main"):
        raise ValueError("remote PR identity mismatch")

def merge(state,run_id,*,execute=False):
    """Dry run by default. No bypass, auto-merge scheduling or branch deletion."""
    with (Path(state)/"publication.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another publication operation active") from exc
        row,repo,patch,paths=approved(state,run_id)
        ticket=json.loads(row["ticket_json"])
        if ticket.get("profile")!="local-registry":
            raise ValueError("merge requires approved generic queue run")
        with closing(ledger(state)) as db,db:
            p=db.execute("SELECT * FROM publications WHERE run_id=?",(run_id,)).fetchone()
        if (not p or type(p["pr_number"]) is not int or p["pr_number"]<1
                or p["branch"]!="devpilot/"+run_id or p["base_sha"]!=row["base_sha"]
                or not re.fullmatch(r"[a-f0-9]{40}",p["commit_sha"])):
            raise ValueError("published run identity required")
        p=dict(p)
        number=p["pr_number"]
        commit=p["commit_sha"]
        base=p["base_sha"]
        verify_commit(repo,commit,base,patch)
        pr=api("pulls/"+str(number))
        identity(pr,p)
        result={"run_id":run_id,"pr_number":number,"commit":commit,"base":base,
                "remote_writes":False,"would_merge":False}
        if pr.get("merged") is True:
            if execute:
                from .merge_intent import require
                require(state,p)
                rec=reconcile(state,run_id,number)
                if rec["status"]!="merged" or rec.get("queue_done") is not True:
                    raise ValueError("merged PR reconciliation not confirmed")
                return dict(result,**{"status":"already_merged","queue_done":True,"merge_commit":rec["merge_commit"]})
            return dict(result,status="already_merged")
        if pr.get("state")!="open":
            raise ValueError("PR is not open")
        def gate():
            current,_,_,_=approved(state,run_id)
            if current["approved_digest"]!=row["approved_digest"]:
                raise ValueError("approval changed")
            binding=verify_ticket(state,run_id)
            if load(binding["policy_path"],repo,base,ticket).digest!=binding["policy_sha256"]:
                raise ValueError("local policy changed")
            ci=inspect(state,run_id)
            if ci["status"]!="passed" or ci["commit"]!=commit or ci["pr_number"]!=number:
                raise ValueError("fresh required CI not passed: "+ci["status"])
            current_pr=api("pulls/"+str(number))
            identity(current_pr,p)
            if (current_pr.get("state")!="open" or current_pr.get("merged") is not False
                    or current_pr.get("mergeable") is not True
                    or current_pr["base"]["sha"]!=base or remote_main()!=base):
                raise ValueError("PR not mergeable or base advanced")
            if type(current_pr.get("draft")) is not bool:
                raise ValueError("draft status unknown")
            return current_pr
        pr=gate()
        result.update(status="dry_run",would_merge=True,would_mark_ready=pr["draft"])
        if not execute:
            return result
        if pr["draft"]:
            subprocess.run(["gh","pr","ready",str(number),"--repo",REPO],
                           check=True,timeout=60,capture_output=True)
        pr=gate()
        if pr["draft"] or pr.get("mergeable_state")!="clean":
            raise ValueError("PR not ready or GitHub merge state not clean")
        # Expected head is enforced by GitHub at merge time. Strict required
        # checks are enforced server-side. No administrative bypass or --auto.
        from .merge_intent import record
        record(state,p)
        subprocess.run(["gh","pr","merge",str(number),"--repo",REPO,"--merge",
                        "--match-head-commit",commit],check=True,timeout=60,capture_output=True)
        rec=reconcile(state,run_id,number)
        if rec["status"]!="merged" or rec.get("queue_done") is not True:
            raise ValueError("merge not confirmed; inspect remote before retry")
        return dict(result,status="merged",remote_writes=True,would_merge=False,
                    queue_done=True,merge_commit=rec["merge_commit"])
