# Roadmap

Décision du 10 décembre 2026 : dépôt indépendant créé pour réutiliser l'orchestration sur plusieurs projets. Archipel est le pilote. Voir https://github.com/Ryxeuf/archipel/issues/1 et les ateliers du dépôt Archipel.

| Lot | Périmètre | État |
|---|---|---|
| v0.1a | Contrat JSON, CLI doctor/validate, tests du contrat | Bootstrap |
| v0.1b | Worktree, exécution OpenCode isolée, journal SQLite/JSONL | Simulation implémentée ; isolation OS et OpenCode réel à réaliser |
| v0.1c | Validation indépendante, correction bornée, rapports, B03 | À réaliser |
| v0.2 | GitHub Issues/Projects, dépendances, Ready autorisé, réconciliation | À réaliser |
| v0.3 | PR, protection main, CI, auto-merge et réparation distante | À réaliser |
| v0.4 | systemd, pause/reprise, supervision web, métriques | À réaliser |

Un seul modèle en mémoire et un seul ticket actif initialement. Pas de framework multi-agent, Redis ou Kubernetes au MVP. Pas de publication avant recette de sécurité. Le statut Done signifie fusion confirmée, et non simple réussite locale.

Voir [la recette intermédiaire v0.1b](V0.1b.md). La publication du worker simulé ne valide pas les garde-fous d'exécution réelle.

### Laboratoires v0.1b

B05-A, B05-B, B05-C.1 et B05-C.2 : recettes locales rapportées conformes le 10 décembre 2026. B05-C.3 : relais Unix en lecture seule et laboratoire implémentés, tests et recette locale à exécuter. B05-C.4 : inférence et limites à réaliser. B05-D/G et B06 restent ouverts. Voir [B05-C](B05-C.md).

B05-C.3 : recette fonctionnelle rapportée conforme, PR #1 fusionnée. B05-C.4a : inférence non streamée de laboratoire implémentée, recette à réaliser. B05-C.4b : streaming SSE et durcissement à réaliser avant OpenCode.

Recette locale du 10/12/2026 : B05-C.3 et B05-C.4a validés fonctionnellement, 24/24 tests en 0,208 s. B05-C.4b SSE et durcissement restent ouverts.

B05-C.4b1 : transport SSE tamponné et quotas de laboratoire implémentés, recette ouverte. B05-C.4b2 : streaming temps réel, outils structurés et durcissement restent à réaliser.

Recette locale B05-C.4b1 : 32/32 tests réussis en 0,189 s et 9/9 contrôles fonctionnels SSE. B05-C.4b2 reste ouvert. Fusion à confirmer.

PR #3 fusionnée. B05-C.4b2 : prototype SSE progressif et outil inerte lab_echo, recette ouverte ; compatibilité OpenCode générale et durcissement restent à réaliser.

B05-C.4b2 : recette locale rapportée réussie (40/40 tests, 2/2 inférences, tool calling lab_echo et retour structuré). B05-D prochain : compatibilité OpenCode en laboratoire ; B05-F/G obligatoires avant activation du worker. Usage SSE absent, budget réservé uniquement.

B05-D.1 : probe OpenCode texte seul implémenté ; recette locale ouverte. Lecture outillée et compatibilité générale à réaliser avant B05-E.

B05-D.1 : recette locale rapportée réussie le 14/12/2026, 48/48 tests en 0,176 s et OpenCode 1.19.6 transport SUCCESS. B05-D.2 lecture outillée prochain ; budgets adaptés aux appels auxiliaires, sécurité et usage réel des tokens restent ouverts.

PR #5 fusionnée. B05-D.2 et B05-E : laboratoires groupés lecture et édition de fixture implémentés, recette ouverte ; B05-F/G puis B06 restent requis avant ticket réel.

B05-D.2/E : recette locale rapportée réussie le 14/12/2026, 55/55 tests en 0,164 s, read SUCCESS et edit SUCCESS. Prochaine livraison groupée B05-F/G/B06 : supervision, sécurité et intégration du worker, sans activation avant recette. B03 ticket Archipel ensuite.

PR #6 fusionnée. B06 : worker candidat expérimental implémenté, recette fixture ouverte ; B05-F/G et checks indépendants restent à finaliser avant B03.

B06 : recette nominale worker candidat réussie sur fixture le 14/12/2026, run 2772d7851c4a47b5bbc211eb3b56362f, diff exact et applicable, dépôt source et worktree inchangés. Tests unitaires de la PR #7 non rapportés dans ce retour. B05-F/G et checks indépendants restent ouverts ; aucun usage Archipel autorisé à ce stade.

PR #7 fusionnée, 62 tests rapportés validés. v0.1c : profil de checks statiques fixture et durcissement partiel implémentés ; recette ouverte. Checks Archipel, B05-F/G complets et autocorrection restent ouverts.

PR #8 : recette locale rapportée réussie le 14/12/2026, 70/70 tests en 0,194 s, run 8d3dcbbccebd4f09b66b14bc552bde49 validated, checks statiques fixture/verify PASS, dépôt original propre. Prochaine priorité : profil Archipel de confiance et recette OS B05-F/G, puis premier ticket B03. Pas encore de validation métier générique.

PR #8 fusionnée. B03 : profil pilote M2 figé bf4cb4b, projection minimale, checks confinés, ticket proposé ; recette locale ouverte. Sécurité exhaustive et autocorrection restent ouvertes.

B03 première exécution réelle : 75/75 tests, 5/5 checks et préflight, mais faux positif métier détecté en revue (coordonnées décimales rejetées). Candidat refusé, test ciblé et ticket renforcés, nouvelle recette requise avant fusion.

B03 seconde recette locale : 75/75 tests en 0,186 s, 5/5 checks renforcés, correctif conforme en revue du diff, dépôt original propre. Run 5f7397611c0c4549aabf381bd74c81e2. Contrôle négatif sur base et ancien candidat encore à réaliser ; PR #9 reste brouillon. Prochaine priorité : boucle de réparation et traçabilité de l'approbation humaine.

PR #9 fusionnée. PR #10 : contrôle négatif automatique M2 et réparation bornée par check, preuves par tentative, empreinte du candidat et approbation pending. Recette ouverte ; sécurité exhaustive et profils génériques restent ouverts.

PR #10 : recette nominale M2 rapportée réussie, run 5519e95cafbe4e2fb5a9e93c55d0350f, contrôle négatif de la base confirmé, 5/5 checks candidat, approbation pending, première tentative sur deux. 80 tests unitaires non rapportés dans ce retour, réparation réelle non sollicitée. Budget réservé 8192 atteint. Prochaines priorités : profils réutilisables, budgets et approbation persistante.

PR #10 fusionnée. PR #11 : sélection de profil indépendante de l'ID, SHA explicitement approuvé, budgets locaux bornés et revue SQLite liée au diff. Registre générique de checks encore ouvert ; recette locale requise.

Recette locale rapportée le 14/12/2026 par capture : run 66e5bdca51d54c2f912615ce85fede03, M2 base historique, options 16 appels / 16384 tokens réservables / 900 s, statut validated, acceptance_verified=true, attempts=1, approval_status=pending, durée terminal environ 102 s. Commande runs fonctionnelle. Diff, métriques détaillées, résultat des 86 tests et persistance effective d'une décision humaine non visibles ; restent à confirmer. Aucun résultat de consommation réelle ni publication démontré.

