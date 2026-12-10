# DevPilot

Orchestrateur local de développement logiciel assisté par LLM. Premier projet pilote : [Archipel](https://github.com/Ryxeuf/archipel).

## Objectif

Transformer des spécifications approuvées en modifications testées, puis ultérieurement en PR fusionnées après CI. GitHub Issues/Projects pour le pilotage, SQLite pour les exécutions. Le LLM ne décide jamais de la réussite.

## Première version

Python 3.11+, Git, OpenCode et Ollama. Un ticket à la fois, contexte ciblé, worktree isolé, contrôles indépendants et tentatives bornées. Aucun push, commit ou auto-merge par le worker initial. Le moteur de jeu n'est pas modifié par l'installation.

Voir [roadmap](docs/ROADMAP.md) et [spécification v0.1](docs/V0.1.md).

## Démarrage

Le bootstrap comprend un contrat de ticket JSON et une CLI de validation. L'exécution réelle de l'agent nécessite une isolation OS vérifiée et sera activée seulement après recette. Un worktree seul ne constitue pas cette isolation.

```sh
python3 -m devpilot doctor
python3 -m devpilot validate examples/ticket.json
python3 -m unittest discover -s tests -v
```

Pas de dépendance Python externe pour ce premier socle.

## Répétition locale v0.1b (Linux)

Utiliser uniquement un dépôt et un environnement Git de confiance. Depuis DevPilot :

~~~sh
python3 -m devpilot run-once examples/ticket.json \
  --repo "$HOME/Sites/archipel" \
  --base "$(git -C "$HOME/Sites/archipel" rev-parse HEAD)" \
  --state-dir "$HOME/.local/state/devpilot"
~~~

Le résultat simulated indique une répétition réussie, et non la réalisation du ticket. Aucun LLM ni check métier n'est lancé. Consulter le [détail v0.1b](docs/V0.1b.md) pour les journaux, les restrictions et le nettoyage manuel.
