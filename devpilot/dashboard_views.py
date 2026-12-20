"""Read-only bounded dashboard views; no changes to execution or authorization."""
from collections import Counter
from datetime import datetime
import json
import re
from urllib.parse import parse_qs

GROUPS=(("À traiter",("pending","ready","observed")),
        ("En cours",("running",)),("À examiner",("validated",)),
        ("Terminés",("done",)),("À surveiller",("rejected","failed","withdrawn","delivery_isolated")))

def filters(query):
    if len(query)>1024:
        raise ValueError("query too long")
    values=parse_qs(query,keep_blank_values=True,max_num_fields=4)
    if set(values)-{"q","status","priority"} or any(len(v)!=1 for v in values.values()):
        raise ValueError("invalid filters")
    q=values.get("q",[""])[0].strip()
    status=values.get("status",[""])[0]
    priority=values.get("priority",[""])[0]
    allowed={s for _,states in GROUPS for s in states}
    if len(q)>120 or status not in allowed|{""} or (priority and (not re.fullmatch(r"[0-9]{1,3}",priority) or int(priority)>100)):
        raise ValueError("invalid filter value")
    return {"q":q,"status":status,"priority":priority}

def ticket_name(row):
    try:
        ticket=json.loads(row.get("payload") or "{}")["ticket"]
        return str(ticket["id"])[:160],str(ticket["objective"])[:300]
    except (ValueError,TypeError,KeyError):
        return "",""

def select(rows,f):
    result=[]
    for row in rows:
        ident,objective=ticket_name(row)
        text=(" "+str(row["number"])+" #"+str(row["number"])+" "+ident+" "+objective).casefold()
        if f["q"].casefold() not in text or (f["status"] and row["status"]!=f["status"]):
            continue
        if f["priority"] and row["priority"]<int(f["priority"]):
            continue
        result.append(dict(row,ticket_id=ident,objective=objective))
    return result

def board(rows,f,slug="archipel"):
    from .dashboard import e,pill,link_run
    selected=select(rows,f)
    path="/projects/"+slug
    options='<option value="">Tous les statuts</option>'+''.join('<option value="'+e(s)+'"'+(' selected' if f["status"]==s else '')+'>'+e(s)+'</option>' for _,states in GROUPS for s in states)
    body='<h2 id="backlog">Kanban</h2><form class="filters" method="get" action="'+e(path)+'"><label>Recherche<input name="q" maxlength="120" value="'+e(f["q"])+'"></label><label>Statut<select name="status">'+options+'</select></label><label>Priorité minimale<input type="number" min="0" max="100" name="priority" value="'+e(f["priority"])+'"></label><button type="submit">Filtrer</button><a href="'+e(path)+'">Réinitialiser</a></form>'
    body+='<p class="muted">'+str(len(selected))+' / '+str(len(rows))+' tickets chargés (200 maximum). Lecture seule, déplacement automatique selon le statut enregistré.</p>'
    counts = {status: sum(r["status"] == status for r in selected)
              for status in ("done", "rejected", "failed")}
    total = sum(counts.values())
    if total:
        rate = 100 * counts["done"] / total
        summary = (f'Livrés {counts["done"]}/{total} ({rate:.0f} %) · '
                   f'Rejetés {counts["rejected"]} · Échecs {counts["failed"]}')
        body += '<p>' + summary + '</p>'
    body += '<div class="kanban">'
    groups=list(GROUPS)+[("Autres",tuple(sorted({r["status"] for r in selected}-{s for _,states in GROUPS for s in states})))]
    for label,states in groups:
        if not states:
            continue
        items=[r for r in selected if r["status"] in states]
        body+='<details class="lane"'+(' open' if items else '')+'><summary><strong>'+e(label)+'</strong> <small>'+str(len(items))+'</small></summary>'
        for row in items:
            body+='<article class="ticket"><small>#'+e(row["number"])+' · Priorité '+e(row["priority"])+'</small><p><strong>'+e(row["ticket_id"] or "Ticket "+str(row["number"]))+'</strong></p><p>'+e(row["objective"])+'</p>'+pill(row["status"])
            if row.get("adaptive"):
                plan=row["adaptive"]
                body+='<p>DA11 · '+e(plan["status"])+' · <a href="/resource-history">Ressources</a></p>'
                if "level" in plan:
                    from .adaptive import LEVELS
                    level=plan["level"]
                    calls,tokens,seconds,_=LEVELS[level]
                    body+=f'<small>Reprise {int(plan["ordinal"])+int(plan.get("legacy",0))}/3 · N{int(level)} · {calls} appels · {tokens} tokens · {seconds//60} min</small>'
            if row.get("run_id"):
                body+=' · '+link_run(row["run_id"])
            body+='</article>'
        if not items:
            body+='<p class="muted">Aucun ticket</p>'
        body+='</details>'
    return body+'</div>'

