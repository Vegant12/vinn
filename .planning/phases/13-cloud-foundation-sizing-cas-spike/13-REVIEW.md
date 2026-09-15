---
phase: 13-cloud-foundation-sizing-cas-spike
reviewed: 2026-09-15T05:52:00Z
depth: standard
files_reviewed: 12
files_reviewed_list:
  - .env.example
  - .gitleaks.toml
  - RUNBOOK.md
  - docker-compose.yml
  - engine/config.py
  - engine/tests/test_measure_wan_write.py
  - engine/tests/test_migrate_to_neon.py
  - engine/tests/test_settings.py
  - engine/tests/test_spike_graphql_cas.py
  - scripts/measure_wan_write.py
  - scripts/migrate_to_neon.py
  - scripts/spike_graphql_cas.py
findings:
  critical: 1
  warning: 2
  info: 3
  total: 6
status: issues_found
---

# Phase 13: Code Review Report

**Reviewed:** 2026-09-15T05:52:00Z
**Depth:** standard
**Files Reviewed:** 12
**Status:** issues_found

## Summary

Reviewed the Neon migration/config surface (`engine/config.py`, `scripts/migrate_to_neon.py`),
the WAN-write timing harness (`scripts/measure_wan_write.py`) that backed the already-applied
CLOUD-04 DSN cutover, the standalone GraphQL CAS spike (`scripts/spike_graphql_cas.py`), their
tests, and the supporting config/docs (`.env.example`, `.gitleaks.toml`, `docker-compose.yml`,
`RUNBOOK.md`).

Credential handling is generally careful and deliberate: `migrate_to_neon.py` routes
`PGPASSWORD`/`PGHOST`/etc. through the subprocess environment (never argv) with a dedicated test
proving it (`test_password_never_reaches_argv`); `measure_wan_write.py` never logs or prints a
DSN; `spike_graphql_cas.py` keeps its PAT out of the project's typed `Settings`, redacts it from
every JSONL log row, and never lets it reach `argv` for the `gh` subprocess calls it does make.
`engine/config.py`'s `SecretStr` fields and file-mode gate are consistent with their tests.

Two substantive issues were found. The GraphQL CAS spike's scratch-repo creation aborts on an
unexpected visibility result without deleting the just-created repo first — exactly the
"leftover public repo" failure mode this review was asked to weight heavily, and one the
project's own CLAUDE.md treats as a regulatory event, not a cosmetic one. Separately, the
WAN-write harness's "size the synthetic batch off real production volume" design does not
actually do that for any of its five target tables, because the `etl_run_log.source` values it
queries (`ohlcv_flow`, `ticker_flags`, …) never match the physical table-name keys (`ohlcv`,
`flow`, `indicators`, …) the sizing lookup uses — the batch is silently always sized at the
hardcoded floor. This directly undermines the representativeness of the measurement that
justified the already-applied Neon cutover.

## Critical Issues

### CR-01: Scratch repo is not deleted if the post-create visibility check fails

