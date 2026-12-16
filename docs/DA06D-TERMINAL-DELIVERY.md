# DA-06D — Isolation des échecs de livraison

Audit du 16 décembre 2026, base d2ee670. PR #57 CI #26 réussie, cinq tests de transitions isolées. service.tick privilégie toute ligne validated ; delivery.advance retourne failed sans transition de file. ci.inspect conserve une observation liée au SHA mais ne modifie pas la file. Une CI rouge peut donc bloquer indéfiniment les autres tickets.

## Contrat proposé, à implémenter séparément

P0 : isoler uniquement une CI définitivement échouée, sur observation persistée et vérifiée de la PR et du candidat exacts. Distinguer assertion/échec de check et interruption infrastructure ; ne pas assimiler blocked, pending, erreur API, stale_base ou closed à un échec de code. Aucun rerun, fermeture distante, push ou fusion automatique du candidat isolé. Conserver run, réservation, contrat, diff, PR et observation. Ne jamais marquer done ; les dépendants restent bloqués. Prévoir état explicite de livraison isolée et adapter publication, monitoring, retry, dashboard et réconciliation ; ne pas réutiliser failed sans auditer ses consommateurs. Transition SQLite conditionnelle et idempotente ; reprise après interruption, sans réactivation par sync. Vérifier les protections et l'état distant avant toute nouvelle livraison. Une PR isolée reste visible pour intervention explicite ; aucun auto-merge externe ne doit être activé.

## Réception indépendante

1. CI failure confirmée : isolation persistante, aucune écriture distante, prochain ticket indépendant admissible au cycle suivant, dépendant non admissible.
2. Pending, ambiguous, API indisponible, interruption infrastructure : aucune isolation terminale automatique.
3. Observation SHA/PR/réservation différente : refus, aucune mutation de file.
4. Redémarrage après isolation : aucune republication ni réactivation ; preuve intacte.
5. PR fusionnée extérieurement après isolation : signaler divergence, ne pas promouvoir automatiquement sans réconciliation vérifiée.
6. Régression : livraison nominale, protections, reprise après push et fusion inchangées.

Les cas stale_base et closed exigent des transitions distinctes, à spécifier ensuite. Réparation distante non autorisée dans ce lot. Tests en fixtures temporaires uniquement. Aucun test de cette proposition exécuté ; aucun code de production modifié.

### Complément PR #59

Audit distant en lecture seule des PR isolées, limité à dix entrées ; identité PR vérifiée, fusion externe ou audit incertain bloque le dispatch sans promotion ni écriture distante. Test de dispatch réel SQLite avec worker, réseau et contrôles externes simulés : ticket indépendant exécuté, dépendant prioritaire non réservé. CI de la première version réussie (#28), nouvelle version à qualifier. Limite : au-delà de dix isolations, intervention manuelle ; aucun mécanisme de désisolation automatique.

### DA-06D.3 — transitions distinctes après publication

Une observation persistée `stale_base` ou `closed` déclenche le même état de quarantaine `delivery_isolated`, avec motif distinct dans error. Les contrôles d'identité restent obligatoires. Pas de fermeture, de réouverture, de retry ou de fusion distante. L'audit des PR isolées reste actif, y compris si une PR fermée est rouverte. Une base obsolète avant publication n'est pas couverte par ce lot : le registre peut ne pas contenir de PR et une publication partielle doit être réconciliée avant toute transition. Tests non exécutés localement.
