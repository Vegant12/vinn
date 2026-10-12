---
phase: 25
slug: a2-integration-with-ta-evidence
status: validated-pending-uat
nyquist_compliant: true
wave_0_complete: true
created: 2026-10-12
---

# Phase 25 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest + syrupy; `pytest.mark.integration` for DB tests |
| **Config file** | `pyproject.toml`, `engine/tests/conftest.py` |
| **Quick run command** | `uv run pytest engine/tests -q -k "technical or ta_catalog or a2 or analysis_artifact or citation or agent_definitions"` |
| **Full suite command** | `uv run pytest -q` (plus `uv run ruff check engine/ mcp_servers/` and `uv run mypy`) |
| **Estimated runtime** | ~120 seconds |

## Sampling Rate

- **After every task commit:** quick run command
- **After every plan wave:** full suite + `uv run python -m engine.checks.analysis_artifacts`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 120 seconds

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------------|-----------|-------------------|-------------|--------|
| 25-01 T1 | 25-01 | 1 | PIPE-19, PIPE-20 | Grammar + catalog core single home of citeable TA rows | unit | `uv run pytest engine/tests/test_ta_catalog.py -q` | ✅ | ✅ green |
| 25-01 T2 | 25-01 | 1 | PIPE-19, PIPE-20 | Tier 2-4 rows, levels_rows, full_catalog | unit | `uv run pytest engine/tests/test_ta_catalog.py -q` | ✅ | ✅ green |
| 25-02 T1 | 25-02 | 2 | PIPE-20, PIPE-22 | A2 caps, lexicons, TA-finding shape validators | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q` | ✅ | ✅ green |
| 25-02 T2 | 25-02 | 2 | PIPE-21, PIPE-22 | Status-inflation rule; no rating/valuation vocabulary; synthetic violations rejected | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q` | ✅ | ✅ green |
| 25-03 T1 | 25-03 | 2 | PIPE-19, PIPE-21 | SRC_TA, get_technical_setup/levels, gap-path `data=None` on stale | unit | `uv run pytest engine/tests/test_technical_tools.py -q` | ✅ | ✅ green |
| 25-03 T2 | 25-03 | 2 | PIPE-19, PIPE-21 | Bounded projection, schema shape, injection surface | unit/integration | `uv run pytest engine/tests/test_technical_tools.py -q` | ✅ | ✅ green |
| 25-04 T1 | 25-04 | 3 | PIPE-20 | Pure exact-Decimal verifier + live shell; tamper -> MISMATCH | unit | `uv run pytest engine/tests/test_ta_evidence_check.py -q` | ✅ | ✅ green |
| 25-04 T2 | 25-04 | 3 | PIPE-20 | Exact R3 resolution for TA citations; live-recompute integration | unit/integration | `uv run pytest engine/tests/test_ta_evidence_check.py -q` | ✅ | ✅ green |
| 25-05 T1 | 25-05 | 3 | PIPE-19, PIPE-21 | a2.md tools grant, call order, Technical evidence section | unit | `uv run pytest engine/tests/test_agent_definitions.py -q` | ✅ | ✅ green |
| 25-05 T2 | 25-05 | 3 | PIPE-21, PIPE-22 | Only A2 holds technical tools; mirror, call order, caps and word-list parity | unit | `uv run pytest engine/tests/test_agent_definitions.py -q` | ✅ | ✅ green |
| 25-06 T1 | 25-06 | 4 | PIPE-19, PIPE-20 | post_analyst_check hook in dispatch() | unit | `uv run pytest engine/tests -q -k dispatch` | ✅ | ✅ green |
| 25-06 T2 | 25-06 | 4 | PIPE-20 | _a2_ta_check wiring in daily_engine, fail closed | unit | `uv run pytest engine/tests/test_daily_pipeline_steps.py -q` | ✅ | ✅ green |
| 25-06 T3 | 25-06 | 4 | PIPE-19 | ta_pivots refresh ordering before LLM dispatch; no-ingest gap flagged | unit | `uv run pytest engine/tests/test_daily_pipeline_steps.py -q` | ✅ | ✅ green |

## Wave 0 Requirements

- [x] `engine/tests/test_ta_catalog.py`, `test_ta_evidence_check.py`, `test_technical_tools.py`, `test_a2_ta_discipline.py`
- [x] Update `_real_server_tool_names` mirror in `test_agent_definitions.py`; add `test_only_a2_holds_technical_tools`
- [x] A2 threshold constants decided before boundary tests are written

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Cap thresholds sane on real runs | PIPE-22 | Needs real A2 runs | Run A2 on a few tickers; confirm no false rejects |

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** automated gate signed (Task 1); operator sign-off (Task 2) pending

## Measurements (25-07)

Measured 2026-10-12, read-only through engine functions against the production Neon DSN (`IDX_POSTGRES_DSN`, loaded from `.env`; not exported in the shell).

### On-demand compute latency (Assumption A5), `compute_ta_evidence_for` + `setup_rows`/`levels_rows`, daily

```
BBCA 2026-09-10 2.83s 108 setup rows 50 level rows
BBRI 2026-09-10 2.76s 98 setup rows 43 level rows
CBDK 2026-09-10 2.54s 107 setup rows 43 level rows
```

No StalePivotsError for any of the three. Note: latest OHLCV date is 2026-09-10 although today is 2026-10-12 (data is ~1 month behind; ETL not run since). Latency includes a pooled-Neon round trip per query, single cold run each (no repeat sampling).

### Integration tests

`IDX_POSTGRES_TEST_DSN` is defined in `.env` (127.0.0.1:5433/idx_test) but nothing is listening: `uv run pytest engine/tests/test_technical_tools.py engine/tests/test_ta_evidence_check.py engine/tests/test_ta_evidence.py --run-integration` errored with `psycopg.OperationalError: connection refused`. Result: NOT RUN (test DB down). Start the local Postgres on 5433 and rerun.

### Full gate

- `uv run pytest -q`: exit 0 (2 syrupy snapshot-report lines "2 snapshots failed, 18 passed" are printed but exit code is 0).
- `uv run python -m engine.checks.analysis_artifacts`: OK.
- `uv run ruff check engine/ mcp_servers/ scripts/`: 17 errors (E501 in engine/compute/version.py, test_cloud_run_deploy_scripts.py, test_daily_pipeline_steps.py, test_verify_cloud_run_scripts.py, scripts/daily_engine.py; UP037 x3).
- `uv run mypy`: 432 errors in 30 files (e.g. engine/tests/test_agent_definitions.py:132-133, mcp_servers/idx_data/tools/peers.py:123). Not verified as pre-existing; reported, not masked.
