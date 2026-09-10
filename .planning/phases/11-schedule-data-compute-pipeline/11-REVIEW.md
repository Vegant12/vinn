---
phase: 11
status: gaps_found
reviewed: 2026-09-10
scope: scripts/daily_engine.py, scripts/catchup_phase11.py, engine/etl/ihsg.py, engine/brief/gaps.py, engine/brief/load.py, launchd/com.idxresearch.dailyengine.plist, .github/workflows/daily-watchdog.yml, engine/checks/watchdog_logic.py, infra/schema.sql (phase 11's full diff)
---

# Phase 11 — Code Review

Advisory review of phase 11's full diff, run via 8 parallel finder angles (3 correctness, 3
cleanup, 1 altitude, 1 conventions) plus a verification pass reading the actual source. This is
non-blocking per the execute-phase workflow — phase 11 is marked complete regardless — but the
findings are real and several are severity-worthy enough to record properly rather than let
scroll past.

## High severity

### 1. Cross-ticker gap contamination — one ticker's `adjust`/`indicators` failure blocks or degrades every other ticker's brief that day

**Files:** `scripts/daily_engine.py:212-263` (`_data_step_adjust`, `_data_step_indicators`),
`engine/brief/gaps.py:94-122` (`FEED_TO_NAMESPACES`), `engine/brief/load.py:427-441`
(`load_brief_inputs`)

`_data_step_adjust`/`_data_step_indicators` write exactly **one** `etl_run_log` row per day,
aggregating the whole ~40-ticker tracked universe. If one ticker's `write_adj_factors` raises,
that day's `adjust` source is marked `PARTIAL` for **every** ticker. `load_stale_feeds()` is
computed once per day in `load_brief_inputs` and reused unchanged for every ticker's
`classify_gaps()` call. `FEED_TO_NAMESPACES` maps `adjust → ohlcv`, and `classify_gaps`'s
blocking pass checks only `namespace in stale_ns` with no per-ticker scoping — so any other
ticker with a fired price/indicator trigger that day gets its rating change refused (BLOCKING)
even though *that ticker's* computation succeeded, and every ticker in the brief gets a spurious
`DEGRADED ohlcv.*` note.

This directly contradicts `gaps.py`'s own stated design ("a gap in an UNRELATED field... does
not block. Everything else in the brief renders normally even when one ticker is blocked") and
risks blowing past OPS-06's ~1-alert-per-week budget. Independently found by 4+ of the 8 review
angles — high confidence. The new tests (`test_stale_adjust_with_fired_ohlcv_trigger_blocks_the_rating_change`)
only ever exercise a single ticker and never test "ticker A's failure vs. ticker B's fired
trigger," which is the actual production shape given the day-level `run_log` grain.

**Recommended fix:** per-ticker `etl_run_log` rows for `adjust`/`indicators` (matching how every
other DATA_STEPS source is keyed), or a per-ticker stale-set computed inside the per-ticker gap
classification loop rather than once for the whole day.

### 2. `ihsg.py`'s `backfill()` still paces at the httpx floor (0.5-1.5s) against a confirmed Cloudflare-gated endpoint, instead of `idx_fetch.pace()`'s mandated 2-5s

**File:** `engine/etl/ihsg.py:380` (pacing call), `:385` (`_default_fetcher_factory` →
`CurlCffiFetcher`)

The fetcher was correctly swapped to `CurlCffiFetcher` (quick-260902-j5z), but `backfill()`'s
inter-request pacing was deliberately left unchanged — the module's own docstring admits this
is "a known under-pace... deliberately left unchanged." This is also a direct CLAUDE.md
violation ("Pace requests at 1 per 2-5 seconds with jitter. Never burst.") — flagged
independently by the conventions-angle reviewer with the same citation. `scripts/catchup_phase11.py`'s
`ihsg` stage is the first stage in `CATCHUP_STAGES` and drives exactly this under-paced path
across a multi-month walk — the highest-confidence finding across all 8 angles (6 of 8
independently converged on it).

**Recommended fix:** route `ihsg.backfill()`'s pacing through `idx_fetch.pace()` instead of
`httpx_fetch.pace_httpx()`, or make pacing a property of the fetcher class so a future fetcher
swap can't silently leave the old pacing behind again.

## Medium severity

### 3. `skip_if_complete` trusts a locally-committed row, not the remote push

**File:** `scripts/daily_engine.py:684-702` (guard), contrast with `_push`'s own docstring
(`:331-338`)

