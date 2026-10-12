---
phase: 25-a2-integration-with-ta-evidence
plan: 03
subsystem: idx-data-mcp
tags: [mcp, ta, pipe-19, pipe-21]
requires: ["25-01"]
provides:
  - get_technical_setup and get_technical_levels tools on idx-data
  - SRC_TA constant in mcp_servers/envelope.py
affects: [25-04, 25-07]
key-files:
  created: [mcp_servers/idx_data/tools/technical.py, engine/tests/test_technical_tools.py]
  modified: [mcp_servers/envelope.py, mcp_servers/idx_data/server.py]
decisions:
  - "D-25-01: TA evidence computed on demand via compute_ta_evidence_for; nothing persisted"
  - "D-25-02: StalePivotsError / ValueError / no ohlcv -> Envelope(as_of=None, source=SRC_TA, data=None); tool never raises for data conditions"
metrics:
  tasks: 2
  files: 4
  completed: 2026-10-12
---

# Phase 25 Plan 03: Technical MCP Tools Summary

Two read-only idx-data tools return catalog rows inside the standard Envelope, with source `computed:ta_engine@<TA_ENGINE_VER>` and an explicit null gap when pivots are stale or bars are missing.

## Decisions
D-25-01 and D-25-02 as in the plan. No SQL in the tool module; the engine's bound-parameter queries are reused.

## Measured payload sizes through the tool (JSON of rows, daily; caps 16,000 / 12,000)

| Fixture | setup | levels |
|---------|-------|--------|
| BBCA 5y | 8522 | 3049 |
| BBRI 5y | 7706 | 2621 |
| CBDK 5y | 8488 | 2623 |

(Larger than 25-01's figures because these include the JSON keys `label`/`value` per row.) All under the caps; tests enforce this for daily/weekly/monthly.

## Deviations from Plan
Tasks 1 and 2 were committed together (c5f7273) since both live in one test module. No behavioural deviation.

## Deferred Issues
The integration test skips without IDX_POSTGRES_TEST_DSN; plan 25-07 runs it. The known `test_zon09_ratio_never_read_by_production_code` failure (catalog reads zone_distance_ratio) is untouched.

## Known Stubs
None.

## Self-Check: PASSED
Technical tools, tier-config and agent-definition tests pass (1 integration skipped); ruff clean on owned files; mypy clean; commit c5f7273 exists.
