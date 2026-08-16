---
phase: 03-market-data-ingestion
plan: 08
subsystem: etl
tags: [idx-getannouncement, content-hash-dedup, retention-gap, postgres, psycopg]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 01
    provides: "infra/schema.sql announcements table (id TEXT PRIMARY KEY -- sha256(url+title))"
  - phase: 03-market-data-ingestion
    plan: 02
    provides: "engine/ingest/idx_fetch.py Fetcher protocol, fetch_with_retry, pace()"
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py upsert_many, engine/etl/run_log.py run()/(source, run_key) gate"
provides:
  - "engine/etl/announcements.py -- GetAnnouncement ingestion with sha256(url+title) dedup, paging, and a hard retention-floor guard"
  - "RETENTION_FLOOR = 2023-07-01 constant, importable by 03-07 (ticker_flags) and 03-12 (financials/corporate actions cross-check)"
affects: [03-07, 03-12]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Retention-floor guard as three-way disposition (STALE below floor / partial_window straddling / OK with rows_written=0 when retained-but-empty) rather than a boolean -- the distinction between 'feed limit' and 'nothing happened' is DATA-16's whole point"
    - "Multi-value-per-source-record mapping: to_announcement_rows() returns one row per comma-separated Kode_Emiten code, all sharing one content-hash id by design; storage-level collapse on the shared id is accepted (schema.sql's PK is id alone) and documented rather than worked around"
    - "JSONB columns wrapped with psycopg.types.json.Jsonb(...) only at the DB-write boundary (_for_db), keeping to_announcement_rows()'s output plain-Python and directly assertable in tests"

key-files:
  created:
    - engine/etl/announcements.py
    - engine/tests/test_announcements_etl.py
  modified: []

key-decisions:
  - "url identity component falls back to idx:no-pengumuman:{NoPengumuman} when a record has no attachments, rather than an empty string, so two distinct no-attachment announcements with the same title don't collide"
  - "TglPengumuman parsed as ISO-first with %d/%m/%Y fallbacks, naive timestamps interpreted as Asia/Jakarta then stored as UTC -- the plan's <interfaces> block did not specify the feed's exact date format, so a total/tolerant parser was built instead of assuming one shape"
  - "run_for_window() filters to tracked tickers client-side after fetching the whole date-window feed unfiltered, rather than issuing one paginated fetch per tracked ticker -- cheaper against the shared Cloudflare-gated endpoint and still lets fetch_window() accept an optional per-ticker kodeEmiten for future use"

requirements-completed: [DATA-14, DATA-16]

duration: ~50min
completed: 2026-08-15
---

# Phase 3 Plan 08: IDX Announcements Ingestion Summary

**`engine/etl/announcements.py` ingests GetAnnouncement with sha256(url+title) content-hash dedup, `ON CONFLICT DO NOTHING` upserts, and a mandatory retention-floor guard that records pre-2023-07 windows as `STALE`/`below_retention_floor` rather than a silent zero.**

## Performance

- **Duration:** ~50 min (session included one interruption/resume; net wall-clock work is estimated)
- **Tasks:** 2
- **Files modified:** 2 (both new)

## Accomplishments

- **Content-hash identity** (`announcement_id`): `sha256(url + normalized_title)`, stable across whitespace variation in the title, distinct for distinct URLs.
- **Total, non-raising record mapping** (`to_announcement_rows`): maps one `GetAnnouncement` reply to zero or more rows (one per comma-separated `Kode_Emiten` code), strips `/Portals/0`, defaults `attachments` to `[]` never `NULL`, stores the whole source record in `raw`, and returns `[]` for a record missing a usable title or date rather than raising.
- **The retention-floor guard** (`run_for_window`): a window entirely below `RETENTION_FLOOR = 2023-07-01` performs zero fetches and records `STALE`/`below_retention_floor`; a window straddling the floor fetches only the retained part and records `partial_window: True` with the excluded range; a retained window that returns zero results is recorded as `OK`/`rows_written=0` — never confused with the STALE case.
- **Paging and idempotent writes**: pages via `index_from += PAGE_SIZE`, pacing with `idx_fetch.pace()` between pages (not before the first or after the last); upserts with `conflict_key=('id',)` and `update_columns=[]` (`ON CONFLICT DO NOTHING`); a `StaleData` mid-paging stops the window and records `PARTIAL` with `pages_completed`, never raising.
- **`backfill()`**: walks an arbitrary `[start, end]` range in `window_days`-sized chunks, newest first.
- **CLI** (`main`): `--start/--end/--tickers/--window-days/--force`, prints one line per window's outcome plus an explicit `FEED GAP: ...` line naming any portion of the requested range below `RETENTION_FLOOR`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Content-hash identity and record mapping** - `09f1473` (feat)
2. **Task 2: Paged windowed ingestion, DO NOTHING dedup, and the retention-gap guard** - `18c097d` (feat)

**Plan metadata:** (this commit, docs: complete 03-08 plan)

## Files Created/Modified

