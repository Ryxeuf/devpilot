"""B05-D: first OpenCode transport rehearsal, no tools or repository access."""
import json
import difflib
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

from .relay import GatewayServer, MODEL


def config(mode='text', budget=None):
    from .budget import Budget
    budget = budget or Budget()
    from .tool_compat import READ, WRITE
    permissions={'*':'deny'}
    if mode!='text':
        permissions.update({name:'allow' for name in sorted(READ if mode=='read' else WRITE)})
    return {
        "provider":{"devpilot":{"npm":"@ai-sdk/openai-compatible","name":"DevPilot",
            "options":{"baseURL":"http://127.0.0.1:11435/v1","apiKey":"local-lab"},
            "models":{MODEL:{"name":"Archipel Coder","limit":{"context":budget.context,"output":128 if mode=="text" else budget.output}}}}},
        "model":"devpilot/"+MODEL,
        "small_model":"devpilot/"+MODEL,
        "permission":permissions,
        "autoupdate":False,
        "share":"disabled",
        "plugin":[],
    }


# All commands in this script are fixed, not model-generated.
BOOT = r'''
import os, socket, subprocess, sys, time
from pathlib import Path
assert not Path("/home/remy").exists()
try:
    with socket.create_connection(("127.0.0.1",11434),timeout=1):
        raise RuntimeError("direct Ollama reachable")
except OSError:
    pass
if sys.argv[1]!="edit":
    try:
        Path("/workspace/probe").write_text("blocked")
    except OSError:
        pass
    else:
        raise RuntimeError("workspace writable")
print("Sandbox preflight: PASS",file=sys.stderr,flush=True)
relay=subprocess.Popen(["/usr/bin/socat","TCP-LISTEN:11435,bind=127.0.0.1,reuseaddr,fork",
                         "UNIX-CONNECT:/relay/relay.sock"],stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL)
try:
    for i in range(50):
        try:
            with socket.create_connection(("127.0.0.1",11435),timeout=.1):
                break
        except OSError:
            time.sleep(.1)
    else:
        raise RuntimeError("internal relay not ready")
    raise SystemExit(subprocess.run(["/agent/opencode","run","--pure","--format","json",
        "--agent",("build" if sys.argv[1]=="edit" else "plan"),"--model","devpilot/archipel-coder:latest",
        sys.argv[2]],stdin=subprocess.DEVNULL).returncode)
finally:
    relay.terminate()
    relay.wait(timeout=5)
'''


def verify_events(raw):
    text = []
    for line in raw.splitlines():
        try:
            event=json.loads(line)
        except ValueError:
            continue
        if not isinstance(event,dict):
            continue
        if event.get("type") in ("error","tool_use"):
            return False
        if event.get("type")=="text":
            part=event.get("part",{})
            if isinstance(part,dict) and isinstance(part.get("text"),str):
                text.append(part["text"])
    return "".join(text).strip()=="DEVPILOT_OK"


