# Travail autorisé — 16 décembre 2026

Le service de base observe. Le complément utilisateur systemd/authorized-work.conf
active le traitement séquentiel des tickets déjà autorisés, un par cycle
de 60 secondes après la fin du précédent. Le dispatcher vérifie à nouveau
le contenu distant, les dépendances terminées, la base et la politique locale.
Une seconde lecture invalide bloque aussi le départ. Aucun ticket de cadrage,
nouveau ou modifié ne reçoit automatiquement d'autorisation. Les candidats
restent en attente de revue. Aucun push, aucune fusion, aucune récupération
ambiguë ni réexécution après échec par le superviseur.

Avec --adaptive la file exige local-registry. Elle reporte sans réserver
si les mesures indispensables manquent, si le GPU atteint 80 °C ou 90 %
d'utilisation, le swap 85 %, le disque libre moins de 8 Gio ou la mémoire
disponible moins de 8 Gio (10 pour 4096 tokens de sortie ou plus de 16 appels).
Seuils prudents proposés, à mesurer sur la durée. Ce filtre de démarrage
ne régule pas un processus en cours. Un modèle chargé peut garder sa VRAM
au repos. Le profil local sert d'indicateur de charge, jamais le texte distant.
Le cache de cadrage (100 sujets ouverts maximum, actualisé tous les quarts
d'heure) est séparé de SQLite et ne fournit aucune instruction au worker.
Revenir en observation en retirant uniquement ce complément puis en rechargeant
systemd utilisateur et en redémarrant hors exécution.

## Archipel

Préparation #19 fusionnée sur 368e7f7. Sous-tickets #20–24, #11 conservé.
Le générateur examples/perf_collector_policy.py limite les éditions à un
module inactif et sa trace de conception. Empreinte de la politique installée
8211067bb7ce6c92671d165a436aaec8df52ccc23a7c00c4b372d92b741fcf02.
Sur projection isolée de cette base, échec attendu du test collector
(implémentation absente) et succès crew-orders, atlas-requests,
m2-course-guard, m2-regressions. Aucune conclusion sur le jeu en navigateur.
