# DA-06D.4 — Intégrité des contrats

PR62 CI35 success, merge e91181a. Audit: automatic guard verifies immutable record, provenance, trust, proposal, qualification and artifact manifest. Publisher rechecks before push and PR creation; merger rechecks before ready and merge. Existing merged branch previously bypassed verify_ticket before reconciliation. Candidate adds a check on that path.

Important: an externally merged PR normally closes its issue, and provenance also pins main. A normal completed merge interrupted before local reconciliation may therefore be rejected by this new check. Do not merge this candidate until recovery semantics are qualified; distinguish trusted merge intent and external merge, do not relax provenance for remote writes.

Prepublication also currently calls the full guard, which pins remote main; real automatic stale candidates may be blocked rather than isolated. Need separate read-only provenance comparison allowing only base change, preserving all other checks. No authorization to publish on stale base.

Required tests: edited body (including reverted edit), revoked label, changed author, modified artifacts, revoked trust at dispatch/push/create/ready/merge; interrupted trusted merge versus external merge. Network mocked; no production writes. This lot is an audit and candidate, not qualified.

## Candidate implementation

Persistent exact merge intent before gh merge; shared publication lock for reconciliation; historical base comparison restricted to read-only isolation. Unit fixtures added. CI pending. Intent proves authorization to attempt merge, not actor identity; legacy merges without intent require manual reconciliation. Full integration and existing fixture compatibility must be checked before merge.

CI #36: two legacy reconciliation fixtures lacked intent. Corrected fixtures and negative tests; CI #37 success on 0372435. Added real trust/provenance fixtures and DA05 qualified historical contract integration with Git/Bubblewrap. Latest CI required; Bubblewrap tests may be skipped depending on runner. No production deployment.
