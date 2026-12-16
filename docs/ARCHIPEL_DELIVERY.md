# Archipel delivery — MVP backlog


15/12/2026 — DevPilot PR #30 merged 773cd50; Archipel maintainer follow-up #10 merged 9a05412. PR #31 moves focus to actual Archipel MVP delivery. Static audit of main 9a05412 finds M2.2.4c existing interpolation, lightweight position polls, full snapshot sync, map cache and HUD FPS; simulated canvas motion test does not measure browser rendering. Six framing issues created in Archipel #11–16; roadmap/documentation PR #17 at 530d82b. Priorities: PERF-01 instrumentation, PERF-02 real baseline, PERF-03 measured optimization, GEO-01 authority audit, GEO-02 coherent geography, SIM-01 continuity audit. These are unlabelled framing issues, not executable DevPilot tickets. No authorization, worker changes or measurements. Next prepare independent PERF-01 oracle, exact local policy and executable envelope after roadmap merge. Actual browser performance remains unmeasured. Keep human review and remote write gates. Existing supervisor observe-only. Future improvement: expose planning backlog separately from executable queue, reconcile CI ledger presentation, adaptive scheduling, incident qualification.

## Delivery protocol

1. Select one narrowly scoped ticket with explicit contract and independent test. Prepare trusted test in separate maintainer PR. Establish negative baseline (where appropriate) and green regressions on exact merged base.
2. Convert framing issue to strict devpilot envelope, label only after review; local authorization still mandatory. Pin exact base and local check policy; no agent access to test/CI writes. Sequential tickets must be rebased and reauthorized on fresh main.
3. Execute bounded worker, inspect evidence and real browser results as applicable. Approve exact candidate only after acceptance; use guarded publish/merge and reconcile. Add new oracle to required CI separately if preparation needs a red test.
4. Keep source records, existing design history, version/tag rules and explicit human gates. Do not equate imported tickets with approved work.

## References

- https://github.com/Ryxeuf/archipel/pull/17
- https://github.com/Ryxeuf/archipel/issues/11
- https://github.com/Ryxeuf/archipel/issues/12
- https://github.com/Ryxeuf/archipel/issues/13
- https://github.com/Ryxeuf/archipel/issues/14
- https://github.com/Ryxeuf/archipel/issues/15
- https://github.com/Ryxeuf/archipel/issues/16

16/12/2026 — PERF-01 Archipel prep #18 merged 40451993c0de0fde125d9d42871b535c6f30f673. Maintainer baseline logs: Perf disabled PASS; enabled assertion Missing opt-in performance API (expected); crew, atlas, course, M2 historical suite PASS; motion stalls 0, maxStep 0.4500000000000455. No actual browser measurement. Policy generator pins this exact base, editable play.html and PROJECT_STATUS.md only, five independent checks, at most two attempts, repair restricted to recognized assertion category (Python wrapper around Node may classify failure as unknown; do not assume repair). Label ready after policy preparation, explicit local authorization still required. Browser smoke test of candidate mandatory before approval. No code change in DevPilot engine. No automatic remote writes.

16/12/2026 — PERF-01 incident run ebcd4e519ff44d03b1c0538f1b2fa15c: terminal failed, 139.51 s, 4 completed calls, 4096 reserved; OpenCode read 50 KB first 708 lines of play.html and historical documentation, emitted textual tool-call markup and length termination without verified edit. Exact underlying generation cap not established. Resilience increment: CLI rejects empty and checkout-contained state paths before side effects; service reports resolved state directory; dispatcher links exact terminal failed runs while retaining manual recovery for ambiguous reservations; bounded diagnostic classification and targeted read/edit guidance. No automatic retry, no change to default inference budget, no new authority. Existing incident still requires explicit queue recover. Tests authored, not run here. Next: host-selected per-call cap and transport lab, split PERF-01 with smaller oracles; preserve original failed evidence. Web recovery and automatic retry deferred.

### Contrôle du 16 décembre 2026
Lecture seule des deux registres locaux. Le ticket 11 est déjà failed avec le run
ebcd4e519ff44d03b1c0538f1b2fa15c terminé en échec. Aucun recover rejoué,
aucune relance. Les deux unités utilisateur sont actives, superviseur en observation.
La récupération passée ne démontre pas la réconciliation automatique.
Tests temporaires avec worker simulé et SQLite réel, 282 tests réussis au total,
git diff --check propre. Pas de nouveau run réel. En plus de la réservation,
du contenu du ticket, du dépôt et de la base, la réconciliation exige ticket_id
et finished_at. Sept divergences testées restent running. drain conserve le
résultat failed et s'arrête. Ajout du contrôle PR en lecture seule sans secrets
ni identifiants Git persistants, car aucun workflow ne couvrait cette branche.
