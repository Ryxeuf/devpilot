# DA06D.8 — Budget partition

Observed #49 run 9b7e32913cd448b6ad26bd88c8f877c2: seven calls in attempt 1, authorized assertion failure, one call in attempt 2, budget exhausted. Original rejected run 731c775d2376450ba369e845713f1fe3 retained. No local evidence modified.

Owner-approved target: 24 calls, 24576 reserved output tokens, 900 seconds, output 1024, context 32768, reserve_percent 50 in private archipel-repair.json (version 1). Existing configurations unchanged. First attempt capped at 12 calls and 12288 reserved tokens; unused capacity rolls forward. Shared deadline, not a separate time guarantee. No refund based on reported usage. Refusal reasons are fixed labels. Repair guidance is fixed host text, never raw logs. Independent checks and publication gates unchanged.

Remaining: secure fresh-policy admission after terminal budget failure (existing restart-failed pins old policy and is insufficient); test full integration, including first-attempt exhaustion, archive and provenance checks, and live qualification. Do not deploy or retry #49 until recovery is implemented and validated. No claim of live qualification.

Recovery candidate: queue retry-budget --number 49 --previous-run 9b7e32913cd448b6ad26bd88c8f877c2 --digest 26f85cf29ebf13edc04e980a9387217183da29f9b30dd4070ae2b3de3433dfc4 --state-dir STATE. Requires stopped service, private opt-in with exact new budget and reserve_percent 50, terminal failed identity, immutable old binding, no publication, fresh qualification. Prior rejected archive retained. New archive hashes selected attempt artifacts. No local execution yet. CI59 passed before recovery changes; final CI and integration audit required. Live qualification requires local Ollama and verification of both old evidence trees, new run, independent checks, CI, merge and idle.

## DA06D.8d — audited recovery contract

The local operator stops the service and explicitly invokes retry-budget with the
exact failed reservation and ticket digest. The command performs no inference,
candidate replay, publication or remote write. A valid historical auto-contract
and qualification bundle, terminal worker identity/error and latest attempt
diagnostic are required. The renewed policy changes only inference limits and the
repair reserve (and, if main advanced, the base); trust, check definitions, repair
eligibility, catalog and protected-oracle rules must remain identical. Fresh
baseline qualification is mandatory before ready. The renewed base and policy
digest are pinned; later advancement or revocation blocks execution.

Both historical run trees are preserved in place: the rejected-run archive is
reverified and its selected root/attempt evidence is hashed, and the exhausted
run's events and selected attempt artifacts are hashed. Worktrees/workspaces are
never reused. Evidence files are checked for symlinks, ownership and bounded size.
The recovery and retry-history records plus pending transition are atomic.
Dispatch consumes the single authorization with its new reservation; subsequent
generic retry/restart or reservation reset cannot bypass it. Publication rechecks
both archives, the exact new reservation and policy. A failed/interrupted consumed
recovery requires manual investigation, not another automatic run. Optional
--diagnostic accepts a locally supplied single printable line (1000 bytes max);
otherwise only fixed host guidance enters the prompt. No historical raw logs,
diffs or agent output are forwarded. queue history exposes the new reservation.

The 50% reserve protects calls and reserved output tokens, not wall time.
A first-attempt partition refusal without a verified candidate aborts rather
than granting access to repair quota. Per-attempt cumulative budget and fixed
refusal labels are recorded. The 900-second shared deadline is unchanged.

Integration tests exercise actual Git, SQLite, fresh admission, the worker and
independent checks with GitHub observations and OpenCode responses substituted.
Cases include two historical runs, same/advanced base, forced assertion repair,
publication guard, immutable evidence, revoked provenance, changed check policy,
manual policy bypass, lock contention, interrupted transaction, digest
withdrawal and consumed reservation. The development sandbox blocks NETLINK_ROUTE
and Unix sockets; a local-only fixture runner substitutes sandbox checks for
debugging and is not an isolation qualification. The unchanged GitHub CI must
run the actual Bubblewrap suite before merge.

## DA06D.8e — local qualification

After the merged revision is installed and the private opt-in is verified, use
retry-budget once, then inspect pending/ready and queue history before restarting
the service. Verify the third run is distinct, both prior evidence trees remain
unchanged, budget 24/24576/900 and reserve 50%, targeted and global checks pass,
CI succeeds and the publication is merged before declaring #49 done. If a
guard refuses or another exhaustion occurs, stop and retain all three runs.
Live Ollama and actual Archipel delivery remain local qualification, not CI proof.
