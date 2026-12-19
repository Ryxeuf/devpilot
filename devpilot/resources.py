"""Bounded Linux host monitoring, independent of HTTP requests.

No privileges, no external network, no process command lines. Missing sensors
remain unknown. Samples are in memory for the lifetime of the dashboard.
"""
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
import csv
import math
import os
import shutil
import subprocess
import sqlite3
import threading
import time

PROC=Path("/proc")
SYS=Path("/sys")

def read(path):
    try:
        with path.open() as f:
            return f.read(262144)
    except OSError:
        return ""

def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and n>=0 else None
    except (ValueError,TypeError):
        return None

def cpu_counters(text):
    result={}
    for line in text.splitlines():
        p=line.split()
        if not p or not (p[0]=="cpu" or p[0].startswith("cpu") and p[0][3:].isdigit()):
            continue
        try:
            v=[int(x) for x in p[1:9]]
            if len(v)>=4 and min(v)>=0:
                result[p[0]]=(sum(v),v[3]+(v[4] if len(v)>4 else 0))
        except ValueError:
            pass
    return result

def cpu_delta(old,new):
    result={}
    for k,(total,idle) in new.items():
        if k not in old:
            continue
        dt=total-old[k][0]
        di=idle-old[k][1]
        if dt>0 and 0<=di<=dt:
            result[k]=round(100*(dt-di)/dt,1)
    return result

def memory(text):
    values={}
    for line in text.splitlines():
        p=line.split()
        if len(p)>=3 and p[2]=="kB" and p[1].isdigit():
            values[p[0].rstrip(":")]=int(p[1])*1024
    def usage(total,available):
        t,a=values.get(total),values.get(available)
        if t is None or a is None or not 0<=a<=t:
            return None
        return {"total":t,"available":a,"used":t-a,
                "percent":round(100*(t-a)/t,1) if t else None}
    return {"ram":usage("MemTotal","MemAvailable"),"swap":usage("SwapTotal","SwapFree"),
            "cache":values.get("Cached")}

def disk_counters(text,names):
    result={}
    for line in text.splitlines():
        p=line.split()
        if len(p)<14 or p[2] not in names:
            continue
        try:
            # Linux diskstats sectors are always 512 bytes.
            result[p[2]]=(int(p[5])*512,int(p[9])*512)
        except ValueError:
            continue
    return result

def net_counters(text):
    result={}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name,raw=line.split(":",1)
        p=raw.split()
        name=name.strip()
        if name=="lo" or len(p)<16:
            continue
        try:
            result[name]=(int(p[0]),int(p[8]))
        except ValueError:
            continue
    return result

def rates(old,new,seconds):
    result={}
    if seconds<=0:
        return result
    for name,pair in new.items():
        if name in old:
            delta=[a-b for a,b in zip(pair,old[name])]
            if min(delta)>=0:
                result[name]=[round(x/seconds) for x in delta]
    return result

def temperatures(sysroot=SYS):
    result=[]
    for hw in sorted((sysroot/"class/hwmon").glob("hwmon*"))[:32]:
        name=read(hw/"name").strip()[:80]
        for path in sorted(hw.glob("temp*_input"))[:32]:
            try:
                value=float(read(path).strip())/1000
                if math.isfinite(value) and -40<=value<=150:
                    label=read(path.with_name(path.name.replace("_input","_label"))).strip()[:80]
                    result.append({"name":name,"label":label or path.stem,"celsius":round(value,1)})
            except ValueError:
                pass
    return result[:64]

GPU_FIELDS=("name","utilization.gpu","memory.used","memory.total","temperature.gpu","power.draw","clocks.gr")
def parse_gpu(text):
    result=[]
    for row in csv.reader(text.splitlines(),skipinitialspace=True):
        if len(row)!=len(GPU_FIELDS):
            continue
        result.append(dict(zip(("name","utilization","used_mib","total_mib","temperature","watts","clock_mhz"),
                               [row[0].strip()[:120]]+[number(x.strip()) for x in row[1:]])))
    return result[:8]