Recette complémentaire rapportée : 86/86 unittest en 0,217 s. Run 66e5bdca51d54c2f912615ce85fede03 : 5/5 checks, préflight PASS, diff conforme en revue, SHA256 0903b517b22bed2228fa5015783fc2689f22ba87586b894ba0d6980805de8f8c, 8 inférences complètes (80,698508 s cumulées), 8192/16384 tokens réservés, usage absent. Dépôt Archipel propre. Décision approved persistée pour le run antérieur 5519e95cafbe4e2fb5a9e93c55d0350f, SHA256 7c7a64f06cd3396645fb0d50d8d09127db7d9b6c9522f1b79b259a27077989ea, base bf4cb4bc3995d8bee76a4adbcc7abc314c81b9b4, date 2026-12-14T21:13:00.843583+00:00. Nouveau run pending. Aucun patch publié. Recette nominale PR #11 réussie ; dépassement du précédent plafond de huit appels non exercé en réel, profil générique et sécurité exhaustive encore ouverts. Prochaine priorité : ingestion GitHub et queue persistante avec autorisation locale.

PR #11 fusionnée. PR #12 : ingestion GitHub en lecture seule, queue SQLite, autorisation par digest et base, priorité, déduplication et dépendances bloquantes. Profil M2 historique seulement ; recette ouverte, pas de publication.

Recette nominale A–H de la PR #12 déclarée intégralement validée par Rémy le 14/12/2026. Résultats bruts et nombre de tests effectivement exécutés non transmis ; 94 tests attendus. Pas de preuve d'exécution réelle d'un ticket depuis la queue ni de publication. Prochaine priorité : publication contrôlée d'un diff approuvé, réconciliation GitHub/CI et extension du registre des checks. Dépendances et sécurité exhaustive restent ouvertes.

PR #12 fusionnée. PR #13 : préparation locale d'une branche approuvée et observation PR/CI liées au commit. Push et fusion manuels, dépendances encore bloquées, registre générique et sécurité exhaustive ouverts. Recette à réaliser.

Recette locale A–E du 14/12/2026 déclarée conforme par Rémy. Captures : commit DevPilot ARCHIPEL-B03-001, diff conforme, main bf4cb4b inchangée, publication SQLite prepared pour run 5519e95cafbe4e2fb5a9e93c55d0350f. Tests (99 attendus) et idempotence confirmés globalement par utilisateur, logs détaillés non transmis. Aucun push, PR Archipel ni observation CI démontrés. Recette distante et garde-fous de publication automatique restent ouverts.

PR #13 fusionnée. PR #14 : plan de publication explicite, diagnostic des protections, réconciliation fusion/main et dépendances avec réautorisation de base obsolète. Aucun push automatique. Registre générique, sécurité exhaustive et reprise de crash restent ouverts ; recette locale à réaliser.

Recette locale rapportée le 15/12/2026 : 103/103 unittest en 0,282 s. Plan du run 5519e95cafbe4e2fb5a9e93c55d0350f réussi ; commit préparé d2b86b65f73a9e5ebf8f280a3f184007845ead80, base distante bf4cb4bc3995d8bee76a4adbcc7abc314c81b9b4, automatic_publication=false. API protection classique main : HTTP 404 Branch not protected ; API rulesets : []. Aucun check obligatoire identifié ; aucune autorisation de push/fusion automatique. Publication prepared persistée, issue #2 pending sans run ni base, checkout Archipel propre. Pas de publication distante ni réconciliation réelle démontrée. Priorité suivante : registre de checks réutilisable et sécurité, définition d'une politique CI avant automatisation. Recette nominale locale acceptée.

PR #15 (draft): opt-in local JSON check registry for run-once, pinned project/base, projected protected scripts, mandatory identifiers, confined execution and evidence digest. Historical profiles retained. Ten registry unit tests added; local suite and actual sandbox recipe pending. Queue integration, negative baseline, exhaustive security and CI automation remain open.

PR #15 local recipe on 35b206c: 113/113 tests (0.286 s), registry 10/10 (0.005 s), CLI confirmed; actual Bubblewrap fixture negative AssertionError then positive PASS (0.063633 / 0.031582 s). No inference or end-to-end worker run. SQLite ResourceWarnings observed; explicit connection closing and conservative generic retry blocking added for finalization, pending final regression. Next: registry/queue integration and durable execution. CI protections and automatic publication remain open.

Final local regression reported 15 December 2026 on f8afddc: 113/113 unittest in 0.537 s with tracemalloc=5 and ResourceWarning explicitly enabled; no ResourceWarning visible. git diff --check produced no diagnostics; both checkouts clean, Archipel HEAD bf4cb4bc3995d8bee76a4adbcc7abc314c81b9b4 unchanged. Updated CLI help wording not re-reported; option previously confirmed. Nominal local acceptance complete; full generic worker/inference, Node runtime recipe, generic failure classification, queue integration and exhaustive isolation remain unvalidated. No automatic publication enabled. Ready for human review and manual merge.

PR #15 merged (d38b082). PR #16 draft: Archipel generic ticket ingestion, explicit per-ticket local policy binding, digest recheck in worker, bounded queue drain and reserved run identity with manual recovery. Six queue tests added, not executed here. Multi-project routing, automatic recovery of ambiguous running workers, full generic OpenCode recipe and automatic publication remain open.

Recette locale rapportée le 15/12/2026 sur la branche PR #16 (commit 85235f1) : étapes A–D déclarées conformes par Rémy (119 tests globaux et 14 tests queue attendus, chiffres et logs non transmis ; migration confirmée verbalement). Recette E confirmée par capture : QUEUE END-TO-END SUCCESS ; véritable dépôt Git temporaire, queue/worker et checks Bubblewrap, snapshot GitHub et remote_main simulés, édition déterministe à la place du LLM. Tickets #2 puis #1, deux runs validated, acceptance_verified=true, attempts=1, approval_status=pending ; runs 26fcc9582a274d1db3c35e0aebc3e873 et ea484c5689a64285a517e17831ecf8ac. Drain termine idle ; assertions sur identité réservation/run, empreinte de politique, intégrité du dépôt source et base inchangée franchies. Aucune publication, aucune inférence réelle. Recette nominale acceptée pour revue humaine. Récupération d'un run terminal après interruption réelle, arrêt brutal d'un worker, concurrence réelle, sécurité exhaustive, multi-projets, publication et CI automatiques non validés. Prochaine priorité : recette réelle d'un ticket générique depuis GitHub et publication contrôlée avec protections CI avant toute fusion automatique.

PR #16 merged (0315730). PR #17 phase A draft: first real generic B03 pilot prepared in Archipel (9411ae3), issue #2 migrated; independent trusted tests, CI PR workflow and scoped AGENTS.md exception, no game code change. Pinned sandbox baseline recipe and generic publication queue-binding evidence gate added. Five publication tests added, not run here. Next: baseline and one real local LLM run, review, manual publication/CI observation, validate protections before any automatic publication or CI repair. Multi-project routing, crash/concurrency and exhaustive security remain open.

