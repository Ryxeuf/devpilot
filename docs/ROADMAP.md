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
