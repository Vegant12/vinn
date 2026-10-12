---
phase: 25
slug: a2-integration-with-ta-evidence
status: validated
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
| 25-08 T1 | 25-08 | 1 | PIPE-20 | Normalised is_ta_label; \Z grammar anchors | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q && uv run ruff check engine/ta/finding_grammar.py engine/tests/test_a2_ta_discipline.py && uv run mypy engine/ta/finding_grammar.py` | ✅ | ✅ green |
| 25-08 T2 | 25-08 | 1 | PIPE-19, PIPE-20, PIPE-22 | Near-miss TA labels refused; zero tolerance on collapsed citation label | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py engine/tests/test_citation_resolver.py engine/tests/test_analysis_artifact.py engine/tests/test_agent_definitions.py -q && uv run python -m engine.checks.analysis_artifacts && uv run ruff check engine/schema/analysis_artifact.py engine/analysis/citation_resolver.py engine/tests/test_a2_ta_discipline.py engine/tests/test_citation_resolver.py && uv run mypy engine/schema/analysis_artifact.py engine/analysis/citation_resolver.py` | ✅ | ✅ green |
| 25-09 T1 | 25-09 | 1 | PIPE-20 | Catalog defect -> CATALOG-ERROR, not stale; _tf ValueError; typed _zone_slot | unit | `uv run pytest engine/tests/test_ta_catalog.py engine/tests/test_ta_evidence_check.py -q && uv run ruff check engine/ta/catalog.py engine/analysis/ta_evidence_check.py engine/tests/test_ta_catalog.py engine/tests/test_ta_evidence_check.py && uv run mypy engine/ta/catalog.py engine/analysis/ta_evidence_check.py` | ✅ | ✅ green |
| 25-09 T2 | 25-09 | 1 | PIPE-19 | TA tools: data gap -> envelope, catalog defect -> named ToolError | unit | `uv run pytest engine/tests/test_technical_tools.py engine/tests/test_agent_definitions.py engine/tests/test_ta_catalog.py -q && uv run ruff check mcp_servers/idx_data/tools/technical.py engine/tests/test_technical_tools.py && uv run mypy mcp_servers/idx_data/tools/technical.py` | ✅ | ✅ green |
| 25-10 T1 | 25-10 | 1 | PIPE-20 | R3 prompt names verified agent_ids; post_synthesis_check fails closed | unit | `uv run pytest engine/tests/test_dispatch.py engine/tests/test_agent_definitions.py -q && uv run ruff check engine/analysis/dispatch.py engine/tests/test_dispatch.py && uv run mypy engine/analysis/dispatch.py` | ✅ | ✅ green |
| 25-10 T2 | 25-10 | 1 | PIPE-20 | _r3_citation_audit wired in daily_engine | unit | `uv run pytest engine/tests/test_daily_engine.py engine/tests/test_daily_pipeline_steps.py engine/tests/test_dispatch.py -q && uv run ruff check scripts/daily_engine.py engine/tests/test_daily_engine.py && uv run mypy scripts/daily_engine.py` | ✅ | ✅ green |

## Wave 0 Requirements

- [x] `engine/tests/test_ta_catalog.py`, `test_ta_evidence_check.py`, `test_technical_tools.py`, `test_a2_ta_discipline.py`
- [x] Update `_real_server_tool_names` mirror in `test_agent_definitions.py`; add `test_only_a2_holds_technical_tools`
- [x] A2 threshold constants decided before boundary tests are written

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Cap thresholds sane on real runs | PIPE-22 | Needs real A2 runs | Run A2 on a few tickers; confirm no false rejects |

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies (every map row has a command)
- [x] Sampling continuity: no 3 consecutive tasks without automated verify (every map row has a command, so no gap)
- [x] Wave 0 covers all MISSING references (all File Exists cells are ✅; Wave 0 boxes [x])
- [x] No watch-mode flags (grep: 0 watch flags in map commands)
- [x] Feedback latency < 120s (quick run 26.7s, exit 0, 2026-10-12)
- [x] `nyquist_compliant: true` set in frontmatter (frontmatter has nyquist_compliant: true)

**Approval:** automated gate signed (Task 1); operator sign-off recorded (see below)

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

### Integration tests (gap closure, 2026-10-12)