Recette réelle B03 générique rapportée le 15/12/2026 : suite unitaire confirmée OK par Rémy (124 attendus, sortie brute non fournie), contrôle négatif sandbox B03 GENERIC BASELINE SUCCESS, suite historique PASS. Issue Archipel #2 importée via GitHub, digest 002f4af03778fe69e9b6f3e443ddc32bf5f1f52eee7c14d585eb80a889c50241, base 9411ae33f518d3e41cd98715419a7b0574f8258c, politique f59fa109dcc3269ea45fbd06ad4e622442ca77dd9ebda4f44a6a926dc94e2338. Run réel 01e5a49fd2734c63b4e7bd654adc7ed4 validated, une tentative, deux checks PASS (0.514352 s garde, 9.285662 s régressions), empreinte candidat 79b0c92cc5d0036827f0d2ba8516b0df5ff93dfd96ee7927a415c386656ecf2a identique au sha256sum. Réservation/run concordants, checkout source propre et SHA inchangé. Revue du diff : garde Math.abs > Number.MAX_SAFE_INTEGER avant calcul de distance, finitude et clamp préservés, trace dans les deux fichiers autorisés ; réserve documentaire : la phrase 'Aucun changement de logique du jeu' est imprécise pour cette correction de comportement, à clarifier dans la documentation de publication. Durée started→agent_finished 86.186 s ; sept appels (six complets, un interrompu), cumul 73.539 s, 7168 tokens réservés sur 16384, usage réel indisponible. Revue humaine SQLite encore pending, aucune publication. Main Archipel toujours non protégée lors de la vérification distante. Pas de nouvelle inférence requise pour la recette de publication manuelle du candidat exact. Automatisation push/merge, réparation CI et sécurité exhaustive non validées.

15/12/2026 — première publication réelle : branche devpilot/01e5a49fd2734c63b4e7bd654adc7ed4, commit 09728322d7229e95c221a2c963aa7ba7a705e184, Archipel PR #3, CI 49557701594 success (job m2-navigation, deux suites PASS). Ruleset Main 29588722 actif, PR obligatoire, check m2-navigation GitHub Actions 15368 obligatoire, strict, sans bypass, suppression/force push interdits. Fusion distante vérifiée : 543dddd51e35a07319b0db8e0317fc6ab07953ad. Réconciliation locale et queue done confirmées globalement par Rémy, sortie brute non fournie. Ajout du diagnostic read-only publication protection : protections classiques et règles effectives de main, lecture des détails des rulesets pour exemptions; absence de preuve ne vaut pas absence d'exemption. Pas de décision d'autorisation automatique fondée sur ce diagnostic; règles héritées/non accessibles et permissions insuffisantes restent des limites. Quatre nouveaux tests non exécutés ici. AGENTS.md Archipel à harmoniser via PR distincte, désormais main protégée. Prochaine priorité après recette : publication automatisée contrôlée, séparée de la fusion automatique et de la réparation CI.

PR #17 merged 69a29a6; final acceptance confirmed by maintainer. PR #18 draft: explicit dry-run/execute publisher with current ticket/policy/base checks, exact tree reconstruction, ruleset gate and creation-only branch lease, draft PR idempotent lookup and recovery. Ten tests added, not run here. No automatic merge, CI repair, daemon or multi-project. Next: local acceptance and real new-ticket publication. Archipel rules documentation still needs separate PR.

15/12/2026 — PR #18 initial acceptance A–E confirmed by Rémy (138 tests total and ten publisher tests expected, raw logs unavailable). Archipel preparation PR #4 merged, base 6a6fcb2b815c7f416b6d30e8723706d7f47a7401 verified; issue #5 ARCHIPEL-ATLAS-REQUESTS-001 depends on reconciled issue #2. F–I confirmed by maintainer. Added pinned sandbox preflight examples.archipel_atlas_preflight: malformed collection oracle expected to fail specifically on ('malformed', ...), B03 guard and historical regressions expected PASS; policy written outside repo only on success. No further inference or publication executed here. Next: baseline, explicit authorization, queue next, human review and publisher dry run/execute/retry. New atlas oracle not yet required by remote CI; separate trusted integration after fix.

15/12/2026 — Atlas negative baseline succeeded on 6a6fcb2, policy 8e16a4e979f31a5ef1fbbcd3dc5964001d0fd90ddd23b711e771b29dc349d456. Real run f60d2ed80d824444a2355fcc372de825 rejected in 86.584 s, seven complete calls, 7168 reserved tokens, actual usage unknown. Candidate 3b159f4a8f6feef261f8ea40330f6e7422ca9ddd725d6511d585c05e9b7ba517 used command.requests || [] and skipped non-strings; {} still fails as noniterable. Atlas check FAIL 0.314138 s, B03 PASS 0.464301 s, regressions PASS 9.179554 s. Queue #5 rejected, #2 done, approval not_eligible. Preserve original evidence. Added explicit queue retry with previous-run and ticket digest, local human-reviewed bounded diagnostic, matching current issue/base/policy and rejected evidence, queue retry history and next reservation link. One new authorized run from clean base; no automatic generic repair and no direct SQLite edits. Retry command itself is new human authorization, dispatch remains separate. No raw candidate log promoted to instructions. If interrupted before worker start or ticket/policy changes after retry authorization, manual inspection may be required; no automatic retry recovery. Six new mock/SQLite tests added, not executed here. Next: test, retry #5, review and publish. No Archipel changes in this increment.

15/12/2026 — recette reprise contrôlée sur 725e89f : 144/144 tests en 0.938 s, aucune alerte ResourceWarning visible. Issue #5 réautorisée explicitement depuis f60d2ed80d824444a2355fcc372de825, diagnostic humain borné, nouveau run 8c98bdcfa5b64488b6e2b61405165885 validated en une tentative, approbation pending. Historique previous_run/next_run confirmé et snapshot rejeté conservé. Candidat 093c672e88f4f7d4c531d8d46bee8728ab34aa92234d27cdf55805846e4e021c : Array.isArray avant itération, filtre typeof, garde géographique inchangée, deux fichiers autorisés. Checks atlas 0.364101 s PASS, B03 0.464290 s PASS, régressions 9.234528 s PASS. Revue technique conforme ; formulation documentaire sur tableaux mixtes imprécise (seuls éléments non chaînes ignorés), et mention absence de tests correspond au moment de génération, pas à la validation indépendante ultérieure. Aucun changement du patch approuvé. Réparation générique automatique encore désactivée. Prochaine recette : approbation exacte, dry run, publication execute, répétition idempotente et CI. Aucun push Archipel effectué dans cette étape.

15/12/2026 — recette réelle publication contrôlée réussie : run 8c98bdcfa5b64488b6e2b61405165885 approuvé sur digest 093c672e88f4f7d4c531d8d46bee8728ab34aa92234d27cdf55805846e4e021c, base 6a6fcb2b815c7f416b6d30e8723706d7f47a7401. Dry run would_push=true, would_create_pr=true, merge=false. --execute crée branche devpilot/8c98bdcfa5b64488b6e2b61405165885 et PR Archipel #6 draft au commit c3781109f304f4c49ded23ec31514c381c42d95e, no_checks. Deuxième --execute retrouve la même PR/branche/commit, aucun nouveau push visible, ci_pending. Observation ci_passed, CI GitHub 49568017830 job 152625510336 m2-navigation SUCCESS en 16 s, SHA exact confirmé via API. Main Archipel toujours sur base, Ruleset 29588722 actif, aucun bypass, check strict Actions 15368 et PR obligatoire. Fusion manuelle et réconciliation #5 restantes. Idempotence nominale réelle acquise; crash entre écritures et concurrence distante non éprouvés réellement. Oracle atlas local PASS mais pas encore inclus dans CI obligatoire, intégration mainteneur distincte après fusion. PR #18 DevPilot déjà sortie du brouillon au moment de la vérification; pas de fusion effectuée par assistant.

