# Phase 12: Ledger Write Safety & Grading Fix — Research

**Researched:** 2026-09-10
**Domain:** Concurrency-safety retrofit (advisory file lock) + two live test-failure diagnoses, in an existing Python/Postgres/git codebase. No new libraries, no new architecture — this is a bug-fix phase inside Phases 6/8/9's established patterns.
**Confidence:** HIGH — every claim below was either read directly from the live source tree or reproduced by actually running the named tests against the live Postgres integration DB in this session (`--run-integration`, `IDX_POSTGRES_TEST_DSN=postgresql://idx:devpassword123@127.0.0.1:5433/idx_test`). No web research was needed or used; this phase has no external-library dimension.

## Summary

All four findings this phase must close were reproduced live in this session, not inferred from reading code. Three of the four are genuinely separate root causes hiding behind two vague symptom descriptions ("`outcome.graded == 0`" and "rerun makes an extra commit"); the fourth (JRNL-02) is a precise, well-scoped gap that Phase 8's own retrofit (plan 08-10) documented as **not yet closed for the grading write path** at the time it landed.

1. **JRNL-02 gap (confirmed by code inspection, not yet caught by any test):** `scripts/daily_engine.py` line 822 calls `store.write_graded_fields(ledger_path, ...)` directly, with **no `journal_lock`** held. This is the third writer of `ledger/predictions.jsonl` (after `commit_decision`'s `append_prediction` and `_commit_brief`'s later `git add`/`commit` of the same file) and it is the only one of the three that bypasses the lock. Phase 8 plan 08-10 already fixed the *other* daily_engine gap (`_persist_run_log`'s `ops(OPS-02)` commit) and left a static coverage test (`test_daily_engine_has_no_unlocked_git_commit`) asserting `git-commit-call-count == journal_lock-block-count == 2` — that invariant will need updating when a third lock block is added here, because `write_graded_fields` itself never calls `git commit` (the commit happens later, inside `_commit_brief`'s own lock).

2. **LEDGER-04 (`outcome.graded == 0`) — root cause found, reproduced live:** the test builds a prediction with `made_at = DAY - 365 days`, but the shared `daily_repo` fixture only seeds `index_daily`/`ohlcv` for a 200-calendar-day window (`DAY-199 .. DAY`). `grading.grade_matured`'s benchmark-price lookup (`_index_close_on_or_before` for `index_daily` on `made_at`, ±`MAX_PRICE_LOOKBACK_DAYS=10`) finds no row anywhere near `made_at`, so the prediction is correctly marked `SkippedGrade`, not `MaturedGrade` — this is `engine/ledger/grading.py`'s D-11 contract working exactly as designed ("a prediction with no usable price is left UNGRADED... never graded against a substituted price"). **The production grading code has no bug here.** The bug is in the test's own data: it asks for a benchmark price 365 days in the past from a fixture that only stocks 200 days of history.

3. **OPS-03 (`test_rerun_with_identical_content_makes_no_commit`) — root cause found, reproduced live, confirmed to be a REAL duplicate-commit bug, not test-state leakage:** `RunLogRow` (`engine/schema/run_log.py`) carries `started_at`/`finished_at`/`duration_s`, which are wall-clock timestamps captured fresh on every `run_date()` call. `upsert_run_row` (`engine/ledger/run_log_store.py`) correctly *replaces* rather than appends the row for an already-logged date (the row-count-per-date invariant holds), but the replacement row's *content* is never byte-identical across two runs of the same date, because the timing fields always differ. `_persist_run_log`'s `git diff --cached --quiet` check therefore never short-circuits on a rerun, and the `ops(OPS-02)` commit fires again — every single time — even when the brief, scorecard, and ledger are all byte-identical. This is a genuine violation of REQUIREMENTS.md's OPS-03 text ("a rerun for the same date produces the same result"): a rerun today produces a *new commit with a new sha* every time, which is observably not "the same result."

4. **LEDGER-05 (scorecard reflects a graded row) — no additional code needed, but "live" needs scoping.** `compute_scorecard`/`render_scorecard` (`engine/brief/scorecard.py`) already read whatever `read_predictions()` returns; the existing test (`test_ledger04_...`) already asserts the scorecard renders `"| Graded (matured) | 1 |"` once grading actually produces a `MaturedGrade`. **Checked the real production `ledger/predictions.jsonl` in this session: none of the three real predictions (BBCA, CBDK, BBRI) have matured yet** — the earliest `matures_at` is 2026-12-19, over three months away. There is no real matured prediction to grade in production today, so "a live run" for this criterion can only mean a live integration-test run against the real Postgres schema and a real git repo (which is exactly what `test_ledger04_...` already does), not an actual production grading event. Flag this for the planner/operator — see Open Questions.

