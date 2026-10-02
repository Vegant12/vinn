# Phase 17: Concentration Cap Removal - Research

**Researched:** 2026-10-02
**Domain:** Deleting shipped, tested risk-plane code (3 checks + grandfathering) from a Python 3.13 / Pydantic / Postgres engine without breaking readers of history
**Confidence:** HIGH (every claim below is from a direct read of this repo, tagged `[VERIFIED: codebase]`; no external library research is needed)

<user_constraints>
## User Constraints (from CONTEXT.md)

Decision basis: operator answered "go with Claude's recommendation" for all four gray areas. Every decision is a Claude-recommended default, not an individually confirmed operator choice. Planner should surface any that look wrong (see "Where CONTEXT.md is wrong or underspecified").

### Locked Decisions
- **D-01:** Annotate the 68.25% as pre-removal with a dated note (2026-10-02) in `05-CALIBRATION.md`, STATE.md and the CI comment at `.github/workflows/ci.yml:201`, landing in the same change as the code deletion.
- **D-02:** Re-measure against the post-removal check set only if the existing replay/calibration harness can do it without new infrastructure; if re-measured, the new number needs a fresh dated operator sign-off (same discipline as Phase 10). If not cheap, annotation alone satisfies RISK-10.
- **D-03:** Retired tests (`test_grandfathered.py` and the cap-specific cases in `test_risk_checks.py`, `test_risk_engine.py`, `test_risk_verdict_schema.py`, `test_policy_docs.py`) move to an archive directory outside the pytest collection path (e.g. `engine/tests/archive/` excluded via config, or `docs/archive/`), with a README stating why the caps existed and why they were removed. Not deleted.
- **D-04:** `policy/grandfathered_breaches.yml` and the IPS "Grandfathered Breaches" section are preserved in the archive and in git history, not left live.
- **D-05:** Historical `risk_verdicts` rows with removed `check_id`s are kept. The DB CHECK constraint and the `grandfathered` column/constraint in `infra/schema.sql` must still admit existing rows; narrowing the `CheckId` Literal in code (`engine/schema/risk_verdict.py`) must not break reading history. Planner/researcher to choose the migration shape (additive-safe, no row deletion).
- **D-06:** `RISK_RULESET_VER` gets a major bump (a check removed, per `engine/risk/version.py`) to 2.0.0, with `test_ruleset_ver.py` snapshot updated in the same commit.
- **D-07:** `policy/IPS.md` states plainly that no position-size limit applies. The conviction-linked sizing rows go with the rest of the table. Liquidity, ticker flags, turnover ceiling and holding period sections stay.
- **D-08:** The dated reasoning for removal (2026-10-02) is kept in IPS.md as a short "Position Sizing — removed" section so it is on the record, with the old table preserved in the archive. Do not delete the reasoning.
- **D-09:** When cap output is absent, the brief omits the concentration section cleanly, with no blank heading, no exception, no stale data. A single neutral line ("No position-size limits apply (IPS)") is acceptable only if a render path would otherwise have an empty risk block.
- **D-10:** No informational/non-gating concentration display is added (new scope). Deferred.
- **D-11:** Consumers to verify against a stubbed absence: `engine/brief/render.py`, `engine/brief/contracts.py`, `engine/brief/load.py`, `mcp_servers/idx_data/tools/triggers_risk.py`, `scripts/record_override.py`, `scripts/daily_engine.py`, `engine/schema/override.py`, `mcp_servers/envelope.py`.

### Claude's Discretion
Exact archive location and migration shape (D-03, D-05); exact wording of the IPS removal section; whether D-02 re-measure is feasible.

### Deferred Ideas (OUT OF SCOPE)
- Non-gating informational concentration display in the brief (new capability, own phase if wanted).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| RISK-07 | Single-position, sector, top-5 caps removed from risk engine | Deletion inventory below; `CHECK_ORDER`/`_CHECK_FUNCS`/`limits.py`/`BookSnapshot` |
| RISK-08 | `grandfather.py` + schema retired, `CheckId` narrowed, `RISK_RULESET_VER` bumped | History-safe narrowing design (Pattern 1); note D-06's snapshot claim is wrong |
| RISK-09 | IPS.md rewritten, dated reasoning preserved | IPS inventory + `test_policy_docs.py` coupling |
| RISK-10 | 68.25% re-measured or annotated pre-removal | Finding: figure is trigger-only; mechanically unaffected. Annotation sites enumerated |
| RISK-11 | Retired tests archived, not deleted | Archive mechanics (`testpaths` is `engine/tests` only) and per-file split |
| RISK-12 | Liquidity / ticker-flag / correlated-cluster unchanged | Regression-pin strategy; a retained 3-check test must still pass |
</phase_requirements>

