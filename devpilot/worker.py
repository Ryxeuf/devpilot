"""Local orchestration rehearsal; never execute ticket commands or a real LLM."""
from contextlib import closing
import fcntl
import json
import re
import sqlite3
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .ticket import validate


def now():
    return datetime.now(timezone.utc).isoformat()


def git(repo, *args):
    result = subprocess.run(
        ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
         '-c', 'submodule.recurse=false', '-C', str(repo), *args],
        capture_output=True, text=True, timeout=60, check=True,
    )
    return result.stdout.strip()


class SimulatedAgent:
    """Deterministic no-op; proves orchestration, not ticket acceptance."""

    def run(self, ticket, worktree):
        return {'agent': 'simulated', 'changed': False, 'checks_executed': False}


class OpenCodeAgent:
    """Fail closed until OS isolation and independent validation are proven."""

    def run(self, ticket, worktree):
        raise ValueError('OpenCode execution is disabled pending isolation acceptance')


def run_once(ticket, repo, base, state_dir, agent='simulated', *, allow_experimental=False, validate_checks=False, budget=None, approved_base=None, policy_path=None, expected_policy_sha256=None, reserved_run_id=None, retry_context=None):
    """Run one approved ticket against a pinned local commit, retaining evidence."""
    ticket = validate(ticket)
    if retry_context is not None and (agent!='opencode' or ticket.get('profile')!='local-registry' or not validate_checks or not reserved_run_id):
        raise ValueError('retry context requires reserved generic execution')
    if reserved_run_id is not None and not re.fullmatch(r'[a-f0-9]{32}',reserved_run_id):
        raise ValueError('invalid reservation ID')
    if agent not in ('simulated','opencode') or (agent=='opencode' and not allow_experimental):
        raise ValueError('Only simulated agent enabled by default; experimental candidate requires explicit opt-in')
    policy = None
    if ticket.get('profile') == 'local-registry':
        if not policy_path or not validate_checks or agent != 'opencode':
            raise ValueError('local-registry requires explicit policy and experimental validation')
        from .registry import load
        policy = load(policy_path, repo, base, ticket)
        if expected_policy_sha256 is not None and policy.digest!=expected_policy_sha256:
            raise ValueError('approved policy digest changed')
        if "inference" in policy.data:
            from .budget import Budget
            approved = Budget.from_policy(policy.data["inference"])
            if budget is not None and (budget.calls, budget.tokens, budget.seconds) != (
                    approved.calls, approved.tokens, approved.seconds):
                raise ValueError("session limits differ from local policy")
            budget = approved
        elif retry_context is not None:
            from .generation_recovery import GUIDANCE
            from .budget import Budget
            if retry_context["diagnostic"] == GUIDANCE and budget == Budget(16, 16384, 900):
                budget = Budget(16, 32768, 900, output=2048) if len(ticket["allowed_paths"]) == 2 else Budget(8, 16384, 900, output=2048)
    elif policy_path is not None:
        raise ValueError('policy requires local-registry profile')
    if validate_checks and policy is None:
        if agent!='opencode':
            raise ValueError('checks require OpenCode candidate')
        from .checks import approve
        approve(ticket)
    if not isinstance(base, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', base):
        raise ValueError('Base must be a full Git commit SHA')
    from . import m2_profile
    from .profiles import is_m2, validate_base
    if agent=='opencode' and is_m2(ticket):
        if not validate_checks:
            raise ValueError('M2 requires checks')
        validate_base(ticket,repo,base,approved_base)
    repo = Path(repo).resolve(strict=True)
    state = Path(state_dir).resolve()
    root = Path(git(repo, 'rev-parse', '--show-toplevel')).resolve()
    if root != repo:
        raise ValueError('Repository must be its worktree root')
    if state == repo or state.is_relative_to(repo) or repo.is_relative_to(state):
        raise ValueError('State directory and repository must be separate')
    if git(repo, 'rev-parse', '--verify', base + '^{commit}') != base:
        raise ValueError('Base does not identify a commit')
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (state / 'worker.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Another worker holds this state directory') from exc
        with closing(sqlite3.connect(state / 'runs.sqlite3')) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, ticket_json TEXT NOT NULL,
                repo TEXT NOT NULL, base_sha TEXT NOT NULL, worktree TEXT NOT NULL,
                status TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
                error TEXT)''')
            if db.execute("SELECT 1 FROM runs WHERE status = 'running' LIMIT 1").fetchone():
                raise ValueError('Unreconciled run: inspect SQLite, logs and worktree before retrying')
            run_id = reserved_run_id or uuid.uuid4().hex
            run_dir = state / 'runs' / run_id
            run_dir.mkdir(parents=True, mode=0o700)
            worktree = run_dir / 'worktree'
            db.execute('INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)',
                       (run_id, ticket['id'], json.dumps(ticket, sort_keys=True),
                        str(repo), base, str(worktree), 'running', now()))
            db.commit()

            def event(name, **details):
                with (run_dir / 'events.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps({'at': now(), 'event': name, **details}) + '\n')

            def finish(status, error=None):
                db.execute('UPDATE runs SET status=?, finished_at=?, error=? WHERE id=?',
                           (status, now(), error, run_id))
                db.commit()

            try:
                event('started', ticket_id=ticket['id'], base_sha=base, agent=agent)
                if agent == "opencode" and budget is not None:
                    from dataclasses import asdict
                    event("inference_budget", **asdict(budget))
                git(repo, 'worktree', 'add', '--detach', '--', str(worktree), base)
                event('worktree_created', path=str(worktree))
                if git(worktree, 'rev-parse', 'HEAD') != base:
                    raise RuntimeError('Worktree base mismatch')
                if git(worktree, 'status', '--porcelain=v1', '--untracked-files=all'):
                    raise RuntimeError('Worktree not clean before simulation')
                if agent=='opencode':
                    if retry_context is not None:
                        event('retry_context',**retry_context)
                    from .adaptive import active
                    if active.get():
                        event("adaptive_retry",level=active.get()["level"],reason=active.get()["reason"])
                    from .repair import execute
                    result=execute(ticket,worktree,validate_checks,event,budget=budget,**({'policy':policy} if policy is not None else {}),**({'initial_feedback':(retry_context['diagnostic'],)} if retry_context is not None else {}))
                    event('agent_finished',**result)
                    if git(worktree,'status','--porcelain=v1','--untracked-files=all'):
                        raise RuntimeError('Trusted worktree changed')
                    finish(result['status'])
                    return {'run_id':run_id,'status':result['status'],'worktree':str(worktree),
                            'candidate_diff':str(run_dir/'candidate.diff'),
                            'execution_enabled':True,'acceptance_verified':result['acceptance_verified'],
                            'attempts':len(result['attempts']),'approval_status':result['approval_status']}
                result = SimulatedAgent().run(ticket, worktree)
                event('agent_finished', **result)
                if git(worktree, 'status', '--porcelain=v1', '--untracked-files=all'):
                    raise RuntimeError('Unexpected changes during no-op simulation')
                event('simulation_complete', acceptance_verified=False)
                finish('simulated')
                return {'run_id': run_id, 'status': 'simulated', 'worktree': str(worktree),
                        'execution_enabled': False, 'acceptance_verified': False}
            except (Exception, KeyboardInterrupt) as exc:
                # Record bounded diagnostics; never run issue-supplied commands.
                error = str(exc)[:2000]
                event('failed', error=error)
                finish('failed', error)
                raise RuntimeError(f'Run {run_id} failed: {error}') from exc
