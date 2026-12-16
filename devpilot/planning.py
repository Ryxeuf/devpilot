"""Read-only planning cache. Never used by the dispatcher."""
import json
from pathlib import Path
import subprocess
import time
from .queue import LABEL, REPO


def refresh(state):
    path = Path(state)/"planning.json"
    if path.exists() and 0 <= time.time()-path.stat().st_mtime < 900:
        return
    raw = subprocess.check_output(["gh","issue","list","--repo",REPO,"--state","open",
                                   "--limit","100","--json","number,title,labels"],timeout=20)
    if len(raw) > 1024*1024:
        raise ValueError("planning snapshot too large")
    items = [{"number":i["number"],"title":i["title"][:180]} for i in json.loads(raw)
             if type(i["number"]) is int and LABEL not in {label["name"] for label in i["labels"]}]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items))
    tmp.replace(path)
