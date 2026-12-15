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
