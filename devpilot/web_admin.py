"""Explicit local-only administrative forms, delegating to existing trusted APIs."""
import hashlib
import hmac
import json
import re
from urllib.parse import parse_qs

def parse_form(raw):
    if not 0<len(raw)<=8192:
        raise ValueError("invalid form size")
    values=parse_qs(raw.decode("utf-8"),strict_parsing=True,keep_blank_values=True,max_num_fields=12)
    if any(len(v)!=1 for v in values.values()):
        raise ValueError("duplicate form field")
    return {k:v[0] for k,v in values.items()}

def action(state,fields,csrf):
    from . import queue, projects, review
    supplied=fields.pop("csrf","")
    if not hmac.compare_digest(supplied.encode(),csrf.encode()):
        raise PermissionError("invalid CSRF token")
    name=fields.pop("action","")
    if name in ("recover","restart-failed") and set(fields)=={"number","run","digest","confirm"}:
        if fields["confirm"]!="yes" or not re.fullmatch("[0-9a-f]{32}",fields["run"]):
            raise ValueError("confirm exact reservation")
        number=int(fields["number"])
        if name=="recover":
            return queue.recover(state,number,expected_run=fields["run"])
        from .retry import restart_failed
        return restart_failed(state,number,fields["run"],fields["digest"])
    if name=="sync" and set(fields)=={"slug"}:
        slug=fields["slug"]
        if slug=="archipel":
            with queue.queue_lock(state):
                return queue.sync(state,queue.fetch_issues())
        return projects.sync(state,slug)
    if name=="review" and set(fields)=={"run_id","digest","decision","note","confirm"}:
        if fields["confirm"]!="yes":
            raise ValueError("explicit review confirmation required")
        return review.decide(state,fields["run_id"],fields["digest"],fields["decision"],fields["note"])
    raise ValueError("unsupported action or fields")

def form(csrf,action,hidden,body):
    from .dashboard import e
    fields=dict(hidden,csrf=csrf,action=action)
    return '<form method="post" action="/admin">'+''.join('<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">' for k,v in fields.items())+body+'</form>'

def projects_panel(root,csrf=None):
    from .dashboard import rows,e,table,pill
    projects=[{"slug":"archipel","remote":"Ryxeuf/archipel","enabled":1}]
    projects+=rows(root,"projects.sqlite3","projects","SELECT slug,remote,enabled FROM projects ORDER BY slug LIMIT 20")
    data=[]
    for p in projects:
        slug=p["slug"]
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}",slug):
            continue
        label='<a href="/projects/'+e(slug)+'">'+e(slug)+'</a>'
        sync=form(csrf,"sync",{"slug":slug},'<button type="submit">Synchroniser</button>') if csrf and p["enabled"] else "—"
        data.append([label,e(p["remote"]),e("historique" if slug=="archipel" else "observation"),sync])
    return "<h2>Projets</h2>"+table(["Projet","Dépôt","Mode","Action"],data)

def project_picker(root,slug):
    from .dashboard import rows,e
    slugs=["archipel"]+[p["slug"] for p in rows(root,"projects.sqlite3","projects","SELECT slug FROM projects ORDER BY slug LIMIT 20")]
    return '<div class="project-picker" aria-label="Choisir un projet">'+''.join('<a class="action-link" href="/projects/'+e(p)+'"'+(' aria-current="page"' if p==slug else '')+'>'+e(p)+'</a>' for p in slugs if re.fullmatch(r"[a-z][a-z0-9-]{0,39}",p))+'</div>'

def project_page(root,slug,csrf=None,filters=None):
    from .dashboard_views import board
    filters=filters or {"q":"","status":"","priority":""}
    from .dashboard import rows,e,table,pill,page,render,snapshot
    if slug=="archipel":
        return render(snapshot(root),project_picker(root,slug),filters)
    found=rows(root,"projects.sqlite3","projects","SELECT slug,remote,enabled FROM projects WHERE slug=?",(slug,))
    if not found:
        return None
    issues=rows(root,"projects.sqlite3","project_issues","SELECT number,priority,deps,status,payload FROM project_issues WHERE slug=? ORDER BY priority DESC,number LIMIT 200",(slug,))
    body="<h2>"+e(found[0]["remote"])+"</h2><p>Observation uniquement</p>"
    body+=board(issues,filters,slug)
    return page("Backlog",project_picker(root,slug)+body,"backlog",slug)

def review_form(root,data,csrf):
    from .dashboard import rows,e
    r=data["run"]
    if r["status"]!="validated" or rows(root,"runs.sqlite3","reviews","SELECT decision FROM reviews WHERE run_id=?",(r["id"],)):
        return ""
    evidence=data["evidence"]
    try:
        validation=json.loads(evidence["validation.json"])
        digest=hashlib.sha256(evidence["candidate.diff"].encode("utf-8")).hexdigest()
    except (ValueError,KeyError):
        return ""
    if validation.get("candidate_sha256")!=digest or validation.get("acceptance_verified") is not True:
        return ""
    return "<h2>Décision humaine</h2><p>SHA256 : "+e(digest)+"</p>"+form(csrf,"review",{"run_id":r["id"],"digest":digest},'<label>Décision <select name="decision"><option value="rejected">Rejeter</option><option value="approved">Approuver</option></select></label><p><label>Motif <textarea name="note" required maxlength="2000"></textarea></label></p><label><input type="checkbox" name="confirm" value="yes" required> Je confirme avoir examiné le candidat exact.</label><p><button type="submit">Enregistrer la décision définitive</button></p>')


def incidents_panel(root,csrf=None):
    from .dashboard import rows,e,link_run
    incidents=rows(root,"queue.sqlite3","queue","""SELECT number,status,reservation,digest
        FROM queue WHERE status IN ('failed','running') ORDER BY number LIMIT 100""")
    body="<h2>Incidents et réservations</h2>"
    for item in incidents:
        run=item["reservation"]
        if not run or not re.fullmatch("[a-f0-9]{32}",run):
            continue
        running=item["status"]=="running"
        body+="<p>#"+e(item["number"])+" · "+e(item["status"])+" · "+link_run(run)+"</p>"
        if csrf:
            label="Réconcilier la réservation" if running else "Autoriser une nouvelle exécution"
            body+=form(csrf,"recover" if running else "restart-failed",
                       dict(number=item["number"],run=run,digest=item["digest"]),
                       '<label><input type="checkbox" name="confirm" value="yes" required> Je confirme pour ce run</label> <button>'+label+'</button>')
    return body if incidents else ""
