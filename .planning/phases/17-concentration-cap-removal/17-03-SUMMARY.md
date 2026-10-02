---
phase: 17-concentration-cap-removal
plan: 03
subsystem: risk
tags: [risk, policy, archive, ruleset-2.0.0, RISK-07, RISK-08, RISK-09, RISK-10, RISK-11, RISK-12]
requires: ["17-01", "17-02"]
provides:
  - "run_checks emits only liquidity, ticker_flag and (when measured) correlated_cluster"
  - "CheckId narrowed to three live ids; RETIRED_CHECK_IDS"
  - "RISK_RULESET_VER 2.0.0 with pin test"
  - "IPS.md states no position-size limit applies, dated 2026-10-02"
  - "docs/archive/phase-17-retired-caps/ archive with README"
affects: [risk, brief, policy, ci]
key-files:
  modified:
    - engine/schema/risk_verdict.py
    - engine/risk/checks.py
    - engine/risk/limits.py
    - engine/risk/book.py
    - engine/risk/engine.py
    - engine/risk/version.py
    - engine/schema/override.py
    - scripts/record_override.py
    - engine/brief/render.py
    - mcp_servers/idx_journal/tools/reads.py
    - policy/IPS.md
    - infra/schema.sql
    - .github/workflows/ci.yml
    - .planning/STATE.md
  removed:
    - engine/risk/grandfather.py
    - engine/schema/grandfathered.py
    - policy/grandfathered_breaches.yml
    - engine/tests/test_grandfathered.py
  created:
    - docs/archive/phase-17-retired-caps/ (README, policy/, engine/, tests/ copies)
decisions:
  - "DDL unchanged: CHECK list, grandfathered column and constraint stay so historical rows remain valid (D-05)"
  - "RiskVerdictRow keeps grandfathered field and WARN-only validator for column parity"
  - "Archived modules/tests use .py.txt so pytest, ruff and mypy skip them"
metrics:
  tasks: 3
  commit: 61eb472
  completed: 2026-10-02
---

# Phase 17 Plan 03: Retire concentration caps and grandfathering Summary

Single commit `61eb472` removes the single-position, sector and top-5 checks plus grandfathering, narrows `CheckId`, bumps `RISK_RULESET_VER` to 2.0.0, rewrites `policy/IPS.md`, archives the retired code/tests/policy, and annotates the 68.25% quiet-day rate as pre-removal.

Pre-removal commit SHA (HEAD before the commit): `9c062142a52b97a08d68c80e22e4fa5345e057cc`.

## What changed

- Tasks 1 and 2 made no commit; Task 3 made the one commit (feat(17): retire concentration caps and grandfathering).
- Consumers narrowed: `OverrideEntry` (sector branch removed), `record_override.py` prompts, brief render ("(grandfathered)" suffix removed), `read_policy` (`grandfathered-breaches` name removed). `mcp_servers/idx_data/tools/triggers_risk.py` untouched, so `get_risk_report` still shows historical rows.
- New tests: `test_risk_version_and_check_order`, `test_retired_modules_not_importable`, `test_run_checks_emits_no_retired_ids`, `test_retired_check_ids_rejected`, `test_check_ids_are_the_three_live_checks`, `test_retired_row_survives_write_date_rerun` (integration), `test_load_risk_verdicts_excludes_retired_rows` (integration), `test_retired_check_id_rejected_in_override`, and four policy/archive/annotation tests in `test_policy_docs.py`.
- `test_live_checks_golden` and the `test_risk_absence_*` tests pass unchanged; `.ambr` snapshot files are byte-identical to HEAD~1.

## Before / after evidence

Plan range 2026-09-22..26 is outside the loaded calendar (2021-12-01..2026-09-16), so 2026-09-14..16 was used. "Before" was produced from a throwaway worktree at the pre-removal HEAD.

| Date | Before (rows / pass / warn / block) | After |
|---|---|---|
| 2026-09-14, 15, 16 (each) | 13 / 4 / 3 / 6 | 7 / 1 / 0 / 6 |

Per check, identical across all three days: liquidity BLOCK x3, ticker_flag BLOCK x3, correlated_cluster PASS x1 are unchanged before and after. Removed rows: single_position (PASS 1, WARN 2), sector (PASS 1, WARN 1), top5_concentration (PASS 1). The 6 BLOCKs are pre-existing live-check results on the dev database, not caused by this change. Files: `17-03-evidence-before.txt`, `17-03-evidence-after.txt`.

## Deviations from Plan

1. **[Rule 3 - Blocking] Before-evidence date range.** The plan's 2026-09-22..26 raises CalendarRangeError; used 2026-09-14..16. A first attempt ran after the archive `git mv` and failed on import, so the before data was regenerated from a worktree at HEAD (removed afterwards).
2. **[Rule 1] `test_ips_states_no_position_size_limit` uses a line-anchored regex** for "## Grandfathered Breaches": the plan-mandated removal text legitimately names that heading in prose, so a plain substring check would always fail.
3. Line-length (E501) rewraps of module docstrings in touched files.

## Deferred / pre-existing (not caused by this plan)

- `test_market_context_computes_ihsg_change_pct`, `test_load_brief_inputs_raises_on_non_trading_day` (calendar range), `test_phase9_coverage` (x2, missing 09-VALIDATION.md), 6 ruff errors in cloud_run deploy script tests, repo-wide mypy errors (378 after, 379 before). `test_settings::test_postgres_and_raw_data_settings_default_safely` failed once in a full run with DSN env exported and passed in isolation (env-sensitive). Pytest reports "1 snapshot failed" in full runs on the stashed baseline as well.

## Known Stubs

None.

## Threat Flags

None. `grandfathered-breaches` was removed from the `read_policy` surface (T-17-11).

## Self-Check: PASSED

Commit 61eb472 exists; archive README, IPS removal section, evidence files and SUMMARY present; archive collects 0 pytest items.