Test Postgres on 127.0.0.1:5433 accepting connections (pg_isready); `.env` loaded explicitly, DSN not recorded.

- Run 1: `pytest engine/tests/test_technical_tools.py engine/tests/test_ta_evidence_check.py engine/tests/test_ta_evidence.py engine/tests/test_dispatch.py engine/tests/test_daily_engine.py --run-integration -q`: 135 passed in 47.75s, exit 0.
- Run 2 (snapshot question): `pytest engine/tests/test_indicators.py engine/tests/test_ta_engine_ver.py --run-integration -q`: 62 passed, exit 0; syrupy still prints "2 snapshots failed. 11 snapshots passed." in its report summary while the exit code is 0. Which two snapshots fail was not identified; `--snapshot-update` was not run and no `.ambr` file changed. Pre-existing, outside gap scope, left as is.

### Full gate

- `uv run pytest -q`: exit 0 (2 syrupy snapshot-report lines "2 snapshots failed, 18 passed" are printed but exit code is 0).
- `uv run python -m engine.checks.analysis_artifacts`: OK.
- `uv run ruff check engine/ mcp_servers/ scripts/`: 17 errors (E501 in engine/compute/version.py, test_cloud_run_deploy_scripts.py, test_daily_pipeline_steps.py, test_verify_cloud_run_scripts.py, scripts/daily_engine.py; UP037 x3).
- `uv run mypy`: 432 errors in 30 files (e.g. engine/tests/test_agent_definitions.py:132-133, mcp_servers/idx_data/tools/peers.py:123). Not verified as pre-existing; reported, not masked.

## Operator sign-off (25-07)

### Live A2 run (BBCA, 2026-09-10)

- Pivots refreshed for BBCA (as_of 2026-09-10, ta_engine_ver 1.6.0, 318 rows). A2 dispatched: cost $0.29, 165,992 tokens, committed as 0b770f4 at `analysis/BBCA/2026-09-10/a2.md`.
- First write was refused: 44 findings vs A2_FINDINGS_MAX=40 (PIPE-22 cap fired as designed). A2 dropped 5 low-value findings (day high, day low, 2026-09-04 close, Stochastic K, Bollinger lower) and resubmitted; accepted with 39 findings.
- `verify_ta_findings_live` returned `[]` (zero problems). Narrative 886/2500 chars, 39 findings, 20 TA findings (cap 24). No hedge or certainty words; nothing called confirmed.
- A2 recorded data gaps that look like ETL issues, not phase-25 defects: BBCA missing the 2026-09-09 bar; get_index stamped 2026-09-17 (after the analysis date); get_triggers empty for BBCA.

### Operator decisions (verbatim)

- D-25-05: keep fail closed (flag-and-exclude).
- D-25-07: keep caps as is (narrative 2500, findings 40, TA findings 24, hedge 3).
- D-25-08: accept that the narrative-number rule is not adopted.
- D-25-11: acknowledge no-ingest pivot gap as a known limit.

No constant or policy changed; no gap-closure plan required for these.

### Recorded caveats

- ruff (17 errors) and mypy (432 errors) were NOT diffed against the pre-phase baseline; it is unknown how many are pre-existing.
- DB-backed integration tests did NOT run in 25-07 (test DB at 127.0.0.1:5433 down). Superseded 2026-10-12: they ran in gap closure 25-11, 135 passed, exit 0 (see Integration tests (gap closure)).

## Gap closure (25-08..25-10)

Cross-plan regression 2026-10-12: 10 gap-related test files, 304 passed, 32 skipped (integration), exit 0; `python -m engine.checks.analysis_artifacts` OK; ruff on the 8 touched production files: all checks passed.

- WR-01 closed by 25-10 (option A: verified agent_ids + post_synthesis_check; option B tombstone rejected). Commits: c6a8e35, 7a45da7, bc28125, 35fd69d.
- WR-02 + IN-01 closed by 25-08. Commits: 510fc69, 591f9e2, 88f71e8, 9dfed27.
- WR-03 + IN-03 closed by 25-09. Commits: fefadf7, 85a99d0, bce3931, d03aea4.
- IN-02, IN-04, IN-05: not addressed (out of gap scope).

Traceability: PIPE-19..22 set to Complete in REQUIREMENTS.md (25-08/09/10 SUMMARYs Self-Check PASSED; gap-closure integration run exit 0).