15/12/2026 — PR #18 merged fab5200, Archipel #6 merged d9cbea5, reconciliation confirmed by maintainer (raw output not supplied). PR #19: optional local policy repair block {max_attempts:2..3,assertion_checks:[approved Python check ids]}, existing policies remain single-attempt. Retry only when all failures match explicitly opted-in assertion checks (exit 1, final AssertionError, approved script last traceback frame); timeout/unknown/scope errors stop. Classification is a heuristic, candidate output can spoof logs, never confers approval; no raw log text goes into prompt. Clean base each attempt, full independent validation, same Session for calls/token reservations/inference deadline across attempts, host-selected budget required; wall time includes check/cleanup overhead, not a hard full-run deadline. Five tests added; local suite and isolated recipe pending. Remote CI repair, automatic merge and crash recovery deferred. No Archipel changes in this PR.

PR #19: 149 unit tests reported OK by maintainer, raw logs not supplied. Added deterministic integration lab examples.generic_repair_lab: real temporary Git repository, worker, candidate projection/diff and Bubblewrap Python checks, first assertion FAIL and second PASS, same session with two 1024-token reservations; fake agent only, no Ollama or remote writes. Lab not yet executed.

15/12/2026 — PR #19 deterministic integration lab on 2fb10f1 reported validated by Rémy; raw output not supplied. Nominal real Git/Bubblewrap worker recipe accepted: rejected assertion then validated second candidate, shared simulated inference reservations and unchanged source checkout. 149 unit tests previously confirmed. No real Ollama automatic repair run, remote CI repair, exhaustive assertion provenance or crash recovery qualification. Ready for human review and merge; next: remote CI observation and conservative failure handling.

15/12/2026 — PR #19 merged 8d03a81. PR #20 adds read-only ci watch/list with exact published PR identity, reconstructed approved tree, current main and effective ruleset required context/app checks, complete latest check-run snapshot, conservative categories (missing/pending, passed, failure, interruption/infrastructure, unknown/ambiguous), bounded polling and persisted latest observation. No raw CI logs fetched or passed to model, no rerun, repair, reconciliation or merge authorization. Ten tests added, not executed here. Snapshot API errors stop monitoring rather than infer success; last persisted snapshot may be stale and is not an authorization. Historical merged run may be used for read-only connectivity smoke test; active CI path tested with mocks until next real ticket. Next: explicit failure diagnostics/repair policy, secured merge and service. No changes to Archipel.

15/12/2026 — PR #20 acceptance A–D confirmed globally by maintainer on d1a08e0: 159 unit tests expected, read-only smoke test of merged Archipel PR #6 and SQLite observation listing. Raw logs not supplied. Active required-check polling against a real open PR, CI failure log retrieval, remote repair and crash recovery remain unqualified. No remote mutation or merge authorization provided by monitor. Ready for human review; next: explicit guarded merge with fresh CI/protection verification and separate remote repair policy.

15/12/2026 — PR #20 merged 09620aa. PR #21 adds publication merge RUN --state-dir STATE (dry run default), --execute explicitly authorizes ready transition, merge of exact approved head and reconciliation. Generic queue only, local policy/ticket/approval and reconstructed tree rechecked, fresh CI via ci.inspect, exact PR identity, current base, mergeable true and clean ready state before merge. No --admin/--auto/branch deletion. Existing merged PR can be reconciled idempotently; dry run never changes remote or queue. GitHub enforces expected head and strict rules server-side; no atomic compare-and-swap on base available through gh, concurrent base/protection changes remain a race, not exhaustive safety. Ten tests added, not executed here. Historical merged run smoke test is read-only unless --execute is explicitly supplied; real merge of an active PR remains to qualify with a new ticket. No unattended scheduler, remote CI repair or Archipel changes.

15/12/2026 — PR #21 acceptance A–D confirmed globally by maintainer on 994aa61: 169 unit tests expected, historical merged Archipel PR #6 dry run and explicit idempotent reconciliation. Raw outputs not supplied. No fresh active PR merge exercised, no remote mutation needed for this recipe. Concurrent remote base/ruleset changes remain a race; no unattended merge enabled. Ready for human review and merge. Next PR #22: bounded persistent orchestration service under systemd, explicit local authorization and conservative defaults; active end-to-end qualification remains required before enabling unattended publication or merge.

15/12/2026 — PR #21 merged 098a580. PR #22 adds persistent local supervisor service once/run/status and user systemd unit; observe-only default, explicit --execute-work for already authorized queue items, one dispatch per cycle, monitor published PRs, latest atomic status, singleton lock, stop signals and error backoff. Interrupted reservations require manual recovery; no auto approval/publication/merge/reconciliation or remote CI repair. Ten tests added, not executed here. Systemd host smoke test required, active work cycle and crash recovery still to qualify. See docs/SERVICE.md. No Archipel changes.

15/12/2026 — PR #22 host acceptance A–E on 6d9c894: 179 tests OK in 0.995 s. Manual observation cycle 0.755079 s, imported 2 issues, no errors; persisted status identical. systemd user unit installed, active PID 101057, initial cycle 0.646669 s, imported 2 issues, no errors, execution_enabled=false, remote_writes=false, no active CI observations. At status sample memory 15.6M, peak 45.6M, CPU 129 ms. Enable succeeded (default.target.wants symlink). Observed nominal startup and status only; restart, logout/login, active dispatch, live CI and interrupted recovery not exercised. No Ollama inference or remote writes. Keep observe-only until a dedicated authorized-work qualification. Next PR #23: local read-only administration dashboard with explicit security boundary.

15/12/2026 — PR #22 merged 4e7bff8. PR #23 adds authenticated read-only loopback dashboard with responsive server-rendered HTML, private token, fixed evidence routes, no-follow evidence reads, HTML escaping, read-only SQLite, CSP and Host/Origin validation, separate systemd user unit. Shows bounded backlog, runs/reviews, publication/CI snapshots and per-run raw validation/diff/report/events/metrics; no mutations, no automatic approval, no network exposure, no aggregate metrics or full history pagination. Twelve HTTP/SQLite tests added, not executed here. Host and mobile SSH tunnel acceptance pending. See docs/DASHBOARD.md. No changes to Archipel or running supervisor.

15/12/2026 — PR #23 LAN extension requested after loopback-only access blocked. Explicit --host RFC1918, --lan-cidr private /24 or narrower, client IP and Host/Origin restrictions, TLS cert/key support; plaintext only with --allow-insecure-lan warning. Default unit unchanged. Five additional config tests (196 total expected), not executed here; real LAN/TLS validation pending. No firewall changes or automatic exposure.

15/12/2026 — PR #23 host acceptance on 3b9f787: 196 tests OK in 3.581 s (terminal screenshot). Manual dashboard bound to 192.168.1.86:8765 with explicit private CIDR 192.168.1.0/24 and insecure HTTP opt-in. Host curl returned HTTP 401 Basic challenge; Android direct request timed out. UFW active/default input drop; restricted rule `sudo ufw allow from 192.168.1.0/24 to 192.168.1.86 port 8765 proto tcp` resolved access per maintainer screenshot. Android Brave displays authenticated dashboard, service OK, two tickets done, eleven runs, three publications, execution/remote writes false. LAN overview visually accepted; horizontal scrolling in tables observed. Persistent systemd LAN override provided but not yet verified, individual run-detail mobile navigation and TLS not verified. HTTP plaintext risk remains explicit; no public exposure intended. Keep UFW and authentication enabled. Ready for review; next: multi-project foundation and administration enhancements, separate end-to-end autonomous qualification.

