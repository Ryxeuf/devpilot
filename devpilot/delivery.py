"""One bounded delivery transition for an authorized Archipel queue entry."""
from contextlib import closing
import json
from pathlib import Path
import re
from . import ci, merger, publication, publisher, registry, review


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


def advance(state, row, stop):
    run_id=row["run_id"]
    if row["status"]!="validated" or not run_id or row["reservation"]!=run_id:
        raise ValueError("delivery reservation mismatch")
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
    return {"status":observation["status"],"run_id":run_id,"remote_writes":False}
