"""Read-only recovery of stale candidates, under the publication lock."""
from contextlib import closing
import fcntl
import json
from pathlib import Path
import re
import subprocess
from . import publication, publisher, queue, review, ci, merger, registry


def snapshot(repo, branch):
    ref = publisher.remote_branch(repo, branch)
    raw = subprocess.check_output(["gh","pr","list","--repo",queue.REPO,
        "--state","all","--head",branch,"--limit","100","--json","number"],timeout=60)
    prs = json.loads(raw)
    if not isinstance(prs,list) or len(prs)>1:
        raise ValueError("ambiguous partial publication")
    number = prs[0]["number"] if prs else None
    if number is not None and (type(number) is not int or number<1):
        raise ValueError("invalid PR identity")
    return ref, number


def tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS prepublication_isolation (run_id TEXT PRIMARY KEY, evidence TEXT NOT NULL)")


def recover(state, binding, stop):
    run = binding["run_id"]
    if not re.fullmatch("[a-f0-9]{32}",run):
        raise ValueError("invalid reservation")
    with (Path(state)/"publication.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(publication.ledger(state)) as db:
            p=db.execute("SELECT * FROM publications WHERE run_id=?",(run,)).fetchone()
        if p and p["pr_number"] is not None:
            with closing(publication.ledger(state)) as db,db:
                tables(db)
                saved=db.execute("SELECT evidence FROM prepublication_isolation WHERE run_id=?",(run,)).fetchone()
            if not saved:
                return None
        base=publisher.remote_main()
        if not re.fullmatch("[a-f0-9]{40}",base):
            raise ValueError("invalid remote base")
        if base==binding["base"] or stop.is_set():
            return None
        with closing(review.connect(state)) as db:
            row=db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
            prior=db.execute("SELECT * FROM reviews WHERE run_id=?",(run,)).fetchone()
        if not row or row["status"]!="validated" or not row["finished_at"] or row["base_sha"]!=binding["base"]:
            raise ValueError("invalid stale candidate")
        if prior and prior["decision"]!="approved":
            raise ValueError("rejected candidate")
        data=json.loads((Path(state)/"runs"/run/"validation.json").read_text())
        if data.get("diff_check") is not True:
            raise ValueError("diff verification missing")
        _,repo,patch,_=publication.approved(state,run) if prior else publication.checked_evidence(state,run,row,data["candidate_sha256"])
        verified=publisher.verify_ticket(state,run,isolation_base=base)
        if registry.load(verified["policy_path"],repo,row["base_sha"],json.loads(row["ticket_json"])).digest!=verified["policy_sha256"]:
            raise ValueError("policy changed")
        branch="devpilot/"+run
        ref,number=snapshot(repo,branch)
        if p:
            if p["branch"]!=branch or p["base_sha"]!=row["base_sha"]:
                raise ValueError("ledger mismatch")
            publisher.verify_commit(repo,p["commit_sha"],p["base_sha"],patch)
            if ref not in (None,p["commit_sha"]):
                raise ValueError("remote branch mismatch")
        elif ref or number:
            raise ValueError("unregistered remote publication")
        pr=None
        if p and p["pr_number"] is not None and number!=p["pr_number"]:
            raise ValueError("persisted partial PR identity changed")
        if number:
            pr=ci.api("pulls/"+str(number))
            merger.identity(pr,dict(p,pr_number=number))
            if pr.get("merged") is not False or pr.get("state") not in ("open","closed"):
                raise ValueError("partial PR merged or uncertain")
        if snapshot(repo,branch)!=(ref,number) or publisher.remote_main()!=base:
            raise ValueError("remote state changed during recovery")
        if stop.is_set():
            return None
        evidence=dict(run_id=run,repo=str(repo),branch=branch,ref=ref,pr_number=number,
                      base=binding["base"],remote_base=base,pr=pr)
        with queue.queue_lock(state):
            with closing(queue.db_open(state)) as q, q:
                q.execute("BEGIN IMMEDIATE")
                current=q.execute("SELECT * FROM queue WHERE number=?",(binding["number"],)).fetchone()
                if not current or dict(current)!=dict(binding) or current["reservation"]!=run or current["status"]!="validated":
                    raise ValueError("queue binding changed")
                with closing(publication.ledger(state)) as db,db:
                    tables(db)
                    db.execute("INSERT INTO prepublication_isolation VALUES(?,?) ON CONFLICT(run_id) DO UPDATE SET evidence=excluded.evidence",(run,json.dumps(evidence)))
                    if number:
                        db.execute("UPDATE publications SET pr_number=?,observation=? WHERE run_id=?",(number,json.dumps(pr),run))
                q.execute("UPDATE queue SET status='delivery_isolated',error='stale_base before publication' WHERE number=?",(binding["number"],))
        return dict(status="delivery_isolated",run_id=run,remote_writes=False)


def audit(state, runs):
    with closing(publication.ledger(state)) as db,db:
        tables(db)
        entries=[json.loads(r["evidence"]) for r in db.execute("SELECT evidence FROM prepublication_isolation") if json.loads(r["evidence"])["run_id"] in runs]
    results=[]
    for e in entries:
        ref,number=snapshot(e["repo"],e["branch"])
        if (ref,number)!=(e["ref"],e["pr_number"]):
            raise ValueError("isolated partial publication changed")
        if number:
            pr=ci.api("pulls/"+str(number))
            from .requalification import archived
            if e["run_id"] in archived(state) and (pr.get("state")!="closed" or pr.get("merged") is not False):
                raise ValueError("retired partial PR reopened or merged")
            if pr!=e["pr"]:
                # Mutable metadata is intentionally not trusted as identity.
                merger.identity(pr,dict(pr_number=number,branch=e["branch"],commit_sha=e["pr"]["head"]["sha"]))
            if pr.get("merged") is not False:
                raise ValueError("isolated partial PR merged or uncertain")
        results.append(dict(run_id=e["run_id"],pr_number=number,status="isolated_partial"))
    return results