def gpu():
    binary=shutil.which("nvidia-smi")
    if not binary:
        return None
    try:
        p=subprocess.run([binary,"--query-gpu="+",".join(GPU_FIELDS),"--format=csv,noheader,nounits"],
                         capture_output=True,text=True,timeout=2,check=True)
        return parse_gpu(p.stdout[:65536]) or None
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return None

def counters(proc=PROC,sysroot=SYS):
    # Report individual whole physical disks (no partitions, loop, dm or md).
    names={p.name for p in (sysroot/"block").glob("*") if (p/"device").exists()}
    return {"cpu":cpu_counters(read(proc/"stat")),
            "disk":disk_counters(read(proc/"diskstats"),names),
            "net":net_counters(read(proc/"net/dev"))}

def sample(state,old,new,seconds,proc=PROC,sysroot=SYS):
    from .admission import pressure
    mem=memory(read(proc/"meminfo"))
    storage=None
    try:
        v=shutil.disk_usage(state)
        storage={"total":v.total,"used":v.used,"available":v.free,
                 "percent":round(100*v.used/v.total,1) if v.total else None}
    except OSError:
        pass
    uptime=read(proc/"uptime").split()
    load=read(proc/"loadavg").split()[:3]
    clocks=[]
    for p in sorted((sysroot/"devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"))[:256]:
        v=number(read(p).strip())
        if v is not None:
            clocks.append(v/1000)
    return {"at":datetime.now(timezone.utc).isoformat(),"cpu":cpu_delta(old["cpu"],new["cpu"]),
            **mem,"psi_full_avg10":pressure(proc/"pressure/memory"),"storage":storage,"disk":rates(old["disk"],new["disk"],seconds),
            "net":rates(old["net"],new["net"],seconds),"gpu":gpu(),
            "temperatures":temperatures(sysroot),"uptime":number(uptime[0]) if uptime else None,
            "load":[number(x) for x in load],"cpu_mhz":round(sum(clocks)/len(clocks),1) if clocks else None}

class Monitor:
    def __init__(self,state,interval=2):
        self.state=state
        self.interval=interval
        self.history=deque(maxlen=150)
        self.lock=threading.Lock()
        self.stop_event=threading.Event()
        self.thread=None
        self.error=False
        self.history_error=False
    def start(self):
        if self.thread is None:
            self.thread=threading.Thread(target=self.loop,daemon=True,name="devpilot-resources")
            self.thread.start()
    def close(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=3)
    def loop(self):
        old=counters()
        last=time.monotonic()
        next_persist=0
        while not self.stop_event.wait(self.interval):
            try:
                new=counters()
                now=time.monotonic()
                value=sample(self.state,old,new,now-last)
                with self.lock:
                    self.history.append(value)
                    self.error=False
                old,last=new,now
                if now>=next_persist:
                    next_persist=now+10
                    try:
                        from .resource_history import persist
                        persist(self.state,value)
                        with self.lock:
                            self.history_error=False
                    except (OSError,ValueError,TypeError,OverflowError,sqlite3.Error):
                        with self.lock:
                            self.history_error=True
            except (OSError,ValueError,TypeError,OverflowError):
                with self.lock:
                    self.error=True
    def snapshot(self):
        with self.lock:
            return list(self.history),self.error or self.history_error