**Primary recommendation:** Wrap `store.write_graded_fields(...)`'s call site in `scripts/daily_engine.py` in `with journal_lock(repo_root):`, mirroring the exact pattern already used for `_commit_brief` and `_persist_run_log` (do not invent a new locking primitive or add CAS/expected_head semantics — this is an internal, single-process write, not an interactive MCP tool call). Fix `test_ledger04_...`'s `made_at` to fall inside the fixture's already-seeded 200-day window rather than widening the fixture. Redefine `_persist_run_log`'s "did anything change" check to exclude pure-timing fields when it decides whether the `ops(OPS-02)` commit is a no-op, OR make the test assert on business-relevant fields only — this is a real design decision, not a mechanical fix; see Open Questions for the tradeoff.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|---|---|---|---|
| Ledger write mutual exclusion (JRNL-02) | Compute plane (`engine/journal/cas.py::journal_lock`) | Orchestration (`scripts/daily_engine.py`) | The lock primitive already exists in the compute plane; this phase's job is retrofitting a missed call site, not designing new locking. |
| Grading computation (`grade_matured`) | Compute plane (`engine/ledger/grading.py`) | — | Pure/DB-read-only; unchanged by this phase. No lock needed here — only the write needs it. |
| Ledger persistence (`write_graded_fields`) | Compute plane (`engine/ledger/store.py`) | Orchestration caller must supply the lock | The function's own internal read-modify-write is what races; the fix is a caller-side lock acquisition, not an internal change to `store.py`. |
| Run-log/status persistence (`_persist_run_log`) | Orchestration (`scripts/daily_engine.py`) | — | Already correctly locked (Phase 8 plan 08-10). Its idempotency *content* (not its locking) is what OPS-03 needs fixed. |
| Test fixtures (`daily_repo`, `_prediction_row`, `_calendar_dates`) | Test tier only | — | Two of the four failures live entirely in test data/assumptions, not production code. Do not conflate fixture fixes with production fixes in the plan's task boundaries. |

## User Constraints

No CONTEXT.md exists for this phase — `/gsd-discuss-phase` was skipped by explicit user choice. There are no locked decisions or discretion notes to copy forward. The planner should treat this RESEARCH.md's diagnoses as the primary input, and should raise the Open Questions below (especially the OPS-03 semantics question) as decisions needing explicit sign-off, since they were not pre-decided by a discuss-phase session.

## Phase Requirements

