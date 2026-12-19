# DA-07A — Pression mémoire et reprise

19 décembre 2026. Archipel #59 livré, #60 arrêté deux fois, #61 et #62 une fois.
Les mesures au repos ne permettent pas d'attribuer les arrêts à Ollama.
Les seuils proposés ici sont des choix conservateurs à mesurer sur le PC cible.

## Contrat

- Pendant le calcul, chaque attente de deux secondes écrit memory.jsonl dans le dossier
  de preuves (éventuellement attempt-NN). RAM, swap, horodatage Unix, PSI full avg10
  en pourcentage, série et motif. Une ligne avec motif peut précéder un retour au calme.
  Arrêt à trois lectures de suite à 5 % ou une à 20 %. RAM disponible sous 4 Gio,
  télémétrie RAM absente ou swap à 60 % restent immédiatement bloquants.
- Le dashboard ajoute psi_full_avg10 aux échantillons et agrégats. Migration additive
  au premier enregistrement. Les anciennes valeurs restent inconnues. Arrêter les anciens
  collecteurs avant migration. Pour revenir en arrière, conserver le collecteur récent
  ou restaurer une copie cohérente de resources.sqlite3 réalisée avant migration.
- Le superviseur adaptatif inscrit une pression confirmée par le worker dans
  queue.sqlite3 (pressure_events) lors de la transition running vers failed.
  Attente de 120 s, portée à 900 s si un autre incident date de moins de 30 min.
  Pas de nouvelle réservation durant la pause. La livraison et le suivi CI restent actifs.
  Il faut 60 s de lectures sous 2 % sans interruption supérieure à 150 s.
  Les lectures manquantes interrompent la stabilisation. Consulter service status,
  memory_recovery et queue.reason. Conserver un intervalle de service de 60 s.
- Avec --auto-admit uniquement, un contrat automatique identique bénéficie au plus
  d'une reprise par numéro et empreinte, seulement au premier incident isolé.
  Après incident rapproché, le ticket reste failed pour examen. Le service passe
  ensuite aux autres tickets. L'autorisation est consommée avant les appels externes.
  Refus, arrêt brutal ou changement de base nécessitent une intervention.
  guard et restart-failed vérifient provenance, base, politique, identité et preuves.
  La réservation suivante repasse les contrôles d'admission. Ni journal agent
  ni contenu GitHub ne peut sélectionner une commande de reprise.
- Les échecs antérieurs à cette version restent intacts. Pour #60 uniquement,
  vérifier le digest, l'identifiant du dernier run et la base avec queue list.
  Utiliser queue restart-failed à base inchangée. Après une fusion, ne pas forcer
  la base de #61 et #62. Une nouvelle qualification est nécessaire si main a avancé.

## Profil facultatif

Le mode par défaut conserve archipel-coder:latest. Pour essayer le mode réduit,
préparer sur l'hôte Ollama un alias dédié à partir du même modèle et vérifier
son Modelfile et la fenêtre effective avec ollama ps pendant la charge.

~~~sh
printf 'FROM archipel-coder:latest\nPARAMETER num_ctx 16384\n' > /tmp/DevPilot-16k.Modelfile
ollama create archipel-coder-16k:latest -f /tmp/DevPilot-16k.Modelfile
ollama show --modelfile archipel-coder-16k:latest
~~~

Définir DEVPILOT_OLLAMA_ADAPTIVE=1 dans l'environnement du superviseur uniquement
après validation locale. Un retry PSI ou moins de 16 Gio disponibles au lancement
sélectionne cet alias côté relais et limite OpenCode à 16384. L'alias doit exister.
Aucun téléchargement ou écrasement par le service. Retirer la variable pour désactiver.
Budget hôte, quota de réparation et modèle demandé par le client restent contrôlés.
Vérifier metrics.jsonl (ollama_context_profile), memory.jsonl et la qualité du résultat.
La réduction de contexte peut nuire aux tâches longues. Elle ne garantit pas une
baisse de la mémoire totale si plusieurs modèles restent chargés.

## Validation

Tests de pics, arrêt immédiat, migration, interruption de stabilisation, second
incident, profil local, réservation et reprise SQLite avec worker simulé.
30 tests ciblés réussis. Suite locale 532 tests avec les mêmes 24 échecs et
11 erreurs que la base 4678e3f (525 tests) dans l'environnement restreint.
CI Linux avec Bubblewrap requise. Aucun essai sur la RTX 3070 ni changement local
du service effectué depuis l'environnement de développement.
