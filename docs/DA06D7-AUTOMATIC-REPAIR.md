# DA06D.7 — Automatic repair

Status: implementation candidate, not qualified.

## Production evidence (owner-provided logs, 17 December 2026)
Archipel #48 PR51 CI32 merged e3c93d8; #49 run 731c775d2376450ba369e845713f1fe3 rejected at 08:25:50 CET after one attempt; #50 PR52 CI33 merged 66d30ae. Correct selection order 48,49,50. #49 candidate SHA256 bf8b89a208ede0b630c0d38da3f4b704a2ca9c9cd0ef7ca551803ec94d16b606; policy SHA256 115541306b35de5d8479c408b194a4e85a1d735086cfd2ab30926c45aa7f6f01. Targeted assertion failed; four global checks passed. Candidate inserted !id inside if(id). No publication. automatic_repair_eligible=false. Supervisor returned idle. Preserve all old evidence.

## Audit and decision
contract_builder previously omitted repair and inference. worker already loads host budget; repair.execute shares Session, starts from original base, retains attempt directories, stops on noneligible failures or exhausted budget. registry validates protected inputs and all checks; repair_diagnostics supplies fixed feedback, never raw logs. Classification is heuristic, not attestation. Existing manual policies remain compatible.

## Local opt-in
Private file trust/archipel-repair.json (0600, private directory), absent means disabled. Example:
```json
{"version":1,"enabled":true,"assertion_checks":["reception-final-route-manual"],"inference":{"calls":8,"tokens":8192,"seconds":600,"output":1024,"context":32768}}
```
Only explicitly named targeted Python checks with qualified assertion rules; global regressions never repairable by this automatic policy. Exact expected assertion pinned into policy; other assertion messages fail closed. Limit bounded by ticket and permanent trust. Budget is shared inference reservation, not total wall-clock validation limit. No publication changes. Activate only while idle; changing opt-in may invalidate existing automatic proposals, deliberately fail closed. No local opt-in changed here.

## Remaining acceptance
DA06D.7a: full CI, real integration fixture with first wrong candidate and second corrected, exhaustion and independent queue continuation, budget and revocation tests. DA06D.7b: secure new-base re-admission of rejected ticket with immutable old evidence, explicit owner authorization, digest pin, fresh provenance and baseline, bounded retries and no duplicate remote publication. Existing retry.py rejects changed base; do not bypass it. Live qualification after deployment and local opt-in. Do not edit #49 or reset its state manually.
