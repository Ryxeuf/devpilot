# DevPilot — dashboard local (PR #23)

First version is read-only, Python standard library, responsive server-rendered HTML, no JS, CDN or external service. Separate user systemd unit; does not launch or change supervisor. Dashboard displays up to 200 tickets/runs/publications and latest local supervisor/CI snapshot; no live process health inference, no pagination or aggregate full-history counts. Run details show bounded retained validation, diff, report, events and metrics as escaped text. Metrics are raw evidence, not aggregate actual token consumption. No raw CI logs, system journal, approvals, retries or controls yet. SQLite uses mode=ro and query_only; only new persistent file is private dashboard.token. Evidence paths are fixed and symlink traversal refused. Missing data can be absent or return a generic 503.

Security: binds only 127.0.0.1; mandatory HTTP Basic (user devpilot, random persistent token 0600), exact Host/Origin checks, no-store, CSP, no CORS, all mutating methods denied. Basic auth is not TLS: never expose this port via LAN/public proxy; use an authenticated SSH local-forward or equivalent secure tunnel. Local users/processes with access to state remain trusted. No public remote administration, no multi-user role model. Token shown only by explicit local cat; do not share in chat/logs. Stop service before rotating/removing token.

## Run locally

```fish
cd ~/Sites/devpilot
python3 -m devpilot dashboard --state-dir ~/.local/state/devpilot --port 8765
```

Open http://127.0.0.1:8765 and authenticate as devpilot, password from `cat ~/.local/state/devpilot/dashboard.token` in a separate local terminal.

## Install as user service

```fish
install -m 644 systemd/devpilot-dashboard.service ~/.config/systemd/user/devpilot-dashboard.service
systemctl --user daemon-reload
systemctl --user enable --now devpilot-dashboard.service
systemctl --user status devpilot-dashboard.service --no-pager
```

For remote desktop or mobile with SSH local forwarding support, connect to the existing PC SSH endpoint and forward client localhost:8765 to server 127.0.0.1:8765. Example on an SSH client with terminal: `ssh -N -L 8765:127.0.0.1:8765 remy@YOUR_PC_HOST`. Open the same localhost URL on the client. Keep tunnel private. No router port forwarding for dashboard.

## Acceptance

Run unit suite, start dashboard, inspect backlog, historical rejected and validated runs, PR #6, status snapshot. Verify login required, no mutation controls, mobile layout. Never paste token into chat. Stop foreground server before enabling unit on same port. Tests use actual loopback HTTP and temporary SQLite; host/mobile validation not yet executed.