`_persist_run_log` commits the run-log row with its final `status` **before** `_push` is
attempted; a push failure only lands in an in-memory error list, never back into the row already
on disk. `skip_if_complete` reads that local row. If the 20:00 fire completes the brief/commit
locally but `git push` fails, the local row still reads `status: OK` — the 22:00 fallback fire
then sees "OK" and skips before any network call, so `origin/main` (what OPS-04's watchdog
actually reads) never receives that day's brief. The fallback fire's one job is defeated by
exactly the incompleteness it exists to catch.

**Recommended fix:** have `skip_if_complete` verify against the remote (e.g. check for a
same-day `ops(OPS-02)` commit on `origin/main`) rather than trusting the local row alone.

### 4. `catchup_phase11.py`'s `_stage_adjust`/`_stage_indicators` never write to `etl_run_log`

**File:** `scripts/catchup_phase11.py:380-451`

Every other catch-up stage delegates through its module's `backfill()`, which internally wraps
each call in `run_log.run(...)`. `_stage_adjust`/`_stage_indicators` call `write_adj_factors`/
`write_indicators` directly with a bare `try/except`, writing no `etl_run_log` row at all —
contradicting the module's own documented resumability contract ("every stage gates on
`(source, run_key)`... a completed one is a zero-cost no-op"). A Ctrl-C'd catch-up always fully
recomputes both steps on resume, and no row ever records that the historical compute pass for
these two sources ran (so `load_stale_feeds()` can never see a catch-up-era failure for them).

### 5. `_stage_indicators` can silently report "OK, 0 rows" for an inverted date range

**File:** `scripts/catchup_phase11.py:404-430`

`start = max(row[0], oracle_start); end = min(row[1], oracle_end)` is never checked for
`start > end`. If a ticker's ohlcv coverage doesn't overlap the oracle's currently-loaded range,
`write_indicators` returns 0 with no exception, and the stage records `status: OK,
rows_written: 0` — a real "indicators never computed for this ticker" gap reported as a clean
success, masking exactly what `--coverage-only` exists to surface.

## Lower severity / advisory

- **`launchd/com.idxresearch.dailyengine.plist`'s PATH is a hand-maintained allowlist**, extended
  twice this same phase for the identical root cause (a bare-named Homebrew/uv tool unresolvable
  in launchd's minimal environment). The next such tool will fail the same silent way. A more
  durable fix would resolve PATH from the real login-shell environment at install time rather
  than growing a literal list.
- **An unexpected exception in the pre-gate `ihsg` step can hide inside a `SKIPPED` row with no
  alert** (`scripts/daily_engine.py:711` area) — `run_status()` always returns `SKIPPED` over
  `errors`, and `alert_gate` never fires on `SKIPPED` regardless of `errors` content. Narrow edge
  case (requires a day the oracle already independently knows is non-trading).
- **`scripts/catchup_phase11.py` substantially reimplements `scripts/backfill_phase3.py`'s stage
  orchestration engine** (`Stage`/`StageContext`/`StageOutcome`/`run_stage`, outcome
  normalization, pacing-estimate math, per-source stage runners) rather than importing it — two
  independent copies that can silently diverge.
- **`_HTTPX_PACED_STAGES` misclassifies `announcements`** as httpx-paced for `--dry-run`
  estimation; it actually paces via `idx_fetch.pace()` — makes dry-run wall-clock estimates
  ~2.5-4x too optimistic for that stage.
- Several efficiency notes: `_data_step_adjust` recomputes a ticker's entire `adj_factor` history
  every single day rather than incrementally; `_stage_indicators` issues one DB round-trip per
  ticker instead of a batched query; the four independent network-fetch DATA_STEPS run
  sequentially rather than concurrently; `ledger/run_log.jsonl` gets re-parsed 2-3 times per run.
- Some duplication in the per-ticker try/except/PARTIAL pattern across `_data_step_adjust`,
  `_data_step_indicators`, `_stage_adjust`, and `_stage_indicators` (four near-identical copies
  across two files).

## Disposition

Not fixed as part of plan 11-04 — that plan's scope was observing and closing the live
scheduling gap, not a correctness audit, and Findings 1-2 in particular warrant their own
focused fix-and-verify cycle rather than a rushed patch at the tail end of this phase. Recorded
here so they aren't lost. Finding 1 (cross-ticker gap contamination) is the one worth prioritizing
first — it's a real, live correctness gap in the rating-change-refusal logic BRIEF-09 depends on.
