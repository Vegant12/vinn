# Phase 12: Ledger Write Safety & Grading Fix - Pattern Map

**Mapped:** 2026-09-10
**Files analyzed:** 5 (2 production edits, 3 test edits/additions)
**Analogs found:** 5 / 5 -- this is a gap-closure phase; every file being touched already has an
in-repo sibling doing the exact same thing correctly. There is no "no analog" case here.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `scripts/daily_engine.py` (wrap `store.write_graded_fields` call, ~line 819-827) | orchestration / service call-site | file-I/O (git-tracked working-tree write, single-process, no CAS) | `scripts/daily_engine.py:917-960` (`_commit_brief`) and `scripts/daily_engine.py:375-441` (`_persist_run_log`) -- both in the SAME file | exact (same file, same lock idiom, same author intent) |
| `engine/tests/test_journal_lock_retrofit.py` (new test: hold lock externally, assert `write_graded_fields` call site refuses and ledger is byte-identical) OR new `engine/tests/test_grading_lock_retrofit.py` | test (integration) | request-response (call `run_date`, assert on `outcome`/filesystem/git state) | `engine/tests/test_journal_lock_retrofit.py::test_run_log_commit_takes_the_lock` (lines 183-217) -- same "hold lock externally, call the production function directly, assert `JournalLockUnavailable`, assert no commit, assert data survives on disk" shape | exact |
| `engine/tests/test_phase8_coverage.py::test_daily_engine_has_no_unlocked_git_commit` (lines 142-148) -- update the static invariant | test (static/unit, no DB) | transform (source-text assertion) | itself -- this is an edit to an existing test, not a new file; the "closest analog" is its own pre-Phase-12 form | exact (self) |
| `engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` (line 636-664) -- change `made_at` from `DAY - 365 days` to a value inside the 200-day seeded window | test (integration) | CRUD (seed -> run -> assert graded row + scorecard render) | itself, plus `_prediction_row` helper (line 603) and the `daily_repo` fixture's `_calendar_dates(DAY, 200)` window (line 301) which define the constraint the new `made_at` must satisfy | exact (self, constrained by sibling fixture) |
| `engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit` (line 432-443) + `_persist_run_log`'s no-op comparison in `scripts/daily_engine.py` (lines 375-441) -- exclude wall-clock-only fields from the "did anything change" check | orchestration (production fix) + test (assertion, unchanged in shape) | request-response / idempotency check | `engine/ledger/store.py::write_graded_fields` (lines 82-124) and `engine/ledger/run_log_store.py::write_ack` (lines 105-147) -- both already implement "build new state in memory, compare a defined field subset, write only if something meaningful changed" | role-match (the idiom to extend, not the exact function) |

## Pattern Assignments

### `scripts/daily_engine.py` -- wrap `store.write_graded_fields(...)` in `journal_lock` (JRNL-02)

**Analog:** `scripts/daily_engine.py:919-960` (`_commit_brief`) and `scripts/daily_engine.py:375-441`
(`_persist_run_log`) -- same file, two already-shipped, already-tested precedents.

**Imports** (already present at `scripts/daily_engine.py:77`, no new import needed):
```python
from engine.journal.cas import JournalLockUnavailable, journal_lock
```

**Current unlocked call site** (`scripts/daily_engine.py:813-827`):
```python
ledger_path = repo_root / store.LEDGER_PATH

ledger_rows = store.read_predictions()
grading_outcome = step(
    "grading", lambda: grading.grade_matured(conn, ledger_rows, today=day)
)
if grading_outcome is not None and grading_outcome.graded and not dry_run:
    step(
        "ledger-write",
        lambda: store.write_graded_fields(
            ledger_path,
            {g.prediction.id: g.patch() for g in grading_outcome.graded},
        ),
    )
    ledger_rows = store.read_predictions()  # re-read so this run's scorecard sees the grades
```

**Lock-wrap idiom to copy** (`_persist_run_log`, `scripts/daily_engine.py:417-440` -- the
closest-shaped precedent: locks a plain read-modify-write file write, not a git-commit sequence):
```python
try:
    with journal_lock(repo_root):
        subprocess.run(
            ["git", "add", *add_paths], cwd=repo_root, check=True,
            capture_output=True, text=True,
        )
        diff_check = subprocess.run(
            ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
        )
        if diff_check.returncode != 0:
            subprocess.run(
                ["git", "commit", "-m",
                 f"ops(OPS-02): {row.date.isoformat()} run {row.status}"],
                cwd=repo_root, check=True, capture_output=True, text=True,
            )
except JournalLockUnavailable as exc:
    raise JournalLockUnavailable(
        f"{row.date.isoformat()} run-log/status commit could not acquire the journal lock: "
        f"{exc}"
    ) from exc
```

