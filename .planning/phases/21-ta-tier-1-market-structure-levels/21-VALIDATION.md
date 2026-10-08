---
phase: 21
slug: ta-tier-1-market-structure-levels
status: draft
nyquist_compliant: true
wave_0_complete: true
created: 2026-10-07
---

# Phase 21 — Validation Strategy

> Per-phase validation contract. Full detail: `21-RESEARCH.md` § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.x |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| **Quick run command** | `uv run pytest engine/tests/test_ta_structure.py engine/tests/test_ta_levels.py engine/tests/test_ta_breakouts.py engine/tests/test_ta_alignment.py engine/tests/test_ta_policy_parity.py engine/tests/test_ta_tier1_walk_forward.py engine/tests/test_ta_engine_ver.py engine/tests/test_ta_pivots.py -q` |
| **Full suite command** | `uv run pytest -q` |
| **Estimated runtime** | Per-file budget 60 s (90 s for test_ta_tier1_walk_forward.py). Each plan records the measured runtime and decimation step in its SUMMARY. Planning-time: weekly to_timeframe on 252 bars is about 0.24 ms per call. |

## Sampling Rate

- **After every task commit:** quick run command (files that do not exist yet are created by their plan; before 21-04 run the plan's own `<verify>` command instead)
- **After every plan wave:** full suite command
- **Before `/gsd-verify-work`:** full suite green (2 known unrelated failures in `test_phase9_coverage.py`; "snapshot failed" lines from the intentional tamper test are expected), plus `uv run mypy` and `uv run ruff check engine/ mcp_servers/` clean
- **Max feedback latency:** 60 s per test file

## Per-Task Verification Map

| Plan-Task | Wave | Requirement / rule | Behavior verified | Automated command |
|-----------|------|--------------------|-------------------|-------------------|
| 21-01-T1 | 1 | TA-04 (ZONE-03 invariant), contracts | frozen output types; Zone/ZoneBand reject price_low >= price_high; no `price` field; swing_order | `uv run pytest engine/tests/test_ta_types.py engine/tests/test_ta_pivots.py -q` |
| 21-01-T2 | 1 | TA-03 criterion 2 | policy rule IDs/text == RULES; param table == params.py; bite test | `uv run pytest engine/tests/test_ta_policy_parity.py -q` |
| 21-02-T1 | 1 | TA-02..07 harness | events walk-forward + future-invariance modes pass on real pivots and fail on mutants | `uv run pytest engine/tests/test_ta_walk_forward.py -q` |
| 21-02-T2 | 1 | fixtures | zigzag/flat/staircase builders with known pivots | `uv run pytest engine/tests/test_ta_synthetic_fixtures.py -q` |
| 21-03-T1 | 1 | TA-04, TA-05 inputs | tf-generic ATR/vol_ratio/SMA200/52w equal compute_from_bars on daily; None on short history | `uv run pytest engine/tests/test_ta_indicators.py engine/tests/test_indicators.py -q` |
| 21-03-T2 | 1 | Pipeline (Pattern 8) | ta_pivots step after indicators; per-ticker PARTIAL isolation; no brief namespace | `uv run pytest engine/tests/test_daily_pipeline_steps.py engine/tests/test_daily_engine.py engine/tests/test_brief_gaps.py -q` |
| 21-04-T1 | 2 | TA-02 (STRUCT-01..03) | HH/LH/EH/HL/LL/EL labels; trend; insufficient_data | `uv run pytest engine/tests/test_ta_structure.py -q` |
| 21-04-T2 | 2 | TA-03 (STRUCT-04, BOS-01..04, CHOCH-01..02) | replayed BOS/CHoCH, close-based, consumed once, none in sideways, trend not mutated | `uv run pytest engine/tests/test_ta_structure.py -q -k "bos or choch or replay"` |
| 21-04-T3 | 2 | TA-02/03 criterion 5 | labels/events walk-forward + trend future-invariance on 3 replay + 3 deep fixtures; 2 mutants fail; formed_on guard | `uv run pytest engine/tests/test_ta_structure.py -q` |
| 21-05-T1 | 2 | TA-04 (ZONE-01..03) | anchor-to-min clustering, bands never degenerate, width bound, per-bar causality | `uv run pytest engine/tests/test_ta_levels.py -q` |
| 21-05-T2 | 2 | TA-04 (ZONE-04..09) | type, touches/cooldown, last_tested, strength points/ordinal, distance, cap, broken_level tag | `uv run pytest engine/tests/test_ta_levels.py -q` |
| 21-05-T3 | 2 | TA-04 criterion 5 | zones future-invariant on real data; unconfirmed-pivot mutant fails | `uv run pytest engine/tests/test_ta_levels.py -q` |
| 21-06-T1 | 2 | TA-07 (MTF-01) | as_of_bar / sessions_since_bar_close / provisional mid-week, month-end, holiday week; in-progress-period mutant fails | `uv run pytest engine/tests/test_ta_alignment.py -q` |
| 21-06-T2 | 2 | TA-07 (MTF-02..05) | 256-case exhaustive label table vs independent predicates; conflicts; proximity | `uv run pytest engine/tests/test_ta_alignment.py -q -k exhaustive` |
| 21-07-T1 | 3 | TA-05 (BRK-01, 02, 08) | trigger on close beyond a t-1 zone; vol_ratio, distance_atr; trend_at_trigger | `uv run pytest engine/tests/test_ta_breakouts.py -q` |
| 21-07-T2 | 3 | TA-05 (BRK-03..07) | developing/confirmed/weak/failed all reachable both directions; retest never reclassifies | `uv run pytest engine/tests/test_ta_breakouts.py -q` |
| 21-07-T3 | 3 | TA-05 criterion 5 | trigger walk-forward + status future-invariance on real data; follow-through-peek mutant fails | `uv run pytest engine/tests/test_ta_breakouts.py -q` |
| 21-08-T1 | 4 | TA-02..07 assembly | compute_ta_evidence bounded, deterministic, D-03 twin path, banned-terms clean | `uv run pytest engine/tests/test_ta_evidence.py -q` |
| 21-08-T2 | 4 | security V5, D-03 | validators before conn; pivots_as_of only; StalePivotsError; CLI JSON | `uv run pytest engine/tests/test_ta_evidence.py engine/tests/test_ta_pivots.py -q` (+ `--run-integration` when a scratch DB exists) |
| 21-08-T3 | 4 | TA-23 gate | TA_ENGINE_VER 1.1.0; payload snapshot includes tier1; tamper test bites | `uv run pytest engine/tests/test_ta_engine_ver.py -q` |
| 21-09-T1 | 5 | criterion 5 end to end | evidence future-invariance + capped-history consistency on 6 fixtures; evidence mutant rejected; CI guard | `uv run pytest engine/tests/test_ta_tier1_walk_forward.py -q` |
| 21-09-T2 | 5 | criterion 2 | every rule marked in its module and tested; no hidden tunables; pinned signatures | `uv run pytest engine/tests/test_ta_policy_parity.py -q` |
| 21-09-T3 | 5 | Wave 0 measurement (Pitfall 3) | firing-rate report generated with flags | `uv run pytest engine/tests/test_ta_tier1_report.py -q && uv run python -m scripts.ta_tier1_report` |
| 21-10-T1 | 6 | operator gate | sign-off captured | checkpoint (manual) + `uv run pytest engine/tests/test_ta_policy_parity.py -q` |
| 21-10-T2 | 6 | operator gate | APPROVED status; any value change bumped 1.1.1 | `uv run pytest engine/tests/test_ta_policy_parity.py engine/tests/test_ta_engine_ver.py -q` |
| 21-10-T3 | 6 | live state | ta_pivots re-stamped; live evidence CLI | checkpoint (manual) + `uv run pytest engine/tests/test_ta_store.py engine/tests/test_ta_evidence.py -q` |

No three consecutive tasks lack an automated command. The two checkpoint tasks still carry a pre-pause automated check.

## Wave 0 Requirements

- [ ] `engine/tests/walk_forward.py` — `assert_events_walk_forward`, `assert_future_invariant` (21-02-T1)
- [ ] Mutants proven to fail: harness-level in 21-02-T1; module-level in 21-04-T3, 21-05-T3, 21-06-T1, 21-07-T3; evidence-level in 21-09-T1 (in place of a single `test_ta_tier1_walk_forward.py` holding every mutant, so that parallel plans do not share a file)
- [ ] `engine/tests/ta_fixtures.py` — synthetic series builders (21-02-T2)
- [ ] `engine/ta/params.py`, `rules.py`, `policy/ta-structure.md` (21-01-T2)
- [x] Monthly/weekly swing counts measured at planning time (recorded in 21-02 objective and 21-01 D-21-16)
- [x] Zones per ticker, breakout rate, BOS/CHoCH counts measured on real tickers (21-04/05/07 SUMMARYs, consolidated by 21-09-T3)

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Operator sign-off on `[ASSUMED]` rule/parameter values and decisions D-21-01..16 | TA-03, TA-04, TA-05 (all Tier 1) | Design choices with no external authority | 21-10 Task 1: review 21-TIER1-MEASUREMENTS.md and the policy/ta-structure.md Parameters and Decisions. **Done 2026-10-07 (operator, option veto-rule: BRK-01 vetoed; all else APPROVED).** Re-review 21-12 2026-10-07: approve-all. |
| Live ta_pivots re-stamp and live evidence CLI | TA-23 / Pattern 8 | Needs operator-credentialed Neon DSN | 21-10 Task 3 Done 2026-10-08 (operator ran): re-stamped at 1.1.1, all 7 pivot counts equal 21-10 (BBCA 318, BBRI 355, CBDK 115, PANI 358, PTRO 345, AMMN 220, RAJA 349); live BBCA evidence CLI ran with no StalePivotsError, at most 1 event per (timeframe, trigger_date, direction). Integration 3 passed (-m integration, --run-integration, disposable idx_test on local docker Postgres, no skips), 2026-10-08 (operator ran). |

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies
- [x] No 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] `nyquist_compliant: true` set in frontmatter (set by 21-10 Task 2)

**Approval:** approved 2026-10-07 (gap closure 21-11/21-12, approve-all)
