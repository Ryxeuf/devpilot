"""Experimental candidate-only worker. No repository code execution or publication."""
import difflib
import hashlib
import json
import os
import signal
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .ticket import path_valid
from .opencode_lab import config, BOOT, verify_task
from .relay import GatewayServer
from .tool_compat import WRITE

MAX_FILE=8*1024*1024
MAX_TOTAL=256*1024*1024
MAX_FILES=20000
MAX_DIFF=512*1024
# Only existing regular source/text files are editable in this increment.
EDITABLE={".js",".mjs",".cjs",".ts",".tsx",".jsx",".css",".html",".py",".md"}
BLOCKED={"agents.md","opencode.json","opencode.jsonc","package.json","package-lock.json",
         "pyproject.toml","setup.py","makefile","dockerfile","compose.yml","compose.yaml"}
BLOCKED_DIRS={".github",".git",".opencode","tests","test","tools","scripts","ci","devpilot"}


def approved_path(name):
    parts=Path(name).parts
    return (path_valid(name) and not any(p.startswith(".") or p.casefold() in BLOCKED_DIRS for p in parts)
            and not parts[-1].casefold().startswith('test_') and parts[-1].casefold() not in BLOCKED and Path(name).suffix.lower() in EDITABLE)


def manifest(root, skip_git=False):
    """Reject links, special files, hardlinks and oversized trees; never follow links."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError('workspace root is not a regular directory')
    def walk_error(exc):
        raise exc
    result={}
    total=0
    for directory, dirs, files in os.walk(root,followlinks=False,onerror=walk_error):
        for name in list(dirs)+files:
            p=Path(directory)/name
            rel=p.relative_to(root).as_posix()
            if skip_git and rel==".git":
                if name in dirs:
                    dirs.remove(name)
                continue
            st=p.lstat()
            if stat.S_ISDIR(st.st_mode):
                result[rel]=("dir",stat.S_IMODE(st.st_mode),"")
            elif stat.S_ISREG(st.st_mode) and st.st_nlink==1:
                total+=st.st_size
                if st.st_size>MAX_FILE or total>MAX_TOTAL:
                    raise ValueError("workspace size limit")
                result[rel]=("file",stat.S_IMODE(st.st_mode),hashlib.sha256(p.read_bytes()).hexdigest())
            else:
                raise ValueError("unsupported workspace entry: "+rel)
            if len(result)>MAX_FILES:
                raise ValueError("workspace entry limit")
    return result


def selection(ticket, before):
    paths=set(ticket["allowed_paths"])
    if any(not approved_path(p) or p not in before or before[p][0]!="file" for p in paths):
        raise ValueError("allowed_paths must list existing approved regular source files")
    return paths


def changes(before,after,allowed):
    if set(before)!=set(after):
        delta = {key: [path[:160] for path in sorted(paths)[:4]]
                 for key, paths in (("added", after.keys()-before.keys()),
                                    ("removed", before.keys()-after.keys()))}
        raise ValueError("creation/deletion of entries not supported: "+json.dumps(delta))
    changed=[]
    for p in sorted(before):
        if before[p]!=after[p]:
            if p not in allowed or before[p][:2]!=after[p][:2] or before[p][0]!="file":
                raise ValueError("unauthorized change: "+p)
            changed.append(p)
    if not changed:
        raise ValueError("empty candidate")
    return changed


def copy_workspace(worktree,workspace,before):
    workspace.mkdir()
    for name,(kind,mode,digest) in before.items():
        dest=workspace/name
        if kind=="dir":
            dest.mkdir(exist_ok=True)
        else:
            shutil.copyfile(worktree/name,dest)
            dest.chmod(mode)
    # Copy directory modes last so restrictive modes cannot prevent construction.
    for name,(kind,mode,digest) in reversed(list(before.items())):
        if kind=="dir":
            (workspace/name).chmod(mode)
    if manifest(workspace)!=before:
        raise ValueError("workspace copy mismatch")


def candidate_diff(worktree,workspace,changed):
    result=[]
    size=0
    for name in changed:
        a=(worktree/name).read_bytes().decode("utf-8")
        b=(workspace/name).read_bytes().decode("utf-8")
        if "\0" in a+b or not a.endswith("\n") or not b.endswith("\n"):
            raise ValueError("only newline-terminated UTF-8 text supported")
        patch="".join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),
                       fromfile="a/"+name,tofile="b/"+name))
        size+=len(patch.encode())
        if size>MAX_DIFF:
            raise ValueError("diff size limit")
        result.append(patch)
    return "".join(result)


def reference_paths(ticket,workspace):
    """Suggest only projected read-only references, within a bounded prompt."""
    paths=[]
    size=0
    for name in ticket.get("context_paths",[]):
        if not path_valid(name) or name in ticket["allowed_paths"]:
            continue
        path=workspace/name
        if not path.resolve().is_relative_to(workspace.resolve()) or not path.is_file() or path.is_symlink():
            continue
        size+=len(name)+4
        if size>4096:
            break
        paths.append(name)
    return paths


def run_agent(workspace,evidence,ticket,feedback=(),budget=None,session=None):
    """Retry a text-only response once within the same inference reservation."""
    if not budget or ticket.get("profile") != "local-registry":
        return _run_agent(workspace,evidence,ticket,feedback,budget,session)
    from .streaming import Session
    from .agent_diagnostics import classify
    if session is None:
        session = Session(budget.calls,budget.tokens,budget.seconds)
    before = manifest(workspace)
    try:
        return _run_agent(workspace,evidence,ticket,feedback,budget,session)
    except ValueError as exc:
        if str(exc)!="agent did not complete an edit: textual_tool_call; inspect evidence":
            raise
        if (session.refusal or session.calls+2 > session.attempt_call_limit
                or session.reserved+2*budget.output > session.attempt_token_limit
                or time.monotonic() >= session.deadline or manifest(workspace)!=before):
            raise
        from .budget_recovery import read_evidence
        from .registry import unique_object
        raw = read_evidence(evidence/"agent-events.jsonl").decode()
        diag = json.loads(read_evidence(evidence/"agent-diagnostic.json"),object_pairs_hook=unique_object)
        if (diag!=classify(raw,0,False) or diag["category"]!="textual_tool_call"
                or diag["finish_reason"]!="stop"):
            raise
        for line in raw.splitlines():
            event = json.loads(line,object_pairs_hook=unique_object)
            if event["type"]=="tool_use":
                part = event["part"]
                if part["tool"] not in ("read","grep","glob") or part["state"]["status"]!="completed":
                    raise
            elif event["type"] not in ("text","step_start","step_finish"):
                raise
    archive = evidence/"text-only"
    archive.mkdir(mode=0o700)
    for name in ("agent-events.jsonl","agent-diagnostic.json","stderr.log"):
        if (evidence/name).is_file():
            (evidence/name).rename(archive/name)
    message = ("Previous output was text only. Start with a short read, then invoke "
               "the native edit tool. Never print XML, JSON tool calls or a patch.")
    return _run_agent(workspace,evidence,ticket,tuple(feedback)+(message,),budget,session)


def _run_agent(workspace,evidence,ticket,feedback=(),budget=None,session=None):
    from .stage_focus import excerpt, mounts
    from .lab_profiles import LabBudget
    bindings = mounts(workspace,ticket,evidence.name.startswith('stage-'))
    if type(budget) is LabBudget:
        # A lab cannot write any projected dependency or test, even transiently.
        bindings = ["--ro-bind", str(workspace), "/workspace"]
        for path in ticket["allowed_paths"]:
            if not approved_path(path):
                raise ValueError("invalid laboratory edit")
            bindings.extend(mounts(workspace,dict(allowed_paths=[path]),True)[3:])
    preview = excerpt(workspace, ticket) if evidence.name.startswith("stage-") else ""
    executable=shutil.which("opencode")
    if not executable:
        raise ValueError("opencode not found")
    # Explicit config, no project-local OpenCode config allowed in this mode.
    for p in workspace.rglob("*"):
        if p.name.casefold() in {"opencode.json","opencode.jsonc",".opencode"}:
            raise ValueError("project OpenCode configuration not supported")
    with tempfile.TemporaryDirectory(prefix="devpilot-worker-") as tmp:
        root=Path(tmp)
        cfg=root/"config.json"
        from .memory_recovery import compact_context
        from .relay import MODEL
        compact = type(budget) is not LabBudget and compact_context()
        settings = config("edit",budget)
        if compact:
            settings["provider"]["devpilot"]["models"][MODEL]["limit"]["context"] = 16384
        cfg.write_text(json.dumps(settings))
        relaydir=root/"relay"
        relaydir.mkdir(mode=0o700)
        server=GatewayServer(relaydir/"relay.sock",live_enabled=True,metrics_path=evidence/"metrics.jsonl",
                             opencode_enabled=True,tool_policy=WRITE,budget=budget,session=session)
        server.compact_context = compact
        server.staged = evidence.name.startswith("stage-")
        if server.staged:
            server.stage_start = server.session.calls
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        prompt="Modify only these existing files: "+json.dumps(ticket["allowed_paths"])+". Do not execute commands. Task: "+ticket["objective"]+"\nAcceptance criteria: "+json.dumps(ticket["acceptance_criteria"],ensure_ascii=True)
        prompt += "\nUse targeted grep and short reads around relevant symbols; avoid reading entire large files or historical documentation. Make small edits using actual tool calls, not textual tool-call markup. Append a concise trace if requested. All edited files MUST end with a newline. Preserve the final newline in each edit, including Markdown. No trailing spaces. Do not execute shell commands."
        references=reference_paths(ticket,workspace)
        if references:
            prompt += "\nRead-only references relative to /workspace. Use these exact paths if needed: "+json.dumps(references)
        if server.staged:
            prompt += "\nComplete this stage only. Use the current workspace, including prior stage changes."
        if feedback:
            prompt += '\nPrevious attempt feedback (check identifiers or local diagnostic): '+json.dumps(list(feedback))+'. Correct the task in the provided workspace. Do not change tests.'
        if server.staged:
            prompt += preview
        prompt += ticket.get("_protected_examples", "")
        # Limit regular output files in the sandbox process, not in the host worker.
        boot="import resource\nresource.setrlimit(resource.RLIMIT_FSIZE,(16*1024*1024,16*1024*1024))\n"+BOOT
        argv=["bwrap","--unshare-all","--die-with-parent","--new-session",
              "--ro-bind","/usr","/usr","--symlink","usr/lib","/lib","--symlink","usr/lib","/lib64",
              "--symlink","usr/bin","/bin","--proc","/proc","--dev","/dev",
              "--tmpfs","/tmp","--dir","/home","--dir","/agent",
              "--ro-bind",str(Path(executable).resolve()),"/agent/opencode",
              *bindings,"--ro-bind",str(cfg),"/config.json",
              "--ro-bind",str(relaydir),"/relay","--clearenv","--setenv","HOME","/tmp",
              "--setenv","PATH","/usr/bin","--setenv","XDG_CONFIG_HOME","/tmp/config",
              "--setenv","XDG_DATA_HOME","/tmp/data","--setenv","XDG_CACHE_HOME","/tmp/cache",
              "--setenv","XDG_STATE_HOME","/tmp/state","--setenv","OPENCODE_CONFIG","/config.json",
              "--setenv","OPENCODE_DISABLE_AUTOUPDATE","true","--setenv","OPENCODE_DISABLE_LSP_DOWNLOAD","true",
              "--setenv","OPENCODE_DISABLE_MODELS_FETCH","true","--chdir","/workspace",
              "/usr/bin/python3","-c",boot,"edit",prompt]
        try:
            with (evidence/"agent-events.jsonl").open("wb") as out,(evidence/"stderr.log").open("wb") as err:
                proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=err,close_fds=True,start_new_session=True)
                try:
                    from .admission import wait_agent
                    timeout = max(1,session.deadline-time.monotonic())+20 if session is not None else budget.seconds+20 if budget else 620
                    code=wait_agent(proc,timeout,evidence,server.quota_refused,lab=type(budget) is LabBudget)
                finally:
                    if proc.poll() is None:
                        try:
                            os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        proc.wait()
            raw=(evidence/"agent-events.jsonl").read_text(errors="replace")
            from .agent_diagnostics import classify
            verified=verify_task(raw,None,WRITE,{"edit","write"})
            diagnostic=classify(raw,code,verified)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(diagnostic,indent=2)+"\n")
            if diagnostic["category"]!="completed":
                raise ValueError("agent did not complete an edit: "+diagnostic["category"]+"; inspect evidence")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


def staged_edit(workspace, evidence, ticket, feedback, budget, session):
    """Two scoped calls on a fresh projection, with one shared deadline and quota."""
    from .streaming import Session
    if session is None:
        session = Session(budget.calls, budget.tokens, budget.seconds)
    from .adaptive import active
    plan = active.get()
    paths = ticket["allowed_paths"]
    ceilings = session.attempt_call_limit, session.attempt_token_limit
    try:
        for index, name in enumerate(paths):
            if index == 0 and plan and plan["checkpoint"]:
                from .adaptive_proof import restore
                before = manifest(workspace)
                restore(evidence.parents[2],plan,workspace,name)
                changes(before,manifest(workspace),{name})
                (evidence/"restored.json").write_text(json.dumps(plan["checkpoint"]))
                continue
            if index == 0:
                session.attempt_call_limit = (session.calls + ceilings[0]) // 2
                session.attempt_token_limit = (session.reserved + ceilings[1]) // 2
            else:
                session.attempt_call_limit, session.attempt_token_limit = ceilings
            directory = evidence / ("stage-%02d" % (index+1))
            directory.mkdir(mode=0o700)
            before = manifest(workspace)
            available = min(session.attempt_call_limit-session.calls,
                            (session.attempt_token_limit-session.reserved)//budget.output)
            stage = dict(ticket, allowed_paths=[name], objective=(
                f"Stage {index+1}/2. Implement only the portion in {name}. "
                f"The other file {paths[1-index]} is mounted read-only. "
                "Stop after editing the current file. A separate process handles the other file. "
                f"At most {available} calls left for this stage. Use at most {max(0, available-3)} "
                "exploratory calls. Save three for editing and finishing. Locate the named "
                "function in the current file using the line hints below. Avoid unrelated files. "
                + ticket["objective"]))
            run_agent(workspace, directory, stage, feedback, budget, session=session)
            after = manifest(workspace)
            changes(before, after, {name})
            if index == 0:
                (directory/"checkpoint.json").write_text(json.dumps({"path":name,"sha":after[name][2]}))
    finally:
        session.attempt_call_limit, session.attempt_token_limit = ceilings
        with (evidence/"metrics.jsonl").open("wb") as target:
            for file in sorted(evidence.glob("stage-*/metrics.jsonl")):
                with file.open("rb") as source:
                    shutil.copyfileobj(source, target)


def run_candidate(ticket,worktree, *, validate_checks=False, evidence=None, feedback=(), budget=None, policy=None, session=None):
    if ticket.get("profile")=="local-registry" and (policy is None or not validate_checks):
        raise ValueError("local policy and independent checks required")
    if validate_checks and policy is None:
        from .checks import approve
        approve(ticket)
    evidence=worktree.parent if evidence is None else evidence
    before=manifest(worktree,skip_git=True)
    from . import m2_profile
    from .profiles import is_m2 as selects_m2
    is_m2=selects_m2(ticket)
    if is_m2 and not validate_checks:
        raise ValueError('M2 requires independent checks')
    projected=policy.projection(before) if policy is not None else (m2_profile.projection(before) if is_m2 else before)
    allowed=selection(ticket,projected)
    workspace=evidence/"workspace"
    copy_workspace(worktree,workspace,projected)
    from .generation_recovery import GUIDANCE
    from .adaptive import active
    staged = policy is not None and budget and (GUIDANCE in feedback or active.get()) and len(allowed) == 2
    agent_ticket = ticket
    if policy is not None and (staged or feedback):
        from .stage_focus import scenarios
        examples = scenarios(workspace, ticket, policy, (active.get() or {}).get("checks"))
        if examples:
            agent_ticket = dict(ticket, _protected_examples=examples)
    from . import functional
    target = functional.prepare(active.get() or {}, policy, ticket, worktree, workspace, evidence) if policy and budget and active.get() else None
    if target:
        functional.edit(target, workspace, evidence, agent_ticket, feedback, budget, session)
    elif staged:
        staged_edit(workspace, evidence, agent_ticket, feedback, budget, session)
    else:
        run_agent(workspace,evidence,agent_ticket,feedback,budget,**({"session":session} if session is not None else {}))
    after=manifest(workspace)
    changed=changes(projected,after,allowed)
    if manifest(worktree,skip_git=True)!=before:
        raise ValueError("trusted worktree changed")
    patch=candidate_diff(worktree,workspace,changed)
    (evidence/"candidate.diff").write_text(patch)
    # git apply --check does not execute the candidate or modify files.
    subprocess.run(["git","-c","core.hooksPath=/dev/null","-C",str(worktree),
                    "apply","--check",str(evidence/"candidate.diff")],check=True,timeout=60,
                   capture_output=True)
    validation={"status":"candidate","changed_paths":changed,"diff_check":True,
                "checks_executed":False,"acceptance_verified":False,
                "requested_checks":ticket["targeted_checks"]+ticket["global_checks"]}
    (evidence/"validation.json").write_text(json.dumps(validation,indent=2)+"\n")
    (evidence/"report.md").write_text("# Candidate only\n\nDiff scope and applicability checked. No business checks executed. Human review required.\n")
    if validate_checks:
        if policy is not None:
            return policy.validate(ticket,worktree,workspace,validation,evidence)
        if is_m2:
            return m2_profile.validate_m2(ticket,worktree,workspace,validation,evidence=evidence)
        from .checks import validate_fixture
        return validate_fixture(ticket,worktree,workspace,validation,evidence=evidence)
    return validation
