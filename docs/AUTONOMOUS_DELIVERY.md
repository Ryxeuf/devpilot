DevPilot — Boucle de développement autonome

Objectif

Permettre au propriétaire de concevoir les évolutions dans ChatGPT, de les transmettre sous forme de tickets GitHub et de laisser DevPilot les développer, les valider, les publier et les fusionner sans intervention humaine récurrente.

Principes

- La politique permanente de confiance est définie localement par le propriétaire.
- Les issues GitHub ne peuvent fournir aucune commande arbitraire.
- Les contrats individuels restent liés au digest du ticket, au commit de référence et au digest de la politique.
- Les tests indépendants, la CI et les politiques de sécurité restent protégés.
- Le LLM ne possède aucun identifiant de publication.
- L'exécution multiprojet reste hors du premier périmètre.
- Les chantiers de performance Archipel sont suspendus pendant cette qualification.

Roadmap

- [x] DA-01 — Politique permanente de confiance.
- [x] DA-02 — Génération automatique des contrats individuels.
- [x] DA-03 — Qualification automatique sur le commit de référence.
- [x] DA-04 — Vérification de la provenance des issues.
- [x] DA-05 — Intégration au superviseur.
- [ ] DA-06 — Qualification de trois livraisons consécutives.
- [ ] DA-07 — Exécution multiprojet.
- [ ] DA-08 — Publication multiprojet.
- [ ] DA-09 — Rapports automatiques dans GitHub.
- [ ] DA-10 — Récupération autonome des échecs.
- [ ] DA-11 — Développement de DevPilot par lui-même.
- [ ] DA-12 — Campagne autonome de 24 heures.

DA-01

Introduction du module trust.py et d'une politique JSON locale, privée, désactivable et indépendante des tickets.

La politique définit le dépôt, la branche, les auteurs autorisés, les chemins modifiables, les contrôles obligatoires et le nombre maximal de tentatives.

Cette première étape ne modifie pas le superviseur et ne déclenche aucune autorisation automatique.

La provenance réelle des issues, l'identité Git du checkout et la qualification des tests seront vérifiées avant toute activation de la préparation automatique.

Critères de réception

- Absence de configuration : aucune nouvelle autorisation.
- Configuration invalide : refus.
- Auteur non autorisé : refus.
- Périmètre dépassé : refus.
- Contrôle obligatoire absent : refus.
- Politique désactivée : refus.
- Aucun changement du comportement actuel du superviseur.

État de validation

Tests unitaires à exécuter avant publication. Aucune qualification réelle revendiquée à ce stade.

## DA-02 — Construction déterministe

Ajout du catalogue local des contrôles et du constructeur de propositions de contrats. Les projections sont vérifiées sur le commit Git de référence. Aucun contrat actif ni aucune autorisation ne sont écrits. La provenance distante, la qualification indépendante et la publication atomique restent des prérequis à toute activation.

## DA-03 — Qualification indépendante

Introduction de contract_qualification.py, distinct du benchmark LLM
qualification.py.

- Projection directe des blobs du commit Git.
- Validation par le registre local existant.
- Exécution des contrôles dans Bubblewrap.
- Protection des scripts et dépendances par empreintes SHA256.
- Assertion négative attendue définie localement.
- Refus des erreurs infrastructurelles et des timeouts.
- Preuve liée au ticket, à la base, à la politique et au catalogue.
- Aucun changement du superviseur ni autorisation automatique.

Validation unitaire et intégration réelle à terminer avant fusion.

### Persistance des preuves

Les qualifications peuvent enregistrer une preuve privee
dans qualifications/archipel/ISSUE/SHA256.

Publication atomique, verification des empreintes,
journaux conserves, permissions privees et idempotence.

Validation locale CachyOS : 380 tests, dont huit
scenarios reels Git et Bubblewrap.

Aucune activation du superviseur ni autorisation automatique.

## DA-04 — Provenance GitHub

Verification GraphQL en lecture seule :

- Identite stable du depot et de son auteur.
- Branche principale et commit distant.
- Ticket ouvert, non edite et correctement etiquete.
- Correspondance exacte du payload et de son digest.
- Verification de la politique permanente.
- Empreinte du corps complet du ticket.
- Reverifications avant admission.

La premiere version refuse les tickets edites.
Une erreur API bloque la verification.

Validation locale : 408 tests.
Requete GraphQL reelle validee sur Archipel issue 22.

Aucune modification du superviseur.
Aucune autorisation automatique creee.

## DA-05 — Intégration initiale (à qualifier)

Option explicite --auto-admit, exige --auto-deliver, --adaptive et --execute-work.
Les contrats automatiques sont distingués par leur chemin privé automatic-contracts.
Les preuves et la politique sont persistées avant la transaction d'admission.
La queue et le publisher revérifient provenance, confiance, catalogue, règles et preuves.
Les autorisations manuelles restent compatibles. Désactiver la confiance bloque les
contrats automatiques existants ; retirer --auto-admit bloque les nouvelles admissions.
Une qualification refusée reste pending. La première version ne saute pas un ticket
bloqué de priorité supérieure. Les tests de bout en bout et la reprise après interruption
restent à qualifier avant activation.

### Validation DA-05

429 tests locaux réussis, dont 21 spécifiques à DA-05.
Qualification réelle Git, SQLite et Bubblewrap.
Réponses GitHub simulées. Activation permanente et livraisons réelles reportées à DA-06.


## DA-05B — Réception versionnée (expérimental)

Opt-in privé archipel-reception.json, désactivé par défaut. Le manifeste docs/devpilot/reception.json sur origin/main ajoute uniquement des contrôles Python ciblés reception-* avec script test_reception_*.py et assertion exacte. Les contrôles locaux ne peuvent être remplacés. Le manifeste et les scripts sont protégés par empreintes. Les dépendances applicatives doivent être projetées par les contrôles globaux ou le contexte du ticket. La confiance dans le manifeste repose sur la branche main protégée et le processus mainteneur; aucune attestation individuelle du commit n'est encore vérifiée. Ne pas activer avant qualification de bout en bout et vérification de la protection distante.

Validation DA-05B : 444 tests réussis, dont 15 spécifiques à la réception versionnée. Qualification locale réelle Git, SQLite et Bubblewrap. GitHub simulé.