## Summary

This is a deletion-and-containment phase, not a library phase. All blast radius is inside the repo. The deletion itself is small (`engine/risk/checks.py` three functions plus registry entries, `grandfather.py`, `engine/schema/grandfathered.py`, `policy/grandfathered_breaches.yml`, constants in `limits.py`, a field on `BookSnapshot`). The hard parts are the things that read or rewrite history: (a) `load_risk_verdicts` validates every stored row through a strict Pydantic `Literal`, so narrowing `CheckId` makes any brief re-render for a historical date raise; (b) `write_date` deletes every same-day row whose `(check_id, subject)` is absent from the current run, so re-running the engine for a past date would silently erase the retired rows that D-05 says to keep; (c) the test suite uses the retired check ids as fixtures in ~10 files, including a committed syrupy golden.

Two findings change the plan relative to CONTEXT.md. First, the 68.25% quiet-day rate is computed by `engine/triggers/replay.py` as `trigger_count == 0`; the replay test and harness import no risk code. Removing risk checks cannot change that number, so D-02's re-measure is unnecessary and an annotation is the honest outcome. The behavioural change that does exist is at the brief level: `BriefInputs.is_quiet` is false whenever any risk row is WARN/BLOCK, and today the grandfathered BBCA/BBRI/Financials WARNs fire on every day, so no brief is ever quiet. After removal, briefs become quiet far more often. That is the real, user-visible quiet-day effect and should be stated in the annotation. Second, `05-CALIBRATION.md` no longer exists in the working tree (deleted in v1.0 milestone archival commit `a1cdad7`; recoverable only from git history), so D-01's "annotate 05-CALIBRATION.md" cannot be done in place.

**Primary recommendation:** Keep the DB schema untouched, narrow the live `CheckId` in code, add a `RETIRED_CHECK_IDS` constant, make the brief loader and `write_date`'s stale-row DELETE both scope to live check ids, then delete code and archive tests/policy in the same commit that rewrites IPS.md.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Risk verdict computation | Compute plane (`engine/risk/`) | — | Pure functions over `BookSnapshot`; LLMs never involved |
| Policy statement / removal reasoning | State plane (git, `policy/IPS.md`) | Archive dir | IPS.md authoritative; engine reads only `## Portfolio Value` from it |
| Historical verdict storage | Database (`risk_verdicts`) | — | Additive-safe: schema unchanged, rows retained |
| Brief rendering of risk | Compute plane (`engine/brief/`) | — | Deterministic markdown; must tolerate absence |
| Operator override recording | Script (`scripts/record_override.py`) + `engine/schema/override.py` | Journal MCP | Shares `CheckId` with risk schema |
| Read-only risk reporting | MCP `idx_data` (`triggers_risk.py`) | — | Already `check_id: str`, tolerant of history |

## Standard Stack

No new dependencies. Existing: Python 3.13, Pydantic 2.13.x, psycopg 3.3.x, pytest 9.1+, syrupy 5.5+ (golden snapshot), ruff, mypy strict on `engine/` and `mcp_servers/` `[VERIFIED: pyproject.toml]`.

**Don't hand-roll:** a DB migration framework (repo uses idempotent `infra/schema.sql` re-applied by `engine/etl/db.apply_schema`; no migration tool). Do not add one for a no-op schema change.

## Architecture Patterns

### Data flow after the change

```
positions/*.md (HOLDING) ──load_holdings──┐
policy/IPS.md ## Portfolio Value ─────────┤
ticker_flags / indicators (DB) ───────────┼─> BookSnapshot (no `grandfathered` field)
price series ─> correlated_clusters ──────┘          │
                                                     v
                         run_checks: CHECK_ORDER = liquidity, ticker_flag, correlated_cluster
                                                     │
                       write_date: DELETE stale rows  │  (scoped to LIVE check_ids only)
                       + upsert ──> risk_verdicts ◄───┘   historical retired rows untouched
                                                     │
              load_risk_verdicts (WHERE check_id = ANY(live)) ──> BriefInputs.risk
                                                     │
                       render._section_risk / is_quiet / breaches ──> brief, notify, daily_engine
```

