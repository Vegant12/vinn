---
phase: 03-market-data-ingestion
plan: 01
subsystem: data-plane-foundation
tags: [postgres, docker-compose, schema, pydantic-settings, pytest]
requires: []
provides:
  - infra/schema.sql (11 fact tables + trading_days view)
  - docker-compose.yml (Postgres 18 service)
  - engine/config.py postgres_dsn / postgres_test_dsn / raw_data_dir settings
  - engine/tests/conftest.py pg_conn fixture + --run-integration flag
affects:
  - every Phase 3 ETL plan (03-04 through 03-13) that writes into these tables
tech-stack:
  added: [httpx, lxml, pandas, "psycopg[binary,pool]", pymupdf, yfinance]
  patterns:
    - "DATA-16/DATA-17 enforced as schema constraints (source/as_of NOT NULL, natural-key PKs), not application-level discipline"
    - "pg_conn pytest fixture applies infra/schema.sql fresh per test and truncates on teardown, mirroring the scratch_repo/scratch_remote git-fixture shape"
key-files:
  created:
    - infra/schema.sql
    - docker-compose.yml
    - engine/tests/test_schema_sql.py
  modified:
    - pyproject.toml
    - engine/config.py
    - engine/tests/conftest.py
    - engine/tests/test_settings.py
    - .env.example
    - .gitignore
decisions:
  - "postgres:18's official Docker image requires mounting the volume at /var/lib/postgresql, not the legacy /var/lib/postgresql/data path -- discovered live, fixed in docker-compose.yml"
  - "Required-looking .env.example lines (IDX_POSTGRES_PASSWORD, IDX_POSTGRES_DSN) commented out to preserve the pre-existing OPS-08 invariant that the template ships no assigned IDX_ value"
metrics:
  duration_minutes: 45
  tasks_completed: 3
  files_changed: 10
  completed: 2026-08-14
---

# Phase 3 Plan 01: Postgres Foundation Summary

Stood up the Postgres 18 foundation every later Phase 3 ETL plan writes into: dependencies,
a versioned Docker Compose service bound to localhost, an 11-table `infra/schema.sql` that
encodes DATA-05/10/16/17 as hard constraints rather than discipline, three new `Settings`
fields, and the repo's first live-Postgres pytest plumbing (`--run-integration` + `pg_conn`).

## What Was Built

**Task 1 — Dependencies, compose service, DB settings.** Added `httpx`, `lxml`, `pandas`,
`psycopg[binary,pool]`, `pymupdf`, `yfinance` to `pyproject.toml` with the rationale comment
the plan specified; registered the `integration` pytest marker (required because
`--strict-markers` is already in `addopts`). `docker-compose.yml` runs `postgres:18` bound to
`127.0.0.1:5433` (never `0.0.0.0`), with the password sourced from
`${IDX_POSTGRES_PASSWORD:?...}` so a missing `.env` fails loudly rather than starting
unconfigured. `engine/config.py`'s `Settings` gained `postgres_dsn`, `postgres_test_dsn`
(both `SecretStr | None = None`, no default on purpose — an unset DSN must fail at the call
site) and `raw_data_dir: Path = Path("var/raw")` (gitignored, because XBRL zips/PDFs are
GOV-02-forbidden extensions).

**Task 2 — `infra/schema.sql`.** 11 `CREATE TABLE IF NOT EXISTS` statements
(`ohlcv`, `flow`, `index_daily`, `ticker_flags`, `announcements`, `corporate_actions`,
`financials`, `ownership`, `macro`, `etl_run_log`, `price_reconciliation`) plus the
`trading_days` view. Three deliberate divergences from the blueprint, all present and
verified: (a) `corporate_actions.ratio_old_shares`/`ratio_new_shares INTEGER` pair replaces a
free-text `ratio` column (DATA-05), with `CHECK` constraints enforcing the pair is
all-or-nothing and required for share-changing action types; (b)
`ticker_flags.special_notation TEXT[]` instead of a raw string (DATA-10); (c) a purpose-built
`etl_run_log (source, run_key)` replaces the blueprint's daily-brief `run_log`, which is not
created here. Every fact table carries `source TEXT NOT NULL`, `as_of DATE NOT NULL`,
`ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()` and a natural-key `PRIMARY KEY`. Verified
live against a real `postgres:18` container: applied cleanly, then re-applied a second time
with zero errors (only expected `NOTICE: relation "..." already exists, skipping` lines).

