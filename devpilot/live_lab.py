"""A trusted client exercises live text and a harmless tool round trip."""
import json
import subprocess
import tempfile
import threading
from pathlib import Path
from .relay import GatewayServer
from .live import TOOL

CLIENT = r'''
import http.client,json,socket,time
def call(body):
    conn=http.client.HTTPConnection("localhost",timeout=315)
    sock=socket.socket(socket.AF_UNIX)
    sock.settimeout(315)
    sock.connect("/relay/relay.sock")
    conn.sock=sock
    start=time.monotonic()
    try:
        conn.request("POST","/v1/chat/completions",json.dumps(body),{"Content-Type":"application/json"})
        res=conn.getresponse()
        if res.status != 200:
            raise RuntimeError(res.read().decode())
        text=""; name=""; args=""; ident=""; done=False
        for line in res:
            if not line.startswith(b"data: "):
                continue
            value=line[6:].strip()
            if value==b"[DONE]":
                done=True
                break
            for c in json.loads(value)["choices"]:
                d=c["delta"]
                text+=d.get("content") or ""
                for t in d.get("tool_calls",[]):
                    ident=t.get("id",ident)
                    name+=t.get("function",{}).get("name","")
                    args+=t.get("function",{}).get("arguments","")
        if not done:
            raise RuntimeError("incomplete stream")
        print(json.dumps({"text":text,"tool":name,"elapsed":time.monotonic()-start}),flush=True)
        return text,ident,name,args
    finally:
        conn.close()
tool=json.loads(TOOL_JSON)
base={"model":"archipel-coder:latest","stream":True,"max_tokens":128,"tools":[tool]}
messages=[{"role":"user","content":"Call lab_echo with text DEVPILOT_OK. Do not answer directly. After the tool result, reply exactly with the returned text and do not call any more tools."}]
text,ident,name,args=call(dict(base,messages=messages))
if name!="lab_echo" or json.loads(args)!={"text":"DEVPILOT_OK"} or not ident:
    raise RuntimeError("expected lab_echo call")
print("Structured tool call: PASS",flush=True)
messages += [{"role":"assistant","content":None,"tool_calls":[{"id":ident,"type":"function","function":{"name":name,"arguments":args}}]},
             {"role":"tool","tool_call_id":ident,"content":"DEVPILOT_OK"}]
text,ident,name,args=call(dict(base,messages=messages))
if text.strip()!="DEVPILOT_OK" or name:
    raise RuntimeError("unexpected final answer")
print("Tool result round trip: PASS",flush=True)
print("B05-C.4b2: SUCCESS",flush=True)
'''


def live_lab(state_dir):
    state = Path(state_dir).expanduser().resolve()
    state.mkdir(parents=True,mode=0o700,exist_ok=True)
    import uuid
    metrics=state/("live-"+uuid.uuid4().hex+".jsonl")
    with tempfile.TemporaryDirectory(prefix="devpilot-") as tmp:
        server=GatewayServer(Path(tmp)/"relay.sock",live_enabled=True,metrics_path=metrics)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            script="TOOL_JSON="+repr(json.dumps(TOOL))+"\n"+CLIENT
            argv=["bwrap","--unshare-all","--die-with-parent","--new-session",
                  "--ro-bind","/usr","/usr","--symlink","usr/lib","/lib","--symlink","usr/lib","/lib64",
                  "--proc","/proc","--dev","/dev","--tmpfs","/tmp","--dir","/home",
                  "--ro-bind",tmp,"/relay","--clearenv","--setenv","HOME","/tmp",
                  "--setenv","PATH","/usr/bin","--chdir","/tmp","/usr/bin/python3","-c",script]
            return subprocess.run(argv,timeout=690,stdin=subprocess.DEVNULL,close_fds=True).returncode
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            print("Metrics:",metrics)