| ID | Description | Research Support |
|---|---|---|
| JRNL-02 | Writes use compare-and-swap / lock discipline against concurrent writers so a concurrent write fails loudly instead of clobbering | Exact unlocked call site identified (`scripts/daily_engine.py:822`); exact fix pattern identified (mirror `_persist_run_log`'s `journal_lock` wrap, Phase 8 plan 08-10); exact test-side consequence identified (`test_daily_engine_has_no_unlocked_git_commit`'s static invariant needs updating) |
| LEDGER-04 | Grading runs automatically in the daily engine when a prediction matures | Root cause of `outcome.graded == 0` found and reproduced live: test fixture's `made_at` (365 days back) falls outside the `daily_repo` fixture's 200-day seeded `index_daily` window; production grading logic is correct and needs no change |
| LEDGER-05 | `reports/scorecard.md` regenerates daily with raw counts | Downstream of LEDGER-04; scorecard rendering code already handles a graded row correctly (proven by the test's own final assertion once LEDGER-04 is fixed); no production matured prediction exists yet, so "live" must mean integration-test-live, not production-live — flagged as Open Question |
| OPS-03 | Pipelines are keyed so that a rerun for the same date produces the same result | Root cause of the rerun extra-commit found and reproduced live: `RunLogRow.started_at`/`finished_at`/`duration_s` differ every run, so the `ops(OPS-02)` commit never no-ops on rerun even when the brief is byte-identical — this is confirmed to be a real bug, not test-state leakage or pollution (reproduced in complete test isolation, single-test run) |

## Architecture Patterns

### System Architecture Diagram — the race this phase closes

```
                     ┌─────────────────────────────────────────────────────┐
                     │              ledger/predictions.jsonl                │
                     │         (single file, single git working tree)      │
                     └─────────────────────────────────────────────────────┘
                              ▲                    ▲                    ▲
                              │ append              │ rewrite (grade)    │ stage+commit
                              │                      │  <-- UNLOCKED,     │
                              │                      │      THIS PHASE    │
                     ┌────────┴────────┐    ┌────────┴────────┐  ┌───────┴────────┐
                     │ commit_decision │    │write_graded_fields│  │ _commit_brief  │
                     │ (idx-journal    │    │ (daily_engine.py  │  │ (daily_engine  │
                     │  MCP tool)      │    │  grading step)    │  │  .py)          │
                     └────────┬────────┘    └────────┬──────────┘  └───────┬────────┘
                              │                        │                    │
                              ▼                        ▼                    ▼
                     write_with_cas()          journal_lock(repo_root)  journal_lock(repo_root)
                     -> journal_lock()          MISSING (fix: add it)   already present (08-10)
                     -> cas_check()
                     -> apply_write()
                     -> git add/commit

  Race window before this phase's fix: commit_decision() can acquire the lock, append a row,
  and commit -- ALL while write_graded_fields() is mid-read-modify-write on the SAME file,
  unlocked. write_graded_fields() then overwrites the file with content computed from a stale
  snapshot, silently reverting commit_decision()'s just-committed append in the working tree.
  The next commit (_commit_brief, which DOES hold the lock) then stages that reverted state and
  commits it -- commit_decision()'s change is lost from HEAD with no error anywhere.
```

### Pattern: the established lock-wrap idiom (reuse exactly, do not reinvent)

Every writer of the shared working tree acquires `engine.journal.cas.journal_lock(repo_root)`, does its git add/diff/commit sequence (or, for `write_graded_fields`, its file rewrite) **entirely inside** the `with` block, and lets `JournalLockUnavailable` propagate with the calling context (date, which step) attached. Three call sites already do this correctly and should be treated as the template:

```python
# Source: scripts/daily_engine.py:919-960 (_commit_brief) -- existing, correct pattern
def _commit_brief() -> tuple[bool, str | None]:
    try:
        with journal_lock(repo_root):
            subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True,
                            capture_output=True, text=True)
            diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"],
                                         cwd=repo_root, capture_output=True)
            if diff_check.returncode == 0:
                return False, None
            subject = _commit_subject(day, quiet=quiet, decisions=decisions)
            subprocess.run(["git", "commit", "-m", subject], cwd=repo_root,
                            check=True, capture_output=True, text=True)
            sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_root,
                                  check=True, capture_output=True, text=True).stdout.strip()
            return True, sha
    except JournalLockUnavailable as exc:
        raise JournalLockUnavailable(
            f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
        ) from exc
```

```python
# Source: scripts/daily_engine.py:417-441 (_persist_run_log) -- existing, correct pattern.
# Note the comment: writes happen OUTSIDE the lock (survive a refused commit for next-run
# pickup); only the git subprocess sequence is inside it.
try:
    with journal_lock(repo_root):
        subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True,
                        capture_output=True, text=True)
        diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"],
                                     cwd=repo_root, capture_output=True)
        if diff_check.returncode != 0:
            subprocess.run(["git", "commit", "-m",
                             f"ops(OPS-02): {row.date.isoformat()} run {row.status}"],
                            cwd=repo_root, check=True, capture_output=True, text=True)
except JournalLockUnavailable as exc:
    raise JournalLockUnavailable(
        f"{row.date.isoformat()} run-log/status commit could not acquire the journal lock: {exc}"
    ) from exc
```

**The fix this phase needs, applying the same idiom** (illustrative — exact code is the planner's/executor's call, not prescribed here beyond the pattern):

```python
# scripts/daily_engine.py, around line 819-827 -- CURRENT (unlocked):
if grading_outcome is not None and grading_outcome.graded and not dry_run:
    step(
        "ledger-write",
        lambda: store.write_graded_fields(
            ledger_path,
            {g.prediction.id: g.patch() for g in grading_outcome.graded},
        ),
    )
    ledger_rows = store.read_predictions()

# FIX PATTERN -- wrap the write itself in the same lock every other writer uses:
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

Why the lock scope is correct at exactly this boundary (not wider, not narrower): `write_graded_fields` performs its own fresh `read_predictions()` immediately before computing `new_rows` and writing them (`engine/ledger/store.py:87` and `:106-124`) — the entire read-modify-write happens inside the function body. Locking only the call site is sufficient to make that whole sequence atomic with respect to `commit_decision`'s `write_with_cas`, which acquires the *same* lock (`engine/journal/cas.py:155`) for its own read-modify-write-commit. The earlier `ledger_rows = store.read_predictions()` (line 815, used only to decide *which* predictions are matured) does **not** need to be inside the lock: if a concurrent `commit_decision()` appends a new prediction between that read and the grading write, the new row simply isn't graded this run (it gets picked up next run) — a delay, not data loss. Do not widen the lock to cover the whole `run_date()` body; that would block `commit_decision()` (an interactive MCP tool call) for the entire run's duration, including the LLM analysis step, which can take minutes.

### Pattern: "fails loudly" already has a precedent for what that means in this codebase

`step()` (`scripts/daily_engine.py:650-655`) catches *any* exception (including `JournalLockUnavailable`) and appends it to `outcome.errors` rather than crashing the whole run — this is the existing, established meaning of "fails loudly" for every other locked write in this file (`_commit_brief`, `_persist_run_log`). The grading-write fix should follow the identical contract: on a lock timeout, `write_graded_fields` is never called (no partial/torn write is possible — the whole function is inside or outside the lock, never half), the ledger file is left byte-identical to its pre-run state, `outcome.errors` names the date and step, and the run still produces a brief (a broken grading step must not cost the day its brief, matching the existing `test_a_broken_grading_step_leaves_matured_empty_and_records_the_error` precedent for a *different* kind of grading failure).

### Anti-Patterns to Avoid

- **Inventing CAS semantics (expected_head/expected_blob) for `write_graded_fields`.** JRNL-02's compare-and-swap language describes the MCP write tools (`commit_decision`, `update_position`) that accept a caller-supplied expected-state snapshot across an interactive, multi-step tool-call round trip from an LLM agent. `write_graded_fields` is called synchronously, once, from inside a single `run_date()` process — there is no separate "read" step by an external caller that could go stale across a round trip. A plain `journal_lock` wrap (mutual exclusion, no CAS token) is both sufficient and the established precedent (`_persist_run_log` uses exactly this, with no CAS).
- **"Fixing" LEDGER-04 by widening the `daily_repo` fixture's seeded date range** (e.g., bumping `_calendar_dates(DAY, 200)` to 400 days). This is explicitly called out as the wrong kind of fix in ROADMAP.md's phase-12 success criterion 2 ("not worked around with a deeper test fixture"), and it would also inflate setup cost for every other test that reuses `daily_repo`. The correct fix is narrower: change the *test's own* `made_at` value so the scenario it constructs (a matured prediction) fits inside the fixture's existing, intentional 200-day window — e.g. `made_at = DAY - dt.timedelta(days=180)` still exercises real maturity/grading logic and needs no fixture change at all.
- **Treating `test_rerun_with_identical_content_makes_no_commit`'s failure as test-pollution and adding test isolation/ordering fixes.** Reproduced in this session with that single test run completely alone (`pytest ...::test_rerun_with_identical_content_makes_no_commit --run-integration -q`, no other test in the session) — it still fails identically. The 09-12 deferred-items.md's speculation ("likely shared Postgres state leaking... or a scratch-repo/calendar-fixture drift") is **not correct for this test**; do not spend plan time chasing test isolation for it.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Mutual exclusion for the grading write | A new lock class, a DB advisory lock, a second `FileLock(...)` instance | `engine.journal.cas.journal_lock(repo_root)` (the existing one) | `test_all_three_writers_use_one_lock_path` (in `engine/tests/test_journal_lock_retrofit.py`) already asserts `"FileLock(" not in text` for `daily_engine.py`/`record_override.py` — a second lock primitive fails this test immediately, and more importantly, two separate `flock`s over the same file give no mutual exclusion between them at all. |
| Detecting "did the run actually change anything" for the OPS-03 fix | A new diff/hash mechanism over the whole run_log row | Compare a narrowed field subset before deciding to write/commit, following the same "validate/compare first, write second" discipline `write_graded_fields`/`write_ack` already use | The codebase's existing idiom (`engine/ledger/store.py`, `engine/ledger/run_log_store.py::write_ack`) is "build the new state in memory, compare, write only if something meaningful changed" — extend that idiom rather than inventing a parallel one. |

## Common Pitfalls

### Pitfall 1: Conflating LEDGER-04's fixture bug with a production grading bug
**What goes wrong:** Spending plan time debugging `engine/ledger/grading.py` or `engine/compute/grader.py` when the actual defect is 100% in the test's constructed data.
**Why it happens:** The symptom (`outcome.graded == 0`) reads like a grading-logic bug from the assertion message alone.
**How to avoid:** The diagnosis is already done (see Summary #2) — `MAX_PRICE_LOOKBACK_DAYS=10` and the fixture's 200-day seed window are the two numbers that matter; `made_at = DAY - 365` fails both. Verify with: `grading_outcome.skipped[0].reason` (visible via `outcome.skipped_grades == 1` in the reproduced failure) will name the missing `index_daily.close` lookup.
**Warning signs:** If a fix touches `engine/ledger/grading.py` or `engine/compute/grader.py`, that is very likely the wrong file — those modules' own dedicated unit-test suite (`engine/tests/test_daily_grading.py`, stub-connection based) is already green and untouched by this bug.

### Pitfall 2: Fixing OPS-03 by relaxing the test instead of the production behavior
**What goes wrong:** Changing `test_rerun_with_identical_content_makes_no_commit` to tolerate a second commit (e.g., asserting only that the *brief* commit didn't duplicate) "fixes" the red test without fixing the requirement it exists to prove.
**Why it happens:** It is the path of least resistance — the test is the thing that's red, and touching test code feels lower-risk than touching `_persist_run_log`.
**How to avoid:** Re-read REQUIREMENTS.md's OPS-03 text before deciding: "Pipelines are keyed so that a rerun for the same date produces the same result." A rerun that produces a new commit sha every time is not producing "the same result" by any reasonable reading, regardless of what the test asserts. The fix belongs in `_persist_run_log`'s no-op decision (exclude wall-clock-only fields from the "did anything change" comparison), not in the test. See Open Questions for the exact design tradeoff this requires.
**Warning signs:** A plan task that touches only `engine/tests/test_daily_engine.py` and claims to satisfy OPS-03 without touching `scripts/daily_engine.py` or `engine/ledger/run_log_store.py` should be treated with suspicion.

### Pitfall 3: The static lock-count invariant test will silently start lying if not updated in the same commit as the JRNL-02 fix
**What goes wrong:** `engine/tests/test_phase8_coverage.py::test_daily_engine_has_no_unlocked_git_commit` asserts `text.count('"commit", "-m"') == text.count("with journal_lock(repo_root):") == 2`. Adding a third `with journal_lock(repo_root):` block (for the grading write, which never itself calls `git commit`) makes this assertion `2 == 3` and it will fail — which is *correct* (the test doing its job), but if the plan forgets this test exists, the JRNL-02 fix will visibly break CI's `mcp-servers` job rather than landing clean.
**Why it happens:** The invariant was written when "lock blocks" and "commit call sites" happened to be numerically equal (2 and 2); that equality was coincidental, not structural, and this phase breaks it on purpose.
**How to avoid:** Update the assertion to check the two counts independently, e.g. `assert text.count('"commit", "-m"') == 2` and `assert text.count("with journal_lock(repo_root):") == 3` as two separate assertions, with a comment explaining why they're no longer expected to be equal (the grading write locks without committing — the commit for that file happens later, inside `_commit_brief`'s own lock scope).
**Warning signs:** `uv run pytest engine/tests/test_phase8_coverage.py -q --run-integration` going red after an otherwise-correct JRNL-02 fix.

### Pitfall 4: `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` and `test_non_trading_date_is_a_clean_skip` are two MORE pre-existing failures in the same deferred-items cluster, and are NOT named in this phase's four requirement IDs
**What goes wrong:** Assuming fixing the two named tests (`test_ledger04_...`, `test_rerun_...`) will leave the suite green, then discovering `test_quiet_day_...` and `test_non_trading_date_...` are still red for unrelated reasons.
**Why it happens:** Phase 9's deferred-items.md bundled all four failures under one entry with one shared (and, for two of the four, incorrect) hypothesis ("likely shared Postgres state... or calendar-fixture drift").
**How to avoid:** Both were reproduced live and independently diagnosed in this research session (neither is test-pollution — both fail identically run completely alone):
  - `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` asserts `_commit_count == before + 1`, but `run_date` has made **two** commits per invocation since Phase 7's OPS-02 run-log commit was added — this was already correctly fixed once, in the *sibling* test file `engine/tests/test_journal_lock_retrofit.py::test_daily_engine_commit_succeeds_when_lock_is_free` (corrected to `before + 2` in Phase 8 plan 08-10), but the fix was never propagated to `test_daily_engine.py`'s own copy of the same assertion.
  - `test_non_trading_date_is_a_clean_skip` asserts `2026-01-01` is *not* a trading day, with a comment claiming it was "never inserted into index_daily" — but the `daily_repo` fixture's `_seed_index_daily(pg_conn, dates)` seeds `index_code='COMPOSITE'` for *every calendar day* in `_calendar_dates(DAY, 200)` (weekends and holidays included, not just real trading days), so `trading_days` (a view: `SELECT ts FROM index_daily WHERE index_code='COMPOSITE'`, per `infra/schema.sql`) *does* have a row for 2026-01-01 in this fixture, and `is_trading_day` correctly (per its own DATA-08 contract: "answered by row presence, never a weekday calculation") returns `True`. The test's comment is simply wrong about its own fixture's behavior.
**Warning signs:** None of REQUIREMENTS.md's four Phase-12 IDs (LEDGER-04, LEDGER-05, JRNL-02, OPS-03) obviously map to these two — they are collateral findings from the same investigation, not separately tracked requirements. The planner must explicitly decide whether to fix them in this phase (same file, same test session, low marginal cost, and leaving two more red tests in `daily-engine`'s CI job after a "gap closure" phase is a visibly incomplete result) or defer them again with a *better* diagnosis than the one already on record. See Open Questions.

### Pitfall 5: CI's `daily-engine` job has no `continue-on-error` and no `-k`/`--deselect` filtering
**What goes wrong:** Assuming these failures are already tolerated/ignored by CI and therefore lower priority.
**Why it happens:** They've been red for two phases (since Phase 9) without apparently blocking merges.
**How to avoid:** `.github/workflows/ci.yml`'s `daily-engine` job (lines 224-256) runs `engine/tests/test_daily_engine.py -q --run-integration` with no failure-tolerance flag at all — this job is very likely genuinely red on `main` right now. Confirm the actual CI run status before planning verification steps, rather than assuming a soft-fail configuration exists.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|---|---|---|---|---|
| Docker Postgres (`idx-postgres` container) | `--run-integration` test suite (`pg_conn` fixture) | ✓ (confirmed running, `Up 25 hours (healthy)`, port 5433) | postgres:18 | — |
| `IDX_POSTGRES_TEST_DSN` | Same | ✓ (present in `.env`: `postgresql://idx:devpassword123@127.0.0.1:5433/idx_test`) | — | — |
| `filelock` (already a dependency) | `journal_lock` | ✓ (already imported and used throughout `engine/journal/cas.py`) | unchanged, no version bump needed | — |
| git CLI | Every write path this phase touches | ✓ | system git | — |

No missing dependencies. This phase requires no new packages, no version bumps, and no infrastructure changes — confirmed by `uv.lock`/`pyproject.toml` needing no edits for anything described above.

## Validation Architecture

### Test Framework
| Property | Value |
|---|---|
| Framework | pytest 9.1.1 (per `.pyc` cache names observed), with `--run-integration` custom marker gating live-Postgres tests |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (`testpaths = ["engine/tests"]`, `markers = ["integration: requires a live PostgreSQL; run with --run-integration"]`) |
| Quick run command | `uv run pytest engine/tests/test_daily_engine.py -q` (non-integration tests only; the four failing tests are all `@pytest.mark.integration` and will be silently skipped without `--run-integration`) |
| Full suite command | `set -a && source .env && set +a && uv run pytest engine/tests/test_daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py -q --run-integration` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| JRNL-02 | `write_graded_fields` refuses to write while the lock is held, and does not corrupt the file | integration | `uv run pytest engine/tests/test_journal_lock_retrofit.py -q --run-integration` (extend with a new test mirroring `test_run_log_commit_takes_the_lock`) | ✅ file exists; ❌ specific test — Wave 0 |
| LEDGER-04 | A matured prediction is graded and the ledger row's graded-only fields are populated | integration | `uv run pytest engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it -q --run-integration` | ✅ exists, currently red |
| LEDGER-05 | `reports/scorecard.md` shows the graded count | integration | Same command as LEDGER-04 (final assertion in the same test: `"| Graded (matured) | 1 |"`) | ✅ exists, currently red |
| OPS-03 | A same-day rerun with unchanged inputs produces no new commit | integration | `uv run pytest engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit -q --run-integration` | ✅ exists, currently red |

### Sampling Rate
- **Per task commit:** the specific test(s) the task targets, with `--run-integration` and the live Postgres container up.
- **Per wave merge:** `uv run pytest engine/tests/test_daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py engine/tests/test_daily_grading.py engine/tests/test_ledger_store.py -q --run-integration`
- **Phase gate:** the exact CI `daily-engine` and `mcp-servers` job command sets (see `.github/workflows/ci.yml` lines 248-256 and 264+) must both pass locally before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] A new concurrency test proving JRNL-02's success criterion 1 directly — hold `journal_lock` externally (mirroring `engine/tests/test_journal_lock_retrofit.py`'s `_FastLockSettings` + `journal_lock(daily_repo, timeout=5.0)` pattern), seed a matured prediction, call `run_date`, and assert: `JournalLockUnavailable` surfaces in `outcome.errors` (not a crash), the row's `graded_at` is still `None`, and the ledger file on disk is byte-identical to its pre-run content. Natural home: `engine/tests/test_journal_lock_retrofit.py` (same file as the other six lock-retrofit proofs), or a new `test_grading_lock_retrofit.py` if the planner prefers a dedicated file for Phase 12's additions.
- [ ] `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`'s `made_at` needs changing to a value inside the fixture's seeded window (e.g. `DAY - dt.timedelta(days=180)`) — this is a one-line test fix, not new test infrastructure.
- [ ] `_persist_run_log`'s no-op detection needs a design decision (see Open Questions) before a test can assert the corrected OPS-03 behavior; write the test after the design decision is made, not before.
- [ ] `test_daily_engine_has_no_unlocked_git_commit`'s two-part assertion needs updating to `2` commits / `3` lock blocks, in the same commit as the JRNL-02 code fix (Pitfall 3).

