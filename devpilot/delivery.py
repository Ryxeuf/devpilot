"""One bounded delivery transition for an authorized Archipel queue entry."""
from contextlib import closing
import json
from pathlib import Path
import re
from . import ci, merger, publication, publisher, registry, review, queue


def approve(state, run_id):
    if not re.fullmatch("[0-9a-f]{32}",run_id):
        raise ValueError("invalid delivery reservation")
    with closing(review.connect(state)) as db:
        row=db.execute("SELECT * FROM runs WHERE id=?",(run_id,)).fetchone()
        prior=db.execute("SELECT decision FROM reviews WHERE run_id=?",(run_id,)).fetchone()
    if not row or row["status"]!="validated" or not row["finished_at"]:
        raise ValueError("only terminal validated candidates can be delivered")
    if prior and prior["decision"]!="approved":
        raise ValueError("existing rejection blocks delivery")
    ticket=json.loads(row["ticket_json"])
    if ticket.get("profile")!="local-registry" or ticket["id"]!=row["ticket_id"]:
        raise ValueError("automatic delivery requires a registry ticket")
    if prior:
        publication.approved(state,run_id)
        return
    binding=publisher.verify_ticket(state,run_id)
    policy=registry.load(binding["policy_path"],row["repo"],row["base_sha"],ticket)
    if policy.digest!=binding["policy_sha256"] or publisher.remote_main()!=row["base_sha"]:
        raise ValueError("authorization or base changed")
    result=json.loads((Path(state)/"runs"/run_id/"validation.json").read_text())
    if not isinstance(result,dict) or result.get("diff_check") is not True:
        raise ValueError("diff verification missing")
    digest=result.get("candidate_sha256")
    publication.checked_evidence(state,run_id,row,digest)
    ci.required_checks()
    review.decide(state,run_id,digest,"approved","Automated local policy verification "+policy.digest)


def isolate_failed(state, row, observation):
    return isolate_terminal(state, row, observation, allow_obsolete=False)


def isolate_terminal(state, row, observation, *, allow_obsolete=True):
    """Persist a verified terminal delivery observation without remote writes."""
    status=observation.get("status")
    obsolete=allow_obsolete and status in ("stale_base","closed")
    checks=observation.get("checks", [])
    if not obsolete and (status!="failed" or not checks
            or not any(c.get("category")=="failed" and c.get("conclusion")=="failure" for c in checks)
            or any(c.get("category") not in ("passed","failed") for c in checks)):
        return False
    run=row["run_id"]
    with queue.queue_lock(state), closing(publication.ledger(state)) as pub:
        p=pub.execute("SELECT * FROM publications WHERE run_id=?", (run,)).fetchone()
        saved=pub.execute("SELECT * FROM ci_observations WHERE run_id=?", (run,)).fetchone()
        if (not p or not saved or observation.get("run_id")!=run
                or observation.get("pr_number")!=p["pr_number"]
                or observation.get("commit")!=p["commit_sha"]
                or p["branch"]!="devpilot/"+run or p["base_sha"]!=row["base"]
                or saved["status"]!=status or saved["pr_number"]!=p["pr_number"]
                or saved["commit_sha"]!=p["commit_sha"]
                or json.loads(saved["snapshot"])!=observation):
            raise ValueError("CI isolation identity mismatch")
        with closing(queue.db_open(state)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT * FROM queue WHERE number=?", (row["number"],)).fetchone()
            if (not current or any(current[k]!=row[k] for k in
                    ("digest","base","repo","run_id","reservation","policy_path","policy_sha256"))
                    or current["reservation"]!=run):
                raise ValueError("CI isolation reservation mismatch")
            if current["status"]=="delivery_isolated":
                return True
            if current["status"]!="validated":
                raise ValueError("CI isolation requires validated queue entry")
            db.execute("UPDATE queue SET status='delivery_isolated',error=? WHERE number=?",
                       ("Delivery "+status+"; isolated PR #"+str(p["pr_number"]),row["number"]))
    return True


def advance(state, row, stop):
    run_id=row["run_id"]
    if row["status"]!="validated" or not run_id or row["reservation"]!=run_id:
        raise ValueError("delivery reservation mismatch")
    # Legacy boundary fixtures without a queue base are not production bindings.
    if "base" in row and not stop.is_set():
        from .prepublication import recover
        recovered=recover(state,row,stop)
        if recovered is not None:
            return recovered
    approve(state,run_id)
    with closing(publication.ledger(state)) as db:
        entry=db.execute("SELECT pr_number FROM publications WHERE run_id=?",(run_id,)).fetchone()
    if stop.is_set():
        return {"status":"stopping","remote_writes":False}
    if not entry or entry["pr_number"] is None:
        result=publisher.publish(state,run_id,execute=True)
        return {"status":"published","run_id":run_id,"pr_number":result["pr_number"],"remote_writes":True}
    observation=ci.inspect(state,run_id)
    if observation["status"] in ("passed","merged") and not stop.is_set():
        return merger.merge(state,run_id,execute=True)
    if not stop.is_set() and isolate_terminal(state,row,observation):
        return {"status":"delivery_isolated","run_id":run_id,"remote_writes":False}
    return {"status":observation["status"],"run_id":run_id,"remote_writes":False}
