# DA06D.6 — Final qualification protocol

Prerequisite: DA06D.5b latest exact-head CI green, no skipped tests, review and merge. CI47 passed 485 tests before audit additions. Audit adds ledger identity and fresh authorization checks around retirement, rejects null PR identity, exercises more than ten archives.

## Acceptance
- Record deployed DevPilot SHA, service flags, local trust digests and GitHub ruleset; no secrets.
- Run full unittest suite on local CachyOS, zero skips; record sandbox runtime and model version.
- Reconcile historical DA06A/B/C evidence, including initial queue selection and final idle cycle.
- Disposable fixtures: stale unpublished, closed stale PR, close response lost, revoked contract, changed head, merge/reopen divergence, archive limit, exhausted requeue, failed dependency, concurrent supervisor and interrupted SQLite transaction.
- Verify old run evidence remains readable, new run has distinct reservation and fresh qualification.
- Real authorized Archipel pilot: independent reception, exact diff, CI exact head, merge and issue closure; no forced failures on production.
- Record actual evidence and unresolved limitations; do not claim reliability from a small sample.

Residual limits: no atomic compare-head close in GitHub; branch-only partial publications require manual resolution; archived audit cost grows linearly. No deployment or real pilot executed by this documentation change.
