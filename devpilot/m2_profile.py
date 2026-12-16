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
    if (ticket.get("profile")!="archipel-m2" and ticket["id"]!=TICKET) or set(ticket["allowed_paths"])!={TARGET,TRACE} or set(ids)!=IDS:
        raise ValueError("unapproved M2 pilot profile")
    return ids


def projection(before):
    files=set(FILES)|{TRACE}
    if not files<=before.keys():
        raise ValueError("missing M2 pilot files")
    dirs={str(p) for name in files for p in Path(name).parents if str(p)!="."}
    return {k:v for k,v in before.items() if k in files|dirs}


def sandbox(workspace, cwd="/workspace/archipel-m2/multiplayer"):
    # Ubuntu uses /usr/lib64 for its ELF loader; Arch uses /usr/lib.
    lib64 = "usr/lib64" if Path("/usr/lib64").is_dir() else "usr/lib"
    return ["bwrap","--unshare-all","--die-with-parent","--new-session",
            "--ro-bind","/usr","/usr","--symlink","usr/lib","/lib","--symlink",lib64,"/lib64",
            "--symlink","usr/bin","/bin","--proc","/proc","--dev","/dev",
            "--tmpfs","/tmp","--dir","/home","--ro-bind",str(workspace),"/workspace",
            "--clearenv","--setenv","HOME","/tmp","--setenv","PATH","/usr/bin",
            "--chdir",cwd]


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
GUARD=r"""import copy,json,subprocess,math
w=json.loads(subprocess.check_output(['node','test_spawn.cjs']))
w['playerScene']=None
w['ship']['target']=None
limit=2**53-1
def course(x,y,world=w):
    packet=dict(world=copy.deepcopy(world),seconds=0,phase=0,idle=0,command=dict(kind='course',x=x,y=y))
    r=json.loads(subprocess.check_output(['node','navigation.cjs'],input=json.dumps(packet)+'\n',text=True))
    assert not r.get('error'),r
    return r
for x,y in [(limit+1,85),(-limit-1,85),(52,limit+1),(52,-limit-1),(1e308,1e308)]:
    previous=copy.deepcopy(w)
    previous['ship']['target']={'x':60,'y':85,'manual':True}
    r=course(x,y,previous)
    assert r.get('reason') and r['world']['ship']['target']==previous['ship']['target'],('extreme',x,y,r.get('reason'))
for x,y in [(150.25,85.5),(-85.72,90.125),(52.5,85.25),(150,85),(limit,85),(-limit,85),(52,limit),(52,-limit)]:
    r=course(x,y)
    assert not r.get('reason'),('valid',x,y,r.get('reason'))
    target=r['world']['ship']['target']
    dx,dy=x-w['ship']['x'],y-w['ship']['y']
    distance=math.hypot(dx,dy)
    fraction=min(1,240/distance)
    assert target and target.get('manual') and math.isclose(target['x'],w['ship']['x']+dx*fraction,abs_tol=1e-7) and math.isclose(target['y'],w['ship']['y']+dy*fraction,abs_tol=1e-7),('clamp',x,y,target)
print('M2 extreme, fractional and boundary coordinate guard PASS')
"""
LIMITS="import resource,os,sys; resource.setrlimit(resource.RLIMIT_FSIZE,(8388608,8388608)); os.execvp(sys.argv[1],sys.argv[1:])"


def run_check(workspace,command,log,timeout=90, *, cwd=None, detailed=False):
    with log.open("wb") as out:
        p=subprocess.Popen((sandbox(workspace) if cwd is None else sandbox(workspace,cwd))+["/usr/bin/python3","-B","-c",LIMITS,*command],
                           stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,
                           start_new_session=True,close_fds=True)
        try:
            code=p.wait(timeout=timeout)
            return {"passed":code==0,"exit_code":code,"timed_out":False} if detailed else code==0
        except subprocess.TimeoutExpired:
            return {"passed":False,"exit_code":None,"timed_out":True} if detailed else False
        finally:
            if p.poll() is None:
                try:
                    os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()


def validate_m2(ticket,worktree,workspace,result, *, evidence=None):
    ids=approved(ticket)
    evidence=worktree.parent if evidence is None else evidence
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
