# DA06D.8 — Budget partition

Observed #49 run 9b7e32913cd448b6ad26bd88c8f877c2: seven calls in attempt 1, authorized assertion failure, one call in attempt 2, budget exhausted. Original rejected run 731c775d2376450ba369e845713f1fe3 retained. No local evidence modified.

Owner-approved target: 24 calls, 24576 reserved output tokens, 900 seconds, output 1024, context 32768, reserve_percent 50 in private archipel-repair.json (version 1). Existing configurations unchanged. First attempt capped at 12 calls and 12288 reserved tokens; unused capacity rolls forward. Shared deadline, not a separate time guarantee. No refund based on reported usage. Refusal reasons are fixed labels. Repair guidance is fixed host text, never raw logs. Independent checks and publication gates unchanged.

Remaining: secure fresh-policy admission after terminal budget failure (existing restart-failed pins old policy and is insufficient); test full integration, including first-attempt exhaustion, archive and provenance checks, and live qualification. Do not deploy or retry #49 until recovery is implemented and validated. No claim of live qualification.
