"""Bounded persistent host observations. No execution authority."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import math
import os
import sqlite3
import time

FILE="resources.sqlite3"
PERIODS={"1h":3600,"24h":86400,"7d":604800,"30d":2592000}
RAW_KEEP=86400
ROLLUP_KEEP=2592000
METRICS=("cpu","ram","swap","gpu","vram","storage","gpu_temp","gpu_watts","disk_read","disk_write","psi_full_avg10")
UNITS=("%","%","%","%","%","%","°C","W","Mio/s","Mio/s","%")

def valid(n):
    return float(n) if type(n) in (float,int) and math.isfinite(n) and n>=0 else None

def extract(s):
    g=(s.get("gpu") or [{}])[0]
    used,total=valid(g.get("used_mib")),valid(g.get("total_mib"))
    disk=s.get("disk") or {}
    return {"psi_full_avg10":valid(s.get("psi_full_avg10")), "cpu":valid(s["cpu"].get("cpu")),
            **{k:valid((s.get(k) or {}).get("percent")) for k in ("ram","swap","storage")},
            "gpu":valid(g.get("utilization")),"vram":100*used/total if used is not None and total else None,
            "gpu_temp":valid(g.get("temperature")),"gpu_watts":valid(g.get("watts")),
            "disk_read":sum(v[0] for v in disk.values())/1024**2 if disk else None,
            "disk_write":sum(v[1] for v in disk.values())/1024**2 if disk else None}

def connect(root,write=False):
    path=Path(root)/FILE
    if write:
        fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        os.close(fd)
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid history database")
    db=sqlite3.connect(path.resolve().as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=1)
    db.row_factory=sqlite3.Row
    try:
        if write:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA journal_size_limit=1048576")
            db.execute("PRAGMA wal_autocheckpoint=256")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS samples(ts INTEGER PRIMARY KEY,"+",".join(k+" REAL" for k in METRICS)+")")
            if "psi_full_avg10" not in {r[1] for r in db.execute("PRAGMA table_info(samples)")}:
                db.execute("ALTER TABLE samples ADD COLUMN psi_full_avg10 REAL")
            db.execute("CREATE TABLE IF NOT EXISTS rollups(ts INTEGER NOT NULL,metric TEXT NOT NULL,n INTEGER NOT NULL,total REAL NOT NULL,lo REAL NOT NULL,hi REAL NOT NULL,PRIMARY KEY(ts,metric))")
            db.commit()
        else:
            db.execute("PRAGMA query_only=ON")
        return db
    except BaseException:
        db.close()
        raise

def persist(root,sample,now=None):
    now=int(time.time() if now is None else now)
    ts=now//10*10
    values=extract(sample)
    with closing(connect(root,True)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        inserted=db.execute("INSERT OR IGNORE INTO samples VALUES("+",".join("?" for _ in range(1+len(METRICS)))+")",(ts,*(values[k] for k in METRICS))).rowcount
        if inserted:
            for k,v in values.items():
                if v is not None:
                    db.execute("INSERT INTO rollups VALUES(?,?,?,?,?,?) ON CONFLICT(ts,metric) DO UPDATE SET n=n+1,total=total+excluded.total,lo=min(lo,excluded.lo),hi=max(hi,excluded.hi)",(ts//300*300,k,1,v,v,v))
        db.execute("DELETE FROM samples WHERE ts<? OR ts>?",(now-RAW_KEEP,now+10))
        db.execute("DELETE FROM rollups WHERE ts<? OR ts>?",(now-ROLLUP_KEEP,now+300))
        db.execute("DELETE FROM samples WHERE ts IN (SELECT ts FROM samples ORDER BY ts DESC LIMIT -1 OFFSET 8641)")
        db.execute("DELETE FROM rollups WHERE rowid IN (SELECT rowid FROM rollups ORDER BY ts DESC LIMIT -1 OFFSET 95051)")
    return bool(inserted)

def series(root,start,end,metric,bucket=60):
    if metric not in METRICS or bucket not in (10,60,300,900,3600) or not 0<=start<end or end-start>ROLLUP_KEEP:
        raise ValueError("invalid history range")
    if not (Path(root)/FILE).exists():
        return []
    with closing(connect(root)) as db:
        if bucket<300 and metric=="psi_full_avg10" and not any(
                r[1]==metric for r in db.execute("PRAGMA table_info(samples)")):
            return []
        if bucket<300:
            q="SELECT ts/?*? AS t,COUNT("+metric+") AS n,SUM("+metric+") AS total,MIN("+metric+") AS lo,MAX("+metric+") AS hi FROM samples WHERE ts>=? AND ts<? AND "+metric+" IS NOT NULL GROUP BY t ORDER BY t"
            rows=db.execute(q,(bucket,bucket,start,end))
        else:
            q="SELECT ts/?*? AS t,SUM(n) AS n,SUM(total) AS total,MIN(lo) AS lo,MAX(hi) AS hi FROM rollups WHERE metric=? AND ts>=? AND ts+300<=? GROUP BY t ORDER BY t"
            rows=db.execute(q,(bucket,bucket,metric,start,end))
        return [dict(row) for row in rows]

def summary(points):
    n=sum(p["n"] for p in points)
    return {"n":n,"mean":sum(p["total"] for p in points)/n if n else None,
            "min":min((p["lo"] for p in points),default=None),"max":max((p["hi"] for p in points),default=None)}

def window(period,now=None):
    if period not in PERIODS:
        raise ValueError("unknown history period")
    end=int(time.time() if now is None else now)
    return max(0,end-PERIODS[period]),end,{"1h":10,"24h":60,"7d":900,"30d":3600}[period]

def chart(points,start,end):
    from .dashboard import e
    if not points:
        return '<p class="muted">Aucune mesure disponible sur cette période.</p>'
    ceiling=max(1,max(p["hi"] for p in points))
    svg='<svg class="history-chart" viewBox="0 0 600 140" role="img" aria-label="Moyennes par intervalle, intervalles manquants non dessinés">'
    for p in points:
        x=max(0,min(599,round((p["t"]-start)/(end-start)*600,2)))
        y=round(140*(1-p["total"]/p["n"]/ceiling),2)
        svg+='<line x1="'+e(x)+'" x2="'+e(x)+'" y1="'+e(y)+'" y2="140" stroke="#8ed4ff" stroke-width="2"><title>'+e(round(p["total"]/p["n"],2))+'</title></line>'
    return svg+'</svg>'

def render(root,period="1h",run_id=None):
    from .dashboard import e,page,rows,ID
    from .dashboard_layout import metadata
    start,end,bucket=window(period)
    title="Historique des ressources"
    body='<p><a class="action-link" href="/resources">Temps réel</a> <a class="action-link" href="/statistics">Statistiques</a></p>'
    if run_id is not None:
        if not ID.fullmatch(run_id):
            raise ValueError("invalid run ID")
        found=rows(root,"runs.sqlite3","runs","SELECT id,ticket_id,started_at,finished_at FROM runs WHERE id=?",(run_id,))
        if not found:
            return None
        run=found[0]
        a=datetime.fromisoformat(run["started_at"])
        b=datetime.fromisoformat(run["finished_at"]) if run["finished_at"] else datetime.now(timezone.utc)
        if a.tzinfo is None or b.tzinfo is None:
            raise ValueError("invalid run timestamps")
        start=max(0,math.ceil(a.timestamp()),int(time.time())-ROLLUP_KEEP)
        end=min(int(time.time()),math.floor(b.timestamp()))
        title="Ressources pendant le run"
        body+='<p><a href="/runs/'+e(run_id)+'">'+e(run["ticket_id"])+'</a></p><p class="notice">Mesures de la machine entière, pas consommation attribuable au seul run. Fenêtre limitée aux données conservées.</p>'
        bucket=10 if start>=time.time()-RAW_KEEP and end-start<=3600 else 60 if start>=time.time()-RAW_KEEP else 300
    else:
        body+='<div class="project-picker">'+''.join('<a class="action-link" href="/resource-history?period='+k+'"'+(' aria-current="page"' if k==period else '')+'>'+label+'</a>' for k,label in (("1h","1 h"),("24h","24 h"),("7d","7 j"),("30d","30 j")))+'</div>'
    body+='<p class="muted">Échantillons persistants toutes les 10 s environ ; agrégats de 5 min conservés 30 jours. Moyennes pondérées par nombre de mesures, pas par durée. Aucun remplissage des trous.</p>'
    if end<=start:
        return page(title,body+'<p>Aucune fenêtre observable.</p>',"stats")
    body+=metadata([("Début UTC",datetime.fromtimestamp(start,timezone.utc).isoformat()),("Fin UTC",datetime.fromtimestamp(end,timezone.utc).isoformat()),("Intervalle",str(bucket)+" s")])
    for key,unit in zip(METRICS,UNITS):
        points=series(root,start,end,key,bucket)
        stats=summary(points)
        def fmt(v):
            return "—" if v is None else f"{v:.2f} {unit}"
        body+='<section class="card history-card"><h3>'+e(key.upper())+'</h3>'+metadata([("Moyenne",fmt(stats["mean"])),("Minimum",fmt(stats["min"])),("Maximum",fmt(stats["max"])),("Mesures",stats["n"])])+chart(points,start,end)+'</section>'
    return page(title,body,"stats")