*(No framework install needed — pytest, the integration marker, and the live Postgres container all already exist and work, confirmed live in this session.)*

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` and `test_non_trading_date_is_a_clean_skip` should be fixed in this phase alongside the two named tests, for CI-green consistency | Pitfall 4, Open Questions | If the operator wants a narrowly-scoped phase (only the four named requirement IDs), fixing these two extra tests is scope creep the plan should not silently absorb — flagged as `[ASSUMED]`, not `[VERIFIED]`, precisely because it is a scope judgment call, not a technical fact. |
| A2 | The correct OPS-03 fix is "exclude wall-clock timing fields from the no-op comparison" rather than "always commit, and redefine the requirement to mean something else" | Common Pitfalls #2, Open Questions | If REQUIREMENTS.md's OPS-03 wording is reinterpreted differently by the operator (e.g., "same result" was only ever meant to apply to the brief/scorecard, and a growing run-log audit trail was always intended), the recommended fix direction is wrong. This is a genuine product decision, not something this research can verify from code alone — flagged `[ASSUMED]`. |

**If this table is empty:** N/A — two assumptions are logged above, both scope/product judgment calls rather than technical uncertainty. Every technical/diagnostic claim in this document (root causes, line numbers, test behavior) is `[VERIFIED: live test run in this session]` or `[VERIFIED: direct source read]`, not assumed.

## Open Questions

1. **What should `_persist_run_log` do differently so OPS-03 holds, concretely?**
   - What we know: the row-per-date invariant (`upsert_run_row`) is already correct; the problem is purely that `started_at`/`finished_at`/`duration_s` make every row's *content* differ across runs, so the commit-suppression check (`git diff --cached --quiet`) never triggers on a rerun.
   - What's unclear: whether the fix should (a) compare only business-relevant fields (`status`, `committed`, `commit_sha`, `decisions`, `graded`, `tickers_covered`, `errors`, `quiet`, `blocking_gap`, `skip_reason`) when deciding whether to stage/commit, while still *writing* the fresh timing fields to disk every time (so the file always reflects the latest run's timing, but git history only gains a new commit when something meaningful changed) — or (b) something else entirely, e.g. never re-run an already-OK date at all (there is already a related but distinct guard, `skip_if_complete`, that does something adjacent for the *whole* run, not specifically for this commit's no-op check).
   - Recommendation: Option (a) is the minimal, most surgical fix and preserves OPS-02's full audit trail on disk (the file always has the latest timing) while making OPS-03's "same result" hold at the git-history level. This should be confirmed with the operator/discuss-phase equivalent before implementation, since it is a product-semantics decision, not a bug fix in the traditional sense.

2. **Are `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` and `test_non_trading_date_is_a_clean_skip` in scope for this phase?**
   - What we know: both are red right now, both root-caused in this session (Pitfall 4), both are one-line-or-comment-only fixes (`before + 1` → `before + 2`; either fix the misleading comment or pick a genuinely-non-trading date that isn't in the seeded range, e.g. a date entirely outside `_calendar_dates`'s window using a date-not-yet-loaded scenario, or seed `trading_days` more realistically by skipping weekends). Neither is named among Phase 12's four requirement IDs.
   - What's unclear: whether "gap closure" scope is strictly the four named IDs, or "leave `daily-engine` CI job green," which is the more natural reading of a phase whose own goal statement says grading "actually works."
   - Recommendation: fix both in this phase. The marginal cost is near-zero (both are one-line test corrections with root causes already fully diagnosed above), and leaving two more known-red tests in the exact file this phase is meant to fix would make the phase's own verification step (`/gsd-verify-work`) misleading — a fresh `pytest engine/tests/test_daily_engine.py --run-integration` after "closing" this phase would still show failures unrelated to what was fixed, which is exactly the kind of unexplained-red-test situation Phase 9's deferred-items.md already flagged once.

3. **Is there a real production matured prediction to validate LEDGER-05 against, or is integration-test-live the ceiling for this phase?**
   - What we know: `ledger/predictions.jsonl` currently holds exactly three rows (BBCA, CBDK, BBRI), none matured (earliest `matures_at` 2026-12-19).
   - What's unclear: whether ROADMAP.md's success criterion 4 ("reflects a real graded row after a live run") anticipated this timing gap, or expected the operator to manually backdate/seed an additional short-horizon test prediction into the real repo to exercise the path end-to-end in production (similar to how LEDGER-01 required "honestly backdated" rows for existing positions).
   - Recommendation: treat the phase's live-run verification as the integration-test suite against the real Postgres schema and a scratch git repo (already the existing pattern, already proven to exercise the real code paths end-to-end) rather than blocking on an actual production grading event three months out. If the operator wants a production proof-of-life sooner, that would require deliberately adding a short-horizon synthetic prediction to the real ledger — a product decision outside this research's scope, and one with real consequences (REQUIREMENTS.md LEDGER-01/02 imply every ledger row should correspond to a real, honestly-made prediction, not a synthetic one).

## Sources

### Primary (HIGH confidence — direct source reads and live test execution in this session)
- `scripts/daily_engine.py` — full read of the grading step (lines 813-828), `_persist_run_log` (lines 375-441), `_commit_brief` (lines 902-962), `step()` (lines 650-655)
- `engine/journal/cas.py` — full read: `journal_lock`, `write_with_cas`, `cas_check`, `read_cas_token`
- `engine/ledger/store.py` — full read: `write_graded_fields`, `append_prediction`, `read_predictions`
- `engine/ledger/grading.py` — full read: `grade_matured`, `find_matured`, `_index_close_on_or_before`, `MAX_PRICE_LOOKBACK_DAYS`
- `engine/ledger/run_log_store.py` — full read: `upsert_run_row`
- `engine/schema/run_log.py` — full read: `RunLogRow` field list
- `engine/etl/calendar.py` — full read: `is_trading_day`, `loaded_range`
- `infra/schema.sql` — `trading_days` view definition
- `mcp_servers/idx_journal/tools/writes.py` — full read: `commit_decision` (lines 848-934)
- `engine/tests/test_daily_engine.py` — full read of fixtures (`daily_repo`, `_calendar_dates`, `_seed_index_daily`, `_prediction_row`) and all four failing tests plus two passing neighbors
- `engine/tests/test_journal_lock_retrofit.py` — full read (all 7 existing lock-proof tests, used as the template for the new JRNL-02 test)
- `engine/tests/test_phase8_coverage.py` (lines 117-148) — the static invariant that will need updating
- `.planning/phases/08-mcp-services-idx-data-idx-journal/08-10-SUMMARY.md` — full read; confirms `_persist_run_log`'s lock retrofit is already done and confirms the `before+1`→`before+2` correction precedent already applied once in a sibling file
- `.planning/phases/09-analysis-pipeline/deferred-items.md` — full read; the original (partially incorrect) hypothesis this research supersedes
- `.github/workflows/ci.yml` (lines 219-289) — confirms `daily-engine` job has no failure tolerance
- **Live test execution, this session:** `uv run pytest engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit engine/tests/test_daily_engine.py::test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit engine/tests/test_daily_engine.py::test_non_trading_date_is_a_clean_skip --run-integration -q` against `postgresql://idx:devpassword123@127.0.0.1:5433/idx_test` (real docker container `idx-postgres`, confirmed healthy) — captured full tracebacks for all four, then re-ran `test_quiet_day...` and `test_non_trading_date...` each completely alone to rule out cross-test pollution (both reproduced identically in isolation).
- **Live inspection, this session:** `ledger/predictions.jsonl` read directly to confirm no real matured prediction currently exists.