**File:** `scripts/spike_graphql_cas.py:139-161`
**Issue:** `create_scratch_repo()` creates the repo via `gh repo create ... --private`, then
verifies visibility and raises `SystemExit` if the result is not exactly
`{"visibility": "PRIVATE"}`. On that failure path the repo has already been created on GitHub —
but the function only aborts; it never calls `delete_scratch_repo()` (or otherwise attempts
cleanup) before raising. If `--private` were ever silently not honored (org policy override, a
`gh` CLI regression, an eventually-consistent visibility read racing the create call), this
leaves a real, possibly non-private, orphaned repo on the account with no automatic remediation
— precisely the failure mode CLAUDE.md treats as a regulatory event ("a public repo constitutes
publication"), not a cosmetic bug. The docstring's own framing ("a public scratch repo is an
abort condition, not a warning") stops at aborting; it does not close the loop by removing the
asset it just created.
**Fix:**
```python
def create_scratch_repo(name: str) -> str:
    gh(
        "repo", "create", f"{GITHUB_OWNER}/{name}", "--private", "--add-readme",
        "--description", "Disposable Phase 13 GraphQL CAS spike repo. Delete after the spike.",
    )
    raw_visibility = gh("repo", "view", f"{GITHUB_OWNER}/{name}", "--json", "visibility")
    parsed = json.loads(raw_visibility)
    if parsed != {"visibility": "PRIVATE"}:
        name_with_owner = f"{GITHUB_OWNER}/{name}"
        cleanup_ok = delete_scratch_repo(name_with_owner)
        raise SystemExit(
            f"scratch repo {name_with_owner} is not PRIVATE ({parsed}) -- aborting. "
            f"Best-effort delete after the fact: {'succeeded' if cleanup_ok else 'FAILED -- "
            "manual gh repo delete required immediately'}. CLAUDE.md's private-repo constraint "
            "is regulatory: a public repo is publication."
        )
    return f"{GITHUB_OWNER}/{name}"
```

## Warnings

### WR-01: `measure_wan_write.py`'s "real db count" sizing never actually fires — batch is always floor-sized

**File:** `scripts/measure_wan_write.py:52-54, 125-144`
**Issue:** `db_baseline()` groups `etl_run_log` by its `source` column, which holds ETL module
names (`ohlcv_flow`, `ticker_flags`, `announcements`, `reconcile`, `financials`, `ownership`,
`macro`, `corporate_actions`, `ihsg` — confirmed via each module's `ETL_SOURCE` constant, e.g.
`engine/etl/ohlcv_flow.py:42`). `FLOOR` and `batch_sizes()` key by physical table name instead
(`ohlcv`, `flow`, `ticker_flags`, `indicators`, `etl_run_log`). Because one ETL module
(`ohlcv_flow`) writes into *two* tables (`ohlcv` and `flow`) under a single `source` key, and
`indicators`/`etl_run_log` never appear as `source` values at all, `db_counts.get(table, 0)` in
`batch_sizes()` misses on every single key. The module comment ("Floors, not targets: the real
per-source counts come from etl_run_log and win when larger") and the script's own docstring
("sized off real etl_run_log counts, never a SELECT 1") are therefore never actually exercised
in production — the synthetic batch silently always equals the hardcoded floor (7 rows for
`ohlcv`/`flow`/`ticker_flags`, 1820 for `indicators`, 6 for `etl_run_log`), regardless of how
much a real night actually writes. `test_batch_sizes_uses_floor` only proves `batch_sizes()`'s
pure logic in isolation with hand-picked keys (`{"ohlcv": 3, "indicators": 5000}`); it never
exercises the real `db_baseline()` → `batch_sizes()` path end-to-end, so this mismatch was never
caught. This matters because the harness's PASS verdict is what justified flipping
`IDX_POSTGRES_DSN` to Neon in production (RUNBOOK.md "Phase 13 — WAN-write budget") — an
artificially small, non-representative batch risks an overly optimistic PASS.
**Fix:** Map `source` names to the table(s) they actually populate before comparing against
`FLOOR`, e.g.:
```python
SOURCE_TO_TABLES: dict[str, tuple[str, ...]] = {
    "ohlcv_flow": ("ohlcv", "flow"),
    "ticker_flags": ("ticker_flags",),
    # indicators/etl_run_log have no etl_run_log source of their own; keep the floor for those.
}

def batch_sizes(db_counts: dict[str, int]) -> dict[str, int]:
    per_table_counts: dict[str, int] = {}
    for source, tables in SOURCE_TO_TABLES.items():
        for table in tables:
            per_table_counts[table] = max(per_table_counts.get(table, 0), db_counts.get(source, 0))
    return {table: max(per_table_counts.get(table, 0), floor) for table, floor in FLOOR.items()}
```
Add a regression test that calls `db_baseline()`-shaped input (real `source` keys) through
`batch_sizes()` and asserts a non-floor size is picked up when the source count exceeds the
floor, so this mismatch cannot silently recur.

### WR-02: A mid-batch exception skips the "leftover synthetic rows" diagnostic and risks an unclosed connection

**File:** `scripts/measure_wan_write.py:408-452`
**Issue:** `_run_writing_mode()`'s `finally:` block runs `cleanup(conn)`, logs it, computes
`leftover = _count_leftover_synthetic_rows(conn)`, and closes `conn` — but the `if leftover: ...`
check and `return exit_code` live *after* the `try/finally` statement, not inside an `except`.
If anything in the `try` block raises (e.g. `run_batch()` hits a transient network error against
Neon mid-batch), the `finally` block still runs cleanup, but the exception then propagates
immediately after `finally` completes, so the `if leftover:` check is never reached — the
operator gets a raw traceback instead of the explicit "FAIL: cleanup left N synthetic rows
behind" message this code was written specifically to surface. Additionally, if `cleanup(conn)`
itself raises (e.g. the connection was dropped by the same network blip that killed the batch),
that new exception replaces the original one and `conn.close()` on the next line never runs,
leaking the connection and leaving any already-written synthetic `ZZWAN*`/`wan_measure` rows
undeleted with no diagnostic at all — exactly the "corrupted reconciliation state" failure mode
called out for this file, against what is now (per RUNBOOK.md) a live production Neon database.
**Fix:**
```python
try:
    ...
    exit_code = 0 if result_verdict in ("PASS", "BASELINE") else 1
except Exception:
    exit_code = 1
    raise
finally:
    try:
        deleted = cleanup(conn)
        _log_row(log_path, {"ts": _utc_now_iso(), "event": "cleanup", "deleted": deleted})
        leftover = _count_leftover_synthetic_rows(conn)
        if leftover:
            print(f"FAIL: cleanup left {leftover} synthetic rows behind", file=sys.stderr)
    finally:
        conn.close()
```
(or equivalently, wrap the whole body in `try/except Exception: print(...); raise` so the
leftover-row check always has a chance to print before the process exits non-zero.)

## Info

### IN-01: Spike's "hard cap across the whole spike" is enforced per-process, not per-spike

**File:** `scripts/spike_graphql_cas.py:60-63, 210-224`
**Issue:** `MAX_MUTATIONS_TOTAL = 20` is described as "a hard cap **across the whole spike**",
and `_MUTATION_COUNTER` is a module-level dict — but the documented usage
(`--scenario baseline`, then a separate `--scenario lost-response`, then a separate
`--scenario two-writer-race` invocation) runs each scenario in its own Python process, so the
counter resets to 0 every time. The cap is therefore only ever enforced within a single scenario
run, not across the full spike as the comment claims. Low real-world risk given GitHub's mutation
cost (5 points × 20 = 100 of a 5,000-point/hour budget), but the comment overstates what the code
does.
**Fix:** Either persist the counter across invocations (e.g. a small counter file under
`PHASE_DIR`, incremented atomically) if the cross-run cap is meant to be real, or narrow the
docstring to "hard cap per scenario invocation."

### IN-02: Unused `datetime` import

**File:** `scripts/spike_graphql_cas.py:33`
**Issue:** `import datetime as dt  # noqa: F401 -- retained for scenario timestamping in later
tasks` — no `dt.` usage exists anywhere in the file. The `noqa` suppresses the lint signal that
would otherwise catch this, so it will not be caught by CI until someone remembers to remove it.
**Fix:** Remove the import (and its `noqa`) until it is actually needed; re-add it in the commit
that uses it.

### IN-03: `--local` no longer measures local Postgres after the Phase 13 DSN cutover

**File:** `scripts/measure_wan_write.py:75-81`
**Issue:** `resolve_target_dsn("local", settings)` returns `settings.postgres_dsn`. Per
RUNBOOK.md's "Phase 13 — WAN-write budget" section, `IDX_POSTGRES_DSN` in `.env` was
deliberately repointed to the same value as `IDX_NEON_DSN_POOLED` as of 2026-09-15. Running
`scripts/measure_wan_write.py --local` today therefore measures Neon, not local Postgres,
despite the flag name and the code comment ("never falls back to a default database") implying
otherwise. This is a consequence of the (documented, intentional) cutover rather than a code
defect, but it is a trap for whoever next reaches for `--local` expecting a true local baseline.
**Fix:** Note this explicitly in the script's own module docstring or `--local`'s `help=` text
(e.g. "measures whatever `IDX_POSTGRES_DSN` currently points at — check RUNBOOK.md before
assuming this is local Postgres"), or add a runtime check that warns if the resolved DSN's host
is a `*.neon.tech` endpoint.

---

_Reviewed: 2026-09-15T05:52:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
