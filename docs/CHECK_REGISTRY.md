# Local check registry — v0.3

Explicit opt-in for run-once only: ticket profile local-registry, --check-policy pointing to a locally owned JSON outside the target repo, --agent opencode --allow-experimental --validate-checks. The policy pins canonical repo path and full base SHA. It lists projected files, editable existing source files, named checks and mandatory checks. Each check selects python3 or node, a protected script from the pinned base, and timeout 1–120 seconds. No shell, free-form command or ticket arguments. Only the minimal projected workspace reaches the agent. Post-agent manifest enforcement and independent read-only bubblewrap check execution reuse existing safeguards. Policy raw SHA256 and per-check durations are recorded in validation.json. Historical fixture and M2 paths are retained.

Example policy (replace repo/base with reviewed local values):
```json
{"version":1,"repo":"/home/user/project","base":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","files":["app.py","test_app.py"],"editable":["app.py"],"checks":{"verify":{"runtime":"python3","script":"test_app.py","timeout":10}},"required":["verify"]}
```

Limitations: explicit trusted base and policy selection by operator; no automatic discovery, queue integration or publication authorization from this policy. Scripts must already exist and their transitive imports must be reviewed; projected candidate code may still influence test behavior. Read-only sandbox is not exhaustive security. No generic negative baseline oracle, no global resource quota, no guarantee of semantic adequacy, no CI/auto-merge enabled. Unit tests use mocked runner; real sandbox and real generic ticket recipe pending. Do not treat successful checks as proof of safety.

## Reported local acceptance — 15 December 2026

Commit 35b206c: 113/113 unit tests in 0.286 s, 10/10 registry tests in 0.005 s, CLI option present. Actual Bubblewrap fixture: baseline rejected with AssertionError (0.063633 s), corrected candidate accepted (0.031582 s), both policy digest dd85506b2597eba20f7be9fd76c80059f884b464de7afe2e2c09b7c5d4887876. No Ollama, no full worker run. ResourceWarning for SQLite connections reported. Finalization closes transaction connections and disables automatic retries for generic checks until reliable infrastructure/business failure classification is implemented. No claim that generic checks distinguish infrastructure errors. Historical M2 repair unchanged. Final regression test pending.

Final local regression reported 15 December 2026 on f8afddc: 113/113 unittest in 0.537 s with tracemalloc=5 and ResourceWarning explicitly enabled; no ResourceWarning visible. git diff --check produced no diagnostics; both checkouts clean, Archipel HEAD bf4cb4bc3995d8bee76a4adbcc7abc314c81b9b4 unchanged. Updated CLI help wording not re-reported; option previously confirmed. Nominal local acceptance complete; full generic worker/inference, Node runtime recipe, generic failure classification, queue integration and exhaustive isolation remain unvalidated. No automatic publication enabled. Ready for human review and manual merge.
