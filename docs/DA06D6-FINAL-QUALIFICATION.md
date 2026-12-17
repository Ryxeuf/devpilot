# DA-06D.6 — Qualification finale

Status: initiated, not accepted. Reference DevPilot main e211cca45201c9a8ce4b17db58982ef8519806b3.
PR65 head 329cf6540c98d5f2dd364970a6ad05251cbe43c2, CI49 run 49926176523: 486 tests, zero failures/skips, 15.074s, sandbox probe OK. Merge confirmed. This is CI evidence, not a local deployment.

## Historical production evidence
Archipel PR36/39/44/45/46: five autonomous deliveries previously observed, exact diffs and green CI, issues 35/38/42/41/43 closed. Recheck remote records and local journal; priority proof requires initial selection snapshot. These deliveries predate final resilience changes.

## Acceptance matrix
- Q1: full CI on exact final head, zero skipped tests.
- Q2: nominal fresh authorized issue, independent baseline rejection and candidate acceptance, exact reservation, PR, CI, merge and closure; no manual worker or merge.
- Q3: independent tickets with priorities and dependencies; prove initial eligible set and order.
- Q4: local rejection/exhaustion, remote CI failure, altered contract and out-of-scope diff; no forbidden publication or merge; independent work proceeds.
- Q5: stale base before/after publication; old run preserved, exact retirement confirmation, new qualification and reservation, maximum two requeues. Reopened/merged retired PR blocks.
- Q6: interruption after remote closure, publication and before SQLite commit; no duplicate remote write or lost evidence.
- Q7: verify current local deployment, trust opt-ins, required checks and ruleset; no protection changes.
- Q8: final idle cycle, no unexpected errors or unresolved runs; archive logs and exact commit IDs.

Q4-Q6 destructive/failure scenarios use disposable fixtures only; do not intentionally break production CI or modify live trust. Existing CI provides partial evidence; collect per-scenario logs and identify gaps. Remote close lacks atomic expected-head condition; residual external race remains. Branch-only partial publication stays isolated. Archive audit cost grows linearly. Requeue limit counts stale candidates, not qualification polling. Do not claim unconditional autonomy.

## Local deployment and evidence collection
Owner runs on CachyOS (fish), after confirming clean checkout and no active run:
```fish
cd ~/Sites/devpilot
git status --short
python3 -m devpilot service status --state-dir ~/.local/state/devpilot
systemctl --user status devpilot.service --no-pager
```
If idle and clean, stop service, fast-forward main, run full tests, restart only after success:
```fish
systemctl --user stop devpilot.service
git switch main
git pull --ff-only
python3 -m unittest discover -s tests -v
```
After successful tests:
```fish
systemctl --user start devpilot.service
git rev-parse HEAD
journalctl --user -u devpilot.service -n 30 --no-pager
```
Never start a second supervisor. If tests fail leave stopped and investigate. Redact secrets before sharing logs.

## Exit gate
All Q1-Q8 evidence reviewed, limitations explicitly accepted by owner, final report versioned. DA07 only after acceptance. No local execution claimed yet.
