# Qualification réelle DevPilot — PR #30

15/12/2026. PR #29 merged 9154e3e. Archipel prep PR #7 merged b6de383125039760bfd949ce223e03b1d5dd1458; issue #8 ARCHIPEL-CREW-ORDERS-001, dependency #5. Independent crew oracle intentionally red until corrected; agent must not edit tests/CI. Existing atlas oracle added to required CI.

## Baseline acceptance — measured on CachyOS
Maintainer supplied actual terminal output at 21:21 CET. Detached worktree at b6de383. Crew assertion line 21 fails on collection None: command.orders is not iterable. Atlas malformed requests PASS; M2 course magnitude guard PASS; historical M2 regression suite PASS (motion, atlas, positions, HTTP navigation). Motion stalls 0, maxStep 0.4500000000000455, capped/stop true. Entire command sequence displayed 10 s. No inference yet. The crew oracle covers malformed/no-op envelopes, not exhaustive valid gameplay orders.

## Next stages
Generate local policy with examples/crew_qualification_policy.py --repo REPO --base BASE; save privately outside repo and inspect. Policy pinned to exact negatively qualified base; four independent checks, two attempts, repair only on recognized crew assertion failure. Sync and inspect exact issue #8 payload/digest. Ensure no other ready/running tickets. Authorize locally, stop observe-only supervisor and execute one service once --execute-work cycle; keep dashboard running, monitor /live and /resources. Restore observer service afterward. Record run ID, attempts, validation, checks, budget and resource samples. Preserve source checkout and evidence. Review exact diff before approval, explicit publication dry run then execute, monitor required CI, guarded merge dry run then execute only after human acceptance. On failure stop and inspect, no blind retries. No persistent execution enablement or unattended remote writes.

After successful candidate, separate maintainer PR adds new crew oracle to required CI. No game version change in prep; follow Archipel versioning rules for game change. Actual lifecycle evidence pending. No new engine code or permissions.
