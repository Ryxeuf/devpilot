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

- [ ] DA-01 — Politique permanente de confiance.
- [ ] DA-02 — Génération automatique des contrats individuels.
- [ ] DA-03 — Qualification automatique sur le commit de référence.
- [ ] DA-04 — Vérification de la provenance des issues.
- [ ] DA-05 — Intégration au superviseur.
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