**Error-context re-raise idiom** (`_commit_brief`, `scripts/daily_engine.py:954-960` -- attach the
date and step name, never let a bare `JournalLockUnavailable` propagate unlabeled):
```python
except JournalLockUnavailable as exc:
    raise JournalLockUnavailable(
        f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
    ) from exc
```

**The fix, applying both idioms to the grading write** (RESEARCH.md's illustrative pattern,
lines 140-153 -- exact code is the executor's call, but the shape is locked in):
```python
def _write_graded(updates: dict) -> int:
    try:
        with journal_lock(repo_root):
            return store.write_graded_fields(ledger_path, updates)
    except JournalLockUnavailable as exc:
        raise JournalLockUnavailable(
            f"{day.isoformat()} ledger grading write could not acquire the journal lock: {exc}"
        ) from exc

if grading_outcome is not None and grading_outcome.graded and not dry_run:
    step("ledger-write", lambda: _write_graded(
        {g.prediction.id: g.patch() for g in grading_outcome.graded}
    ))
    ledger_rows = store.read_predictions()
```

**Scope boundary (do not lock more than this):** the earlier `ledger_rows = store.read_predictions()`
at line 815 (used only to find which predictions are matured) stays OUTSIDE the lock -- a
concurrent append landing between that read and the grading write just means the new row is
graded next run, not data loss. Do not widen the lock to the whole `run_date()` body; that would
block an interactive `commit_decision()` MCP call for the LLM-analysis step's full duration.

**"Fails loudly" contract to preserve** (`step()`, `scripts/daily_engine.py:650-655`):
```python
def step(name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
        errors.append(f"{name}: {exc}")
        return None
```
On a lock timeout: `write_graded_fields` is never called (the whole function is inside or outside
the lock, never half), the ledger file stays byte-identical to its pre-run state,
`outcome.errors` names the date and step, and the run still produces a brief.

---

### `engine/tests/test_journal_lock_retrofit.py` (or new `test_grading_lock_retrofit.py`) -- new JRNL-02 proof for the grading write

**Analog:** `engine/tests/test_journal_lock_retrofit.py::test_run_log_commit_takes_the_lock`
(lines 183-217) -- closest precedent because it also targets a helper called directly (not
through the whole `run_date` commit path) and asserts the row survives on disk despite the
refused commit.

**Imports** (already present at the top of the file, lines 13-43 -- module-load-by-file-location
idiom, reuse verbatim, no new imports needed for a test added to this file):
```python
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.etl.announcements import JAKARTA_TZ
from engine.journal.cas import JournalLockUnavailable, journal_lock
from engine.schema.override import OverrideEntryAdapter
from engine.tests.conftest import git as scratch_git
from engine.tests.test_daily_engine import DAY, daily_repo  # noqa: F401 -- fixture reuse
```

**Fast-lock settings stub to reuse** (lines 46-51 -- avoids a real multi-second timeout in CI):
```python
class _FastLockSettings:
    """Stand-in for engine.config.Settings -- only the two fields journal_lock touches."""

    journal_lock_timeout_seconds = 0.1
    journal_cas_max_attempts = 3
```

**Core pattern to mirror, adapted for the grading write** (`test_run_log_commit_takes_the_lock`,
lines 183-217 -- hold the lock externally, call the production path, assert refusal + survival):
```python
@pytest.mark.integration
def test_run_log_commit_takes_the_lock(
    daily_repo: Path,  # noqa: F811
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _commit_count(daily_repo)
    started = dt.datetime.now(tz=JAKARTA_TZ)

    row = de._build_run_log_row(
        day=DAY, started_at=started, finished_at=started, skipped=True,
        skip_reason="market holiday", tickers_covered=(), quiet=False, decisions=0,
        blocking_gap=False, graded=0, committed=False, commit_sha=None, errors=(),
    )

    with journal_lock(daily_repo, timeout=5.0), pytest.raises(JournalLockUnavailable):
        de._persist_run_log(repo_root=daily_repo, row=row, generated_at=started)

    assert _commit_count(daily_repo) == before
    assert (daily_repo / "ledger" / "run_log.jsonl").exists()
```

**For the grading-write test specifically, Wave 0's gap description (12-RESEARCH.md line 243)
is the exact spec** -- seed a matured prediction (reuse `_prediction_row` +
`test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`'s seeding pattern from
`test_daily_engine.py:636-648`), hold the lock externally, call `de.run_date(...)`, and assert:
1. `JournalLockUnavailable` surfaces in `outcome.errors` (via `step()`), not a crash -- follow
   `test_daily_engine_commit_takes_the_lock`'s shape (lines 80-95: `assert any("commit" in e for
   e in outcome.errors)`, adapted to the grading step's error prefix), not
   `test_run_log_commit_takes_the_lock`'s `pytest.raises` shape, since `run_date` catches the
   exception via `step()` rather than letting it propagate.
2. The seeded row's `graded_at` is still `None` (read via `store.read_predictions(ledger_path)`,
   the same read `test_ledger04_...` uses at line 653).
3. The ledger file on disk is byte-identical to its pre-run content (compare
   `ledger_path.read_text()` before/after, or the file's git blob sha via
   `engine.journal.cas.pre_edit_blob_sha`).

**Held-lock-around-`run_date` idiom** (`test_daily_engine_commit_takes_the_lock`, lines 80-95 --
use this shape, not the `pytest.raises` shape, because the grading write goes through `step()`):
```python
@pytest.mark.integration
def test_daily_engine_commit_takes_the_lock(
    daily_repo: Path,  # noqa: F811
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _commit_count(daily_repo)

    with journal_lock(daily_repo, timeout=5.0):
        outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is False
    assert outcome.commit_sha is None
    assert any("commit" in e for e in outcome.errors)
    assert _commit_count(daily_repo) == before
```

**Don't-hand-roll guard already in this file** (`test_all_three_writers_use_one_lock_path`,
lines 170-177) -- the grading-write fix must not add a second lock primitive; this test already
enforces it and needs no change:
```python
def test_all_three_writers_use_one_lock_path() -> None:
    de_source = SCRIPT_DE.read_text(encoding="utf-8")
    rov_source = SCRIPT_ROV.read_text(encoding="utf-8")

    assert "journal_lock(" in de_source
    assert "journal_lock(" in rov_source
    assert "FileLock(" not in de_source
    assert "FileLock(" not in rov_source
```

---

### `engine/tests/test_phase8_coverage.py::test_daily_engine_has_no_unlocked_git_commit` -- update the static invariant (Pitfall 3)

**Analog:** itself, pre-Phase-12 (lines 142-148) -- this is a required, mechanical edit that MUST
land in the same commit as the JRNL-02 fix or CI's `mcp-servers` job goes red for the right
reason but with no context.

**Current assertion (the one that will start lying):**
```python
def test_daily_engine_has_no_unlocked_git_commit() -> None:
    """JRNL-02 / 08-VERIFICATION.md gap: daily_engine.py has TWO git-committing paths
    (_commit_brief and _persist_run_log). Both must sit inside `with journal_lock(repo_root):`.
    Counting is the cheap invariant -- a third, unlocked commit path added later fails here."""
    text = (REPO_ROOT / "scripts" / "daily_engine.py").read_text(encoding="utf-8")
    assert text.count('"commit", "-m"') == text.count("with journal_lock(repo_root):") == 2
    assert "FileLock(" not in text
```

**Required fix (RESEARCH.md Pitfall 3, lines 189-193) -- split into two independent counts, with
a comment explaining why they diverge:**
```python
def test_daily_engine_has_no_unlocked_git_commit() -> None:
    """JRNL-02 / 08-VERIFICATION.md gap, extended by Phase 12: daily_engine.py has TWO
    git-committing paths (_commit_brief, _persist_run_log) but THREE journal_lock blocks as of
    Phase 12 -- the grading write (`write_graded_fields`) locks the file rewrite without itself
    calling `git commit`; that file's commit happens later, inside _commit_brief's own lock
    scope. The two counts are therefore no longer expected to be equal."""
    text = (REPO_ROOT / "scripts" / "daily_engine.py").read_text(encoding="utf-8")
    assert text.count('"commit", "-m"') == 2
    assert text.count("with journal_lock(repo_root):") == 3
    assert "FileLock(" not in text
```

---

### `engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` -- fix `made_at` (LEDGER-04)

**Analog:** itself + the `daily_repo` fixture it depends on (`test_daily_engine.py:288-320`,
specifically line 301: `dates = _calendar_dates(DAY, 200)`).

**Constraint the new value must satisfy** (`engine/ledger/grading.py:27`):
```python
MAX_PRICE_LOOKBACK_DAYS = 10   # calendar days; covers Lebaran and the year-end break
```

**Current (broken) seeding** (`test_daily_engine.py:640-648`):
```python
made_at = DAY - dt.timedelta(days=365)
row = _prediction_row(
    id_="11111111-1111-1111-1111-111111111111", made_at=made_at, matures_at=DAY
)
ledger_path = daily_repo / LEDGER_PATH
ledger_path.parent.mkdir(parents=True, exist_ok=True)
ledger_path.write_text(row.model_dump_json() + "\n", encoding="utf-8", newline="\n")
scratch_git(daily_repo, "add", str(LEDGER_PATH))
scratch_git(daily_repo, "commit", "-qm", "seed one matured prediction")
```

**Fix -- change only the `made_at` line** (RESEARCH.md's recommended value, line 165):
```python
made_at = DAY - dt.timedelta(days=180)
```
Everything else in the test body (lines 641-664, including the `changed_fields` allow-list
assertion and the final scorecard text assertion) stays unchanged -- the diagnosis
(12-RESEARCH.md Summary #2) confirms production grading code needs no change, only the test's
own constructed `made_at`.

**Explicit anti-pattern** (12-RESEARCH.md lines 165, Pitfall 1): do NOT widen
`_calendar_dates(DAY, 200)` to 400 in the `daily_repo` fixture -- ROADMAP.md's phase-12 success
criterion 2 explicitly calls this out as the wrong kind of fix, and it would inflate setup cost
for every other test reusing `daily_repo`.

---

### `engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit` + `_persist_run_log` no-op fix (OPS-03)

**Analog for the fix idiom:** `engine/ledger/store.py::write_graded_fields` (lines 82-124) and
`engine/ledger/run_log_store.py::write_ack` (lines 105-147) -- both already implement "compare a
defined field subset before deciding to write" as the established codebase idiom (Don't Hand-Roll
table, 12-RESEARCH.md line 173).

**`write_ack`'s validate-first-write-second shape to extend** (`engine/ledger/run_log_store.py:105-147`):
```python
def write_ack(path: Path, updates: Mapping[dt.date, Mapping[str, object]]) -> int:
    """Rewrite `path` applying `updates`, a mapping of run-log date -> a patch of ack fields
    only. Validates every update FIRST, writes SECOND -- the whole new file content is built in
    memory and only written if every update is valid, so a rejected update leaves the file
    byte-identical. Returns the number of rows changed."""
    rows = read_run_log(path)
    by_date: dict[dt.date, RunLogRow] = {row.date: row for row in rows}
    ...
```

**The field this phase's fix must exclude from the no-op comparison**
(`engine/schema/run_log.py:31-33` -- the three wall-clock-only fields on `RunLogRow`):
```python
started_at: dt.datetime                        # tz-aware, Asia/Jakarta
finished_at: dt.datetime                       # tz-aware, Asia/Jakarta
duration_s: Annotated[float, Field(ge=0)]
```

**The failing check site** (`_persist_run_log`, `scripts/daily_engine.py:417-440` -- the `git diff
--cached --quiet` check never suppresses the commit on a rerun because `upsert_run_row` always
writes a content-different row):
```python
with journal_lock(repo_root):
    subprocess.run(
        ["git", "add", *add_paths], cwd=repo_root, check=True,
        capture_output=True, text=True,
    )
    diff_check = subprocess.run(
        ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
    )
    if diff_check.returncode != 0:
        subprocess.run(
            ["git", "commit", "-m",
             f"ops(OPS-02): {row.date.isoformat()} run {row.status}"],
            cwd=repo_root, check=True, capture_output=True, text=True,
        )
```

**Recommended fix direction (RESEARCH.md Open Question 1, HIGH confidence on the technical shape,
MEDIUM confidence on product sign-off):** keep writing the fresh timing fields to
`ledger/run_log.jsonl` on disk every run (so the file always reflects the latest run's timing),
but decide whether to STAGE/COMMIT by comparing only the business-relevant field subset --
`status`, `committed`, `commit_sha`, `decisions`, `graded`, `tickers_covered`, `errors`, `quiet`,
`blocking_gap`, `skip_reason` -- against the previously-committed row for that date, before doing
the `git add`. This is a design decision that should be confirmed before implementation (see
RESEARCH.md Open Questions); the shape of the fix (compare a named field subset, write always,
commit conditionally) is already the established idiom in this codebase and is not itself in
question.

**The test itself needs NO change in shape** -- `test_rerun_with_identical_content_makes_no_commit`
(`test_daily_engine.py:432-443`) already asserts the correct behavior; RESEARCH.md's Pitfall 2
explicitly warns against "fixing" this by relaxing the test:
```python
@pytest.mark.integration
def test_rerun_with_identical_content_makes_no_commit(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)
    before = _commit_count(daily_repo)

    second = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert second.committed is False
    assert second.commit_sha is None
    assert _commit_count(daily_repo) == before
```

## Shared Patterns

### The lock-wrap idiom (applies to every write-path change in this phase)
**Source:** `engine/journal/cas.py::journal_lock` (context manager, lines 94-121) and
`JournalLockUnavailable` (line 36-37); reused verbatim by `_commit_brief`
(`scripts/daily_engine.py:919-960`) and `_persist_run_log` (`scripts/daily_engine.py:375-441`).
**Apply to:** the new `_write_graded` wrapper in `scripts/daily_engine.py`.
```python
@contextmanager
def journal_lock(
    repo: Path, *, timeout: float | None = None
) -> Iterator[FileLock]:
    resolved_timeout = (
        timeout if timeout is not None else get_settings().journal_lock_timeout_seconds
    )
    lock = FileLock(str(lock_path_for(repo)), timeout=resolved_timeout)
    try:
        lock.acquire()
    except Timeout as exc:
        raise JournalLockUnavailable(
            f"could not acquire {lock.lock_file} within {resolved_timeout}s"
        ) from exc
    try:
        yield lock
    finally:
        lock.release()
```
**Rule:** exactly one lock path in the whole codebase (`engine.journal.cas.journal_lock`) --
never construct a second `FileLock(...)`. Enforced by
`test_all_three_writers_use_one_lock_path` in `engine/tests/test_journal_lock_retrofit.py`.

### The `_stub_settings_env` autouse fixture (needed by every integration test touching the lock)
**Source:** `engine/tests/test_daily_engine.py:68-78`.
**Apply to:** already autouse in `test_daily_engine.py` (covers `test_ledger04_...` and
`test_rerun_...` automatically); if the new JRNL-02 test lands in
`test_journal_lock_retrofit.py`, note that file does NOT define its own copy -- it imports
`daily_repo` from `test_daily_engine.py`, and pytest fixtures apply per-module, so a new test in
`test_journal_lock_retrofit.py` needs `IDX_EGRESS_LABEL` stubbed too if it calls anything that
resolves `get_settings()`; check whether that file already has this fixture before assuming it's
inherited.
```python
@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Phase 8 / JRNL-02 retrofit: the commit step now calls journal_lock(repo_root), which
    falls back to get_settings().journal_lock_timeout_seconds when no explicit timeout is
    given. This repo has no committed .env (OPS-08/D-06), so the one REQUIRED Settings field
    needs stubbing here or every commit-path test fails on a pydantic ValidationError before it
    ever reaches git. Mirrors test_idx_journal_cas.py's identical fixture."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```

### "Fails loudly" == recorded in `outcome.errors`, never a crash
**Source:** `step()`, `scripts/daily_engine.py:650-655`.
**Apply to:** the grading-write lock fix must follow this exact contract -- a lock timeout is
caught by `step()` (because `_write_graded` is called via `step("ledger-write", ...)`), appended
to `errors`, and the run still produces a brief. Do not let `JournalLockUnavailable` propagate
uncaught out of `run_date()`.
```python
def step(name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
        errors.append(f"{name}: {exc}")
        return None
```

### Validate-first-write-second, compare-a-named-field-subset idiom
**Source:** `engine/ledger/store.py::write_graded_fields` (lines 82-124) and
`engine/ledger/run_log_store.py::write_ack` (lines 105-147).
**Apply to:** the OPS-03 fix inside `_persist_run_log` -- extend this idiom (build new state in
memory, compare a defined field subset, act only if something meaningful changed) rather than
inventing a parallel diff/hash mechanism, per RESEARCH.md's Don't Hand-Roll table.

## No Analog Found

None. Every file this phase touches has a direct, already-shipped, already-tested in-repo sibling
doing the identical thing (this is the expected shape for a gap-closure/bugfix phase inside an
established pattern, per 12-RESEARCH.md's own framing).

## Metadata

**Analog search scope:** `scripts/daily_engine.py`, `engine/journal/cas.py`,
`engine/ledger/store.py`, `engine/ledger/run_log_store.py`, `engine/schema/run_log.py`,
`engine/tests/test_journal_lock_retrofit.py`, `engine/tests/test_phase8_coverage.py`,
`engine/tests/test_daily_engine.py` -- all read directly in this session (no grep-only inference).
**Files scanned:** 8 source/test files, all fully or near-fully read.
**Pattern extraction date:** 2026-09-10
