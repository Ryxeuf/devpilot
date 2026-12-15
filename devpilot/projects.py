"""Local project registry and isolated, read-only remote backlog imports.

Legacy execution/publication remains Archipel-only. New project queues are
observation-only and never stored in the legacy executable queue.
"""
from contextlib import closing
from pathlib import Path
import json
import re
import sqlite3
import subprocess
from .queue import parse_issue, REPO, LABEL

SLUG=re.compile(r"[a-z][a-z0-9-]{0,39}")
REMOTE=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
MAX_PROJECTS=20

def connect(state):
    root=Path(state)
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    db=sqlite3.connect(root/"projects.sqlite3",timeout=10)
    db.row_factory=sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS projects (
        slug TEXT PRIMARY KEY, remote TEXT NOT NULL COLLATE NOCASE UNIQUE,
        enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))""")
    db.execute("""CREATE TABLE IF NOT EXISTS project_issues (
        slug TEXT NOT NULL, number INTEGER NOT NULL, digest TEXT NOT NULL,
        payload TEXT NOT NULL, priority INTEGER NOT NULL, deps TEXT NOT NULL,
        status TEXT NOT NULL, PRIMARY KEY(slug,number))""")
    return db

def register(state,slug,remote):
    if not SLUG.fullmatch(slug) or slug=="archipel":
        raise ValueError("invalid or reserved project slug")
    if not REMOTE.fullmatch(remote) or remote.split("/")[1] in (".","..") or remote.casefold()==REPO.casefold():
        raise ValueError("invalid or reserved GitHub repository")
    with closing(connect(state)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT * FROM projects WHERE slug=?",(slug,)).fetchone()
        if old:
            if old["remote"].casefold()!=remote.casefold():
                raise ValueError("project identity is immutable")
            return dict(old,mode="observe_only")
        if db.execute("SELECT COUNT(*) FROM projects").fetchone()[0]>=MAX_PROJECTS:
            raise ValueError("project registry limit reached")
        if db.execute("SELECT 1 FROM projects WHERE remote=?",(remote,)).fetchone():
            raise ValueError("repository already registered")
        db.execute("INSERT INTO projects VALUES(?,?,1)",(slug,remote))
    return {"slug":slug,"remote":remote,"enabled":1,"mode":"observe_only"}

def listing(state):
    with closing(connect(state)) as db,db:
        rows=[dict(row,mode="observe_only") for row in db.execute("SELECT * FROM projects ORDER BY slug")]
    return [{"slug":"archipel","remote":REPO,"enabled":1,"mode":"legacy"}]+rows

def fetch(remote):
    raw=subprocess.check_output(["gh","issue","list","--repo",remote,"--state","open",
        "--label",LABEL,"--limit","100","--json","number,state,labels,body"],timeout=60)
    if len(raw)>8*1024*1024:
        raise ValueError("remote snapshot too large")
    data=json.loads(raw)
    if not isinstance(data,list) or len(data)>=100:
        raise ValueError("remote snapshot incomplete")
    return data

def sync(state,slug):
    if slug=="archipel":
        raise ValueError("use legacy queue sync for Archipel")
    with closing(connect(state)) as db,db:
        project=db.execute("SELECT * FROM projects WHERE slug=? AND enabled=1",(slug,)).fetchone()
    if project is None:
        raise ValueError("unknown project")
    items={}
    # Fail entire import on malformed input: retain previous snapshot intact.
    for issue in fetch(project["remote"]):
        number,digest,payload,priority,deps=parse_issue(issue)
        if json.loads(payload)["ticket"].get("profile")!="local-registry":
            raise ValueError("additional projects require local-registry tickets")
        if number in items:
            raise ValueError("duplicate issue")
        items[number]=(slug,number,digest,payload,priority,deps,"observed")
    with closing(connect(state)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE project_issues SET status='withdrawn' WHERE slug=?",(slug,))
        db.executemany("""INSERT INTO project_issues VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(slug,number) DO UPDATE SET digest=excluded.digest,
            payload=excluded.payload,priority=excluded.priority,deps=excluded.deps,status='observed'""",items.values())
    return {"slug":slug,"imported":len(items),"execution_enabled":False,"remote_writes":False}

def backlog(state,slug):
    if slug=="archipel":
        from .queue import listing as legacy
        return legacy(state)
    with closing(connect(state)) as db,db:
        if not db.execute("SELECT 1 FROM projects WHERE slug=?",(slug,)).fetchone():
            raise ValueError("unknown project")
        return [dict(row) for row in db.execute("SELECT * FROM project_issues WHERE slug=? ORDER BY priority DESC,number",(slug,))]
