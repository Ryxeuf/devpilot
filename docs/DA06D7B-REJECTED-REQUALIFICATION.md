# DA06D.7b — Rejected run requalification

Local operator command: python3 -m devpilot queue retry-new-base --state-dir STATE --number NUMBER --previous-run RUN --digest DIGEST

One explicit authorization per issue. Idle queue required. Verify historical automatic binding, policy digest, terminal worker identity, rejected evidence and candidate digest, current immutable GitHub provenance and absence of old remote branch/PR or publication ledger. Archive old binding and evidence hashes transactionally before returning to pending. No worker execution or remote writes in this command. The supervisor must perform fresh admission, baseline qualification and reservation. Old candidate is never applied. Changed or withdrawn ticket stays pinned. Existing same-base retry unchanged.

Historical policy is checked against its stored digest, not rebuilt with the new repair opt-in. Current trust and provenance remain mandatory. No automatic replay of old logs. Local owner may enable repair separately. Limitations: remote snapshots are not atomic; later admission must revalidate. Archive hashes cover root validation, diff and report, not all attempt files. Live qualification remains pending. Original #49 run not modified.

Audit: archived hashes and absence of old remote publication are rechecked at automatic guard (admission, dispatch, publication); manual policy and old base are refused. Fresh provenance must match archived identity except base and provenance digest. CI57: 507 tests passed before hardening; subsequent CI required.
