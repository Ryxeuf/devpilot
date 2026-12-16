"""Mobile-first, server-rendered presentation. No new application authority."""
from datetime import datetime, timezone

NAV=(("home","/","Accueil","⌂"),("backlog","/projects/archipel","Tickets","▤"),
     ("runs","/runs","Runs","◷"),("publications","/publications","PR / CI","⑂"),
     ("stats","/statistics","Stats","▥"),("admin","/administration","Projets","⚙"))

CSS="""
:root{color-scheme:dark;--bg:#0e1420;--panel:#172231;--line:#354458;--text:#e7edf5;--muted:#a9b8cb;--accent:#8ed4ff}
body{background:var(--bg);color:var(--text);line-height:1.55;overflow-wrap:anywhere}
main{max-width:1450px;padding:24px 32px 32px 244px;min-width:0}
header{border:0;padding:0 0 16px;align-items:flex-start}header h1{font-size:26px}
.sidebar{position:fixed;inset:0 auto 0 0;width:212px;background:var(--panel);border-right:1px solid var(--line);padding:20px 14px;z-index:5;overflow:auto}
.brand{font-size:21px;font-weight:750;letter-spacing:-.4px;margin:0 10px 24px;color:var(--text)}
.sidebar nav{display:grid;gap:6px;margin:0}.sidebar a{display:flex;align-items:center;gap:12px;padding:10px 12px;min-height:44px;text-decoration:none;color:var(--muted);border-radius:8px;font-weight:600}
.sidebar a[aria-current=page]{background:#233b50;color:var(--accent)}
.nav-icon{font-size:20px;line-height:1;min-width:20px;text-align:center}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,textarea:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.project-context{color:var(--muted);font-size:13px;margin:4px 0}.project-context a{display:inline-block;padding:6px 0}
.card,.lane,.scroll{background:var(--panel);border:1px solid var(--line);border-radius:12px}
.cards{grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px}.card{padding:16px;min-width:0}
.number{font-size:26px;font-variant-numeric:tabular-nums;line-height:1.25;margin-top:8px}
.section-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin:24px 0 12px}.section-head h2{margin:0}
.record-list{display:grid;gap:10px}.record{padding:14px;border:1px solid var(--line);border-radius:10px;background:var(--panel);min-width:0}
.record-top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap}.record h3{margin:0;font-size:15px}.record p{margin:7px 0}
.record-meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;margin:10px 0 0}.record-meta div{min-width:0}.record-meta dt{font-size:12px;color:var(--muted)}.record-meta dd{margin:0;font-size:13px}
.action-link{display:inline-flex;align-items:center;min-height:44px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;text-decoration:none;font-weight:600}
.notice{border-left:3px solid #e6bc6d;padding:10px 12px;background:var(--panel);border-radius:6px;margin:12px 0}
.muted,small{color:var(--muted)}.pill{font-size:12px;white-space:normal}.good{color:#8ee1b3}.bad{color:#ffb4a9}.warn{color:#f5d17c}
.kanban{grid-template-columns:repeat(auto-fit,minmax(185px,1fr));overflow:visible}.lane{padding:12px;min-width:0}.lane h3{margin:0}.lane summary{cursor:pointer;min-height:44px;display:list-item;padding:6px 0}.lane summary strong{font-size:14px}.lane[open] summary{margin-bottom:8px}.lane .ticket{background:var(--bg)}.lane .ticket a{display:inline-block;padding:6px 0}
.filters{display:grid;grid-template-columns:minmax(180px,2fr) minmax(120px,1fr) minmax(100px,1fr) auto auto;gap:10px;align-items:end}.filters label{min-width:0}
input,select,textarea,button{font:inherit;color:var(--text);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px;min-height:44px;max-width:100%}input[type=checkbox]{min-height:0}textarea{width:100%;min-height:100px}button{cursor:pointer;color:var(--accent)}.filters a{padding:10px 0}
.evidence{margin:10px 0;border:1px solid var(--line);border-radius:9px;background:var(--panel);padding:10px}.evidence summary{cursor:pointer;padding:7px;min-height:44px;font-weight:600}.evidence pre{margin:8px 0 0;max-height:65vh;overflow:auto}
footer{font-size:12px} .project-picker{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
@media(min-width:901px){.record-list{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:900px){main{padding:16px 16px 100px}.sidebar{inset:auto 0 0;width:auto;border-right:0;border-top:1px solid var(--line);padding:5px 4px calc(5px + env(safe-area-inset-bottom));overflow:visible}.brand{display:none}.sidebar nav{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:2px}.sidebar a{flex-direction:column;justify-content:center;gap:3px;padding:6px 1px;min-height:54px;font-size:11px;line-height:1.2;text-align:center}.nav-icon{font-size:19px}.filters{grid-template-columns:repeat(2,minmax(0,1fr))}.filters label:first-child{grid-column:1/-1}.kanban{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:520px){main{padding:12px 12px 100px}.cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.card{padding:12px}.number{font-size:23px}.kanban{grid-template-columns:minmax(0,1fr)}.record{padding:12px}.section-head h2{font-size:18px}.record-meta{grid-template-columns:repeat(2,minmax(0,1fr))}.filters label{width:auto}.sidebar a{font-size:10px}}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
"""

def navigation(active):
    from .dashboard import e
    return '<aside class="sidebar"><div class="brand">DevPilot</div><nav aria-label="Navigation principale">'+''.join('<a href="'+e(url)+'"'+(' aria-current="page"' if key==active else '')+'><span class="nav-icon" aria-hidden="true">'+e(icon)+'</span><span>'+e(label)+'</span></a>' for key,url,label,icon in NAV)+'</nav></aside>'