15/12/2026 — PR #23 merged 437ef9a. PR #24 introduces isolated observation-only project registry/imports with immutable slug/remote identity, composite issue key and atomic snapshot replacement; existing Archipel execution path untouched. Multi-project execution, scheduler and UI selection deliberately deferred until project-specific security policies and resource arbitration. Ten tests added, not executed here. See docs/PROJECTS.md.

15/12/2026 — PR #24 acceptance A–C confirmed globally by maintainer on 6854fa9: 206 unit tests expected, project listing and preserved Archipel backlog. Raw logs not supplied. Additional remote project imports tested with mocks only; actual additional repository registration/import not performed. Multi-project execution remains disabled, legacy Archipel path unchanged. Ready for human review and merge. Next: explicitly enabled dashboard administrative actions with stronger transport, request authentication and CSRF controls; retain CLI as authority for remote writes.

15/12/2026 — PR #24 merged 5a4eb00. PR #25 adds project navigation and explicit --enable-admin for backlog sync and exact candidate review only. Existing queue/review APIs remain authority. Admin LAN requires TLS; loopback supports SSH forwarding. Strict same-origin POST, Basic auth, per-process CSRF token, bounded form parsing, explicit review confirmation. Default read-only, no publication/merge. Ticket authorization (trusted local policy selection), execution dispatch and pause/resume deliberately deferred; long sync blocks single HTTP server for bounded remote call. Ten tests added, not executed here. Existing HTTP LAN mode remains read-only. No systemd override or Archipel changes.

15/12/2026 — PR #25 acceptance A–C confirmed globally by maintainer on d8b0286 (216 unit tests expected, project navigation and local admin synchronization recipe). Raw outputs not supplied. No fresh candidate review or TLS LAN administration qualification claimed. Existing LAN HTTP remains read-only. Ticket authorization, dispatch, pause/resume and remote writes remain outside this milestone. Ready for human review and merge. Next: dashboard Kanban, filters and statistics based on retained evidence; distinguish reserved tokens from actual usage and stale snapshots from live status.

15/12/2026 — PR #25 merged a6613cb. PR #26 adds per-project read-only Kanban, query/status/minimum priority filters, ticket ID/objective from retained payload, responsive layout, run-state distribution and validation rate over loaded runs, mean valid timestamp duration, per-run shared budget reservations where explicitly recorded. No fabricated actual token usage, no full-history aggregates, no drag/drop, no live streaming; maximum 200 loaded records per view. Ten view tests added, not executed here. Existing authorization, HTTP/HTTPS boundary, services and Archipel unchanged. Next: live read-only run monitoring and controlled execution qualification.

15/12/2026 — PR #26 acceptance A–C confirmed globally by maintainer on 5a82fd2: 226 unit tests expected, Kanban/filter/statistics/mobile recipe accepted functionally. Raw outputs not supplied. Maintainer explicitly notes interface can be improved; functional acceptance is not final UX acceptance. Add a dedicated UX refinement milestone after live monitoring and before full autonomous qualification: mobile-first navigation, compact actionable overview, clear project selector, responsive Kanban with sensible empty lanes, readable run timelines and evidence, consistent status hierarchy, accessible touch targets and contrast, minimize horizontal scrolling, preserve authentication and read-only defaults. Validate with real Android screenshots and desktop viewport; no new dependencies or external assets without justification. Proposed scope, not yet implemented. Next PR #27: read-only live run monitoring. No changes to worker or publication authority.

15/12/2026 — PR #26 merged ae65051. PR #27 adds authenticated read-only /live and /live/<run-id> views, 5-second page refresh on active observation pages only, persisted worker event timeline, 64 KiB tail and 50 complete allowlisted events per run, maximum ten running rows; no raw agent output, paths or errors in timeline. Running is persisted status, not proof of process liveness. No new worker instrumentation, token streaming, SSE, background browser scripts or control actions. Terminal run details stop automatic refresh. Ten unit tests added, not executed here. Next: mobile-first UX refinement, then autonomous qualification. Acceptance: historical detail, empty live view, refresh and authenticated access; real running observation still requires an active run.

15/12/2026 — PR #27 acceptance A–C confirmed globally by maintainer on 100d6b1: 236 unit tests expected, live observation page, refresh and historical timeline mobile recipe accepted. Raw test output not supplied. No fresh active worker execution observed in this recipe; active-run qualification remains outstanding. Polling every five seconds, bounded persisted events, no raw model streaming or process-liveness guarantee. Ready for human review and merge. Next PR #28: dedicated mobile-first UX/UI refinement as requested after PR #26; separate overview, backlog, runs, publications, statistics and administration screens; persistent project navigation, readable evidence, touch targets, responsive layouts. Preserve current security boundaries, functional routes and no automatic execution/publication. No changes to worker or Archipel.

15/12/2026 — PR #27 merged 66b330e. PR #28 mobile-first UX refines authenticated server-rendered dashboard: dedicated overview, per-project backlog, run history, publication/CI, statistics and administration screens; persistent desktop sidebar/mobile bottom navigation; project links in header/backlog; compact record cards instead of wide run/PR tables; collapsible empty Kanban lanes and evidence sections (diff initially open); existing live refresh and admin POST safeguards unchanged. No JavaScript, framework, CDN or new runtime dependency. Overview uses last loaded observations, not live service proof; global run/PR/stat screens remain legacy Archipel only, additional projects observation-only. Existing deep links and root filter query preserved; root old section anchors replaced with dedicated navigation. Ten new layout tests authored; real desktop/mobile visual acceptance and full suite pending. Next: autonomous lifecycle qualification, including active-run monitoring, then Archipel backlog delivery.

15/12/2026 — Maintainer requests host resource monitoring within PR #28. Add /resources linked from statistics, independent dashboard-process sampler thread started by serve(), ~2 s cadence plus collection time, bounded 150 in-memory samples, latest 60 displayed as meters. CPU aggregate/per logical core and available cpufreq, RAM MemAvailable/cache, swap capacity, state filesystem capacity, physical-disk sector throughput and per-interface network bytes, uptime/load, hwmon temperatures, optional NVIDIA utilization/VRAM/temperature/power/clock via bounded nvidia-smi. Missing sensors are unknown, stale observations flagged. No extra privileges, no network requests, no changes to worker/supervisor or admin authority. GPU command timeout 2 s; multiple dashboard processes each collect independently. No persistent history, per-process accounting, Ollama model inventory, recursive storage accounting or automatic resource gating yet. Twelve new tests authored, actual host measurements and browser acceptance pending. Next milestones: persistent history/correlation, autonomous lifecycle qualification, Archipel backlog, adaptive scheduling.