### Pattern 1: History-safe narrowing (recommended migration shape for D-05)
- `engine/schema/risk_verdict.py`: `CheckId = Literal["liquidity","ticker_flag","correlated_cluster"]`. Add `RETIRED_CHECK_IDS: frozenset[str] = frozenset({"single_position","sector","top5_concentration"})` with a docstring pointing at the archive. `_TICKER_SUBJECT_CHECKS = {"liquidity","ticker_flag"}`, `_BOOK_SUBJECT_CHECKS = {"correlated_cluster"}`; delete the free-text `sector` comment.
- `infra/schema.sql`: **leave the `check_id` CHECK list and the `grandfathered` column + `grandfathered_only_warns` constraint exactly as is**; add a comment that the three retired ids are retained for history. `CREATE TABLE IF NOT EXISTS` is a no-op on existing databases, so narrowing the DDL would only diverge fresh from existing DBs, and `test_schema_sql.py::test_grandfathered_only_warns_constraint_exists` already asserts the constraint text. Zero migration needed. `[VERIFIED: infra/schema.sql:300-319, engine/tests/test_schema_sql.py:135]`
- `RiskVerdictRow.grandfathered`: recommend KEEPING the field (always False for live rows) and its coherence validator. `RISK_VERDICT_COLUMNS` is derived from `model_fields` and drives the upsert column list; keeping it avoids touching the upsert and column parity with the table. (Planner discretion; dropping it is also workable because the DB default is FALSE, but then the MCP `RiskVerdictRow.grandfathered: bool` and tests that insert `grandfathered` need touching.)
- `engine/brief/load.py::load_risk_verdicts`: change WHERE to `ts = %(day)s AND check_id = ANY(%(live)s::text[])` with `live = list(CHECK_IDS)`. Without this, re-rendering any historical date (catch-up, backfill, rerun) raises `ValidationError` on retired rows. `_rows_as` interpolates only module constants; the new value is a bound parameter. `[VERIFIED: engine/brief/load.py:354-364]`
- `engine/risk/engine.py::write_date`: the stale-row DELETE (`NOT EXISTS ... unnest`) currently deletes ANY row for `day` not in this run's output. On a rerun of a past date it would delete the retained retired rows, violating D-05. Add `AND risk_verdicts.check_id = ANY(%(live)s::text[])` to the DELETE. Add a test: seed a retired row for a date, run `write_date`, assert it survives. `[VERIFIED: engine/risk/engine.py:260-272]`

### Pattern 2: Absence-first rendering verification (SC #4)
Per PITFALLS Pitfall 11: write the stubbed-absence tests before deleting. Parametrize over `inputs.risk` in three states and run through `render_brief`, `is_quiet`, `breaches`, `daily_engine` quiet/decision counting, and `notify_daily`:
1. Empty `()` risk tuple (existing `EMPTY_SECTION` branch at `render.py:204`).
2. Only liquidity + ticker_flag + correlated_cluster rows (the live post-removal shape).
3. A mix including a retired-id row loaded directly: asserts the loader filter keeps it out (it cannot be constructed as `RiskVerdictRow` once narrowed, so test the SQL filter against a seeded DB row using raw INSERT, as `test_idx_data_tools.py::insert_risk_verdict` does).

### Anti-Patterns to Avoid
- **Narrowing the Literal without scoping loader and DELETE** (see Pattern 1): breaks history either loudly (brief raise) or silently (data loss).
- **Deleting tests or leaving them commented out**: use the archive (RISK-11).
- **Keeping `policy/grandfathered_breaches.yml` live**: `mcp_servers/idx_journal/tools/reads.py` exposes it as `read_policy("grandfathered-breaches")`; a live file with no consumer reads as policy still in force.

## Deletion / Edit Inventory (verified by grep)

**Delete (code):** `engine/risk/grandfather.py`; `engine/schema/grandfathered.py`; `check_single_position`, `check_sector`, `check_top5_concentration` and their three `CHECK_ORDER`/`_CHECK_FUNCS` entries and the `grandfather_for` / `TickerRisk`-sector imports in `engine/risk/checks.py` (module docstring says "five checks" and cites RISK-01..06; update). `engine/risk/limits.py`: remove `SINGLE_POSITION_CAP_PCT`, `CONVICTION_LOW_CAP_PCT`, `CONVICTION_LOW_THRESHOLD`, `SECTOR_CAP_PCT`, `TOP5_CAP_PCT`, `TOP5_COUNT`, `TOP5_BREACH_VERDICT`, and the module docstring about blueprint §7.3 defaults and `Literal` import if unused. Keep `LIQUIDITY_*` and `CORRELATION_*`.