- `engine/etl/announcements.py` (470 lines) — `announcement_id`, `to_announcement_rows`, `fetch_window`, `run_for_window`, `backfill`, `main`, `RETENTION_FLOOR`, `PAGE_SIZE`, `ANNOUNCEMENT_COLUMNS`
- `engine/tests/test_announcements_etl.py` (489 lines) — 23 offline tests, no network, no real sleeps

## Decisions Made

See `key-decisions` in frontmatter: the no-attachment URL fallback, the tolerant `TglPengumuman` date parser, and client-side ticker filtering after an unfiltered date-window fetch (rather than per-ticker paginated fetches).

## Deviations from Plan

None — plan executed as written. Two points where the plan's own text was internally
inconsistent were resolved in favor of the more detailed/authoritative section, both
noted here for traceability (not deviations from *intent*, just from an ambiguous
literal reading):

- The `<must_haves>` frontmatter's `exports` list names `to_announcement_row` (singular);
  the `<action>` code block for Task 1 defines `to_announcement_rows` (plural, returning
  `list[dict]`) because a single source record can legitimately map to multiple ticker
  rows. Implemented the plural form per the `<action>` block, which is also what the
  `<behavior>` bullets describe (multi-ticker record -> multiple rows). None of Task 1's
  `<acceptance_criteria>` grep/exec checks reference the singular name, so this does not
  affect verification.
- `backfill()`'s pseudocode signature in `<action>` omits a `force` parameter, but the
  CLI's own documented flags include `[--force]`. Added `force: bool = False` to
  `backfill()` (threaded through to each `run_for_window()` call) so `main --force` has
  an effect — the only way the documented CLI flag could do anything.

## Issues Encountered

None specific to this plan's code. One pre-existing, unrelated test failure was observed
in the full-suite run (`engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`)
and logged to `deferred-items.md` per the scope-boundary rule — confirmed via `git status`
that this plan touched no files besides the two new `announcements.py`/
`test_announcements_etl.py`, so the failure predates this plan's changes.

## User Setup Required

None — no external service configuration required. `engine.etl.announcements.main` needs
`IDX_POSTGRES_DSN` set (per `engine/etl/db.py`, already required by every Phase 3 ETL job)
before it can write to a real database; that requirement was established in 03-01/03-04,
not introduced here.

## Next Phase Readiness

- `RETENTION_FLOOR` (2023-07-01) is importable from `engine.etl.announcements` for 03-12's
  corporate-action cross-check and 03-07's flag-source filtering, both of which read this
  table and both need to know the boundary is a feed property, not a market fact.
- `announcements` rows carry the full source record in `raw` (JSONB), so a later
  re-interpretation of `JenisPengumuman`/`PerihalPengumuman` taxonomy never requires a
  re-scrape of a feed whose historical depth is itself limited.
- No blockers for downstream plans. Live-network verification (`uv run python -m
  engine.etl.announcements --start ... --end ...` against a real Postgres and real IDX
  endpoint) was not performed in this worktree (offline-only, per plan's Task
  `<verify>` blocks); the plan's top-level `<verification>` steps 2-3 (live run + FEED GAP
  print against a real window) are deferred to whoever first runs this against a
  provisioned database, consistent with how 03-04's integration tests are gated behind
  `--run-integration`.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

Both created files confirmed present on disk:
- `engine/etl/announcements.py` — FOUND
- `engine/tests/test_announcements_etl.py` — FOUND

Both task commit hashes confirmed present in `git log --oneline`:
- `09f1473` — FOUND
- `18c097d` — FOUND

All 23 tests in `engine/tests/test_announcements_etl.py` pass (`uv run pytest
engine/tests/test_announcements_etl.py -q`). `uv run ruff check engine/` and `uv run mypy`
both clean.

## Addendum: retroactive fix, 2026-08-16

Discovered during 03-15's Task 3 live backfill: `announcements` shipped two defects that made
DATA-14 non-functional against real data despite this plan's unit tests passing at the time.

1. `fetch_window()` queried `lang=id`, transcribed incorrectly from this plan's own
   `<interfaces>` spec into the untested value — `03-RESEARCH.md`'s live retention-floor
   verification actually used `lang=en`. Fixed in `4faf8e3`.
2. The real cause of the empty table: `to_announcement_rows()` read fields
   (`JudulPengumuman`/`TglPengumuman`/`Kode_Emiten`) off the top-level Reply record, but a live
   response nests everything except `attachments` under a `pengumuman` sub-object. Every
   record silently failed the "missing title" guard. `scripts/capture_phase3_fixtures.py`'s
   `step_ca_ratio` (03-03) already unwrapped `pengumuman` correctly — the shape was known
   elsewhere in the codebase, just not carried into this module. Fixed in `2ec0685`, with
   `test_announcements_etl.py`'s fixture helper rewritten to match the real nested shape.

Both bugs were invisible to this plan's original test suite because its fixtures were
hand-built to match the (wrong) implementation rather than derived from a captured real
response — no real `GetAnnouncement` fixture existed on disk anywhere in the repo. Confirmed
fixed against live production data during 03-15: 116 real announcement rows across all 7
tracked tickers, correct titles/dates/tickers spot-checked. See `03-15-SUMMARY.md` for the
full diagnosis and the live backfill evidence.
