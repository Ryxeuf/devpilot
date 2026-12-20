"""Fixed host-only profiles. No model selection by the sandbox or ticket."""
from dataclasses import dataclass
import http.client
import json
import re
import time

BASE = "archipel-coder:latest"
PROFILES = {
    "A": (BASE, .2, 32768),
    "B": (BASE, .5, 32768),
    "C": (BASE, .7, 32768),
    "D": (BASE, .2, 16384),
    "E": ("qwen2.5-coder:14b", .2, 32768),
    "F": ("qwen2.5-coder:7b", .2, 32768),
}


@dataclass(frozen=True)
class LabBudget:
    profile: str
    calls: int = 12
    output = 2048

    @property
    def tokens(self):
        return self.calls*self.output

    @property
    def seconds(self):
        return {12:600,24:1200,48:2700}[self.calls]

    def __post_init__(self):
        if type(self.calls) is not int or self.calls not in (12,24,48):
            raise ValueError("invalid laboratory budget")
        if self.profile not in PROFILES:
            raise ValueError("unknown laboratory profile")

    @property
    def context(self):
        return PROFILES[self.profile][2]

    @property
    def alias(self):
        return "devpilot-da15-"+self.profile.lower()+":latest"

    @property
    def parameters(self):
        return dict(temperature=PROFILES[self.profile][1],num_ctx=self.context,
                    top_k=20,top_p=.8,repeat_penalty=1.05)


def api(endpoint, data=None):
    connection = http.client.HTTPConnection("127.0.0.1",11434,timeout=120)
    try:
        connection.request("GET" if data is None else "POST","/api/"+endpoint,
                           None if data is None else json.dumps(data).encode(),
                           {"Content-Type":"application/json"})
        response = connection.getresponse()
        payload = response.read(4194305)
        if response.status!=200 or len(payload)>4194304:
            raise ValueError("Ollama error on "+endpoint+" HTTP "+str(response.status))
        return json.loads(payload)
    finally:
        connection.close()


def weights(details):
    match = re.search(r"(?m)^FROM .*sha256[-:]([a-f0-9]{64})\s*$",details["modelfile"])
    if not match or "tools" not in details.get("capabilities",[]):
        raise ValueError("local model with native tools required")
    return match[1]


def prepare(budget, create):
    source = PROFILES[budget.profile][0]
    tags = {t["name"]:t["digest"] for t in api("tags")["models"]}
    if source not in tags:
        raise ValueError("missing local model "+source)
    sha = weights(api("show",dict(model=source)))
    alias = budget.alias
    if alias not in tags:
        if not create:
            raise ValueError("missing lab alias "+alias+" (use --prepare)")
        result = api("create",{"model":alias,"from":source,"stream":False,
                               "parameters":budget.parameters})
        if result.get("status")!="success":
            raise ValueError("alias creation failed")
        tags = {t["name"]:t["digest"] for t in api("tags")["models"]}
    info = api("show",dict(model=alias))
    options = dict(line.split(None,1) for line in info["parameters"].splitlines() if line.strip())
    if (weights(info)!=sha or any(float(options.get(k,"nan"))!=v
                                 for k,v in budget.parameters.items())):
        raise ValueError("incompatible lab alias, refusing overwrite: "+alias)
    return dict(model=source,weights=sha,digest=tags[alias],alias=alias,
                parameters=budget.parameters,quantization=info.get("details",{}).get("quantization_level"))


def unload(budget):
    running = api("ps")["models"]
    ours = [m for m in running if m["name"]==budget.alias]
    if not ours:
        return None
    api("generate",dict(model=budget.alias,keep_alive=0,stream=False))
    for _ in range(30):
        if all(m["name"]!=budget.alias for m in api("ps")["models"]):
            return ours[0].get("context_length")
        time.sleep(1)
    raise ValueError("lab model still loaded")