**Edit (code):**
- `engine/risk/book.py`: remove `grandfathered: GrandfatheredFile` and import; `TickerRisk`/`BookSnapshot` otherwise unchanged. Comment on `tickers` ("contributes nothing to any concentration...") should be reworded.
- `engine/risk/engine.py`: remove `load_grandfathered`/`GrandfatheredFile` imports (lines 32, 34), the `grandfathered` param on `build_book` / `evaluate_date` / `write_date` and the `resolved_grandfathered` block; update the `write_date` docstring example (cites `single_position`/`sector`).
- `engine/risk/version.py`: `"2.0.0"`; docstring step 3 refers to a snapshot update that does not apply to risk (see below).
- `engine/schema/override.py`: `check_id: CheckId | None` auto-narrows; `BOOK_CHECKS` is now `{"correlated_cluster"}`; delete the `elif self.check_id == "sector"` branch and fix the comment at line 92. Existing `ledger/overrides.jsonl` is empty (0 lines) `[VERIFIED: wc -l]`, so narrowing strands no stored override.
- `scripts/record_override.py`: prompt text at line 83 (remove three ids); line 102 `subject_raw if check_id_raw == "sector"` case-preservation hack goes (all subjects now upper-case); fix the prompt at lines 71-74 and the comment at 68-72.
- `mcp_servers/idx_journal/tools/reads.py`: drop `"grandfathered-breaches"` from `PolicyName` and `_POLICY_PATHS` (file moves to archive). Check `test_idx_journal_reads.py` for a policy-name enumeration.
- `engine/brief/render.py` lines 219-220: the `(grandfathered)` suffix becomes dead; remove (loader filter means it can never be True for a live row) and delete `test_grandfathered_warn_suffix`. `_CONTRIBUTOR_KEYS` at line ~37 mentions `members` for top5; keep unless unused after removal (`correlated_cluster` writes `clusters`).
- `mcp_servers/idx_data/tools/triggers_risk.py`: `check_id: str`, `grandfathered: bool` are string/bool typed and tolerate history; no break. Decide whether to keep `grandfathered` in the MCP model (recommended: keep, it still mirrors the DB column).
- `mcp_servers/envelope.py`: only a `SRC_RISK` constant; no change.
- `scripts/daily_engine.py`: no cap or grandfather references (only `is_quiet`, `breaches` counts); docstring references fine. Verify `decisions = len(decisions_needed) + len(breaches)` still counts only live rows.
- `RUNBOOK.md` lines 66, 987, 989 (known-limitations rows for `position_cap_pct` coupling and `deepening_tolerance_pp`) and the Phase 5 section (~912-990) describing five checks: update.
- `engine/triggers/positions.py:41`, `report-conventions.md:68-71`, `policy/IPS.md` Scope paragraph, Portfolio Value paragraph ("mirroring `## Grandfathered Breaches`"), Liquidity paragraph ("consistent with the freeze..."), Review paragraph (conviction moves the cap): all reference removed concepts.
- `positions/BBCA.md` (line 77), `BBRI.md` (74), `CBDK.md` (78): body text cites "freeze already in effect under IPS.md's Grandfathered Breaches". These are operator theses (git-authoritative); editing them is a thesis change. Recommend leaving the historical text and noting it, or a single dated annotation by the operator. Flag to planner.
- `position_cap_pct` field (`engine/schema/position.py:55`, `watchlist.py`, `idx_journal/tools/writes.py:117`, all positions and ~15 fixtures) becomes semantically dead (required, `gt=0`). Removing it is a separate, wider schema change and is NOT in this phase's requirements; leave it and record in STATE.md as a follow-up (it is no longer "conviction-coupled"). `[ASSUMED]` that operator wants it left; surfaced as Open Question 2.

## Common Pitfalls

### Pitfall 1: D-06 names a snapshot that does not exist
**What goes wrong:** CONTEXT says `test_ruleset_ver.py` snapshot is updated in the same commit. `engine/tests/test_ruleset_ver.py` tests only `TRIGGER_RULESET_VER` via `engine/checks/ruleset_lock.py` and `engine/triggers/ruleset_lock.json`; `RISK_RULESET_VER` is referenced only in `version.py`, `checks.py`, `limits.py`, and `test_risk_checks.py::test_every_row_carries_the_ruleset_version` (equality with the constant). `[VERIFIED: grep]` There is no risk lock, so bumping to 2.0.0 enforces nothing by itself.
**How to avoid:** Bump `version.py`; fix the stale docstring step; add a small explicit test pinning `RISK_RULESET_VER == "2.0.0"` and `CHECK_ORDER == ("liquidity","ticker_flag","correlated_cluster")` so the intent is enforced. Do NOT touch `TRIGGER_RULESET_VER` or `ruleset_lock.json` (separately versioned; changing thresholds.py constants would trip the append-only lock).

### Pitfall 2: Rerun deletes retained history
See Pattern 1. Failure is silent (no exception), caught only by the added survive-the-rerun test.

