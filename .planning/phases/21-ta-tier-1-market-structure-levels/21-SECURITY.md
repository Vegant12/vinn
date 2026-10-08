---
phase: 21
slug: ta-tier-1-market-structure-levels
status: verified
threats_open: 0
asvs_level: 1
created: 2026-10-08
---

# Phase 21 — Security

## Trust Boundaries

| Boundary | Description | Data Crossing |
|---|---|---|
| CLI args to Postgres | --tickers/--as-of into ta_pivots queries | ticker, date (validated) |
| env to process | IDX_POSTGRES_DSN | credential (never logged) |
| engine output to reader | evidence payload | enum labels; regulatory (no advice) |

## Threat Register

| Threat ID | Category | Component | Disposition | Mitigation / Evidence | Status |
|---|---|---|---|---|---|
| T-21-01 | Tampering | policy vs params drift | mitigate | test_ta_policy_parity.py (engine/tests) | closed |
| T-21-02 | Info disclosure (regulatory) | output types | mitigate | enum-only types; BANNED regex test engine/tests/test_ta_evidence.py:42,150 | closed |
| T-21-03 | Tampering | Zone single value | mitigate | engine/ta/types.py:164,186 post_init price_low<price_high | closed |
| T-21-04 | Repudiation | unversioned param change | mitigate | engine/compute/version.py:93 TA_ENGINE_VER + snapshot test_ta_engine_ver.py | closed |
| T-21-05 | Tampering | lookahead in stateful output | mitigate | assert_future_invariant in test_ta_tier1_walk_forward.py / test_ta_walk_forward.py | closed |
| T-21-06 | Repudiation | harness always-pass | mitigate | mutant tests e.g. test_ta_structure.py:419 _final_pivot_list_bos_fn | closed |
| T-21-07 | DoS | slow harness skipped | mitigate | decimate + integration-mark guard (21-10 test) | closed |
| T-21-08 | DoS | one ticker aborts daily run | mitigate | scripts/daily_engine.py:237,262,286 per-ticker try/except | closed |
| T-21-09 | Tampering | indicator drift across timeframes | mitigate | test_ta_timeframes.py / test_ta_indicators.py equality | closed |
| T-21-10 | Tampering | SQL injection via ticker | accept | store.py:36 ^[A-Z]{4}$ validation (defence in depth present) | closed |
| T-21-11 | Repudiation | stale ta_pivots | mitigate | evidence.py:50,135 StalePivotsError | closed |
| T-21-12 | Tampering | repainting BOS/CHoCH | mitigate | test_ta_structure.py:419-462 mutant + walk-forward | closed |
| T-21-13 | Tampering | unconfirmed pivots in structure | mitigate | structure _check_inputs; test_ta_structure.py | closed |
| T-21-14 | Elevation | formed_on alias | mitigate | test_ta_structure.py:466 test_formed_on_never_compared | closed |
| T-21-15 | Info disclosure (regulatory) | structure output as signal | accept | enum/date output; BANNED test test_ta_evidence.py:150 | closed |
| T-21-16 | Tampering | degenerate zone | mitigate | types.py:164,186 invariant; levels flat_bars test | closed |
| T-21-17 | Tampering | zone chaining | mitigate | test_ta_levels.py staircase/width-bound | closed |
| T-21-18 | Tampering | lookahead via unconfirmed pivots | mitigate | test_ta_levels.py future-invariance + mutant | closed |
| T-21-19 | DoS | O(n^2) zone build | mitigate | LevelContext bisect in levels.py | closed |
| T-21-20 | Info disclosure (regulatory) | strength as probability | mitigate | ordinal+points; grep guard in test_ta_levels.py | closed |
| T-21-21 | Repudiation | stale weekly/monthly evidence | mitigate | as_of_bar/provisional fields; test_ta_timeframes.py | closed |
| T-21-22 | Tampering | in-progress period as closed | mitigate | timeframe_state closed-only guard; mutant test | closed |
| T-21-23 | Tampering | alignment label table gaps | mitigate | exhaustive 256-case test_ta_alignment.py | closed |
| T-21-24 | Info disclosure (regulatory) | label read as BUY/SELL | mitigate | descriptive enums; BANNED test | closed |
| T-21-25 | Tampering | follow-through past as_of | mitigate | test_ta_breakouts.py _follow_through_peek mutant | closed |
| T-21-26 | Tampering | trigger bar shaping zone | mitigate | zone_bands end_index=i-1; test_ta_breakouts.py | closed |
| T-21-27 | Repudiation | repaint excused as status | mitigate | immutable BreakoutTrigger walk-forward | closed |
| T-21-28 | DoS | slow per-bar rebuild | mitigate | bisect zone_bands, decimated CI dates | closed |
| T-21-29 | Info disclosure (regulatory) | breakout read as buy | accept | enum evidence only; BANNED test | closed |
| T-21-30 | Tampering | SQL injection --tickers/--as-of | mitigate | store.py:40,52 validators; evidence.py:62-63,119-120 call before queries | closed |
| T-21-31 | Repudiation | stale ta_pivots | mitigate | evidence.py:135 StalePivotsError | closed |
| T-21-32 | Info disclosure (regulatory) | output as advice | mitigate | BANNED test test_ta_evidence.py:150; repo private per CLAUDE.md | closed |
| T-21-33 | Repudiation | unversioned Tier 1 change | mitigate | version.py:91 1.1.0 entry, snapshot test | closed |
| T-21-34 | DoS | bad ticker aborts CLI | mitigate | evidence.py:178, store.py:185 per-ticker try/except | closed |
| T-21-35 | Tampering | dual-write evidence | mitigate | test_ta_evidence.py:163 no INSERT/UPDATE/CREATE TABLE in source | closed |
| T-21-36 | Repudiation | rules asserted not verified | mitigate | test_ta_policy_parity.py marker/docstring scan | closed |
| T-21-37 | Tampering | lookahead at assembly | mitigate | test_ta_tier1_walk_forward.py | closed |
| T-21-38 | Tampering | hidden tunable | mitigate | test_ta_policy_parity.py / params no-literal scan | closed |
| T-21-39 | Info disclosure | measurement artifact leak | accept | repo private (CLAUDE.md); fixture counts only (21-TIER1-MEASUREMENTS.md) | closed |
| T-21-40 | DoS | Tier 1 tests dropped from CI | mitigate | integration-mark guard with allowlist (21-10) | closed |
| T-21-41 | Repudiation | param change without trace | mitigate | version.py:91-93 comments; parity test | closed |
| T-21-42 | Info disclosure | DSN in logs | mitigate | store.py:147 env-only default; no DSN print found in engine/ta; operator-run live steps out of code scope | closed |
| T-21-43 | Tampering | partial re-stamp | mitigate | store.py write_ta_pivots per-ticker txn; evidence.py:135 guard | closed |
| T-21-44 | Elevation | rule via value-only path | mitigate | process control: 21-11/21-12 summaries (veto routed to gap closure) | closed |
| T-21-45 | Tampering | breakout change unversioned | mitigate | version.py:91-93 1.1.1 comment | closed |
| T-21-46 | Repudiation | rule text drift | mitigate | test_ta_policy_parity.py:73 test_policy_rules_equal_registry | closed |
| T-21-47 | Info disclosure (lookahead) | _armed reading future | mitigate | test_ta_breakouts.py walk-forward; tier1 walk-forward | closed |
| T-21-48 | Tampering | sensitivity patch leak | mitigate | mock.patch.object context per row (test_ta_tier1_report.py) | closed |
| T-21-49 | DoS | O(n x lookback) scan | accept | exits at first decisive close; 0.08 s measured | closed |
| T-21-50 | Repudiation | param change without trace | mitigate | 21-12 operator approve-all with no value change, so no bump needed (1.1.1 stays); sign-off bullet in policy/ta-structure.md (83a1351) | closed |
| T-21-51 | Info disclosure | DSN in logs/chat | mitigate | env-only DSN; operator-run steps out of code scope | closed |
| T-21-52 | Tampering/data loss | tests on live DB | mitigate | operator-run guard procedure (21-11 plan/summary); out of code scope | closed |
| T-21-53 | Tampering | partial re-stamp | mitigate | store.py per-ticker replace; StalePivotsError | closed |
| T-21-54 | Elevation | rule via value-only path | mitigate | 21-12 process control | closed |
| T-21-55 | Elevation | unprompted credentialed write | mitigate | operator approval recorded in 21-11/21-12 summaries | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---|---|---|---|---|
| AR-21-01 | T-21-10 | validated + bound params; tickers from tracked.yml | plan 21-05 | 2026-10-08 |
| AR-21-02 | T-21-15, T-21-29 | enum-only output; banned-terms test | plans 21-03/21-07 | 2026-10-08 |
| AR-21-03 | T-21-39 | private repo, counts only | plan 21-10 | 2026-10-08 |
| AR-21-04 | T-21-49 | bounded scan, 0.08 s measured | plan 21-11 | 2026-10-08 |

Unregistered flags: none (21-05 and 21-09 Threat Flags: None).

Notes: operator-run live DB steps (T-21-42/51/52/55) verified by process documentation only; DSN values never inspected. Test-name evidence was spot-checked by grep (not all executed). Review fixes WR-01/02 and IN-01/02/04/05 applied, no open security findings.

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|---|---|---|---|---|
| 2026-10-08 | 55 | 55 | 0 | gsd-security-auditor |

## Sign-Off

- [x] All threats have a disposition
- [x] Accepted risks documented
- [x] threats_open: 0 confirmed
- [x] status: verified set

**Approval:** verified 2026-10-08
