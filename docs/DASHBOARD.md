# DevPilot — dashboard local (PR #23)

First version is read-only, Python standard library, responsive server-rendered HTML, no JS, CDN or external service. Separate user systemd unit; does not launch or change supervisor. Dashboard displays up to 200 tickets/runs/publications and latest local supervisor/CI snapshot; no live process health inference, no pagination or aggregate full-history counts. Run details show bounded retained validation, diff, report, events and metrics as escaped text. Metrics are raw evidence, not aggregate actual token consumption. No raw CI logs, system journal, approvals, retries or controls yet. SQLite uses mode=ro and query_only; only new persistent file is private dashboard.token. Evidence paths are fixed and symlink traversal refused. Missing data can be absent or return a generic 503.

Security: binds to 127.0.0.1 by default; mandatory HTTP Basic (user devpilot, random persistent token 0600), exact Host/Origin checks, no-store, CSP, no CORS, all mutating methods denied. Basic auth is not TLS: prefer TLS or authenticated SSH forwarding. Explicit private LAN mode is available below; never expose this port to the public Internet. Local users/processes with access to state remain trusted. No public remote administration, no multi-user role model. Token shown only by explicit local cat; do not share in chat/logs. Stop service before rotating/removing token.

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

## Private LAN opt-in (15/12/2026)

Example for the explicitly selected host 192.168.1.86 and assumed subnet 192.168.1.0/24 (verify actual subnet):

```fish
systemctl --user stop devpilot-dashboard.service
python3 -m devpilot dashboard --state-dir ~/.local/state/devpilot --host 192.168.1.86 --lan-cidr 192.168.1.0/24 --port 8765 --allow-insecure-lan
```

HTTP is plaintext and Basic credentials and evidence may be intercepted by other network participants. Use only a trusted LAN; prefer TLS with a client-trusted certificate covering the IP, supplied as --tls-cert and --tls-key instead of --allow-insecure-lan. No automatic certificate issuance. Bind is limited to one RFC1918 IPv4 address and an explicitly selected /24 or narrower private client network; exact Host/Origin checks and authentication remain required. Application source IP checks supplement, not replace, host firewall. Configure firewall for TCP 8765 only from selected subnet if needed; no router forwarding, UPnP or public reverse proxy. Default unit is unchanged (loopback). For persistence, use systemctl --user edit devpilot-dashboard.service and replace ExecStart with empty assignment then the full command with %h paths and explicit LAN options, daemon-reload and restart. Localhost is not served when bound solely to LAN IP. Five new configuration tests; real LAN HTTP/TLS and client-side network tests pending.

15/12/2026 — PR #23 host acceptance on 3b9f787: 196 tests OK in 3.581 s (terminal screenshot). Manual dashboard bound to 192.168.1.86:8765 with explicit private CIDR 192.168.1.0/24 and insecure HTTP opt-in. Host curl returned HTTP 401 Basic challenge; Android direct request timed out. UFW active/default input drop; restricted rule `sudo ufw allow from 192.168.1.0/24 to 192.168.1.86 port 8765 proto tcp` resolved access per maintainer screenshot. Android Brave displays authenticated dashboard, service OK, two tickets done, eleven runs, three publications, execution/remote writes false. LAN overview visually accepted; horizontal scrolling in tables observed. Persistent systemd LAN override provided but not yet verified, individual run-detail mobile navigation and TLS not verified. HTTP plaintext risk remains explicit; no public exposure intended. Keep UFW and authentication enabled. Ready for review; next: multi-project foundation and administration enhancements, separate end-to-end autonomous qualification.

15/12/2026 — PR #24 merged 5a4eb00. PR #25 adds project navigation and explicit --enable-admin for backlog sync and exact candidate review only. Existing queue/review APIs remain authority. Admin LAN requires TLS; loopback supports SSH forwarding. Strict same-origin POST, Basic auth, per-process CSRF token, bounded form parsing, explicit review confirmation. Default read-only, no publication/merge. Ticket authorization (trusted local policy selection), execution dispatch and pause/resume deliberately deferred; long sync blocks single HTTP server for bounded remote call. Ten tests added, not executed here. Existing HTTP LAN mode remains read-only. No systemd override or Archipel changes.