### Pitfall 3: Narrowed Literal breaks tests that use retired ids as plain fixtures
Fixtures using `single_position`/`sector`/`top5_concentration` as generic examples (not cap-testing): `test_brief_render.py` (lines 81, 301, 315-323, 383, 551-553 and golden `__snapshots__/test_brief_render.ambr`), `test_brief_load.py` (157, 454), `test_idx_data_tools.py` (1106-1232, raw SQL inserts, plus `grandfathered=True` tests), `test_journal_lock_retrofit.py:71`, `test_record_override.py` (53, 72, 160-211, 357, 538, 570), `test_risk_verdict_schema.py`, `test_phase5_coverage.py:171` (integration, expects the 5-id set), `test_risk_engine.py:211` (expects 14 rows incl. `set(CHECK_ORDER)`; new count is 3 liquidity + 3 ticker_flag + 1 cluster = 7). Rewrite these onto `liquidity`/`ticker_flag`/`correlated_cluster`; regenerate the render golden with `uv run pytest engine/tests/test_brief_render.py --snapshot-update` and review the diff (only check names/values should change). Tests that insert retired ids via raw SQL to simulate history are still valid and should be kept as the "history survives" tests.

### Pitfall 4: `test_policy_docs.py` couples IPS.md to the grandfather machinery
`IPS_REQUIRED_HEADINGS` includes `## Position Sizing` and `## Grandfathered Breaches`; `IPS_REQUIRED_VALUES` includes `"30%","15%","50%","90%"`; `test_ips_breach_table` (expects 5 rows), `test_grandfathered_yaml_matches_the_ips_prose_table`, `test_grandfathered_yaml_dated_matches_ips_dated` import `engine.risk.grandfather`. Edit the live list (remove those headings/values; keep `## Portfolio Value`, `## Liquidity`, `## Exclusions`, `## Turnover Ceiling`, `## Minimum Holding Period`, `## Monthly Token Budget`, `$20/month`, `Rp 523,049,803`), archive the three grandfather tests and `test_ips_breach_table`, and add a new live test asserting IPS.md contains the removal section, the 2026-10-02 date, and a "no position-size limit" statement. Keep `test_ips_scopes_limits_to_holding` (its "contributes nothing to concentration" assertion requires the Scope wording; reword both consistently, or keep the Scope sentence that SOLD positions are out of every limit). `engine/risk/portfolio.py` parses only `## Portfolio Value` and slices to the next `## ` heading; adding, renaming or reordering other headings is safe, but do not alter the two bold lines (`**Total equity portfolio value:**`, `**As of:**`).

### Pitfall 5: `test_daily_engine.py::_copy_config` copies the real `policy/` dir
Moving `grandfathered_breaches.yml` out of `policy/` is fine for it (copytree copies whatever exists) but its docstring cites `engine.risk.grandfather`; update. `daily_repo` fixtures that exercise the full pipeline will now run with no grandfather file; good regression check.

### Pitfall 6: pytest collection of archived tests
`pyproject.toml` has `testpaths = ["engine/tests"]` and `--strict-markers`. An `engine/tests/archive/` directory WOULD be collected when running `pytest engine/tests`; add `norecursedirs = ["archive"]` or `--ignore=engine/tests/archive` to `addopts`, and archived modules that import deleted modules (`engine.risk.grandfather`) would fail collection or mypy. Preferred: `docs/archive/phase-17-retired-caps/` (outside `testpaths` and outside mypy `files = ["engine","mcp_servers"]` and ruff targets `engine/ mcp_servers/`), files renamed `*.py.txt` or kept `.py` with a README header. Recommend `docs/archive/` plus README (also holds the copies of `grandfathered_breaches.yml`, the old IPS Position Sizing table and Grandfathered Breaches section, and the retired check source via git SHA reference). Verify with `uv run pytest --collect-only` that the archive contributes zero items.

### Pitfall 7: ruff/mypy strictness on partial deletion
Unused imports (`Literal`, `TickerRisk`, `Decimal`, `limits`) after deleting functions fail `ruff check engine/ mcp_servers/` and `mypy` (strict, `warn_unused_ignores`). Run both before committing (CI runs them at `.github/workflows/ci.yml:106-110`).

## 68.25% Quiet-Day Rate (RISK-10): findings and plan

