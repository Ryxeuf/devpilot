"""Frozen historical scenarios. Worktree changes, remote refs and issues are ignored."""
from pathlib import Path
import hashlib
import subprocess
from . import m2_profile

PREFIX = "archipel-m2/multiplayer/"
UI = PREFIX+"play.html"
SERVER = PREFIX+"navigation.cjs"
FILES = (UI, SERVER, PREFIX+"test_spawn.cjs", PREFIX+"crew.js",
         PREFIX+"sailing.js", PREFIX+"perf-probe.js")
CASES = {
    "108": ("0106821f563a5cdb28328cd69d881fd5c0700ef1", "da12_01",
            "play.html, expeditionMetrics around line 4301. Show 1 personne for the captain "
            "alone and plural personnes for 2 or more in both modes. Keep the crew detail."),
    "119": ("f60599d1f93da75cf5d3c8d51d3d27834f2a8e5d", "da09_09",
            "navigation.cjs, course lines 70-110. Record initialDistance on each accepted target "
            "after manual clipping. In play.html sailingStatus near line 1556 append Trajet 25 % "
            "for 75 remaining of 100. Round percent traveled, clamp 0-100. Hide if invalid."),
    "120": ("97899f8e45aa0bbf94626c1ebde97630927c90cb", "da09_10",
            "navigation.cjs, course lines 70-115. Record absolute departureHour on every accepted "
            "target. In play.html sailingStatus near line 1556 append En route depuis 3 h for three "
            "whole elapsed game hours, even across midnight. Accept departure zero, clamp to zero "
            "if clock earlier. Hide for legacy targets, no target and combat."),
}
CASES["repair"] = (*CASES["120"][:2],
    "Repair elapsed time in play.html sailingStatus near line 1556. Case elapsed: expected 1, "
    "observed 0. Use nonnegative whole elapsed hours across midnight. Zero is a valid departure. "
    "At hour 30 after departure at 23 show En route depuis 7 h. Keep legacy behavior.")

HASHES = {'da12_01': 'ee4d7c924f3d8e4215462204278ed3e4da847e71b148abc66bd1f33b4f23896d', 'da09_09': '4220e021cc80c485af7f3580c956b6c5675dcc8ed173daf858bafa7efd848e73', 'da09_10': '5a728fee128a8c7d13958e3cd0469ed4d5c4dafb666086b01dbf8dba896ba6d6'}

# The two defects seen on ticket 120, reconstructed without importing untrusted run files.
REPAIR = """  const hours = Math.max(0, Math.floor((W.time - target.departureHour) / 3600));
  const elapsedTimeText = hours > 0 ? ' · En route depuis ' + hours + ' h' : '';
"""


def inputs(repo, case):
    commit, check, objective = CASES[case]
    script = PREFIX+"test_reception_"+check+".py"
    files = {}
    for path in (*FILES, script):
        files[path] = subprocess.check_output(
            ["git","--no-replace-objects","-C",str(repo),"cat-file","blob",commit+":"+path],
            timeout=15)
    digest = hashlib.sha256()
    for path, data in sorted(files.items()):
        digest.update(path.encode()+b"\0"+hashlib.sha256(data).digest())
    if digest.hexdigest()!=HASHES[check]:
        raise ValueError("unrecognized historical projection")
    if case=="repair":
        for path, anchor, replacement in (
            (SERVER,b"ship.target=dist(ship,target)<",b"target.departureHour=W.time;\n      ship.target=dist(ship,target)<"),
            (UI,b"  return (destination ? 'Cap sur '",REPAIR.encode()+b"  return (destination ? 'Cap sur '"),
            (UI,b"+ ' s' + progressText;",b"+ ' s' + progressText + elapsedTimeText;")):
            if files[path].count(anchor)!=1:
                raise ValueError("invalid repair fixture")
            files[path]=files[path].replace(anchor,replacement)
    ticket=dict(profile="local-registry",objective=objective,
                allowed_paths=[UI] if case in ("108","repair") else [UI,SERVER],
                acceptance_criteria=["Preserve existing information, ETA, progress and simulation.",
                                     "Keep tests unchanged. Make minimal edits."])
    return files, ticket, script


def materialize(files, root):
    root.mkdir(mode=0o700)
    for name,data in files.items():
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)


def check(workspace, script, log):
    if script not in {PREFIX+"test_reception_"+v[1]+".py" for v in CASES.values()}:
        raise ValueError("unknown check")
    return m2_profile.run_check(workspace,("/usr/bin/python3","-B","/workspace/"+script),
                                log,timeout=60,cwd="/workspace",detailed=True)
