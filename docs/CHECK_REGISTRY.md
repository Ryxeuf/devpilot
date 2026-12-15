# Local check registry — v0.3

Explicit opt-in for run-once only: ticket profile local-registry, --check-policy pointing to a locally owned JSON outside the target repo, --agent opencode --allow-experimental --validate-checks. The policy pins canonical repo path and full base SHA. It lists projected files, editable existing source files, named checks and mandatory checks. Each check selects python3 or node, a protected script from the pinned base, and timeout 1–120 seconds. No shell, free-form command or ticket arguments. Only the minimal projected workspace reaches the agent. Post-agent manifest enforcement and independent read-only bubblewrap check execution reuse existing safeguards. Policy raw SHA256 and per-check durations are recorded in validation.json. Historical fixture and M2 paths are retained.

Example policy (replace repo/base with reviewed local values):
```json
{"version":1,"repo":"/home/user/project","base":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","files":["app.py","test_app.py"],"editable":["app.py"],"checks":{"verify":{"runtime":"python3","script":"test_app.py","timeout":10}},"required":["verify"]}
```

Limitations: explicit trusted base and policy selection by operator; no automatic discovery, queue integration or publication authorization from this policy. Scripts must already exist and their transitive imports must be reviewed; projected candidate code may still influence test behavior. Read-only sandbox is not exhaustive security. No generic negative baseline oracle, no global resource quota, no guarantee of semantic adequacy, no CI/auto-merge enabled. Unit tests use mocked runner; real sandbox and real generic ticket recipe pending. Do not treat successful checks as proof of safety.