- The rate is `ReplayReport.quiet_rate = quiet_dates / dates_evaluated` where "quiet" means `trigger_count == 0`. `engine/tests/test_trigger_replay.py` imports `engine.triggers.replay`, `positions`, `mute`, `trigger`; no `engine.risk.checks`. `[VERIFIED: engine/triggers/replay.py:67-68; test_trigger_replay.py imports]` `engine/triggers/replay.py` imports only `engine.risk.portfolio` (`PortfolioValue`), which this phase does not touch. Therefore the 68.25% figure is mechanically independent of the three removed checks, and the PITFALLS premise ("measured with RISK-01 in the risk-check loop") is not true of the trigger replay. D-02's re-measure is not needed.
- **Recommendation:** annotation only, dated 2026-10-02, saying: (a) the figure is trigger-only and unaffected by risk-check removal (cite the code fact); (b) it describes the pre-removal configuration as a matter of record; (c) separately, brief-level quietness (`is_quiet`, which includes risk breaches) is expected to rise because the grandfathered WARNs no longer fire. Do not invent a re-measured rate. Optionally provide evidence that replay output is unchanged by running `uv run pytest engine/tests/test_trigger_replay.py --run-integration` before/after (needs a live Postgres via `IDX_POSTGRES_TEST_DSN`; skip-if-unset is existing behaviour).
- **Annotation sites (all in the same commit as the deletion):**
  1. `.github/workflows/ci.yml:201` comment block.
  2. `.planning/STATE.md:98` decision line (append a dated pre-removal note) and its Blockers line 129.
  3. `engine/tests/test_trigger_replay.py` docstring (lines ~51-58) and the `xfail` `reason` (line ~210). Editing the xfail reason text does NOT affect the CI gate (`skipped == 1`), but do not change `strict=True` or the marker.
  4. `.planning/PROJECT.md:36,48` (optional).
  5. `05-CALIBRATION.md`: **file is absent from the working tree** (removed in `a1cdad7`; history at `01a94b3`, `c8ca051`, `3846947`). `RUNBOOK.md` line ~966 and others still cite its path. Options: (a) do not resurrect it; record the annotation in STATE.md plus a phase-17 note and mention the path is archived; (b) `git show 01a94b3:.planning/phases/05-trigger-risk-engine/05-CALIBRATION.md` and restore under `.planning/milestones/v1.0-research/` with the annotation appended. Recommend (a) with explicit mention in the plan, since restoring a deleted archive file is outside scope. Surface to operator via Open Question 1.
  6. `engine/triggers/thresholds.py` and `ruleset_lock.json` cite `05-CALIBRATION.md` in comments/notes. Do NOT edit (digest-locked; no reason to).

## Code Examples

### Registry after deletion
```python
# engine/risk/checks.py
CHECK_ORDER: tuple[CheckId, ...] = ("liquidity", "ticker_flag", "correlated_cluster")
_CHECK_FUNCS: dict[CheckId, Callable[[BookSnapshot], tuple[RiskVerdictRow, ...]]] = {
    "liquidity": check_liquidity,
    "ticker_flag": check_ticker_flag,
}
```
`run_checks` is unchanged (it special-cases `correlated_cluster`).

### Scoped stale-row DELETE (preserves retired history)
```python
conn.execute(
    "DELETE FROM risk_verdicts WHERE ts = %(day)s "
    "AND check_id = ANY(%(live)s::text[]) AND NOT EXISTS ("
    "SELECT 1 FROM unnest(%(keep_check_ids)s::text[], %(keep_subjects)s::text[]) "
    "AS keep(check_id, subject) "
    "WHERE keep.check_id = risk_verdicts.check_id "
    "AND keep.subject = risk_verdicts.subject)",
    {"day": day, "live": list(CHECK_IDS), "keep_check_ids": keep_check_ids,
     "keep_subjects": keep_subjects},
)
```
Note: `correlated_cluster` rows already lapse correctly: when `clusters is None` the row is not emitted and the existing DELETE removes a stale one; the live-id scope keeps that behaviour.

### Loader filter
```python
where="ts = %(day)s AND check_id = ANY(%(live)s::text[]) ORDER BY check_id, subject",
params={"day": day, "live": list(CHECK_IDS)},
```

## Runtime State Inventory

