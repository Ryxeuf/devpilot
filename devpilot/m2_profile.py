"""Pinned Archipel M2 pilot: minimal projection and independent sandbox tests."""
import json
import os
import signal
import subprocess
from pathlib import Path

BASE="bf4cb4bc3995d8bee76a4adbcc7abc314c81b9b4"
PREFIX="archipel-m2/multiplayer/"
TARGET=PREFIX+"navigation.cjs"
TRACE="docs/PROJECT_STATUS.md"
FILES=tuple(PREFIX+n for n in ("navigation.cjs","sailing.js","crew.js","play.html",
    "ocean.py","passage.py","server.py","test_spawn.cjs","test_motion.cjs",
    "test_client.cjs","test_atlas.py","test_positions.py","test_navigation_http.py"))
COMMANDS={"m2-motion":("node","test_motion.cjs"),
          "m2-atlas":("python3","-B","test_atlas.py"),
          "m2-positions":("python3","-B","test_positions.py"),
          "m2-http":("python3","-B","test_navigation_http.py")}
IDS=set(COMMANDS)|{"m2-course-guard"}
TICKET="ARCHIPEL-B03-001"


def approved(ticket):
    ids=list(dict.fromkeys(ticket["targeted_checks"]+ticket["global_checks"]))
    if ticket["id"]!=TICKET or set(ticket["allowed_paths"])!={TARGET,TRACE} or set(ids)!=IDS:
        raise ValueError("unapproved M2 pilot profile")
    return ids


def projection(before):
    files=set(FILES)|{TRACE}
    if not files<=before.keys():
        raise ValueError("missing M2 pilot files")
    dirs={str(p) for name in files for p in Path(name).parents if str(p)!="."}
    return {k:v for k,v in before.items() if k in files|dirs}


def sandbox(workspace):
    return ["bwrap","--unshare-all","--die-with-parent","--new-session",
            "--ro-bind","/usr","/usr","--symlink","usr/lib","/lib","--symlink","usr/lib","/lib64",
            "--symlink","usr/bin","/bin","--proc","/proc","--dev","/dev",
            "--tmpfs","/tmp","--dir","/home","--ro-bind",str(workspace),"/workspace",
            "--clearenv","--setenv","HOME","/tmp","--setenv","PATH","/usr/bin",
            "--chdir","/workspace/archipel-m2/multiplayer"]


# Fixed trusted harness: no candidate-selected command, no host network.
PROBE="""import os,socket
assert not os.path.exists('/home/remy')
assert not os.path.exists('/workspace/backend/.env')
assert not os.path.exists('/workspace/.git')
assert not os.path.exists('/relay')
try:
    open('/workspace/archipel-m2/multiplayer/test_motion.cjs','a')
except OSError:
    pass
else:
    raise RuntimeError('tests writable')
s=socket.socket()
s.settimeout(.5)
try:
    s.connect(('127.0.0.1',11434))
except OSError:
    pass
else:
    raise RuntimeError('host Ollama reachable')
finally:
    s.close()
print('M2 isolation preflight PASS')
"""
# Read initial world from trusted spawn script, exercise navigation through its stdin API.
GUARD="""import json,subprocess
w=json.loads(subprocess.check_output(['node','test_spawn.cjs']))
w['playerScene']=None
w['ship']['target']=None
packet=dict(world=w,seconds=0,phase=0,idle=0,command=dict(kind='course',x=1e308,y=1e308))
r=json.loads(subprocess.check_output(['node','navigation.cjs'],input=json.dumps(packet)+'\\\\n',text=True))
assert not r.get('error'),r
assert r.get('reason') and r['world']['ship']['target'] is None,r
print('M2 extreme coordinate guard PASS')
"""
# Guard input must contain an actual newline, not a literal backslash-n.
GUARD=GUARD.replace("\\\\n","\\n")
LIMITS="import resource,os,sys; resource.setrlimit(resource.RLIMIT_FSIZE,(8388608,8388608)); os.execvp(sys.argv[1],sys.argv[1:])"


def run_check(workspace,command,log,timeout=90):
    with log.open("wb") as out:
        p=subprocess.Popen(sandbox(workspace)+["/usr/bin/python3","-B","-c",LIMITS,*command],
                           stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,
                           start_new_session=True,close_fds=True)
        try:
            return p.wait(timeout=timeout)==0
        except subprocess.TimeoutExpired:
            return False
        finally:
            if p.poll() is None:
                try:
                    os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()


def validate_m2(ticket,worktree,workspace,result):
    ids=approved(ticket)
    evidence=worktree.parent
    preflight=run_check(workspace,("python3","-B","-c",PROBE),evidence/"check-preflight.log")
    results={}
    for name in ids:
        cmd=("python3","-B","-c",GUARD) if name=="m2-course-guard" else COMMANDS[name]
        results[name]=preflight and run_check(workspace,cmd,evidence/("check-"+name+".log"))
    trace_changed=TRACE in result["changed_paths"]
    accepted=preflight and all(results.values()) and trace_changed
    # Tests do not establish exhaustive security or all gameplay semantics.
    result=dict(result,status="validated" if accepted else "rejected",
                checks_executed=preflight,acceptance_verified=accepted,
                check_results=[{"id":x,"passed":results[x]} for x in ids],
                isolation_preflight=preflight,trace_changed=trace_changed,
                validation_profile="archipel-m2-pinned-pilot")
    (evidence/"validation.json").write_text(json.dumps(result,indent=2)+"\n")
    (evidence/"report.md").write_text("# Archipel M2 pilot\n\n"+
        "\n".join("- "+x+": "+("PASS" if results[x] else "FAIL") for x in ids)+
        "\n\nHuman review required; no publication.\n")
    return result