Local administrative test: stop foreground/dashboard unit, run `python3 -m devpilot dashboard --state-dir ~/.local/state/devpilot --port 8765 --enable-admin`, use local browser or authenticated SSH tunnel. Do not approve historical runs again. For LAN administration use trusted TLS certificate/key and omit insecure flag. No automatic certificate installation. Existing token may have been transmitted over plaintext LAN; rotate before sensitive admin use. Restore existing read-only unit after testing. No new remote repository registration through UI.

15/12/2026 — PR #25 acceptance A–C confirmed globally by maintainer on d8b0286 (216 unit tests expected, project navigation and local admin synchronization recipe). Raw outputs not supplied. No fresh candidate review or TLS LAN administration qualification claimed. Existing LAN HTTP remains read-only. Ticket authorization, dispatch, pause/resume and remote writes remain outside this milestone. Ready for human review and merge. Next: dashboard Kanban, filters and statistics based on retained evidence; distinguish reserved tokens from actual usage and stale snapshots from live status.

15/12/2026 — PR #25 merged a6613cb. PR #26 adds per-project read-only Kanban, query/status/minimum priority filters, ticket ID/objective from retained payload, responsive layout, run-state distribution and validation rate over loaded runs, mean valid timestamp duration, per-run shared budget reservations where explicitly recorded. No fabricated actual token usage, no full-history aggregates, no drag/drop, no live streaming; maximum 200 loaded records per view. Ten view tests added, not executed here. Existing authorization, HTTP/HTTPS boundary, services and Archipel unchanged. Next: live read-only run monitoring and controlled execution qualification.

15/12/2026 — PR #26 acceptance A–C confirmed globally by maintainer on 5a82fd2: 226 unit tests expected, Kanban/filter/statistics/mobile recipe accepted functionally. Raw outputs not supplied. Maintainer explicitly notes interface can be improved; functional acceptance is not final UX acceptance. Add a dedicated UX refinement milestone after live monitoring and before full autonomous qualification: mobile-first navigation, compact actionable overview, clear project selector, responsive Kanban with sensible empty lanes, readable run timelines and evidence, consistent status hierarchy, accessible touch targets and contrast, minimize horizontal scrolling, preserve authentication and read-only defaults. Validate with real Android screenshots and desktop viewport; no new dependencies or external assets without justification. Proposed scope, not yet implemented. Next PR #27: read-only live run monitoring. No changes to worker or publication authority.

15/12/2026 — PR #26 merged ae65051. PR #27 adds authenticated read-only /live and /live/<run-id> views, 5-second page refresh on active observation pages only, persisted worker event timeline, 64 KiB tail and 50 complete allowlisted events per run, maximum ten running rows; no raw agent output, paths or errors in timeline. Running is persisted status, not proof of process liveness. No new worker instrumentation, token streaming, SSE, background browser scripts or control actions. Terminal run details stop automatic refresh. Ten unit tests added, not executed here. Next: mobile-first UX refinement, then autonomous qualification. Acceptance: historical detail, empty live view, refresh and authenticated access; real running observation still requires an active run.

15/12/2026 — PR #27 acceptance A–C confirmed globally by maintainer on 100d6b1: 236 unit tests expected, live observation page, refresh and historical timeline mobile recipe accepted. Raw test output not supplied. No fresh active worker execution observed in this recipe; active-run qualification remains outstanding. Polling every five seconds, bounded persisted events, no raw model streaming or process-liveness guarantee. Ready for human review and merge. Next PR #28: dedicated mobile-first UX/UI refinement as requested after PR #26; separate overview, backlog, runs, publications, statistics and administration screens; persistent project navigation, readable evidence, touch targets, responsive layouts. Preserve current security boundaries, functional routes and no automatic execution/publication. No changes to worker or Archipel.

15/12/2026 — PR #27 merged 66b330e. PR #28 mobile-first UX refines authenticated server-rendered dashboard: dedicated overview, per-project backlog, run history, publication/CI, statistics and administration screens; persistent desktop sidebar/mobile bottom navigation; project links in header/backlog; compact record cards instead of wide run/PR tables; collapsible empty Kanban lanes and evidence sections (diff initially open); existing live refresh and admin POST safeguards unchanged. No JavaScript, framework, CDN or new runtime dependency. Overview uses last loaded observations, not live service proof; global run/PR/stat screens remain legacy Archipel only, additional projects observation-only. Existing deep links and root filter query preserved; root old section anchors replaced with dedicated navigation. Ten new layout tests authored; real desktop/mobile visual acceptance and full suite pending. Next: autonomous lifecycle qualification, including active-run monitoring, then Archipel backlog delivery.
