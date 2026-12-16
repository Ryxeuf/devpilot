# DA-06D.5 — Requalification automatique

DA06D.4: PR63 merged bb5aa0b, CI43 476/476, zero skips.

First conservative implementation: only automatic contracts isolated before publication, with no remote branch or PR. Verify historical contract and exact isolation evidence, observe remote base and absence again under publication then queue locks. Archive complete old queue binding and isolation evidence in queue.sqlite3 atomically with reset to pending. Limit two archived runs per issue, persistent across restart. Existing admission must qualify again; existing dispatcher reserves a fresh run. Old runs, policies and evidence retained. Archived runs remain under read-only remote audit. No remote writes in requalification.

Excluded: published/partially published remote candidates, CI failure, manual contracts, revoked provenance, uncertain remote state. Existing audit cap of ten includes archived runs; exceeding it blocks for manual review. Qualification rejection uses existing admission behavior; the limit counts requeued candidates, not admission polls. No automatic closure of old PRs. Tests use actual SQLite with mocked remote and guard; full real admission/dispatch integration still required. CI pending.

## DA06D.5b candidate

Pin archived digest on queue sync. Persist exact retirement intent before closing a stale PR; no branch deletion, no new run until remote closed/unmerged confirmation. Lost response resumes by reading remote state. Archived runs excluded from active isolation cap but all audited (linear cost). Tests cover lost response, digest change, lock contention and previous rollback. GitHub has no atomic compare-head close operation; concurrent external changes remain a residual race, and remote identity is checked again after close. Partial branch without PR remains isolated. CI pending; no deployment.
