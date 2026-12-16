# Qualification locale du 16 décembre 2026

Modèle archipel-coder, Qwen3 Coder 30,5 B Q4_K_M, contexte actif 32 768.
Machine i7-10700K et RTX 3070 de 8 Gio. Chaque ligne représente un essai
terminé dans Bubblewrap. Six appels au plus et 300 secondes par profil.
Le scénario feature interrompu manuellement sous pression mémoire est
conservé séparément et exclu des essais terminés. Les essais long et feature
ont été menés avec la surveillance de pression après cette interruption.
Aucun résultat de cette campagne ne mesure le nouvel arrêt rapide après HTTP 429.

## Éditions sur fichiers temporaires

Les tâches précisent la sortie exacte. Simple corrige une fonction, multiple
en corrige deux, large ajoute 6 000 lignes avant la cible, feature ajoute
une fonction et long demande une liste littérale de 400 entiers.
La validation compare les octets et le périmètre et exige une édition
structurée sans erreur terminale. Le code généré ne tourne pas sur l’hôte.

| Tâche | Plafond | Verdict | Durée (s) | Appels | Réservés | Premier fragment du premier appel (s) | Lectures | Octets lus | Éditions |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| simple | 1024 | OK | 37.01 | 5 | 5120 | 14.25 | 2 | 288 | 1 |
| simple | 2048 | OK | 13.52 | 4 | 8192 | 0.67 | 1 | 144 | 1 |
| simple | 4096 | OK | 12.75 | 5 | 20480 | 0.29 | 2 | 288 | 1 |
| multiple | 1024 | OK | 18.83 | 6 | 6144 | 1.05 | 2 | 364 | 2 |
| multiple | 2048 | OK | 17.13 | 6 | 12288 | 0.19 | 2 | 364 | 2 |
| multiple | 4096 | OK | 14.17 | 5 | 20480 | 0.19 | 1 | 182 | 2 |
| large | 1024 | agent_exit_nonzero | 141.65 | 6 | 6144 | 0.86 | 4 | 32496 | 1 |
| large | 2048 | OK | 78.28 | 6 | 12288 | 1.75 | 3 | 32241 | 1 |
| large | 4096 | OK | 79.18 | 6 | 24576 | 1.35 | 3 | 32241 | 1 |
| feature | 1024 | OK | 18.5 | 6 | 6144 | 1.36 | 3 | 302 | 1 |
| feature | 2048 | agent_exit_nonzero | 89.09 | 6 | 12288 | 0.18 | 4 | 488 | 1 |
| feature | 4096 | OK | 17.03 | 6 | 24576 | 0.19 | 3 | 224 | 1 |
| long | 1024 | generation_limit | 51.15 | 3 | 3072 | 4.19 | 1 | 118 | 0 |
| long | 2048 | OK | 79.86 | 4 | 8192 | 0.33 | 1 | 118 | 1 |
| long | 4096 | OK | 79.73 | 4 | 16384 | 0.27 | 1 | 118 | 1 |

- 1024 tokens par appel, 3 succès sur 5.
- 2048 tokens par appel, 4 succès sur 5.
- 4096 tokens par appel, 5 succès sur 5.

- Maximum mesuré pour RAM utilisée en Gio de 14.51.
- Maximum mesuré pour swap utilisé en Gio de 12.66.
- Maximum mesuré pour VRAM en Mio de 6969.00.
- Maximum mesuré pour température GPU en °C de 64.44.
- Maximum mesuré pour activité GPU en % de 96.00.

Le premier fragment est mesuré au relais. Octets lus et éditions proviennent
des événements d’outils terminés, sans mesure du contexte complet. Les pics
concernent l’hôte, hors série simple sans moniteur intégré et hors essai
interrompu. Une réservation n’est pas une consommation. Aucun usage réel
fourni par ces réponses. Le premier essai inclut le chargement du modèle.
Un seul passage et un ordre fixe ne justifient aucun changement des défauts.

## Décisions

Douze succès sur quinze. L'essai long à 1 024 a reproduit la combinaison
length, marqueur textuel et absence d'édition vérifiée de #11. Les deux
autres sorties ont réussi ce cas en environ 80 secondes. Ni la cause
du comportement de l'analyseur ni une garantie de succès ne sont établies.
Ne jamais rejouer un appel extrait de la prose. Le profil 4 096 a réussi
les cinq cas mais ne permet que huit appels au maximum avec 32 768 tokens
réservés. Garder 1 024 par défaut. Pour de longues éditions indivisibles,
qualifier 2 048 sur un contrat dédié. La réparation réelle, les deux
échecs et le candidat validé de #20 sont documentés dans AUTHORIZED_WORK.md.

Reproduction avec python3 -m devpilot.qualification suivi d'un répertoire
privé hors Git et de simple, multiple, large, feature ou long. Le moniteur
et le serveur doivent être disponibles. Le service traite toujours les seuls
tickets autorisés. Éviter les essais simultanés sur le même GPU.