### Secondary / Tertiary
None used — this phase required no external documentation, no library research, and no web search. Every claim traces to a primary source above.

## Metadata

**Confidence breakdown:**
- JRNL-02 gap location and fix pattern: HIGH — read directly, fix pattern is an exact mirror of two already-shipped, already-tested precedents in the same file.
- LEDGER-04 root cause: HIGH — reproduced live, traced to an exact line-level cause (`made_at` vs. fixture seed window vs. `MAX_PRICE_LOOKBACK_DAYS`), confirmed the production code path is correct per its own documented contract.
- OPS-03 root cause: HIGH — reproduced live in full isolation (ruling out the deferred-items.md's test-pollution hypothesis), traced to an exact field-level cause (`RunLogRow`'s three wall-clock fields).
- OPS-03 *fix direction* (Open Question 1) and phase-scope questions (Open Questions 2-3): MEDIUM — these are product/scope decisions, not technical facts; the research identifies the tradeoff precisely but cannot verify which choice the operator wants.

**Research date:** 2026-09-10
**Valid until:** This is a bug-diagnosis research document tied to the exact current state of the code (commit at time of research, roughly `0e50970` per git log). It goes stale the moment any of the five files under investigation are edited by a different, unrelated change — re-verify line numbers before executing if significant time or other work has passed since this was written.
