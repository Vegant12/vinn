# Phase 17 — retired concentration caps (archived 2026-10-02)

This directory preserves the single-position, sector and top-5 concentration caps and the grandfathering
machinery that excused them. Nothing here is policy in force and nothing here is imported or collected by
pytest, ruff or mypy.

## What was retired

- Check ids `single_position` (including the conviction <= 3 variant), `sector` and `top5_concentration`.
- Modules `engine/risk/grandfather.py` and `engine/schema/grandfathered.py`.
- `policy/grandfathered_breaches.yml`.
- `policy/IPS.md` sections `## Position Sizing` (table) and `## Grandfathered Breaches` (table and freeze-only
  resolution policy). `## Position Sizing` is replaced by `## Position Sizing — removed`.
- Constants removed from `engine/risk/limits.py`: `SINGLE_POSITION_CAP_PCT`, `CONVICTION_LOW_CAP_PCT`,
  `CONVICTION_LOW_THRESHOLD`, `SECTOR_CAP_PCT`, `TOP5_CAP_PCT`, `TOP5_COUNT`, `TOP5_BREACH_VERDICT`.
- `RISK_RULESET_VER` 1.0.0 -> 2.0.0 (a check removed is a major bump).

## Why the caps existed

`policy/IPS.md` (2026-08-06) set 30% single position, 15% at conviction <= 3, 50% sector and 90% top-5 —
deliberately looser than blueprint §7.3's 8 / 4 / 30 / 55, which were derived for a diversified book rather than
a sub-five-position one. RISK-04 grandfathered the three breaches that existed on that date (BBCA 28.7%, BBRI
42.2%, Financials 70.9%) under a freeze-only policy (no purchase in the breached names, no forced trim), with a
5.0 pp deepening tolerance before a grandfathered WARN would become a BLOCK.

## Why they were removed

From `.planning/PROJECT.md`, Key Decisions, decided 2026-09-12 (v2.0 scope):

> On a three-name book the three caps fire on the same underlying fact wearing different hats — BBCA+BBRI at
> 70.9% Financials *is* the single-position concentration — so removing only the per-stock cap would leave the
> engine breaching every run anyway. The operator wants no limit on how large a stock may be. What survives is
> the set of checks that measure exitability and data integrity rather than concentration preference: RISK-02
> (liquidity), RISK-03 (ticker flags), RISK-05 (correlated clusters).

From `policy/IPS.md` `## Position Sizing — removed` (2026-10-02): a safety check that fires every day and is
waved through every day is the "wallpaper" the original limits were written to avoid; the freeze no longer
applies, and no purchase of BBCA, BBRI or any Financials name is blocked by sizing policy.

## What stays

RISK-02 liquidity, RISK-03 ticker flags and RISK-05 correlated cluster are unchanged. Their output is pinned by
`engine/tests/__snapshots__/test_risk_checks.ambr` (`test_live_checks_golden`), captured before the removal in
plan 17-01 and passing without a snapshot update after it.

## History in the database

`risk_verdicts` rows for the retired ids are kept as history. The schema CHECK list and the `grandfathered`
column / `grandfathered_only_warns` constraint are unchanged. `load_risk_verdicts` and `write_date`'s stale-row
DELETE scope to `CHECK_IDS` (the three live ids), so retired rows are neither rendered into a brief nor erased on
a rerun. `engine/schema/risk_verdict.py::RETIRED_CHECK_IDS` names the retired ids. The `get_risk_report` MCP tool
still shows historical rows verbatim.

## Calibration note

The 68.25% quiet-day rate (172/252) is trigger-only (`engine/triggers/replay.py` counts `trigger_count == 0` and
imports no risk-check code) and is recorded as pre-removal; it was not re-measured. `05-CALIBRATION.md` is no
longer in the working tree: its last content is in git history at
`git show 01a94b3:.planning/phases/05-trigger-risk-engine/05-CALIBRATION.md`.

## Archived files

Last pre-removal commit: `9c062142a52b97a08d68c80e22e4fa5345e057cc`. The `.py.txt` suffix keeps archived modules
(which import deleted code) out of pytest, ruff and mypy. The `tests/*.py.txt` copies are full pre-removal files,
so tests that were retained live also appear in them.

| Archived path | Original path | Notes |
|---|---|---|
| `policy/grandfathered_breaches.yml` | `policy/grandfathered_breaches.yml` | moved |
| `policy/IPS-retired-sections.md` | `policy/IPS.md` | verbatim `## Position Sizing` and `## Grandfathered Breaches` |
| `engine/risk/grandfather.py.txt` | `engine/risk/grandfather.py` | moved |
| `engine/schema/grandfathered.py.txt` | `engine/schema/grandfathered.py` | moved |
| `engine/risk/checks.py.txt` | `engine/risk/checks.py` | pre-removal copy (five checks) |
| `engine/risk/limits.py.txt` | `engine/risk/limits.py` | pre-removal copy |
| `tests/test_grandfathered.py.txt` | `engine/tests/test_grandfathered.py` | moved; whole file retired |
| `tests/test_risk_checks.py.txt` | `engine/tests/test_risk_checks.py` | retired: `test_concentration`, `test_grandfather`, `test_check_single_position_*` (2), `test_cap_coupling_ok_*` (2), `test_check_sector_*` (5), `test_top5_concentration_*` (4), `test_grandfathered_rows_are_always_warn`, `test_book_with_no_holdings_still_emits_book_level_rows` (replaced by `..._emits_only_measured_book_rows`); rewritten: `test_pass_is_recorded`, `test_run_checks_emits_one_row_per_check_and_subject` |
| `tests/test_risk_verdict_schema.py.txt` | `engine/tests/test_risk_verdict_schema.py` | retired: `test_sector_free_text_subject_validates`; renamed/retargeted: top5 / single_position subject tests |
| `tests/test_risk_engine.py.txt` | `engine/tests/test_risk_engine.py` | retired: `test_grandfathered_rows_persist_as_warn`; count in `test_write_date_persists_a_complete_verdict_set` 14 -> 7 |
| `tests/test_phase5_coverage.py.txt` | `engine/tests/test_phase5_coverage.py` | criterion 4 completeness set narrowed to `liquidity`, `ticker_flag` |
| `tests/test_record_override.py.txt` | `engine/tests/test_record_override.py` | retired: `test_sector_check_*` (3), `SECTOR_ANSWERS`, `test_prompt_entry_preserves_sector_name_case` |
| `tests/test_brief_render.py.txt` | `engine/tests/test_brief_render.py` | retired: `test_grandfathered_warn_suffix` |
| `tests/test_policy_docs.py.txt` | `engine/tests/test_policy_docs.py` | retired: `test_ips_breach_table`, `test_grandfathered_yaml_matches_the_ips_prose_table`, `test_grandfathered_yaml_dated_matches_ips_dated` |
