# DA-06D — Base obsolète avant publication

PR #60 CI #31 : 456 tests, 3 erreurs de fixtures sans ci_observations, 22 ignorés. Corrections des tests de frontière, CI du nouveau SHA à vérifier avant fusion.

## Contrat

Avant approve/publish, distinguer base inchangée et base distante confirmée différente (SHA valide). Ne jamais interpréter une exception réseau comme une base obsolète. Vérifier la réservation, le contrat et les preuves locales ; utiliser le verrou publication.lock pour empêcher une publication concurrente, puis une transition queue conditionnelle. Aucun push, fermeture, suppression de branche ou fusion lors de la réconciliation.

- Sans registre : rechercher branche et PR distantes par nom exact, y compris PR fermées/fusionnées ; absence confirmée des deux seulement permet isolation sans PR. Une branche locale orpheline est conservée. Toute présence distante sans registre exige intervention explicite.
- Registre prepared sans PR : vérifier le commit et son arbre contre le diff approuvé ; branche distante absente ou identique, recherche exhaustive des PR. Sans PR, isoler avec preuve de présence/absence de branche. Une branche différente ou réponse ambiguë bloque.
- PR distante exacte mais non enregistrée : réconcilier le numéro et l'identité en lecture seule, y compris PR fermée ou fusionnée. PR ouverte obsolète ou fermée non fusionnée : utiliser le chemin d'isolation publié. PR fusionnée : signaler divergence, ne jamais promouvoir sans vérification de fusion.
- Persister les preuves prépublication dans un registre dédié avant transition de queue ; audit de service adapté aux isolations sans PR (ne pas les traiter comme registre manquant). Réobserver les refs/PR pour détecter une apparition ou fusion externe. Pas de requalification automatique.

## Tests de réception requis

Fixtures SQLite et Git temporaires, réseau simulé : aucun registre/aucune ref ; préparation locale interrompue ; push effectué sans PR ; PR créée avant commit SQLite ; PR fermée/fusionnée avant enregistrement ; branche divergente ; réponse API incomplète ; base changée entre contrôles ; crash après preuve avant transition ; redémarrage après isolation ; ticket indépendant sélectionné et dépendant bloqué ; aucune écriture distante ; régression nominale et protections. Tester également les entrées CLI de publication concurrentes.

Ce document prépare le lot suivant ; aucune implémentation ni exécution des nouveaux tests à ce stade. Ne pas fusionner cette branche avant validation de #60.

## Candidate implementation

Read-only recovery under publication.lock, persistent evidence before queue transition, separate audit for partial publications. Remote merged partial PR blocks rather than promoting. Tests and CI pending. Direct local prepare/observe CLI locking and full crash qualification remain to verify.

### Qualification complémentaire

Les commandes prepare et observe prennent publication.lock ; publisher utilise les variantes internes sous verrou. Tests ajoutés : contention des entrées directes, arrêt réel d'un processus fork via os._exit après commit des preuves avant UPDATE queue, reprise SQLite, dépôt Git temporaire avec remote bare et vérification réelle du commit. API GitHub simulée. CI à vérifier, aucun déploiement. La contention teste les fonctions appelées par la CLI, pas le parsing CLI.