def shell(title,body,active="home",project="archipel"):
    from .dashboard import e
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+e(title)+' — DevPilot</title><link rel="stylesheet" href="/style.css"></head><body>'+navigation(active)+'<main><header><div><h1>'+e(title)+'</h1><p class="project-context">Projet : <a href="/administration">'+e(project)+'</a></p></div><a class="action-link" href="/live">Suivi en cours</a></header>'+body+'<footer>Observations locales potentiellement anciennes · aucune publication ni fusion GitHub depuis cette interface.</footer></main></body></html>')

def heading(title,url=None,label=None):
    from .dashboard import e
    return '<div class="section-head"><h2>'+e(title)+'</h2>'+('<a class="action-link" href="'+e(url)+'">'+e(label)+'</a>' if url else '')+'</div>'

def metadata(pairs):
    from .dashboard import e
    return '<dl class="record-meta">'+''.join('<div><dt>'+e(k)+'</dt><dd>'+e(v)+'</dd></div>' for k,v in pairs)+'</dl>'

def runs_panel(runs):
    from .dashboard import e,pill,link_run
    from .dashboard_views import duration
    body='<div class="record-list">'
    for run in runs:
        t=duration(run)
        body+='<article class="record"><div class="record-top"><h3>'+e(run["ticket_id"])+'</h3>'+pill(run["status"])+'</div><p>Run '+link_run(run["id"])+' · Revue '+pill(run.get("review"))+'</p>'+metadata([("Début",run["started_at"]),("Fin",run["finished_at"]),("Durée",str(round(t,1))+" s" if t is not None else "—")])+'</article>'
    return body+('</div>' if runs else '<p class="muted">Aucun run enregistré.</p></div>')

def publications_panel(pubs):
    from .dashboard import e,pill,link_run
    body='<div class="record-list">'
    for pub in pubs:
        body+='<article class="record"><div class="record-top"><h3>PR '+e(pub["pr_number"])+'</h3>'+"Registre historique "+pill(pub["status"])+'</div><p>Run '+link_run(pub["run_id"])+' · Dernière CI '+pill(pub.get("ci"))+'</p>'+metadata([("Commit",pub["commit_sha"][:12]),("Observation",pub.get("observed_at"))])+'</article>'
    return body+('</div>' if pubs else '<p class="muted">Aucune publication enregistrée.</p></div>')

def overview(data):
    from .dashboard import e,pill
    from .dashboard_views import ticket_name
    service=data["service"]
    q,runs,pubs=data["queue"],data["runs"],data["publications"]
    cards=(("Tickets terminés",str(sum(x["status"]=="done" for x in q))+"/"+str(len(q))),
           ("Runs chargés",len(runs)),("Runs marqués running",sum(x["status"]=="running" for x in runs)),
           ("Publications chargées",len(pubs)))
    body='<section class="card"><div class="record-top"><h3>Dernière observation du superviseur</h3>'+pill(service.get("status"))+'</div>'+metadata([("Cycle terminé",service.get("finished_at")),("Exécution",service.get("execution_enabled")),("Livraison automatique",service.get("automatic_delivery")),("Écritures distantes",service.get("remote_writes"))])+'</section>'
    body+='<p class="muted">Compteurs sur les enregistrements chargés (200 maximum par type). Un statut running ne prouve pas que le processus est actif.</p><div class="cards">'+''.join('<section class="card"><small>'+e(k)+'</small><div class="number">'+e(v)+'</div></section>' for k,v in cards)+'</div>'
    alerts=[x for x in q if x["status"] in ("failed","rejected","withdrawn","delivery_isolated")]
    if alerts:
        body+='<p class="notice">'+str(len(alerts))+' ticket(s) à surveiller. <a href="/projects/archipel">Consulter le backlog</a>.</p>'
    body+=heading("Exécutions récentes","/runs","Toutes les exécutions")+runs_panel(runs[:4])
    body+=heading("Publications récentes","/publications","Toutes les PR")+publications_panel(pubs[:3])
    return shell("Vue d’ensemble",'<p><a class="action-link" href="/resources">Ressources système · temps réel</a> <a class="action-link" href="/resource-history">Historique</a></p>'+body)

def screen(data,view):
    from .dashboard_views import stats_panel
    if view=="runs":
        return shell("Exécutions",heading("Historique","/live","Suivi en cours")+runs_panel(data["runs"]),"runs")
    if view=="publications":
        return shell("Publications et CI",publications_panel(data["publications"]),"publications")
    if view=="stats":
        return shell("Statistiques",'<p><a class="action-link" href="/resources">Ressources système · temps réel</a> <a class="action-link" href="/resource-history">Historique des ressources</a></p>'+stats_panel(data["runs"]),"stats")
    raise ValueError("unknown screen")

CSS += ".spark{display:flex;gap:2px;align-items:center;min-height:30px;overflow:hidden}.spark meter,.spark span{flex:1;min-width:0;width:4px;height:24px}.spark meter{writing-mode:vertical-lr;direction:rtl}"

CSS += ".history-card{margin-top:12px}.history-chart{display:block;width:100%;height:auto;max-height:160px;background:var(--bg);border-radius:8px;margin-top:12px}.project-picker a[aria-current=page]{background:#233b50;color:var(--accent)}"
