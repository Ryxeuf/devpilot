# Ticket pilote B03

```devpilot
{
  "ticket": {
    "schema_version": 1,
    "id": "ARCHIPEL-B03-001",
    "objective": "In archipel-m2/multiplayer/navigation.cjs, reject manual course coordinates whose absolute magnitude exceeds Number.MAX_SAFE_INTEGER before computing distance or changing the ship target. Existing finite-coordinate and 240-unit clamping behavior must remain. Add a short dated trace in docs/PROJECT_STATUS.md. Do not modify tests or other files. Decimal coordinates within the magnitude bound MUST remain valid: Number.isSafeInteger is NOT appropriate because it rejects decimals. Use absolute magnitude comparisons, not integer tests.",
    "context_paths": [
      "archipel-m2/multiplayer/navigation.cjs",
      "archipel-m2/multiplayer/test_motion.cjs",
      "docs/PROJECT_STATUS.md"
    ],
    "allowed_paths": [
      "archipel-m2/multiplayer/navigation.cjs",
      "docs/PROJECT_STATUS.md"
    ],
    "acceptance_criteria": [
      "Manual coordinates outside safe integer magnitude are refused without changing target.",
      "Normal navigation unchanged.",
      "Document decision and tests without claiming tests ran.",
      "Valid fractional coordinates on either axis remain accepted; exactly ±Number.MAX_SAFE_INTEGER remains accepted and normal clamping applies."
    ],
    "targeted_checks": [
      "m2-course-guard",
      "m2-motion"
    ],
    "global_checks": [
      "m2-atlas",
      "m2-positions",
      "m2-http"
    ],
    "max_attempts": 2
  },
  "priority": 50,
  "depends_on": []
}
```
