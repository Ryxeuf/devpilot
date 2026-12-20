"""DevPilot CLI. Real agent execution and publication remain disabled."""
import argparse
import json
import shutil
import sys
from pathlib import Path
from .ticket import validate
from .state_path import state_path


def main():
    parser = argparse.ArgumentParser(prog="devpilot")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    check = sub.add_parser("validate")
    check.add_argument("ticket", type=Path)
    run = sub.add_parser("run-once", help="Rehearse one ticket using the no-op agent")
    run.add_argument("ticket", type=Path)
    run.add_argument("--repo", required=True, type=Path)
    run.add_argument("--base", required=True)
    run.add_argument("--state-dir", required=True, type=state_path)
    run.add_argument("--agent", choices=("simulated", "opencode"), default="simulated")
    run.add_argument("--allow-experimental", action="store_true", help="Opt in to experimental OpenCode execution")
    run.add_argument("--validate-checks", action="store_true", help="Run independent checks for the selected trusted profile")
    run.add_argument("--max-calls",type=int,default=8)
    run.add_argument("--token-budget",type=int,default=8192)
    run.add_argument("--session-seconds",type=int,default=600)
    run.add_argument("--approved-base",help="Explicit locally reviewed SHA; M2 only")
    run.add_argument("--check-policy",type=Path,help="Explicit trusted local registry JSON")
    listing=sub.add_parser("runs")
    listing.add_argument("--state-dir",required=True,type=state_path)
    review=sub.add_parser("review")
    review.add_argument("run_id")
    review.add_argument("--state-dir",required=True,type=state_path)
    review.add_argument("--digest",required=True)
    review.add_argument("--decision",required=True,choices=("approved","rejected"))
    review.add_argument("--note",required=True)
    queue=sub.add_parser("queue")
    queue.add_argument("action",choices=("sync","list","authorize","next","drain","recover","retry","retry-new-base","retry-budget","retry-generation","retry-stage","adaptive-enable","adaptive-disable","adaptive-report","adaptive-future-on","adaptive-future-off","generation-report","restart-failed","history"))
    queue.add_argument("--state-dir",required=True,type=state_path)
    queue.add_argument("--number",type=int)
    queue.add_argument("--digest")
    queue.add_argument("--repo",type=Path)
    queue.add_argument("--base")
    queue.add_argument("--check-policy",type=Path)
    queue.add_argument("--previous-run")
    queue.add_argument("--diagnostic")
    queue.add_argument("--limit",type=int,default=5)
    pub=sub.add_parser("publication")
    pub.add_argument("action",choices=("prepare","observe","plan","reconcile","protection","publish","merge"))
    pub.add_argument("run_id",nargs="?")
    pub.add_argument("--state-dir",required=True,type=state_path)
    pub.add_argument("--pr",type=int)
    pub.add_argument("--execute",action="store_true",help="Allow remote publication or merge; default is dry run")
    ci=sub.add_parser("ci",help="Read-only bounded CI monitoring")
    ci.add_argument("action",choices=("watch","list"))
    ci.add_argument("run_id",nargs="?")
    ci.add_argument("--state-dir",required=True,type=state_path)
    ci.add_argument("--polls",type=int,default=1)
    ci.add_argument("--interval",type=int,default=10)
    service=sub.add_parser("service",help="Local persistent supervisor")
    service.add_argument("action",choices=("once","run","status"))
    service.add_argument("--state-dir",required=True,type=state_path)
    service.add_argument("--interval",type=int,default=60)
    service.add_argument("--auto-deliver",action="store_true",help="Publish validated Archipel registry candidates and merge after protected CI")
    service.add_argument("--auto-admit",action="store_true",help="Qualify and admit trusted Archipel tickets")
    service.add_argument("--adaptive",action="store_true",help="Gate local registry jobs on host resources and cache framing issues")
    service.add_argument("--execute-work",action="store_true",help="Execute already locally authorized tickets")
    projects=sub.add_parser("projects",help="Local project registry and observation-only imports")
    projects.add_argument("action",choices=("list","add","sync","backlog"))
    projects.add_argument("--state-dir",required=True,type=state_path)
    projects.add_argument("--slug")
    projects.add_argument("--remote")
    dashboard=sub.add_parser("dashboard",help="Authenticated read-only dashboard (loopback by default)")
    dashboard.add_argument("--state-dir",required=True,type=state_path)
    dashboard.add_argument("--port",type=int,default=8765)
    dashboard.add_argument("--host",default="127.0.0.1")
    dashboard.add_argument("--lan-cidr")
    dashboard.add_argument("--allow-insecure-lan",action="store_true")
    dashboard.add_argument("--tls-cert",type=Path)
    dashboard.add_argument("--tls-key",type=Path)
    dashboard.add_argument("--enable-admin",action="store_true",help="Enable local sync and candidate review; LAN requires TLS")
    lab = sub.add_parser("lab")
    lab.add_argument("name", choices=("ollama", "inference", "streaming", "live", "opencode", "opencode-read", "opencode-edit"))
    lab.add_argument("--state-dir", type=state_path, default=Path.home()/".local/state/devpilot/labs")
    args = parser.parse_args()
    if args.command=="projects":
        import sqlite3
        import subprocess
        from . import projects
        try:
            if args.action=="list":
                result=projects.listing(args.state_dir)
            elif not args.slug:
                raise ValueError("--slug required")
            elif args.action=="add":
                if not args.remote:
                    raise ValueError("--remote required")
                result=projects.register(args.state_dir,args.slug,args.remote)
            elif args.action=="sync":
                result=projects.sync(args.state_dir,args.slug)
            else:
                result=projects.backlog(args.state_dir,args.slug)
            print(json.dumps(result,indent=2))
            return 0
        except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,subprocess.SubprocessError) as exc:
            print(f"Projects blocked: {exc}",file=sys.stderr)
            return 1
    if args.command=="dashboard":
        from .dashboard import serve
        try:
            return serve(args.state_dir,args.port,host=args.host,lan_cidr=args.lan_cidr,allow_insecure_lan=args.allow_insecure_lan,tls_cert=args.tls_cert,tls_key=args.tls_key,enable_admin=args.enable_admin)
        except (OSError,ValueError) as exc:
            print(f"Dashboard blocked: {exc}",file=sys.stderr)
            return 1
    if args.command=="service":
        from .service import once,serve,status,ERRORS
        try:
            if args.action=="run":
                return serve(args.state_dir,interval=args.interval,execute_work=args.execute_work,adaptive=args.adaptive,auto_deliver=args.auto_deliver,auto_admit=args.auto_admit)
            result=status(args.state_dir) if args.action=="status" else once(args.state_dir,execute_work=args.execute_work,adaptive=args.adaptive,auto_deliver=args.auto_deliver,auto_admit=args.auto_admit)
            print(json.dumps(result,indent=2))
            return 1 if result.get("status")=="blocked" else 0
        except ERRORS as exc:
            print(f"Service blocked: {exc}",file=sys.stderr)
            return 1
    if args.command=="ci":
        import sqlite3
        import subprocess
        from .ci import watch,listing
        try:
            if args.action=="watch" and not args.run_id:
                raise ValueError("run_id required")
            result=listing(args.state_dir) if args.action=="list" else watch(args.state_dir,args.run_id,polls=args.polls,interval=args.interval)
            print(json.dumps(result,indent=2))
            return 0
        except (OSError,ValueError,RuntimeError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError) as exc:
            print(f"CI monitoring blocked: {exc}",file=sys.stderr)
            return 1
    if args.command=="publication":
        import sqlite3
        import subprocess
        from .publication import prepare,observe
        try:
            from .lifecycle import plan,reconcile,protection
            if args.action=="protection":
                result=protection()
            elif not args.run_id:
                raise ValueError("run_id required")
            elif args.action=="merge":
                from .merger import merge
                result=merge(args.state_dir,args.run_id,execute=args.execute)
            elif args.action=="publish":
                from .publisher import publish
                result=publish(args.state_dir,args.run_id,execute=args.execute)
            elif args.action=="prepare":
                result=prepare(args.state_dir,args.run_id)
            elif args.action=="plan":
                result=plan(args.state_dir,args.run_id)
            elif args.action=="reconcile":
                result=reconcile(args.state_dir,args.run_id,args.pr)
            else:
                result=observe(args.state_dir,args.run_id,args.pr)
            print(json.dumps(result,indent=2))
            return 0
        except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError) as exc:
            print(f"Publication blocked: {exc}",file=sys.stderr)
            return 1
    if args.command=="queue":
        import sqlite3
        import subprocess
        from . import queue as q
        try:
            if args.action=="sync":
                result=q.sync(args.state_dir,q.fetch_issues())
            elif args.action=="list":
                result=q.listing(args.state_dir)
            elif args.action=="authorize":
                if not all((args.number,args.digest,args.repo,args.base)):
                    raise ValueError("authorize requires number, digest, repo and base")
                result=q.authorize(args.state_dir,args.number,args.digest,args.repo,args.base,args.check_policy)
            elif args.action=="restart-failed":
                from .retry import restart_failed
                result=restart_failed(args.state_dir,args.number,args.previous_run,args.digest,guidance=args.diagnostic)
            elif args.action in ("adaptive-future-on","adaptive-future-off"):
                from .adaptive import future
                result=future(args.state_dir,args.action=="adaptive-future-on")
            elif args.action=="adaptive-report":
                from .adaptive import report
                result=report(args.state_dir)
            elif args.action in ("adaptive-enable","adaptive-disable"):
                from .adaptive import configure
                result=configure(args.state_dir,args.number,args.previous_run,args.digest,args.action=="adaptive-enable")
            elif args.action=="retry-stage":
                from .stage_recovery import authorize
                result=authorize(args.state_dir,args.number,args.previous_run,args.digest)
            elif args.action=="generation-report":
                from .generation_recovery import report
                result=report(args.state_dir)
            elif args.action=="retry-generation":
                from .budget_recovery import authorize
                from .generation_recovery import LENGTH
                result=authorize(args.state_dir,args.number,args.previous_run,args.digest,automatic_error=LENGTH)
            elif args.action=="retry-budget":
                from .budget_recovery import authorize
                result=authorize(args.state_dir,args.number,args.previous_run,args.digest,guidance=args.diagnostic)
            elif args.action=="retry-new-base":
                from .rejected_requalification import authorize
                result=authorize(args.state_dir,args.number,args.previous_run,args.digest)
            elif args.action=="retry":
                from .retry import retry
                result=retry(args.state_dir,args.number,args.previous_run,args.digest,args.diagnostic)
            elif args.action=="history":
                from .retry import history
                result=history(args.state_dir)
            elif args.action=="drain":
                result=q.drain(args.state_dir,args.limit)
            elif args.action=="recover":
                if args.number is None:
                    raise ValueError("recover requires --number")
                result=q.recover(args.state_dir,args.number)
            else:
                result=q.dispatch(args.state_dir)
            print(json.dumps(result,indent=2))
            return 1 if isinstance(result,dict) and result.get("status")=="rejected" else 0
        except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError) as exc:
            print(f"Queue blocked: {exc}",file=sys.stderr)
            return 1
    if args.command in ("runs","review"):
        import sqlite3
        from .review import list_runs,decide
        try:
            result=list_runs(args.state_dir) if args.command=="runs" else decide(args.state_dir,args.run_id,args.digest,args.decision,args.note)
            print(json.dumps(result,indent=2))
            return 0
        except (OSError,ValueError,sqlite3.Error) as exc:
            print(f"Review blocked: {exc}",file=sys.stderr)
            return 1
    if args.command == "lab":
        from .labs import ollama_lab
        import subprocess
        try:
            if args.name in ("opencode","opencode-read","opencode-edit"):
                from .opencode_lab import opencode_lab
                return opencode_lab(args.state_dir, {'opencode':'text','opencode-read':'read','opencode-edit':'edit'}[args.name])
            if args.name == "live":
                from .live_lab import live_lab
                return live_lab(args.state_dir)
            return ollama_lab(inference=args.name == "inference", streaming=args.name == "streaming")
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"Lab failed: {exc}", file=sys.stderr)
            return 1
    if args.command == "doctor":
        tools = {name: shutil.which(name) for name in ("git", "opencode", "ollama", "gh")}
        print(json.dumps({"python": sys.version.split()[0], "executables": tools,
                          "execution_enabled": False}, indent=2))
        return 0 if all(tools[name] for name in ("git", "opencode", "ollama")) else 1
    try:
        if args.ticket.stat().st_size > 256_000:
            raise ValueError("ticket exceeds size limit")
        ticket = validate(json.loads(args.ticket.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(f"Invalid ticket: {exc}", file=sys.stderr)
        return 2
    if args.command == "run-once":
        from .worker import run_once
        import sqlite3
        import subprocess
        try:
            from .budget import Budget
            budget=Budget(args.max_calls,args.token_budget,args.session_seconds)
            result = run_once(ticket, args.repo, args.base, args.state_dir, args.agent, allow_experimental=args.allow_experimental, validate_checks=args.validate_checks,budget=budget,approved_base=args.approved_base,policy_path=args.check_policy)
        except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
            print(f"Run blocked or failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 1 if result['status']=='rejected' else 0
    print(json.dumps({"id": ticket["id"], "status": "valid", "execution_enabled": False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
