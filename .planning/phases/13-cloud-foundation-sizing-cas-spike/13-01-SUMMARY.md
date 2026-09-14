---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 01
subsystem: config, migration-tooling
tags: [neon, postgres, migration, cloud-05, settings]
requires: []
provides:
  - "Settings.neon_dsn_unpooled / Settings.neon_dsn_pooled"
  - "scripts/migrate_to_neon.py (dump/restore/verify-only/all)"
affects:
  - engine/config.py
  - .env.example
tech-stack:
  added: []
  patterns:
    - "libpq env-var DSN passing (PGHOST/PGPASSWORD/etc.) to keep credentials out of argv"
    - "query_to_xml row-count reconciliation across information_schema.tables"
key-files:
  created:
    - scripts/migrate_to_neon.py
    - engine/tests/test_migrate_to_neon.py
  modified:
    - engine/config.py
    - .env.example
    - engine/tests/test_settings.py
decisions:
  - "verify-only reuses resolve_neon_dsn's -pooler rejection rather than accepting either endpoint for read-only counts, keeping one DSN-resolution path for the whole script"
metrics:
  duration: "35min"
  completed: "2026-09-14"
---

# Phase 13 Plan 01: Neon config surface and migration/reconciliation tool Summary

Typed Neon DSN settings plus a `pg_dump`/`pg_restore` migration CLI whose only accepted proof of
a correct cutover is an independent per-table row-count diff, never `pg_restore`'s exit code.

## What Was Built

**Task 1 — Neon DSN settings (`engine/config.py`, `.env.example`, `engine/tests/test_settings.py`)**
Added `neon_dsn_unpooled` and `neon_dsn_pooled` as `SecretStr | None` fields on `Settings`, no
default, following the same fail-loud discipline as the existing `postgres_dsn` field. Both are
documented in `.env.example` as commented placeholders (Neon console's "Connection Details"
panel, `main` branch). Four new tests cover: loading from `.env`, defaulting to `None` with no
fallback to `postgres_dsn`, `SecretStr` masking in `repr`/`str`, and `extra="forbid"` rejecting a
misspelled key (`IDX_NEON_DSN_POOL`).

**Task 2 — `scripts/migrate_to_neon.py`**
A four-mode CLI (`--dump`, `--restore`, `--verify-only`, `--all`) built around:
- `resolve_local_dsn` / `resolve_neon_dsn`: fail loudly on an unset DSN; `resolve_neon_dsn`
  additionally rejects any DSN containing `-pooler.` (T-13-04 — a transaction-pooled endpoint
  can never silently receive a restore that needs session consistency).
- `conninfo_to_pg_env`: parses a DSN with `psycopg.conninfo.conninfo_to_dict` and maps it to
  `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE`/`PGSSLMODE` + `PGCONNECT_TIMEOUT` so the
  password reaches `pg_dump`/`pg_restore` only through the subprocess environment, never argv
  (T-13-02).
- `dump_local` / `restore_neon`: thin wrappers around `pg_dump --format=custom --no-owner
  --no-privileges` and `pg_restore --clean --if-exists --single-transaction --exit-on-error
  --no-owner --no-privileges`. The `--single-transaction --exit-on-error` pair is the direct
  mitigation for 13-RESEARCH.md Pitfall 2 (a restore that exits 0 having silently skipped
  statements).
- `row_counts` / `diff_counts` / `format_report`: the reconciliation proof itself. `row_counts`
  runs a `query_to_xml`-based exact count over every base table in `information_schema.tables`
  (works without hardcoding the table list, though the plan's 16 named tables are exactly what a
  freshly-migrated database returns). `diff_counts` returns `[]` iff the two per-table dicts are
  identical, treating a table present on only one side as a mismatch, not a skip.

**Task 3 — `engine/tests/test_migrate_to_neon.py`**
11 tests (10 unit + 1 `@pytest.mark.integration`), imported via the repo's established
`importlib.util.spec_from_file_location` pattern for testing non-package `scripts/` modules
(matches `test_backfill_phase3.py` / `test_catchup_phase11.py`). Coverage: every `diff_counts`
branch (match / value mismatch / missing-on-neon / extra-on-neon), `conninfo_to_pg_env`'s
percent-decoding, a `subprocess.run` monkeypatch proving the password never appears in any
captured argv list, both `resolve_neon_dsn` failure modes, and `format_report`'s `MISMATCH`
substring presence/absence. The integration test inserts two `ohlcv` rows via
`engine.etl.db.upsert_many` against the `pg_conn` fixture and asserts `row_counts(...)["ohlcv"]
== 2`; verified passing against the live `docker compose` Postgres container in this
environment, and confirmed to skip cleanly without `--run-integration` or an
`IDX_POSTGRES_TEST_DSN`.

## Deviations from Plan

None — plan executed exactly as written. One minor simplification during authoring: the first
draft of `main()`'s `--verify-only` branch inlined a redundant None-check around
`settings.neon_dsn_unpooled` before falling back to `resolve_neon_dsn`; simplified in place to
call `resolve_neon_dsn(settings)` directly, since it already raises the same message. Not a
deviation from any plan requirement — the acceptance criteria and behavior bullets are unchanged.

## Verification Results

- `uv run pytest engine/tests/test_settings.py -q` — 19 passed
- `uv run pytest engine/tests/test_migrate_to_neon.py -q` — 10 passed, 1 skipped (no
  `--run-integration`)
- `uv run pytest engine/tests/test_migrate_to_neon.py -v --run-integration` (against the live
  `docker compose` Postgres, `IDX_POSTGRES_TEST_DSN` pointed at `idx_test`) — 11 passed
- `uv run pytest engine/tests/ -q` — full suite green, exit 0 (one pre-existing, unrelated
  `syrupy` "1 snapshot failed" informational line in the warnings summary — no test in the run
  reported as failed; not touched by this plan's files)
- `uv run python scripts/migrate_to_neon.py --help` — exit 0, lists all four modes
- `uv run ruff check scripts/migrate_to_neon.py engine/tests/test_migrate_to_neon.py
  engine/config.py engine/tests/test_settings.py` — all checks passed
- `git grep -n "neon.tech" -- ':!*.example' ':!.planning'` — only fixture fake passwords
  (`s3cr3t-pw`, `p%40ss`) in test files, matching the plan's own directive to use those exact
  fake DSNs; no real credential

All acceptance-criteria greps from the plan (`neon_dsn_unpooled`/`neon_dsn_pooled` presence,
commented-only `.env.example` lines, `--single-transaction`/`--exit-on-error`/`PGPASSWORD`
presence, `--dbname` absence, `query_to_xml`/`pooler` presence, required test function names,
`pytest.mark.integration` presence, line-count minimums) were checked individually and pass.

## Self-Check

- FOUND: `engine/config.py` contains `neon_dsn_unpooled`, `neon_dsn_pooled`
- FOUND: `.env.example` contains `IDX_NEON_DSN_UNPOOLED`, `IDX_NEON_DSN_POOLED` (both commented)
- FOUND: `scripts/migrate_to_neon.py` (265 lines)
- FOUND: `engine/tests/test_migrate_to_neon.py` (146 lines)
- FOUND: commit `6b57b09` (Task 1)
- FOUND: commit `90c1071` (Task 2)
- FOUND: commit `45a6855` (Task 3)

## Self-Check: PASSED