| Category | Items Found | Action Required |
|----------|-------------|-----------------|
| Stored data | `risk_verdicts` rows for retired `check_id`s across all historical dates, including `grandfathered=TRUE` rows. Live DB is small (26 MB per STATE.md). Neon/Cloud Run copy is a separate DB (Phase 14 read-only service) that holds the same rows. | None: keep rows; code-only changes (loader filter, scoped DELETE). No data migration. |
| Live service config | `idx-data` MCP on Cloud Run returns `get_risk_report`; `check_id: str` model tolerates history. `idx-journal` Cloud Run exposes `read_policy("grandfathered-breaches")`. | Redeploy of both services is needed for the code change to take effect remotely (deploy scripts exist: `scripts/deploy_cloud_run.py`); ordering is a plan task. Removing the policy name is a client-visible tool-schema change. |
| OS-registered state | None found: launchd plist invokes `run_daily.sh`/`daily_engine` which contains no cap strings. | None, verified by grep of `scripts/`. |
| Secrets/env vars | None reference caps or grandfathering. | None. |
| Build artifacts | Committed `reports/daily/*.md` (2024-08-20, 2026-06-15, 2026-09-10) contain `single_position`/`sector`/`top5_concentration` rows with `(grandfathered)`; `engine/tests/__snapshots__/test_brief_render.ambr`. | Reports are history: do not edit. Snapshot: regenerate. |

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python / uv | all | yes | 3.13.9 | — |
| Postgres test DSN (`IDX_POSTGRES_TEST_DSN`) | integration tests (`test_risk_engine.py`, `test_brief_load.py`, `test_phase5_coverage.py`, replay) | not probed (env var-dependent; tests skip when unset per `conftest.py`) | — | Run non-integration unit set; flag integration as operator/CI-verified |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1+, syrupy 5.5+ (golden), mypy strict, ruff |
| Config file | `pyproject.toml` (`testpaths=["engine/tests"]`, `--strict-markers`; `integration` needs `--run-integration`) |
| Quick run command | `uv run pytest engine/tests/test_risk_checks.py engine/tests/test_risk_verdict_schema.py engine/tests/test_brief_render.py engine/tests/test_record_override.py engine/tests/test_policy_docs.py -q` |
| Full suite command | `uv run pytest && uv run ruff check engine/ mcp_servers/ && uv run mypy` (integration: add `--run-integration` with a test DSN) |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RISK-07 | `CHECK_ORDER == (liquidity, ticker_flag, correlated_cluster)`; `run_checks` emits no retired ids on the real 3-name book | unit | `uv run pytest engine/tests/test_risk_checks.py -k "check_order or run_checks"` | rework existing; new pin test Wave 0 |
| RISK-07 | `write_date` row count 7 for the 3-position seeded book, no retired ids | integration | `uv run pytest engine/tests/test_risk_engine.py --run-integration` | rework (expects 14 today) |
| RISK-08 | `engine.risk.grandfather` / `engine.schema.grandfathered` not importable; `CHECK_IDS` narrowed; `RISK_RULESET_VER == "2.0.0"`; every row carries it | unit | `uv run pytest engine/tests/test_risk_checks.py engine/tests/test_risk_verdict_schema.py` | new pin test Wave 0 |
| RISK-08 | A retired-id row seeded by raw SQL survives `write_date` rerun for that date | integration | `uv run pytest engine/tests/test_risk_engine.py -k retired --run-integration` | Wave 0 |
| RISK-08 | `load_risk_verdicts` on a date holding retired rows returns only live rows, no exception | integration | `uv run pytest engine/tests/test_brief_load.py -k retired --run-integration` | Wave 0 |
| RISK-09 | IPS.md has removal section, date 2026-10-02, no-limit statement, no cap table; `## Portfolio Value` still parses | unit | `uv run pytest engine/tests/test_policy_docs.py` | rework + new test |
| RISK-10 | STATE.md / ci.yml / replay docstring carry the dated pre-removal note; CI gate still `skipped == 1` | unit (grep-style) + CI | `uv run pytest engine/tests/test_policy_docs.py -k preremoval` (new) ; CI step unchanged | Wave 0 |
| RISK-11 | Archive dir exists with README and the retired test files; `pytest --collect-only` collects none of them | manual-ish / unit | `uv run pytest --collect-only -q | grep -c archive` expect 0; `test -f docs/archive/.../README.md` | Wave 0 |
| SC#4 | Render/is_quiet/breaches/notify behave with empty risk, live-only risk, no `(grandfathered)` suffix | unit | `uv run pytest engine/tests/test_brief_render.py engine/tests/test_brief_gaps.py engine/tests/test_notify_daily.py` | rework + new parametrized absence test |
| RISK-12 | liquidity / ticker_flag / correlated_cluster rows byte-identical pre vs post for a fixed book | unit | keep and run existing `test_check_liquidity_*`, `test_ticker_flag_*`, correlation tests unchanged | exists |

Before/after evidence (PITFALLS how-to-avoid #6): capture `evaluate_date` output for a fixed historical window pre-change (`uv run python -m engine.risk.engine --start ... --end ... --dry-run` prints per-date counts) and after; the diff must be exactly the removal of the retired ids' rows. Record in the SUMMARY.

### Sampling Rate
- **Per task commit:** the quick run command above plus ruff and mypy
- **Per wave merge:** full suite
- **Phase gate:** full suite green, `--collect-only` shows zero archive items, integration run green (operator or CI) before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] Absence/degradation test for the brief (empty and live-only risk rows) written BEFORE deletion
- [ ] `test_risk_version_and_check_order` pin test (2.0.0, 3-id `CHECK_ORDER`)
- [ ] Retired-row-survives-rerun and loader-filter integration tests
- [ ] Live IPS removal-section test; pre-removal annotation presence test
- [ ] Archive README and `docs/archive/phase-17-retired-caps/` layout