**Task 3 — Live-Postgres test plumbing.** Extended `engine/tests/conftest.py` with
`pytest_addoption(--run-integration)`, a `pytest_collection_modifyitems` skip-gate for tests
marked `integration`, and a `pg_conn` fixture that applies `infra/schema.sql` to
`IDX_POSTGRES_TEST_DSN`, skips (never fails) when that DSN is unset, and truncates all 11
fact tables on teardown. `engine/tests/test_schema_sql.py` adds 6 offline DDL-contract tests
(no database needed — they parse `infra/schema.sql` text via a `table_body()` helper) proving
DATA-05/10/16/17, plus one `@pytest.mark.integration` test that re-applies the schema through
a live connection and asserts an `ohlcv` insert with `source` omitted raises
`psycopg.errors.NotNullViolation`. Verified live: `6 passed, 1 skipped` without
`--run-integration`; `7 passed` with `--run-integration` against a running
`docker compose postgres` and a manually created `idx_test` database.

## Verification Evidence

- `docker compose up -d postgres && docker compose exec -T postgres pg_isready -U idx -d idx` → `accepting connections`
- `infra/schema.sql` applied via `docker compose exec -T postgres psql` twice in a row — second run produced only idempotent `NOTICE: ... already exists, skipping` lines, no errors
- `uv run pytest engine/tests/ -q` → all green (no `--run-integration`)
- `uv run pytest engine/tests/ --run-integration -q` → all green with a live `idx_test` database (confirmed once with the temporary local `.env` in place, then that `.env` was deleted since it is gitignored dev-only state, not a plan artifact)
- `uv run ruff check engine/` → All checks passed
- `uv run mypy` → Success: no issues found in 47 source files

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] postgres:18 image volume-mount layout changed**
- **Found during:** Task 2, live verification of `infra/schema.sql`
- **Issue:** Mounting the named volume at `/var/lib/postgresql/data` (as Task 1's plan text
  specified) crash-loops the official `postgres:18` image with
  `Error: in 18+, these Docker images are configured to store database data in a format which
  is compatible with pg_ctlcluster`. The 18.x image now expects a single mount at
  `/var/lib/postgresql` and manages the version-specific subdirectory itself.
- **Fix:** Changed `docker-compose.yml`'s volume mount to `idx_pgdata:/var/lib/postgresql`,
  with a comment recording why. Verified the container starts healthy and accepts connections
  with the corrected mount.
- **Files modified:** `docker-compose.yml`
- **Commit:** `4cb7d48`

**2. [Rule 1 - Bug] `.env.example` broke a pre-existing OPS-08 invariant test**
- **Found during:** Task 3, `uv run pytest engine/tests/ -q`
- **Issue:** Task 1's literal plan text for `.env.example` left
  `IDX_POSTGRES_PASSWORD=<choose-a-local-password>` and
  `IDX_POSTGRES_DSN=postgresql://idx:<same-password>@127.0.0.1:5433/idx` uncommented. This
  failed the existing Phase 2 test
  `test_access_contract.py::test_ops_08_env_example_ships_no_assigned_values`, which asserts no
  `IDX_[A-Z_]+=.+` line appears anywhere in the file (the template must ship with no assigned
  value, placeholder or otherwise, on any uncommented `IDX_` line).
- **Fix:** Commented out both lines with `#`, matching the style already used for
  `IDX_POSTGRES_TEST_DSN` and `IDX_RAW_DATA_DIR` on the very next lines, and added a note that
  they're required to run `docker compose up -d postgres` but must be uncommented on the
  operator's own local copy.
- **Files modified:** `.env.example`
- **Commit:** `269707a`

No other deviations. All three tasks match the plan's literal DDL/code blocks otherwise.

## Self-Check: PASSED

All 9 files created/modified in this plan (`pyproject.toml`, `docker-compose.yml`,
`.env.example`, `.gitignore`, `engine/config.py`, `infra/schema.sql`,
`engine/tests/conftest.py`, `engine/tests/test_schema_sql.py`, `engine/tests/test_settings.py`)
confirmed present on disk. All three commit hashes (`8f08ede`, `4cb7d48`, `269707a`) confirmed
present in `git log`.
