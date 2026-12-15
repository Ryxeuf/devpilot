"""Bounded observation of persisted worker events; never a control endpoint."""
from datetime import datetime,timezone
import json
import os
import re
import stat

MAX_TAIL=65536
MAX_EVENTS=50
NAMES={"started":"Démarrage","worktree_created":"Worktree créé",
       "attempt_started":"Tentative démarrée","attempt_finished":"Tentative terminée",
       "attempt_aborted":"Tentative interrompue","repair_budget_exhausted":"Budget épuisé",
       "agent_finished":"Agent terminé","simulation_complete":"Simulation terminée",
       "failed":"Échec","retry_context":"Contexte de reprise"}
STATES={"validated","rejected","failed","running","simulated"}

def tail(root,run_id):
    """Fixed path, no symlinks, bounded read; ignore unfinished final records."""
    if not re.fullmatch(r"[a-f0-9]{32}",run_id):
        raise ValueError("invalid run ID")
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in ("runs",run_id):
            nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd)
            fd=nxt
        leaf=os.open("events.jsonl",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(leaf,"rb") as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("invalid event file")
            offset=max(0,info.st_size-MAX_TAIL)
            stream.seek(offset)
            raw=stream.read(MAX_TAIL)
        if offset:
            raw=raw.partition(b"\n")[2]
        return parse_events(raw)
    except FileNotFoundError:
        return []
    finally:
        os.close(fd)

def parse_events(raw):
    result=[]
    for line in raw.split(b"\n")[:-1]:
        try:
            event=json.loads(line)
            name=event["event"]
            at=event["at"]
            if name not in NAMES or not isinstance(at,str) or len(at)>64 or datetime.fromisoformat(at).tzinfo is None:
                continue
            item={"event":name,"at":at}
            attempt=event.get("attempt")
            if type(attempt) is int and 1<=attempt<=3:
                item["attempt"]=attempt
            status=event.get("status")
            if isinstance(status,str) and status in STATES:
                item["status"]=status
            result.append(item)
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    return result[-MAX_EVENTS:]

def observe(root,run_id=None):
    from .dashboard import rows
    if run_id is not None and not re.fullmatch(r"[a-f0-9]{32}",run_id):
        raise ValueError("invalid run ID")
    sql="SELECT id,ticket_id,status,started_at,finished_at FROM runs "
    found=rows(root,"runs.sqlite3","runs",sql+("WHERE id=?" if run_id else "WHERE status='running' ORDER BY started_at DESC LIMIT 10"),(run_id,) if run_id else ())
    if run_id and not found:
        return None
    data=[]
    for run in found:
        events=tail(root,run["id"])
        data.append({"run":run,"events":events})
    return {"observed_at":datetime.now(timezone.utc).isoformat(),"runs":data}

def render(data,run_id=None):
    from .dashboard import page,e,pill,link_run
    path="/live/"+run_id if run_id else "/live"
    body='<h2>Suivi des exécutions</h2><p class="muted">Observations SQLite et événements locaux · actualisation toutes les 5 secondes. Un état running ne garantit pas que le processus est encore actif.</p><p>Observation : '+e(data["observed_at"])+'</p><p><a href="'+e(path)+'">Actualiser maintenant</a> · <a href="/">Quitter le suivi</a></p>'
    for item in data["runs"]:
        run=item["run"]
        body+='<section class="card"><h3>'+e(run["ticket_id"])+'</h3><p>'+link_run(run["id"])+' · '+pill(run["status"])+'</p><p>Début : '+e(run["started_at"])+' · Fin : '+e(run["finished_at"])+'</p><ol class="timeline">'
        for event in item["events"]:
            body+='<li><small>'+e(event["at"])+'</small><p>'+e(NAMES[event["event"]])
            if "attempt" in event:
                body+=' · '+e(event["attempt"])
            if "status" in event:
                body+=' · '+pill(event["status"])
            body+='</p></li>'
        body+='</ol>'
        if not item["events"]:
            body+='<p class="muted">Aucun événement complet disponible.</p>'
        body+='</section>'
    if not data["runs"]:
        body+='<p>Aucun run enregistré en cours.</p>'
    # Refresh only observation pages, never review forms or administrative POST.
    html=page("Suivi",body,"runs")
    if run_id is None or any(x["run"]["status"]=="running" for x in data["runs"]):
        html=html.replace('</head>','<meta http-equiv="refresh" content="5"></head>',1)
    return html