def render(history,error=False):
    from .dashboard import e,page
    from .dashboard_layout import metadata
    def fmt(n,unit=""):
        return "—" if n is None else str(n)+unit
    def gib(n):
        return "—" if n is None else f"{n/1024**3:.2f} Gio"
    def speed(n):
        return f"{n/1024**2:.2f} Mio/s"
    def meter(n):
        return '<meter min="0" max="100" value="'+e(n)+'"></meter>' if isinstance(n,(int,float)) and 0<=n<=100 else ""
    def card(title,value,extra="",percent=None):
        return '<section class="card"><small>'+e(title)+'</small><div class="number">'+e(value)+'</div>'+meter(percent)+'<p class="muted">'+e(extra)+'</p></section>'
    body='<p><a class="action-link" href="/statistics">Statistiques des runs</a> <a class="action-link" href="/resource-history">Historique des ressources</a></p><p class="muted">Machine hôte · collecte locale toutes les 2 secondes environ · aucune action sur les ressources.</p>'
    if error:
        body+='<p class="notice">Collecte partiellement indisponible. Dernière mesure conservée.</p>'
    if not history:
        body+='<p>En attente de la première mesure.</p>'
    else:
        s=history[-1]
        try:
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(s["at"])).total_seconds()
        except (ValueError,TypeError):
            age=None
        body+='<p class="muted">Mesure : '+e(s["at"])+'</p>'
        if age is None or age>10:
            body+='<p class="notice">Mesure ancienne : vérifier le collecteur.</p>'
        cpu=s["cpu"].get("cpu")
        body+='<div class="cards">'+card("CPU",fmt(cpu," %"),fmt(s["cpu_mhz"]," MHz (moyenne)"),cpu)
        for key,title in (("ram","RAM"),("swap","Swap"),("storage","Disque DevPilot")):
            v=s[key]
            body+=card(title,gib(v["used"])+" / "+gib(v["total"]),gib(v["available"])+" disponible",v["percent"]) if v else card(title,"Indisponible")
        for g in s["gpu"] or []:
            body+=card(g["name"],fmt(g["utilization"]," %"),fmt(g["temperature"]," °C")+" · "+fmt(g["watts"]," W")+" · "+fmt(g["clock_mhz"]," MHz"),g["utilization"])
            used,total=g["used_mib"],g["total_mib"]
            body+=card("VRAM",fmt(used," Mio")+" / "+fmt(total," Mio"),"",100*used/total if used is not None and total else None)
        if not s["gpu"]:
            body+=card("GPU NVIDIA","Indisponible","nvidia-smi absent ou inaccessible")
        body+='</div><h2>CPU par thread logique</h2><div class="cards">'
        for key,v in s["cpu"].items():
            if key!="cpu":
                body+=card(key,fmt(v," %"),"",v)
        body+='</div><h2>Activité disque (périphériques physiques)</h2>'
        body+=metadata([(k,"Lecture "+speed(v[0])+" · Écriture "+speed(v[1])) for k,v in s["disk"].items()]) if s["disk"] else '<p>Indisponible.</p>'
        body+='<h2>Réseau par interface</h2>'
        body+=metadata([(k,"RX "+speed(v[0])+" · TX "+speed(v[1])) for k,v in s["net"].items()]) if s["net"] else '<p>Indisponible.</p>'
        body+='<h2>Températures</h2>'
        body+=metadata([(t["name"]+" / "+t["label"],fmt(t["celsius"]," °C")) for t in s["temperatures"]]) if s["temperatures"] else '<p>Capteurs indisponibles.</p>'
        body+='<h2>Système</h2>'+metadata([("Uptime",fmt(round(s["uptime"]/3600,1) if s["uptime"] is not None else None," h")),("Charge 1/5/15 min"," / ".join(fmt(x) for x in s["load"]) or "—"),("Cache RAM",gib(s["cache"]))])
        body+='<h2>Historique court</h2><p class="muted">150 mesures maximum, non persistées. Plus ancienne à gauche. Valeurs manquantes : espace vide.</p>'
        for title,getter in (("CPU",lambda v:v["cpu"].get("cpu")),("RAM",lambda v:(v["ram"] or {}).get("percent")),("GPU 0",lambda v:(v["gpu"] or [{}])[0].get("utilization"))):
            body+='<section class="card"><h3>'+e(title)+'</h3><div class="spark">'
            for v in history[-60:]:
                n=getter(v)
                body+='<meter min="0" max="100" value="'+e(n)+'" title="'+e(fmt(n," %"))+'"></meter>' if isinstance(n,(int,float)) and 0<=n<=100 else '<span></span>'
            body+='</div></section>'
    return page("Ressources système",body,"stats").replace("</head>",'<meta http-equiv="refresh" content="2"></head>',1)