## Security Domain

`security_enforcement` is absent from config, so treated as enabled; applicability is minimal. No new inputs, endpoints or secrets.

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2/V3 Auth, Session | no | unchanged |
| V4 Access Control | no (removing `read_policy` name narrows an allow-list; the Literal-to-fixed-dict mapping, T-08-20, is preserved) | existing |
| V5 Input Validation | yes | Pydantic `CheckId` Literal narrowing on `OverrideEntry`; loader uses bound params only (`live` array is bound, never interpolated) |
| V6 Cryptography | no | — |

| Pattern | STRIDE | Mitigation |
|---------|--------|-----------|
| SQL injection via new loader predicate | Tampering | bound `ANY(%(live)s::text[])`; `table`/`columns` remain module constants |
| Silent loss of audit data on rerun | Repudiation | scoped DELETE plus survive-the-rerun test |
| Safety-control removal not reflected in policy | Repudiation | IPS removal section in the same commit, enforced by live test |
| Fail-open: removing grandfather could mask a still-required block | Elevation | liquidity and ticker_flag fail-closed branches untouched and covered by retained tests (RISK-12) |

## State of the Art

Not applicable (no external technology). Project-internal precedent: PITFALLS.md Pitfall 11 prescribes absence-first rendering tests, archived tests, same-change IPS rewrite, and before/after evidence; this research follows it, with the correction that the calibration number is trigger-only.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Operator prefers `docs/archive/` over `engine/tests/archive/` and leaving `position_cap_pct` plus operator thesis body text untouched | Edit inventory, Pitfall 6 | Low; affects archive path and a follow-up cleanup task |
| A2 | Keeping `RiskVerdictRow.grandfathered` field and DB column is preferred over dropping them | Pattern 1 | Low; either shape satisfies RISK-08 as written (it names `grandfather.py` and its schema module, not the column) |
| A3 | Not restoring `05-CALIBRATION.md` is acceptable for D-01 | RISK-10 | Medium; D-01 literally lists that file |
| A4 | Redeploying Cloud Run `idx-data` / `idx-journal` is an in-scope task rather than deferred to the next deploy | Runtime State Inventory | Low-medium; stale remote code will still tolerate history but advertises `grandfathered-breaches` policy |

## Open Questions

1. **05-CALIBRATION.md is missing from the tree.** D-01 names it. Recommendation: annotate in STATE.md, ci.yml and the replay test, and state in the plan that the file lives only in git history (`01a94b3`); ask operator only if they want it restored.
2. **`position_cap_pct` is now a dead required field.** Out of RISK-07..12 scope; recommend logging as a follow-up (touches schema, ~15 fixtures, three positions, journal write tool). Confirm.
3. **D-06 wording** ("`test_ruleset_ver.py` snapshot") does not match the code; plan the pin test instead (Pitfall 1).
4. **Operator thesis files** (BBCA/BBRI/CBDK) still describe the freeze. Leave as historical record or have the operator add a dated line.
5. **Quiet-day semantic shift** (briefs become quiet): D-02 re-measure covers triggers only. If the operator cares about the brief-level quiet rate, that is a new measurement not requested here.

## Sources

### Primary (HIGH confidence, direct repo reads)
- `engine/risk/{checks,limits,book,engine,grandfather,portfolio,version}.py`, `engine/schema/{risk_verdict,grandfathered,override}.py`
- `engine/brief/{render,contracts,load}.py`, `scripts/{daily_engine,record_override}.py`, `mcp_servers/idx_data/tools/triggers_risk.py`, `mcp_servers/idx_journal/tools/reads.py`
- `infra/schema.sql` (300-319), `policy/IPS.md`, `policy/grandfathered_breaches.yml`, `pyproject.toml`, `.github/workflows/ci.yml` (185-215)
- `engine/triggers/replay.py`, `engine/tests/test_trigger_replay.py`, `engine/tests/test_ruleset_ver.py`, `engine/tests/test_policy_docs.py`, brief/override/risk/daily tests
- `.planning/research/PITFALLS.md` Pitfall 11, `.planning/STATE.md`, `.planning/REQUIREMENTS.md`, git history for `05-CALIBRATION.md` (`a1cdad7`, `01a94b3`)

### Secondary / Tertiary
- None.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (no new libraries)
- Architecture: HIGH (all call sites read directly)
- Pitfalls: HIGH for items verified by grep/read; MEDIUM for the exact line numbers in tests (counts taken from grep and may shift)

**Research date:** 2026-10-02
**Valid until:** until Phase 17 lands (repo-internal facts; re-grep if other phases touch `engine/risk/` or `engine/brief/` first)
