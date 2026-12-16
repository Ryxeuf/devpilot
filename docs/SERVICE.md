# DevPilot — local supervisor (PR #22)

Default mode imports GitHub issues and watches published PRs only. It never approves, publishes, merges, reruns CI or recovers interrupted reservations automatically. `--execute-work` explicitly permits one already locally authorized queue dispatch per cycle. Existing queue/worker locks and base/policy checks remain authoritative. Invalid issue snapshots and interrupted running reservations block new work; human recovery uses the existing queue recover command after inspecting evidence. SQLite persists queue/publications; service-status.json is an atomic latest-cycle snapshot, not an authorization. An observation can become stale. Merged/closed remote PRs are reported for manual reconciliation; no automatic reconciliation in this version.

## Install on the CachyOS user account

From ~/Sites/devpilot, after tests:

```fish
mkdir -p ~/.config/systemd/user
install -m 644 systemd/devpilot.service ~/.config/systemd/user/devpilot.service
systemctl --user daemon-reload
systemctl --user start devpilot.service
systemctl --user status devpilot.service --no-pager
journalctl --user -u devpilot.service -n 30 --no-pager
```

Unit assumes checkout at %h/Sites/devpilot and /usr/bin/python3. Adjust trusted PATH if OpenCode is elsewhere. No root required. Observe-only default; do not enable execution until reviewed. Enable at login with systemctl --user enable devpilot.service; optional linger requires separate user decision and may keep PC resources occupied after logout. Stop with systemctl --user stop devpilot.service. Stop asks supervisor to finish current cycle; long active work can delay shutdown (unit timeout 1800 s). SIGKILL/power loss may leave running evidence; no blind automatic recovery. Systemd kills remaining cgroup processes on stop. No credentials in unit or logs intentionally, but errors may contain local paths; keep user journal/state private.

To allow only authorized tickets, create user override with systemctl --user edit devpilot.service, replacing ExecStart with empty assignment then same command plus --execute-work; restart after review. Never add automatic remote writes to the service before real active CI/merge qualification.

CLI: python3 -m devpilot service once|run|status --state-dir ~/.local/state/devpilot. Run interval 15..3600 seconds after each cycle; blocked cycle waits at least 120 seconds. Up to 10 active publications per cycle, overflow blocks rather than silently starving. No hard total cycle deadline. Service lock prevents duplicate supervisors, existing locks protect queue and CI. Manual commands can still run independently. Tests cover nominal orchestration with mocks; actual systemd and authorized work execution require host qualification.

15/12/2026 — PR #22 host acceptance A–E on 6d9c894: 179 tests OK in 0.995 s. Manual observation cycle 0.755079 s, imported 2 issues, no errors; persisted status identical. systemd user unit installed, active PID 101057, initial cycle 0.646669 s, imported 2 issues, no errors, execution_enabled=false, remote_writes=false, no active CI observations. At status sample memory 15.6M, peak 45.6M, CPU 129 ms. Enable succeeded (default.target.wants symlink). Observed nominal startup and status only; restart, logout/login, active dispatch, live CI and interrupted recovery not exercised. No Ollama inference or remote writes. Keep observe-only until a dedicated authorized-work qualification. Next PR #23: local read-only administration dashboard with explicit security boundary.

## État qualifié le 16 décembre 2026

Le complément [authorized-work.conf](../systemd/authorized-work.conf) active
--execute-work et --adaptive sur le poste Archipel. Après fusion de #41,
redémarrage sans run actif, deux unités actives et cycle ok avec cinq contrats
importés, aucune erreur et aucune écriture distante. Le superviseur reste
en attente lorsqu'il n'y a pas de travail autorisé. Le mode par défaut
d'une nouvelle installation reste l'observation. Voir [conditions de départ
et incidents](AUTHORIZED_WORK.md). Un échec terminal de la réservation exacte
est maintenant réconcilié dans le cycle qui l'a lancé. Les réservations
orphelines ou ambiguës restent soumises à récupération explicite.

## Livraison automatique du 16 décembre 2026

À la demande explicite du propriétaire, le complément automatic-delivery.conf
remplace authorized-work.conf sur le poste. --auto-deliver exige --execute-work
et --adaptive. Sans ces options le mode d'observation reste disponible.
Le superviseur traite en priorité le premier candidat validated avant tout
nouveau départ. Un cycle vérifie et publie le candidat. Un cycle ultérieur
observe la CI puis appelle la fusion contrôlée et la réconciliation. Aucun
nouvel essai du modèle sur échec ni contournement de la protection de main.
Une réservation ambiguë ou un instantané invalide bloque la livraison.
Un incident durant une écriture distante peut laisser remote_writes inconnu.
Arrêt réversible par retrait du complément de livraison puis rechargement
systemd et redémarrage du service hors exécution.