15/12/2026 — PR #28 host acceptance on 04e4d3c: terminal screenshot confirms 258 tests OK in 5.549 s; nvidia-smi identifies RTX 3070, 1125/8192 MiB VRAM, 0% utilization, 38.06°C, 14.51 W, 210 MHz. Dashboard systemd restart active; Android screenshots confirm new overview, bottom navigation, read-only administration and /resources display. Sample at 19:32:13 UTC: CPU 0.8%, mean frequency 811.5 MHz, RAM 10.73/31.25 GiB (20.53 available), swap 3.86/31.25 GiB, filesystem 310.38/1859.01 GiB (1547.76 available), NVIDIA utilization 0%, 38.12°C, 14.57 W, 210 MHz, VRAM 1125/8192 MiB. Maintainer confirms resources accessible through existing statistics button; discoverability improvement desirable. No code change required for navigation diagnosis. No claim of desktop visual acceptance, sustained sampling under load, every sensor, history, disk/network rates or collector overhead measurement. Ready for human review and merge. Next PR #29: persistent bounded resource history, correlation with run time intervals, clearer access to monitoring, explicit gaps/missing samples; then autonomous lifecycle qualification, Archipel backlog, adaptive scheduling. No automatic resource gating yet.

15/12/2026 — PR #28 merged ddd9af1. PR #29 persists scalar host metrics in resources.sqlite3, ten-second UTC buckets (deduplicated across dashboard processes), raw retention 24 h, five-minute rollups 30 d, bounded row counts (8641 raw, 86410 rollups), WAL checkpointing. History periods 1h/24h/7d/30d, min/max/sample-weighted mean/count, sparse SVG plots, run timestamp window links, direct overview navigation. Full five-minute buckets only for long ranges; partial edges omitted. Disk throughput sums detected physical disks; GPU history is first GPU only. Host-level correlation not per-run attribution. Monitoring continues in dashboard process, not independent service; persistence failures flagged without blocking live samples. No historical network/temperature per-core or process accounting; no resource gating. Twelve tests added, not executed here. Next: autonomous lifecycle qualification with real resource observation, then Archipel backlog, adaptive scheduler.

15/12/2026 — PR #29 acceptance A–E confirmed globally by maintainer on 3c0f1fb: 270 tests expected, historical storage, period views, run links and restart persistence recipe accepted. Raw test logs and sample counts not supplied. Full 30-day retention in production, overhead under load and correlation during a new real run remain unqualified. Ready for human review and merge. Next PR #30: qualify a complete real Archipel ticket lifecycle using existing local authorization, independent checks, explicit review, guarded publication/CI and reconciliation; observe resources throughout, retain evidence, verify failure and recovery boundaries. No new automatic merge or publication permissions implied.

15/12/2026 — PR #30 qualification: Archipel prep #7 merged b6de383125039760bfd949ce223e03b1d5dd1458, issue #8. Maintainer actual baseline logs: expected crew assertion (None collection, command.orders is not iterable), atlas/course/historical M2 regressions PASS. Pinned policy generator and measured baseline documented in docs/QUALIFICATION.md. No execution or publication yet; staged explicit local authorization and one supervisor cycle next.

15/12/2026 — Qualification execution evidence supplied by maintainer: Archipel issue #8, run 19a39ee136244c5e96be392ad966b129, policy SHA256 6a0b399b861e46362cfd7451f889137f4d97960aa6190562fd054504525ed03d, candidate SHA256 49849463b80ca979ae7837115dfb603171965d3add0d74cfd11dbc5f38d807f8. Local-registry status validated, diff_check/checks_executed/acceptance_verified true; only navigation.cjs and docs/PROJECT_STATUS.md changed. Attempt 1 validated, no repair. Crew orders 0.365366 s, atlas requests 0.364269 s, course guard 0.464475 s, M2 regressions 9.186903 s; all exit 0, no timeout. Shared budget 7/16 calls, 7168/16384 reserved tokens, actual usage unknown. Reviewed supplied diff: correctly normalizes non-array orders and skips malformed envelopes, preserves dispatch ordering. Documentation defects: new crew heading splits previous atlas heading from its paragraph; inaccurate claim of no business-code change. Do not silently modify validated candidate; human review must explicitly acknowledge follow-up documentation cleanup, or reject if unacceptable. New crew oracle still not exhaustive for effective valid orders. Approval pending. Raw supervisor cycle status, wall-clock run duration, source cleanliness, host history coverage and metrics not supplied; verify before publication. No fresh publication, CI or merge yet. Next: explicit human approval of exact digest, guarded publish dry run, publish and CI qualification, guarded merge and reconciliation; separate maintainer PR fixes documentation and adds crew oracle to CI. No unattended publication or merge permission.

15/12/2026 — Run 19a39ee136244c5e96be392ad966b129 additional host evidence: started 20:30:54.770708 UTC, finished 20:32:24.487392 UTC, elapsed 89.716684 s (SQLite 89.72). Seven inference calls complete; summed elapsed 76.427779 s, summed first-frame 50.265469 s; checks 10.381013 s. Residual 2.907892 s is arithmetic only, assumes nonoverlapping calls and checks. Actual token usage absent (empty usage objects). Archipel git status --short empty, observer service active. Hardware time-series and supervisor-cycle raw evidence still not supplied. Human approval and publication dry-run not yet supplied; no remote publication authorized by these measurements.

15/12/2026 — Maintainer supplied real review and publication dry-run evidence for run 19a39ee136244c5e96be392ad966b129. Review approved exact candidate SHA256 49849463b80ca979ae7837115dfb603171965d3add0d74cfd11dbc5f38d807f8 on base b6de383125039760bfd949ce223e03b1d5dd1458 at 22:29:44.606806 UTC; accepted documentation cleanup as maintainer follow-up, publication=false. Dry-run prepared commit b603ec63c4f365d8038c4ff4716fd515a90fd36f, branch devpilot/19a39ee136244c5e96be392ad966b129, repository Ryxeuf/archipel, status dry_run, would_push=true, would_create_pr=true, pr_number=null, merge=false. No remote write demonstrated yet. Next explicit publication execute, repeat for idempotence, inspect exact PR and required CI; no merge until separate review of CI and guarded merge plan. Hardware history still not supplied. Follow-up maintainer documentation cleanup and new crew oracle CI integration remain required.

15/12/2026 — Real end-to-end nominal qualification SUCCESS, maintainer supplied terminal evidence: run 19a39ee136244c5e96be392ad966b129 approved exact candidate; dry-run publication prepared b603ec63c4f365d8038c4ff4716fd515a90fd36f. Explicit publish --execute pushed branch and created draft Archipel PR #9 (initial no_checks); second explicit publish returned same PR/head, ci_pending and m2-navigation IN_PROGRESS, no duplicate. GitHub independently verified check m2-navigation job 152970798527, workflow run 49664230143, integration 15368, exact head b603ec6, SUCCESS 22:32:42–22:32:58 UTC (16 s). Dashboard screenshot showed publication ledger ci_pending while latest CI observation passed: distinguish historical ledger from current CI in future UX. Guarded merge dry run: remote_writes=false, would_merge=true, would_mark_ready=true. Explicit merge --execute: status merged, remote_writes=true, queue_done=true, merge commit 5da75059365ae8ba186a599ff704d04f1d91eb7e; local SQLite issue #8 done with exact run ID. GitHub independently confirmed PR #9 merged and main at merge SHA. Maintainer follow-up Archipel PR #10 a2697d926cdb58f12354d33bc3bcba9789cc2b62 created to correct documentary trace and add independent crew oracle to required CI; CI and merge of follow-up pending. No new game code in follow-up. Nominal lifecycle with explicit human gates qualified; not unattended end-to-end autonomy. No fresh repair, crash recovery, CI failure, concurrent base race or sustained resource pressure qualification; raw supervisor cycle and host time-series still not supplied. No actual token usage. Next PR #31: real MVP Archipel backlog, small independently verifiable tickets, pinned policies and explicit gates; prioritize smooth navigation and server-authoritative world/exploration based on current repository audit. Separate future work: CI status presentation, resource scheduling, security hardening before unattended writes. PR #30 ready for human review, pending follow-up CI/merge as separate Archipel change.

