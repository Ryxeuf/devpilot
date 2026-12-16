# v0.2 — Ingestion GitHub et queue locale

PR #11 fusionnée. Source fixe Ryxeuf/archipel, issues ouvertes portant devpilot-ready, lecture gh issue list (authentification locale, aucune écriture). Un bloc Markdown devpilot contient ticket v1, priority 0..100, depends_on (numéros d'issues). Exemple examples/github-issue.md. Snapshot de moins de 100 issues ; au plafond refus fermé. SHA256 du JSON canonique, import pending, autorisation locale explicite number/digest/repo/base. Modification du payload ou disparition de l'issue révoque une autorisation non consommée. Avant next, nouvelle lecture GitHub, transaction SQLite, priorité décroissante puis numéro croissant. Un seul ticket running ; pas de reprise automatique après crash, pas de réexécution d'un ticket terminal. Dépendances enregistrées mais bloquées tant que la confirmation de fusion n'existe pas. Exécution seulement sur profil M2 historique de garde, base explicitement approuvée, budget local 16/16384/900 ; aucun shell depuis issue. Pas de registre générique ni de publication, pas de boucle permanente, pas de garantie contre une modification distante après snapshot. Huit tests ajoutés non exécutés ici. La recette d'ingestion peut être effectuée sans LLM, avec une issue de test créée manuellement ou une issue existante compatible. Sécurité exhaustive encore ouverte.

Recette nominale A–H de la PR #12 déclarée intégralement validée par Rémy le 14/12/2026. Résultats bruts et nombre de tests effectivement exécutés non transmis ; 94 tests attendus. Pas de preuve d'exécution réelle d'un ticket depuis la queue ni de publication. Prochaine priorité : publication contrôlée d'un diff approuvé, réconciliation GitHub/CI et extension du registre des checks. Dépendances et sécurité exhaustive restent ouvertes.

## PR #16 — bounded queue drain and explicit recovery

Archipel remains the only remote source. Local-registry issues are imported pending; authorization requires an explicitly selected local --check-policy, pinned repository/base, and stores the raw digest. Dispatch refreshes GitHub and checks current remote main and policy digest for generic tickets. The worker checks the same digest on its own policy load. M2 compatibility retained. The queue database adds nullable policy_path, policy_sha256 and reservation columns. A dispatch lock serializes next/drain/recover, and SQLite reserves a UUID before the worker starts. Drain --limit 1..20 (default 5) stops on idle, rejection, exception or limit; stale authorizations are revoked. Dependencies still require confirmed merges. Recover --number is explicit: a missing run with no evidence returns pending, a matching terminal run is reconciled, ambiguous or running worker evidence blocks recovery. No automatic retry of interrupted work. Legacy running rows without reservation require manual inspection. No cross-project queue, permanent daemon, automatic publication or CI repair. Existing manual run-once remains separate. Unit tests added; local recipe pending.

Recette locale rapportée le 15/12/2026 sur la branche PR #16 (commit 85235f1) : étapes A–D déclarées conformes par Rémy (119 tests globaux et 14 tests queue attendus, chiffres et logs non transmis ; migration confirmée verbalement). Recette E confirmée par capture : QUEUE END-TO-END SUCCESS ; véritable dépôt Git temporaire, queue/worker et checks Bubblewrap, snapshot GitHub et remote_main simulés, édition déterministe à la place du LLM. Tickets #2 puis #1, deux runs validated, acceptance_verified=true, attempts=1, approval_status=pending ; runs 26fcc9582a274d1db3c35e0aebc3e873 et ea484c5689a64285a517e17831ecf8ac. Drain termine idle ; assertions sur identité réservation/run, empreinte de politique, intégrité du dépôt source et base inchangée franchies. Aucune publication, aucune inférence réelle. Recette nominale acceptée pour revue humaine. Récupération d'un run terminal après interruption réelle, arrêt brutal d'un worker, concurrence réelle, sécurité exhaustive, multi-projets, publication et CI automatiques non validés. Prochaine priorité : recette réelle d'un ticket générique depuis GitHub et publication contrôlée avec protections CI avant toute fusion automatique.

## Reprise après défaillance et passage au ticket suivant

Le statut failed conserve la réservation. Une reprise locale explicite utilise
restart-failed et ne remplace jamais retry sur un candidat rejected.
Voir [travail autorisé](AUTHORIZED_WORK.md). Un ticket nouvellement importé
reste pending. Si main avance, une nouvelle base et des contrôles revus
sont nécessaires. L'ordonnancement ne peut pas promouvoir seul le cadrage
et ne valide jamais une dépendance sur la seule foi d'un diff local.

## Admission de contrats préparés sans action humaine

En mode --auto-deliver uniquement, le superviseur cherche dans le répertoire
privé authorizations de l'état un fichier archipel-N.json pour un ticket
pending dont toutes les dépendances sont terminées. Le nom N est le numéro
GitHub. Répertoire 0700, fichier régulier 0600 appartenant au compte local,
sans lien symbolique. Six champs obligatoires, aucune clé supplémentaire.

- number, entier correspondant exactement au numéro
- ticket_sha256, digest canonique du contrat importé
- repo, chemin absolu de la copie Git
- base, commit de 40 caractères identique à main distant et disponible localement
- policy_path, chemin absolu du registre privé des contrôles
- policy_sha256, empreinte SHA256 du contenu exact de la politique

L'admission vérifie l'empreinte dans la transaction d'autorisation avant
de passer à ready. Le dispatcher revalide le contrat et la politique.
Les tickets déjà terminés, en échec ou rejetés ne sont jamais réactivés.
Les nouveaux tickets sans contrat local restent en attente. Un contrat modifié
ou une base avancée exige une nouvelle préparation. Un fichier conservé
autorise la même enveloppe si elle est retirée puis réintroduite à base
identique avant exécution. Retirer le fichier empêche les admissions futures
mais ne révoque pas une autorisation déjà enregistrée dans SQLite.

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