def duration(run):
    try:
        start=datetime.fromisoformat(run["started_at"])
        end=datetime.fromisoformat(run["finished_at"])
        if start.tzinfo is None or end.tzinfo is None:
            return None
        value=(end-start).total_seconds()
        return value if value>=0 else None
    except (ValueError,TypeError,KeyError):
        return None

def statistics(runs):
    counts=Counter(r["status"] for r in runs)
    times=[t for r in runs if (t:=duration(r)) is not None]
    denom=counts["validated"]+counts["rejected"]
    return {"counts":dict(counts),"validated":counts["validated"],"rejected":counts["rejected"],
            "validation_rate":round(100*counts["validated"]/denom,1) if denom else None,
            "mean_seconds":round(sum(times)/len(times),2) if times else None,"duration_samples":len(times)}

def stats_panel(runs):
    from .dashboard import e
    s=statistics(runs)
    rate="—" if s["validation_rate"] is None else str(s["validation_rate"])+" %"
    mean="—" if s["mean_seconds"] is None else str(s["mean_seconds"])+" s"
    body='<h2>Statistiques des runs</h2><p class="muted">Sur les '+str(len(runs))+' derniers runs chargés (200 maximum). Taux = validated / (validated + rejected). Durées : '+str(s["duration_samples"])+' runs horodatés. Les autres statuts ne sont pas inclus dans le taux.</p><div class="cards">'
    for title,value in (("Validés",s["validated"]),("Rejetés",s["rejected"]),("Taux de validation",rate),("Durée moyenne",mean)):
        body+='<div class="card"><small>'+e(title)+'</small><div class="number">'+e(value)+'</div></div>'
    body+='</div>'
    for status,count in sorted(s["counts"].items()):
        body+='<div class="activity"><span>'+e(status)+' ('+str(count)+')</span><meter min="0" max="'+str(max(1,len(runs)))+'" value="'+str(count)+'"></meter></div>'
    return body

def budget_panel(evidence):
    from .dashboard import e
    try:
        data=json.loads(evidence.get("validation.json","{}"))
        budget=data.get("shared_budget")
        if not isinstance(budget,dict):
            return '<p class="muted">Budget partagé non enregistré pour ce run. Voir la synthèse par tentative.</p>'
        values=[budget[k] for k in ("calls","max_calls","reserved","token_budget")]
        if any(type(x) is not int or x<0 for x in values):
            raise ValueError("invalid budget")
        calls,max_calls,reserved,total=values
        if not max_calls or not total or calls>max_calls or reserved>total:
            raise ValueError("invalid budget bounds")
    except (ValueError,TypeError,KeyError,AttributeError):
        return '<p class="muted">Budget partagé indisponible.</p>'
    return '<h3>Budget d’inférence partagé</h3><p>Appels : '+e(calls)+' / '+e(max_calls)+'</p><p>Tokens réservés : '+e(reserved)+' / '+e(total)+'</p><p class="muted">Réservations de budget, pas une mesure de consommation réelle.</p>'