15/12/2026 — DevPilot PR #30 merged 773cd50; Archipel maintainer follow-up #10 merged 9a05412. PR #31 moves focus to actual Archipel MVP delivery. Static audit of main 9a05412 finds M2.2.4c existing interpolation, lightweight position polls, full snapshot sync, map cache and HUD FPS; simulated canvas motion test does not measure browser rendering. Six framing issues created in Archipel #11–16; roadmap/documentation PR #17 at 530d82b. Priorities: PERF-01 instrumentation, PERF-02 real baseline, PERF-03 measured optimization, GEO-01 authority audit, GEO-02 coherent geography, SIM-01 continuity audit. These are unlabelled framing issues, not executable DevPilot tickets. No authorization, worker changes or measurements. Next prepare independent PERF-01 oracle, exact local policy and executable envelope after roadmap merge. Actual browser performance remains unmeasured. Keep human review and remote write gates. Existing supervisor observe-only. Future improvement: expose planning backlog separately from executable queue, reconcile CI ledger presentation, adaptive scheduling, incident qualification.

16/12/2026 — PERF-01 Archipel prep #18 merged 40451993c0de0fde125d9d42871b535c6f30f673. Maintainer baseline logs: Perf disabled PASS; enabled assertion Missing opt-in performance API (expected); crew, atlas, course, M2 historical suite PASS; motion stalls 0, maxStep 0.4500000000000455. No actual browser measurement. Policy generator pins this exact base, editable play.html and PROJECT_STATUS.md only, five independent checks, at most two attempts, repair restricted to recognized assertion category (Python wrapper around Node may classify failure as unknown; do not assume repair). Label ready after policy preparation, explicit local authorization still required. Browser smoke test of candidate mandatory before approval. No code change in DevPilot engine. No automatic remote writes.

16/12/2026 — PERF-01 incident run ebcd4e519ff44d03b1c0538f1b2fa15c: terminal failed, 139.51 s, 4 completed calls, 4096 reserved; OpenCode read 50 KB first 708 lines of play.html and historical documentation, emitted textual tool-call markup and length termination without verified edit. Exact underlying generation cap not established. Resilience increment: CLI rejects empty and checkout-contained state paths before side effects; service reports resolved state directory; dispatcher links exact terminal failed runs while retaining manual recovery for ambiguous reservations; bounded diagnostic classification and targeted read/edit guidance. No automatic retry, no change to default inference budget, no new authority. Existing incident still requires explicit queue recover. Tests authored, not run here. Next: host-selected per-call cap and transport lab, split PERF-01 with smaller oracles; preserve original failed evidence. Web recovery and automatic retry deferred.

16 décembre 2026 — Réconciliation testée en simulation, qualification réelle
à venir. Priorité suivante aux budgets locaux puis laboratoire comparatif,
administration des incidents et découpage PERF-01 avant reprise.

16 décembre 2026 — [Budgets locaux](INFERENCE.md) et laboratoire de transport
simulé disponibles. Reste à qualifier le modèle en isolation sur les trois
profils avant tout changement des défauts ou reprise de PERF-01.

16 décembre — Laboratoire Bubblewrap et incidents supervisés, 290 tests passés,
git diff --check propre. Six premiers essais réussis. Comparaison étendue
en cours. Suite prévue pour la régulation des ressources et le travail autorisé.

16 décembre — [Travail autorisé et régulation](AUTHORIZED_WORK.md).
293 tests locaux passés, git diff --check propre. Report sans réservation
et séparation des sujets de cadrage testés. Qualification du service sur #20
à suivre. Les autres projets restent en observation.

16 décembre — Arrêt de la série sous pression mémoire, nouveaux seuils et
interruption contrôlée du worker. 294 tests réussis, git diff --check propre.
Le déclenchement du garde-fou est testé par simulation. Pas de test de
saturation volontaire du poste. Voir AUTHORIZED_WORK.md.

16 décembre — Contexte ciblé et synthèse des incidents par tentative.
296 tests réussis, git diff --check propre. Gain réel en appels à mesurer.

16 décembre — Indice fixe en cas de double déclaration, sans élargissement
des conditions de réparation. 298 tests passés, git diff --check propre.

16 décembre — Réconciliation automatique réelle et lien de reprise vérifiés
sur #20. 298 tests passés avec les cas de diagnostic local, git diff --check
propre. La seconde tentative indépendante a été refusée avant validation.

16 décembre — #20 validé avec guidage, en attente de revue. Filtrage des
événements et lien de réservation. Premier essai du nouveau test placé dans
la mauvaise classe, déplacé dans DashboardTests. 299 tests réussis après
correction et git diff --check propre. Voir AUTHORIZED_WORK.md.

16 décembre — Arrêt du client sur refus effectif du quota. 300 tests
locaux réussis et git diff --check propre. Refus et fin normale du dernier
appel autorisé testés sur socket avec amont simulé, attente simulée.
Les mesures de la campagne en cours précèdent ce changement.

16 décembre — [Campagne réelle de 15 essais](QUALIFICATION-2026-12-16.md),
12 succès, 300 tests unitaires et d'intégration réussis, git diff --check
propre. Prochaine décision humaine sur le candidat #20 avant publication.
PR Archipel #25 et #26 en attente pour préserver la base. Le lancement
séquentiel est actif, le passage entre bases et la publication sans intervention
ne sont pas qualifiés. Les autres projets restent en observation.

16 décembre — Livraison Archipel automatique sur autorisation locale et CI
protégée. 304 tests locaux réussis et git diff --check propre. Tests sur bases
temporaires et GitHub simulé pour les transitions, le refus sur preuve invalide,
l'arrêt et la priorité de livraison. Qualification sur un nouveau ticket à suivre.

16 décembre — #43 fusionnée, mode automatique actif sur Archipel. #21
a atteint la limite de 16 appels après plusieurs erreurs de correspondance
dans play.html. Arrêt rapide et réconciliation vérifiés en production.
Reprise guidée avec repères courts. Admission depuis contrats locaux privés
préparée pour le ticket suivant. Tests locaux sur digest, dépendances,
type de fichier et base. Aucun assouplissement du registre.
309 tests passés, git diff --check propre. Autorisation atomique vérifiée sur base temporaire.

### Livraison automatique observée

Archipel #21 a épuisé le premier budget. Après diagnostic local et reprise bornée, les six contrôles ont réussi. Le service a enregistré sa décision, publié et fusionné la PR #28 après la CI. Le commit de fusion est 0be63c8. Les rapports distinguent désormais cette décision de la validation humaine historique.

### Fermeture liée à la fusion — 16 décembre 2026

Le service a admis Archipel #22 sur a0cd53c, validé ses huit contrôles,
créé la PR #30 et confirmé sa fusion 886b43f après CI. La file locale
a enregistré done. Les PR précédentes utilisaient Refs, ce qui laissait
les tickets ouverts sur GitHub. Les nouvelles PR du publieur contiennent
Closes suivi du seul numéro vérifié dans la file. GitHub traite cette
liaison lors de la fusion dans la branche par défaut, selon la configuration
du dépôt. Une PR antérieure reste inchangée. Aucun appel de fermeture
direct depuis le service. La confirmation locale de fusion et la présence
du commit dans main restent obligatoires pour passer à done.

