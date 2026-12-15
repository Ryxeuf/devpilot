# Multi-project foundation — PR #24

Archipel remains the only executable project. Existing queue.sqlite3, runs.sqlite3, approvals, publication policies and systemd services are untouched. Additional repositories use projects.sqlite3, keyed by immutable project slug and issue number. Local registration is explicit; remote issue content cannot register repositories. Only local-registry ticket envelopes are imported for new projects. No dispatch, approval, publication, CI or merge for additional projects in this milestone. Dependencies are project-local metadata only, never executed. No automatic synchronization of additional projects by the supervisor yet.

Commands (Fish compatible):

    set state ~/.local/state/devpilot
    python3 -m devpilot projects list --state-dir "$state"
    python3 -m devpilot projects add --state-dir "$state" --slug demo --remote OWNER/REPO
    python3 -m devpilot projects sync --state-dir "$state" --slug demo
    python3 -m devpilot projects backlog --state-dir "$state" --slug demo

Use a real repository only after explicitly deciding to register it. The label is devpilot-ready. Empty valid snapshots mark previously imported tickets withdrawn. Invalid/duplicate snapshots are rejected without changing stored issues. Limit 20 additional projects and fewer than 100 ready issues per remote. No cross-project migration or shared mutable authorization. Later milestones must parameterize trusted repository identity throughout worker/publication/CI, introduce global resource arbitration, project-specific protections and dashboard selection before allowing execution. Ten unit tests added; host acceptance pending.