def opencode_lab(state_dir,mode='text'):
    from .tool_compat import READ, WRITE
    if mode not in ('text','read','edit'):
        raise ValueError('invalid mode')
    executable=shutil.which("opencode")
    if not executable:
        raise OSError("opencode not found")
    state=Path(state_dir).expanduser().resolve()
    state.mkdir(parents=True,mode=0o700,exist_ok=True)
    evidence=state/("opencode-"+uuid.uuid4().hex)
    evidence.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="devpilot-") as tmp:
        root=Path(tmp)
        workspace=root/"workspace"
        workspace.mkdir()
        (workspace/"README.txt").write_text("Fictional DevPilot workspace\n")
        token=uuid.uuid4().hex
        original=f'TOKEN = "{token}"\n\ndef total(a, b):\n    return a - b\n'
        expected=original.replace("return a - b","return a + b")
        (workspace/"sample.py").write_text(original)
        before=snapshot(workspace)
        prompt={"text":"Reply exactly DEVPILOT_OK. Do not use any tools.",
                "read":"Read /workspace/sample.py using the read tool. Reply exactly with the value of TOKEN, without quotes or markdown.",
                "edit":"Read /workspace/sample.py. Fix only total(a,b) so it adds instead of subtracts. Preserve every other byte. Use edit or write, then reply DONE."}[mode]
        cfg=root/"config.json"
        cfg.write_text(json.dumps(config(mode)))
        relaydir=root/"relay"
        relaydir.mkdir(mode=0o700)
        server=GatewayServer(relaydir/"relay.sock",live_enabled=True,metrics_path=evidence/"metrics.jsonl",
                             opencode_enabled=True,tool_policy=(None if mode=='text' else READ if mode=='read' else WRITE))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        argv=["bwrap","--unshare-all","--die-with-parent","--new-session",
              "--ro-bind","/usr","/usr","--symlink","usr/lib","/lib","--symlink","usr/lib","/lib64",
              "--symlink","usr/bin","/bin","--proc","/proc","--dev","/dev",
              "--tmpfs","/tmp","--dir","/home","--dir","/agent",
              "--ro-bind",str(Path(executable).resolve()),"/agent/opencode",
              ("--bind" if mode=="edit" else "--ro-bind"),str(workspace),"/workspace",
              "--ro-bind",str(cfg),"/config.json",
              "--ro-bind",str(relaydir),"/relay",
              "--clearenv","--setenv","HOME","/tmp","--setenv","PATH","/usr/bin",
              "--setenv","XDG_CONFIG_HOME","/tmp/config","--setenv","XDG_DATA_HOME","/tmp/data",
              "--setenv","XDG_CACHE_HOME","/tmp/cache","--setenv","XDG_STATE_HOME","/tmp/state",
              "--setenv","OPENCODE_CONFIG","/config.json",
              "--setenv","OPENCODE_DISABLE_AUTOUPDATE","true",
              "--setenv","OPENCODE_DISABLE_LSP_DOWNLOAD","true",
              "--setenv","OPENCODE_DISABLE_MODELS_FETCH","true",
              "--chdir","/workspace","/usr/bin/python3","-c",BOOT,mode,prompt]
        try:
            with (evidence/"events.jsonl").open("wb") as out,(evidence/"stderr.log").open("wb") as err:
                result=subprocess.run(argv,timeout=330 if mode=="text" else 620,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                                      close_fds=True)
            raw=(evidence/"events.jsonl").read_text(errors="replace")
            print(raw)
            print((evidence/"stderr.log").read_text(errors="replace"))
            if (evidence/"metrics.jsonl").exists():
                print((evidence/"metrics.jsonl").read_text(errors="replace"))
            ok=result.returncode==0 and verify_events(raw) and (workspace/"README.txt").read_text()=="Fictional DevPilot workspace\n"
            if mode=="read":
                ok=result.returncode==0 and verify_task(raw,token,READ,{"read"}) and snapshot(workspace)==before
            elif mode=="edit":
                after=snapshot(workspace)
                expected_hash=hashlib.sha256(expected.encode()).hexdigest()
                target=dict(before)
                target["sample.py"]=expected_hash
                ok=result.returncode==0 and verify_task(raw,None,WRITE,{"edit","write"}) and after==target
                if after.get("sample.py")==expected_hash:
                    (evidence/"candidate.diff").write_text("".join(difflib.unified_diff(original.splitlines(True),expected.splitlines(True),fromfile="a/sample.py",tofile="b/sample.py")))
            print({"text":"B05-D transport","read":"B05-D.2 read","edit":"B05-E edit"}[mode]+": "+("SUCCESS" if ok else "FAILED"))
            return 0 if ok else 1
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            print("Evidence:",evidence)


def snapshot(root):
    result={}
    for p in root.rglob("*"):
        if p.is_symlink() or not p.is_file():
            raise ValueError("unexpected workspace entry")
        if p.stat().st_size>1024*1024:
            raise ValueError("fixture file too large")
        result[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
    return result


def verify_task(raw,expected,allowed,required):
    text=[]
    used=set()
    for line in raw.splitlines():
        try:
            event=json.loads(line)
        except ValueError:
            continue
        if not isinstance(event,dict):
            continue
        if event.get("type")=="error":
            return False
        part=event.get("part",{})
        if not isinstance(part,dict):
            return False
        if event.get("type")=="tool_use":
            name=part.get("tool")
            if name not in allowed:
                return False
            if part.get("state",{}).get("status")=="completed":
                used.add(name)
        elif event.get("type")=="text" and isinstance(part.get("text"),str):
            text.append(part["text"])
    return bool(used & required) and (expected is None or "".join(text).strip()==expected)
