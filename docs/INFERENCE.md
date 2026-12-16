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