## Boucle de développement autonome

Voir [AUTONOMOUS_DELIVERY.md](AUTONOMOUS_DELIVERY.md).

- DA-01 : politique permanente de confiance — 326 tests locaux réussis et CI initiale verte.
- DA-02 : génération automatique des contrats individuels.

## DA-06D — Isolation CI (candidate)

PR #58 fusionnée. Statut queue `delivery_isolated` distinct des échecs worker, preuve CI persistée et identité vérifiée, exclusion du dispatch de livraison et du monitoring CI normal, affichage alertes. Pas de retry ni de promotion de dépendance. Tests SQLite et cycle superviseur simulé ajoutés ; CI à exécuter. Surveillance des fusions externes isolées et qualification réelle des dépendances restent à compléter. Voir docs/DA06D-TERMINAL-DELIVERY.md.

### Complément PR #59

Audit distant en lecture seule des PR isolées, limité à dix entrées ; identité PR vérifiée, fusion externe ou audit incertain bloque le dispatch sans promotion ni écriture distante. Test de dispatch réel SQLite avec worker, réseau et contrôles externes simulés : ticket indépendant exécuté, dépendant prioritaire non réservé. CI de la première version réussie (#28), nouvelle version à qualifier. Limite : au-delà de dix isolations, intervention manuelle ; aucun mécanisme de désisolation automatique.

## DA-06D.3 — PR publiée obsolète ou fermée

Candidat : isolation persistante sur observation CI vérifiée `stale_base` ou `closed`, conservation de la raison et des preuves, aucune republication ni requalification automatique. Tests de transition et de discordance ajoutés. Cas avant publication et réadmission explicite à traiter séparément. CI à vérifier.

## DA06D-PREPUBLICATION

Candidate implementation and SQLite fixtures; CI pending. Remaining qualification: real Git fixtures, crash boundaries, concurrent CLI prepare/observe and full partial PR tests. See specification.

### Qualification complémentaire

Les commandes prepare et observe prennent publication.lock ; publisher utilise les variantes internes sous verrou. Tests ajoutés : contention des entrées directes, arrêt réel d'un processus fork via os._exit après commit des preuves avant UPDATE queue, reprise SQLite, dépôt Git temporaire avec remote bare et vérification réelle du commit. API GitHub simulée. CI à vérifier, aucun déploiement. La contention teste les fonctions appelées par la CLI, pas le parsing CLI.

## Candidate implementation

Persistent exact merge intent before gh merge; shared publication lock for reconciliation; historical base comparison restricted to read-only isolation. Unit fixtures added. CI pending. Intent proves authorization to attempt merge, not actor identity; legacy merges without intent require manual reconciliation. Full integration and existing fixture compatibility must be checked before merge.

- DA06D.5: bounded prepublication requalification candidate; see DA06D-REQUALIFICATION.md. Published stale candidates and end-to-end qualification remain open.

- DA06D.5b candidate: digest pin, guarded retirement, archived audit and recovery tests; CI and final qualification pending.

- DA06D.5b: PR65 merged e211cca, CI49 486/486 zero skips. DA06D.6 initiated; acceptance matrix in DA06D6-FINAL-QUALIFICATION.md, local evidence outstanding.

- DA06D.7a: opt-in repair integration for automatic contracts; DA06D.7b secure rejected-run re-admission and live qualification pending. See DA06D7-AUTOMATIC-REPAIR.md.
- DA06D.7b: explicit one-shot rejected-run requalification on a fresh base; live qualification pending.
- DA06D.8a–c: bounded inference partitions, refusal diagnostics and fixed repair guidance. DA06D.8d: fresh budget recovery pending; DA06D.8e: live qualification pending.
- DA06D.8d: explicit one-shot budget recovery implemented; audit checks historical qualification and prior rejected archive. Integration and live qualification remain required.

- DA06D.8d: audit and real Git/SQLite admission-worker integration, both historical
  evidence archives, immutable renewal scope, one-shot reservation, controlled
  feedback and publication guard. See DA06D8-BUDGET.md. Final CI required.
  DA06D.8e remains the separate owner-local qualification on Archipel #49.

## 2026-12-19 · DA-07A — Mémoire

[Spécification et qualification](DA07A.md). Quatre arrêts PSI observés sur Archipel
#60–62. Détection persistante, pause globale des réservations, reprise bornée,
historique PSI et profil local réduit facultatif. Installation et mesure sur le PC
de Rémy restent à confirmer. Aucun ancien échec remis en file implicitement.

## 2026-12-19 · DA-08 — Reprise après génération interrompue

Voir [spécification DA-08](DA08.md). Requalification unique d'une première
génération tronquée et prise en compte du changement de base après pause mémoire.
Campagne Archipel #71 à #80. Mesurer les livraisons sans aide et les refus.

## 2026-12-19 · DA-08 — Archipel #75

Une lecture suivie de texte tronqué avec marqueur d’outil provoquait un refus
de reprise. Voir DA08.md. Vérifier la concordance stricte des événements et du
diagnostic sans exécuter ni retransmettre le texte. Test de reprise manuelle
sur base avancée après consommation de l’événement, refus des écritures et du
rejeu. Le run réel reste à requalifier localement avec retry-generation.

## DA10 — Reprise après interruption et qualification sur DA09

Voir [DA10](DA10.md). Observer séparément les refus, les autorisations et les
livraisons. Conserver les dix tickets de référence et mesurer le résultat
après reprise sur les six restants. Cible de huit livraisons, non mesurée.

DA10.1 — Voir [DA10](DA10.md) pour les étapes OpenCode avec texte avant outil et la qualification des reprises Archipel 98, 100 et 101.

DA10.2 — [Budget multifichier et reprise manuelle bornée](DA10.md). Qualifier Archipel 100 avant 101 pour préserver la base Git du run interrompu.

DA10.3 — [Contexte par fichier et outils disponibles en fin d’étape](DA10.md). Qualification sur Archipel 101 sans augmentation du budget.

## DA11 — [Reprise automatique sous plafonds matériels](DA11.md)

Activation locale, historique persistant, reprise par fichier, contrôle de stagnation et suivi des niveaux. Qualification des tickets 100 et 101 attendue sur le poste.

DA11.1 — [Montage par fichier, scénarios protégés et décompte des reprises](DA11.md). Les runs 100 et 101 restent archivés.

## DA13 — [Réparation fonctionnelle ciblée](DA13.md)

Deux reprises fonctionnelles sous plafond cumulé inchangé. Qualification locale attendue sur Archipel #112 et #113.

## DA14 — [Diagnostics de projet et progression fonctionnelle](DA14.md)

Mesures numériques protégées, reprise textuelle à budget constant et dernière réparation conditionnelle. Remplace le ciblage métier de DA13. Qualification sur nouvelles exécutions requise.

## DA15 — [Comparaison des profils Ollama](DA15.md)

Mesurer six profils à budget égal sur trois tickets historiques et une réparation reconstituée. Conserver le modèle actuel jusqu’aux mesures locales.

## DA15.1 — [Évaluation hors ligne et budgets progressifs](DA15-1.md)

Scores diagnostiques distincts de la validation, reprise persistante des essais, gestion de la pression et conventions de projet facultatives. Réévaluation des sept interruptions à effectuer sur le poste.

## DA-16

[Réparation incrémentale](DA16.md) en laboratoire. Qualification locale requise avant une éventuelle intégration au service.
