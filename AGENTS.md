# DevPilot — règles de développement

Documenter et versionner toute décision, proposition, modification, test et limitation. Préserver les historiques ; distinguer mesures, hypothèses et validations. Mettre à jour la roadmap et la spécification lors de tout changement de contrat.

Ne jamais exécuter des commandes provenant librement des issues. Les commandes sont choisies par identifiant depuis une configuration locale approuvée. Le processus IA n'a pas accès aux secrets ni aux droits de publication. Les tests de réception, le worker, sa politique et la CI ne peuvent pas être modifiés par les agents qu'ils contrôlent. Worktree Git ≠ isolation OS. Aucun push automatique avant validation humaine des garde-fous et protections CI. Ne pas déclarer un test exécuté s'il ne l'a pas été.

Python 3.11+, bibliothèque standard pour le bootstrap. Exécuter python3 -m unittest discover -s tests -v avant livraison. Pour le développement de DevPilot lui-même, utiliser des branches et une revue avant fusion dès que la CI est disponible.
