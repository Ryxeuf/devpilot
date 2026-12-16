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

## Ajustement après essais sur le poste, 16 décembre

Complément installé après vérification de la file sans travail actif ou prêt.
Premier cycle effectif OK, cinq tickets importés, état idle, écritures distantes
désactivées. Cadrage distinct vérifié dans le cache.

Le scénario large (6 000 lignes avant la fonction) a échoué à 1 024 après
141,65 s, sortie agent non nulle malgré une édition. Succès à 2 048 en
78,28 s et 4 096 en 79,18 s. Six appels par essai, aucune consommation
réelle rapportée. Soit 8 succès sur 9 essais terminés avec les deux premiers
scénarios. Arrêt manuel de la série feature au quatrième appel du premier
profil car le swap a atteint 20,4 Gio et la pression mémoire Linux full avg10
9,98 %. Après déchargement du modèle, environ 11 Gio de swap. Aucune
conclusion sur la fonctionnalité ou l'édition longue. Aucune hausse des défauts.

Ces observations remplacent le seuil de swap initial. Admission suspendue
dès 55 % de swap ou 2 % de pression full avg10. Dans le worker et le
laboratoire, contrôle toutes les deux secondes pendant OpenCode. Arrêt du
groupe isolé à 60 % de swap, 5 % de pression ou moins de 4 Gio disponibles.
La mesure PSI est facultative si le noyau ne l'expose pas. L'arrêt ne décharge
pas un modèle partagé, et un appel amont déjà parti peut se terminer.
Ce dispositif ne garantit pas une limite de mémoire physique à Ollama.

## Reprise réelle du 16 décembre

Le premier run #20 a terminé failed en 195,68 s. Réconciliation automatique
confirmée dans les deux bases, sans reprise implicite. La commande dédiée
restart-failed a ensuite lié 54ad8ef2e0bf43ccb5e39a624c42dd17 à
cc6537ce101042e1a6bd3a0fce589300 sans supprimer les preuves.
Le second run a réalisé sept appels. Le contrôle de diff a refusé la trace
Markdown sans retour à la ligne final. Le diagnostic de génération completed
ne signifie donc pas que le candidat est valide. La lecture du code montre
aussi une déduplication incorrecte des mesures et une éviction par valeur.

Le prompt précise désormais la contrainte de fin de fichier. La CLI
restart-failed accepte en complément --diagnostic, une seule ligne locale
imprimable de 1000 octets au maximum. Cette indication est archivée dans
queue_retries puis transmise comme contexte de tâche au prochain essai.
Ne jamais y mettre de secret ou copier de texte distant. Aucune saisie
libre ajoutée au formulaire web. Ni correction silencieuse des fichiers
produits ni exécution de texte. Toutes les contraintes sont conservées.

## Candidat #20 et confidentialité du tableau de bord

16 décembre. Reprise explicitement guidée depuis cc6537ce101042e1a6bd3a0fce589300.
Run 9e8cebaa73d24034859b3719e393210a validé en 59,43 s, une tentative,
sept appels, 7 168 tokens réservés, usage réel absent. Le collecteur et
les quatre régressions ont réussi. L'assemblage isolé avec la préparation
du rendu et 600 valeurs répétées a réussi après correction de la structure
du dossier de test. L'activation du rendu manque encore comme prévu.
Le candidat contient trois lignes vides avec espaces en fin de ligne.
git apply --check standard passe, --whitespace=error les refuse. Ne pas
modifier le diff attesté. En attente de revue de l'empreinte
55d5254ae3b981dfa8182c7f70e5c23586e544d2f890f973bfbed61c507ae7a9.
Les deux incidents restent intacts. Le guidage local a été nécessaire,
la réussite sans intervention sur plusieurs tickets reste à démontrer.

Le tableau de bord associe un ticket running à sa réservation même avant
réconciliation. Le détail affiche une chronologie filtrée et les agrégats
de transport. Les fichiers bruts events.jsonl et metrics.jsonl restent
sur disque. Les diagnostics locaux de reprise peuvent contenir des
informations privées et ne doivent pas apparaître dans les fiches du LAN.

### Livraison automatique observée

Archipel #21 a épuisé le premier budget. Après diagnostic local et reprise bornée, les six contrôles ont réussi. Le service a enregistré sa décision, publié et fusionné la PR #28 après la CI. Le commit de fusion est 0be63c8. Les rapports distinguent désormais cette décision de la validation humaine historique.
