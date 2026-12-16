# Budgets locaux — 16 décembre 2026

La politique local-registry v1 accepte un champ facultatif inference.
Exemple expérimental à intégrer uniquement après revue locale.

```json
{"inference":{"calls":8,"tokens":32768,"seconds":900,"output":4096,"context":32768}}
```

Les cinq entiers sont obligatoires ensemble. Aucune autre clé admise.
De 1 à 32 appels, de 30 à 1 200 secondes, de 1 024 à 32 768 tokens
par multiples de 1 024. La réserve couvre calls × output. Les sorties
possibles sont 1 024, 2 048 et 4 096. Seul le contexte 32 768 est
admis, conformément au num_ctx observé via ollama show archipel-coder
--parameters. Aucun modèle chargé lors du contrôle ollama ps.
La taille effective en exécution reste à mesurer.

La file vérifie le digest de la politique avant réservation et le worker
le revérifie avant exécution. Toute modification exige une nouvelle approbation.
En run-once, les options --max-calls, --token-budget et --session-seconds
doivent correspondre à la politique. Sans ce champ, la file conserve
16/16384/900 et la CLI 8/8192/600 avec sortie 1024. Le laboratoire texte
reste à 128. Aucun profil issu du ticket. Les limites sont tracées dans
inference_budget. Les réparations du registre partagent la session.
Le relais réserve avant émission, y compris si le transport échoue.
Les valeurs envoyées par le client sont remplacées par le plafond local.
Une réservation ne mesure pas la consommation réelle.

## Recette reproductible

`python3 -m unittest discover -s tests -p test_inference_profiles.py -v`

Pour chaque sortie, socket Unix temporaire et amont simulé. Une interruption
puis un succès épuisent deux appels. La troisième demande reçoit HTTP 429.
Vérification du plafond transmis malgré deux paramètres client excessifs.
Contrôle par lecture du code des bornes inchangées de 512 Kio pour la
requête, le flux SSE et le tampon d'outils, 65 536 caractères pour les
arguments. Délai par appel limité à 300 s et au temps restant.
Le premier passage complet a révélé une doublure de politique incomplète
dans test_retry, corrigée avec les données d'une politique sans profil.
286 tests réussis après correction, git diff --check propre.

Aucune modification de politique installée. Avant toute évolution des défauts,
comparer sur fixtures isolées les éditions courtes, longues et multiples,
lectures ciblées, réparations, troncatures et appels textuels. Relever
latences, ressources, usage disponible et validité des événements.
Ne jamais rejouer le texte comme commande. L'effet du template et la qualité
des éditions restent inconnus.

## Laboratoire réel et incidents du 16 décembre

python3 -m devpilot.qualification avec répertoire privé hors Git et scénario
simple, multiple, large, feature ou long. Chaque profil dispose de six appels
et 300 s. Comparaison exacte à une sortie spécifiée sur fichier temporaire,
sans exécuter le code produit. Essai de protocole et d'édition, sans prétendre
mesurer le raisonnement libre. Le moniteur de ressources mesure l'hôte entier.
Les trois sorties ont réussi simple (37,01 / 13,52 / 12,75 s) et multiple
(18,83 / 17,13 / 14,17 s). Première série sans moniteur intégré. Usage absent.
Contexte actif 32768, parser et renderer qwen3-coder. Ordre fixe et cache
empêchent toute conclusion comparative de vitesse ou de causalité.

La fiche du run agrège les lectures, octets retournés et éditions déclarées.
Lecture limitée à 256 Kio par flux, estimation signalée pour les anciens runs.
Aucune sortie agent brute ajoutée au dashboard. Le registre historique et
la dernière observation CI sont distingués. Administration locale avec
authentification, contrôle d'origine, CSRF et confirmation de la réservation.
recover réconcilie sans rejouer. queue restart-failed exige --number,
--previous-run, --digest et --state-dir. Nouvelle réservation possible
uniquement après contrôle du contrat distant, de main, du run terminal,
du registre et de l'absence de candidat ou validation ambiguë. La ligne
précédente est archivée dans queue_retries. retry reste réservé aux rejets.
Les essais de reprise sont simulés. Aucune relance du ticket 11.

## Références projetées

16 décembre, ticket #20. L'agent a d'abord cherché le test à la racine
puis tenté plusieurs recherches avant de lire son emplacement réel.
Le contrat contenait le chemin complet. Le prompt suggère désormais
les chemins context_paths en lecture seule présents dans la projection
et distincts des fichiers modifiables, à concurrence de 4 096 caractères.
Aucun contenu automatiquement injecté. Les chemins absents, les liens
et les traversées ne sont pas proposés. La sélection des outils reste identique.
Le dashboard agrège par tentative les appels réservés, les interruptions
ou rejets de transport et le verdict de validation. Les données de transport
manquantes peuvent sous-estimer les compteurs. Aucun log agent ajouté.

## Réparation du collecteur

16 décembre 2026. Run #20 54ad8ef2e0bf43ccb5e39a624c42dd17.
La première tentative a produit un conflit de déclaration JavaScript.
Les quatre régressions ont réussi et seul collector a échoué. Le lanceur
Python approuvé a produit une assertion classée comme réparable, déclenchant
une seconde tentative sur la base originale avec cinq appels restants.
Le message générique ne conservait pas la nature de cette erreur.

Dorénavant, une expression bornée aux 16 premiers Kio du rapport peut
classer ce conflit. Seule une recommandation locale fixe de séparer les
noms des fonctions et du stockage est envoyée au modèle. Aucune reprise
du nom, du texte ou du code issu du journal. Un faux positif ne peut
ni autoriser une réparation ni changer les tests. La même indication
est disponible sur redémarrage explicite pour les assertions de contrôles
demandés, sur tentative rejetée de même empreinte. Détection confirmée
sur le journal historique de #20. L'efficacité de la correction reste à mesurer.

## Refus définitif de quota

Après une vraie tentative de réparation sur #20 et un essai feature à 2 048,
OpenCode a attendu longtemps après les derniers appels réservés. La cause
exacte de ce délai historique reste inconnue. Le relais signale désormais
au worker un refus de réservation définitif. Un appel refusé conserve sa
réponse HTTP 429 et ne part jamais vers Ollama. Le worker classe
budget_exhausted au prochain contrôle, sans attendre une éventuelle stratégie
de nouvelle tentative du client. L'ultime appel encore autorisé conserve
le droit de terminer. Le budget partagé, les validations et la conservation
des preuves restent identiques. Une absence de code retour propre ne permet
jamais d'accepter un candidat sur la seule présence d'une modification.
