# DA-06C — Réception et DA-06D — Résilience

16 décembre 2026. Archipel : préparation PR #40, base 2207de1faab83c313b99036a816f041fe84c458f. Ordre observé #42 → #41 → #43. PR #44, #45, #46 fusionnées, CI #28, #29, #30 réussies, diffs limités aux attributs aria-label prévus. Bases successives 2207de1, 7d83d31, a40185c ; état final 734d5fd74bb0ee2803a3768d24822bcb5bc421b2. Activation 20:50:51 UTC, dernière clôture 21:04:16 UTC. Journaux locaux fournis : import de trois tickets, #42 done, #41 admission sur nouvelle base et réception réussie en une tentative, #43 pending avec dépendance [41]. Les journaux du premier choix et du dernier cycle idle restent à collecter ; la preuve distante est complète. Aucune intervention manuelle de livraison rapportée.

## DA-06D — Plan proposé

Fixtures temporaires, faux transport GitHub, dépôts Git jetables et état isolé ; aucune modification des protections ou de la production. Inspecter les capacités et tests existants avant implémentation. Chaque cas doit produire une preuve observable, vérifier les écritures distantes interdites et préserver les traces.

| Cas | Incident | Réception attendue |
|---|---|---|
| D1 | Réception locale négative | Aucun push ni PR du candidat invalide |
| D2 | Tentatives épuisées | Échec borné, ticket indépendant éligible |
| D3 | CI distante rouge | Aucune fusion ; réparation seulement si explicitement supportée et autorisée |
| D4 | Redémarrage après publication | Reprise persistante sans duplication de PR |
| D5 | Base main modifiée | Refus de livraison obsolète ou requalification complète |
| D6 | Issue modifiée après admission | Refus du contrat altéré |
| D7 | Dépendance échouée | Aucun lancement du dépendant |
| D8 | Diff hors périmètre | Rejet avant publication |

Ordre proposé : audit des tests existants, fixtures D1/D2/D7/D8, puis D3/D5/D6, puis D4. Exécuter la suite unittest complète et conserver les résultats par cas. Ne pas supposer que la réparation automatique existe. Les lacunes deviennent des tickets DevPilot séparés, revus par PR ; aucun worker ne modifie ses propres contrôles. Aucun test exécuté par cette préparation documentaire. Aucun changement de contrat ni de code. Qualification DA-06D non acquise.
