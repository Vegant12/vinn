---
phase: quick-260909-ubs
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scripts/daily_engine.py
  - engine/tests/test_daily_engine_idempotent.py
  - launchd/com.idxresearch.dailyengine.plist
  - RUNBOOK.md
  - .github/workflows/daily-watchdog.yml
  - engine/checks/watchdog_logic.py
autonomous: true
requirements: [OPS-01, OPS-03, OPS-04, DELIV-01]
user_setup: []

must_haves:
  truths:
    - "A repeat same-day invocation on a date whose run_log row is already OK exits before any network call, recomputation, commit or notification"
    - "A repeat same-day invocation on a date whose row is SKIPPED/PARTIAL/FAILED still runs in full -- that retry IS the self-heal the fallback fire exists to provide"
    - "The guard does not change behaviour for a --start/--end backfill range, a --dry-run, or a historical single date"
    - "The installed launchd agent fires twice every weekday, 20:00 and 22:00 local time -- ten calendar-interval entries total"
    - "The plist header explains the 2026-09-09 observation and states that the second fire is a safety-net retry made safe by a named idempotency mechanism, not a duplicate run"
    - "The OPS-04 watchdog cutoff sits after the LATER fire, so it cannot raise a false absence alert on a day the 20:00 fire skipped and the 22:00 fire succeeded"
    - "RUNBOOK names both fire times and their roles, records the third chart-timing observation, and states the between-fires sleep risk plainly rather than implying coverage that does not exist"
  artifacts:
    - path: "scripts/daily_engine.py"
      provides: "run_date early-exit guard for an already-OK date, its narrow resolver, and the --force override"
      contains: "skip_if_complete"
    - path: "engine/tests/test_daily_engine_idempotent.py"
      provides: "Tests proving the guard blocks an OK re-run and does NOT block a SKIPPED re-run"
      contains: "skip_if_complete"
    - path: "launchd/com.idxresearch.dailyengine.plist"
      provides: "Ten StartCalendarInterval entries: weekdays 1-5 at Hour=20 and at Hour=22"
      contains: "<integer>22</integer>"
    - path: ".github/workflows/daily-watchdog.yml"
      provides: "Watchdog cutoff realigned to 80 minutes after the LATER (22:00 WIB) fire"
      contains: "20 16 * * 1-5"
    - path: "RUNBOOK.md"
      provides: "Two-fire scheduling procedure, third chart-timing data point, residual sleep-gap risk"
      contains: "22:00"
  key_links:
    - from: "launchd/com.idxresearch.dailyengine.plist"
      to: "~/Library/LaunchAgents/com.idxresearch.dailyengine.plist"
      via: "RUNBOOK three-token sed + launchctl bootout/bootstrap"
      pattern: "launchctl bootstrap gui"
    - from: "launchd 22:00 fallback fire"
      to: "scripts/daily_engine.py::run_date early-exit guard"
      via: "the second fire is only safe because the guard exists -- without it the fire re-notifies and re-commits"
      pattern: "skip_if_complete"
    - from: ".github/workflows/daily-watchdog.yml"
      to: "engine/checks/watchdog_logic.py"
      via: "cron cutoff must fall AFTER the LATEST fire, else watchdog_decision finds no row for today"
      pattern: "cron: \"20 16 \\* \\* 1-5\""
---

<objective>
Add a second launchd fire at 22:00 WIB alongside the existing 20:00 WIB fire, so a late-publishing
IHSG chart self-heals within the same evening instead of requiring the schedule time to be guessed
correctly on the first try — and add the early-exit guard that makes a second same-day invocation
safe.

Purpose: on 2026-09-09 the real 20:00 WIB fire correctly recorded SKIPPED (`index_daily` had no row
for the day — `helper/GetIndexChart` had not published), but the chart WAS available by ~21:47 WIB
when checked manually. The publish window sits somewhere in 20:00–21:47, later than the 20:00
estimate the previous quick task landed on. This is the third real chart-timing observation (17:15
twice on 2026-09-02/03, 20:00 once on 2026-09-09), all showing the same-day chart unavailable at
whatever fixed hour was chosen. Guessing a fourth fixed time repeats the same failure mode; firing
twice does not.

Output: a `run_date` guard that makes a repeat same-day invocation a no-op on an already-OK day, a
plist with ten calendar intervals, a watchdog cutoff moved behind the later fire, RUNBOOK updated
for both fire times and the residual risks, and the live agent reinstalled and verified.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@CLAUDE.md

@scripts/daily_engine.py
@launchd/com.idxresearch.dailyengine.plist
@RUNBOOK.md
@.github/workflows/daily-watchdog.yml
@engine/checks/watchdog_logic.py
@scripts/run_daily.sh
@engine/tests/test_daily_engine_idempotent.py

<facts_established_during_planning>
Every claim below was read out of the code at plan time. Nothing here is assumed.

**1. There is NO already-done guard in `run_date`. A second same-day fire on an already-OK day
would re-notify and re-commit. The guard must be built; this is not a pure schedule change.**

`scripts/daily_engine.py::run_date` (lines 607–983) was read end to end. Its only early exits are:
`dry_run` (line 830), the calendar gate (lines 709–740), and `_commit_brief`'s
`git diff --cached --quiet` (lines 877–881). Nothing anywhere reads `ledger/run_log.jsonl` to ask
"has this date already completed?" before doing work. The chain from `step("triggers", ...)`
(line 749) onward — risk (753), grading (760), `_llm_analysis_step` (786), `load_brief_inputs`
(802), brief write (847–850), commit (907), run-log (929), push (948), notify (956) — runs
unconditionally on every invocation for a trading day.

Consequences of a second fire on a day the first fire already completed OK, each verified:

- **Second brief commit, not a no-op.** `engine/brief/render.py:67` emits
  `generated_at: {inputs.generated_at.isoformat(timespec='seconds')}` into the brief frontmatter,
  and `run_date` resolves that from `dt.datetime.now(JAKARTA_TZ)` at line 647 when no explicit
  `generated_at` is passed — which is the production path, since `run_daily.sh` passes none. Two
  fires two hours apart therefore write byte-different files, `git diff --cached --quiet` at line
  877 returns non-zero, and a SECOND `brief(BRIEF-01): <date> ...` commit lands for the same date.
  `engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit` (line 433)
  passes only because its two calls land inside the same wall-clock second; it does not protect a
  two-hour-later re-fire.
- **Second notification — a DELIV-01 violation.** `run_date` calls `notify_daily.main` at lines
  956–962 with no condition other than the `notify` flag, and
  `engine/tests/test_daily_engine_idempotent.py::test_notify_fires_by_default` (line 309) asserts
  exactly that. `scripts/notify_daily.py::compose` (lines 66–106) returns `None` **only** for
  `row.status == "SKIPPED"`; an OK/quiet or ACTION row re-composes and re-fires the banner.
  DELIV-01 is "exactly one notification per day, not one per trigger" — two banners for one day
  breaks it.
- **Worse: the second banner's Acknowledge button would raise.**
  `engine/ledger/run_log_store.py::write_ack` (lines 123–125) raises when `row.ack_at is not None`
  ("re-acknowledging would ..."), and `upsert_run_row` (lines 67–82) carries `ack_at` forward across
  the re-run. An operator who acknowledged the 20:00 banner and then clicked Acknowledge on the
  22:00 banner would hit that raise.
- **Real token spend, twice.** `_llm_analysis_step` (lines 526–604) re-dispatches whenever the
  re-run's trigger evaluation fires anything unmuted; its PIPE-01 gate is "no unmuted triggers",
  not "already analysed today".
- Safe by comparison, and therefore NOT the reason the guard is needed: `brief_path_for`'s docstring
  (lines 301–304) confirms the brief file is overwritten rather than duplicated, and
  `upsert_run_row` replaces the row in place rather than appending a second one.

Therefore situation (3) from the task brief holds: **the guard is genuinely required before a second
fire time can safely be added.** Task 1 builds it. It is not speculative.

**2. `engine/checks/watchdog_logic.py` needs NO logic change — confirmed by reading it, not
assumed.** `watchdog_decision` (line 22) selects `next(r for r in rows if r.date == today)` and
delegates to `alert_reasons`; `today_wib` (line 28) resolves the WIB calendar date from the clock.
No hour is hardcoded anywhere in the module. The only schedule-dependent text is the docstring at
lines 30–31 naming "the 21:20 WIB cutoff ... 14:20 UTC", which is prose and must be updated to stay
truthful. `engine/checks/alert_gate.py:13` shows `ALERT_STATUSES = ("PARTIAL", "FAILED")` — a
SKIPPED row does not alert, which is why the 2026-09-09 skip was silent.

**3. `caffeinate` coverage: each fire is independently covered, but there IS a sleep gap BETWEEN
them — confirmed by reading `scripts/run_daily.sh`, not assumed.** Line 29 is
`exec /usr/bin/caffeinate -s "$REPO_ROOT/.venv/bin/python" .../daily_engine.py --date "$TODAY"`.
`caffeinate -s` wraps one child process and dies with it. The two launchd fires are two independent
`ProgramArguments` invocations, so each gets its own `caffeinate -s` for its own duration — there is
no shared-coverage assumption to break, and no "the first run's caffeinate must survive to the
second" risk. **But** nothing holds the Mac awake between the end of the 20:00 run (seconds later on
a SKIPPED day) and 22:00, and `pmset repeat` allows exactly one system-wide repeating pair, so a
second 21:55 wake cannot be added alongside the existing 19:55 one. If the Mac idle-sleeps in that
window, launchd defers the 22:00 fire to the next wake — 19:55 the following day, by which point
`run_daily.sh` computes a different `$TODAY`. This is a real residual risk, it is not closable
within this task's scope, and RUNBOOK must say so plainly (Task 2, item D3).

**4. Live state at plan time.** `~/Library/LaunchAgents/com.idxresearch.dailyengine.plist` is
installed and loaded (`state = not running`, i.e. idle) with exactly five intervals at
Hour=20/Minute=0 for Weekdays 1–5 — so a `bootout` before `bootstrap` is required. `pmset -g sched`
reports `wakepoweron at 7:55PM weekdays only`, i.e. the operator DID run the previous task's
`sudo pmset repeat wakeorpoweron MTWRF 19:55:00`; that command does not change and must not be
re-run. `ledger/run_log.jsonl`'s last row is
`{"date":"2026-09-09","started_at":"2026-09-09T20:00:08.752569+07:00",...,"status":"SKIPPED",...}`
— the fire was on time and the skip was correct.
</facts_established_during_planning>

<scope_boundaries>
**DO NOT TOUCH** (explicit operator instruction):
- `engine/etl/ihsg.py`
- `.pre-commit-config.yaml`
- Any other ETL or compute module's logic.

**DO NOT TOUCH — named in the brief as deliberately-preserved behaviour:**
- `_data_step_adjust` / `_data_step_indicators`' `skip_if_done=False` arguments
  (`scripts/daily_engine.py` lines 227 and 250). Plan 11-01 chose that re-run-every-time behaviour
  deliberately for self-healing, and the new guard prevents even reaching that code on an already-OK
  day. Leave both exactly as they are.
- `sudo pmset repeat wakeorpoweron MTWRF 19:55:00` — the wake stays five minutes before the
  EARLIEST fire and is already installed. Do not change it, do not re-run it.

**DO NOT REWRITE — historical records, not stale references:**
- The plist header's 2026-09-02 PATH-bug paragraph, including
  `17:15:08 against a 17:15:00 target -- the scheduler was fine, only its commit failed`.
- `.planning/research/*`, `.planning/phases/*`, `.planning/quick/*` — dated artifacts.
- `IDX_RESEARCH_BLUEPRINT.md`, `CLAUDE.md`, and `.planning/PROJECT.md`'s Vercel-rejection rationale.
  If `PROJECT.md`'s live M-scope checklist line names a single fire time it MAY be updated to name
  both; nothing else in that file changes.
</scope_boundaries>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Early-exit guard so a repeat same-day run on an already-OK date is a true no-op</name>
  <files>scripts/daily_engine.py, engine/tests/test_daily_engine_idempotent.py</files>
  <behavior>
    - `_resolve_skip_if_complete(False, dates=[today], dry_run=False, today=today)` is True
    - `_resolve_skip_if_complete(True, dates=[today], dry_run=False, today=today)` is False (explicit operator override)
    - `_resolve_skip_if_complete(False, dates=[today], dry_run=True, today=today)` is False
    - `_resolve_skip_if_complete(False, dates=[d1, d2], dry_run=False, today=today)` is False (backfill range)
    - `_resolve_skip_if_complete(False, dates=[yesterday], dry_run=False, today=today)` is False (historical re-run)
    - `run_date(..., skip_if_complete=True)` on a date whose run_log row is `status="OK"`: returns
      `skipped=True` with a skip_reason naming the already-complete run; makes NO commit; calls NO
      notifier; leaves the existing run_log row byte-identical (same `started_at`); never reaches
      the ihsg top-up
    - `run_date(..., skip_if_complete=True)` on a date whose row is `status="SKIPPED"` runs in full
      (commits, notifies) — that retry IS the self-heal
    - same for a `PARTIAL` row and a `FAILED` row
    - `run_date(...)` with the default `skip_if_complete=False` behaves exactly as today on an OK
      row, so every pre-existing test in both daily-engine test modules stays green, unchanged
  </behavior>
  <action>
Build the guard that `<facts_established_during_planning>` item 1 proved is needed. Keep it narrow —
it is a scheduling-shape guard, not a new idempotency layer, and it must be impossible for it to
change any existing caller's behaviour by default.

**A. `_resolve_skip_if_complete` — a new module-level resolver**, placed immediately after the
existing `_resolve_ingest` (lines 1021–1038) and written to mirror it in shape, docstring style and
argument order:

```python
def _resolve_skip_if_complete(
    force: bool, *, dates: Sequence[dt.date], dry_run: bool, today: dt.date
) -> bool:
```

Returns `not force and not dry_run and len(dates) == 1 and dates[0] == today`. Its docstring must
say why each clause exists:
  - a `--start/--end` backfill must never be short-circuited per-date;
  - `--dry-run` writes nothing and costs nothing, so there is nothing to protect;
  - a historical single date is RUNBOOK's own documented manual-repair path and must keep working;
  - `--force` is the explicit escape hatch for deliberately re-running today.

**B. A `--force` flag** on `_parse_args`, near `--ingest`, `action="store_true"`, help: "re-run a
date even if its ledger/run_log.jsonl row is already OK (defeats the same-day repeat-fire guard)".

**C. `main()` wiring.** Next to the existing `ingest = _resolve_ingest(...)` call (lines 1075–1080),
add:

```python
skip_if_complete = _resolve_skip_if_complete(
    args.force, dates=dates, dry_run=args.dry_run,
    today=dt.datetime.now(JAKARTA_TZ).date(),
)
```

and pass it into the `run_date(...)` call at line 1084. Resolve it independently of `ingest` — do
not reuse the `ingest` boolean. `--no-ingest` on today should still get the guard, and the two flags
answer different questions.

**D. The guard itself, in `run_date`.** New keyword-only parameter `skip_if_complete: bool = False`;
defaulting to False is what keeps every existing test and caller unchanged. Place the check
**immediately after `resolved_generated_at` is set (line 647) and BEFORE the `if ingest:` ihsg
pre-gate block (line 653)** — an already-complete day must make no network call at all, and
`_data_step_ihsg` is the first thing that would.

```python
if skip_if_complete:
    try:
        existing = next(
            (r for r in read_run_log(repo_root / RUN_LOG_PATH) if r.date == day), None
        )
    except Exception:  # noqa: BLE001 -- fail OPEN, see comment
        existing = None
    if existing is not None and existing.status == "OK":
        return _empty_outcome(day, skip_reason=..., skipped=True)
```

Four things this must get exactly right. Put the reasons in a block comment above the guard, in this
file's existing evidence-citing voice:

  1. **It returns `_empty_outcome(...)` and writes NOTHING.** Calling `_persist_run_log` here would
     upsert a SKIPPED row over the day's real OK row, destroying the very record the guard just read
     — and OPS-04's watchdog reads exactly that field off the remote.
  2. **`status == "OK"` only.** SKIPPED, PARTIAL and FAILED all fall through and re-run. That retry
     is the entire point of the 22:00 fallback: 2026-09-09's row is SKIPPED, and a second fire that
     refused to retry it would deliver nothing.
  3. **It fails OPEN on an unreadable log.** If `read_run_log` raises, proceed with the full run
     rather than skipping the day. `engine/checks/watchdog_logic.py` (lines 49–52) already fails
     CLOSED on a corrupt log and alerts; a guard that ALSO refused to run would turn one alert into
     a missing brief. Print the reason to stderr; do NOT append to `errors` — that would flip an
     otherwise-clean day to PARTIAL and double-alert.
  4. **The skip_reason must be diagnosable.** Include the date, that this was the repeat same-day
     fire, the existing row's status and its `started_at`, e.g.
     `f"{day.isoformat()} already completed OK at {existing.started_at.isoformat(timespec='seconds')} -- repeat same-day run exited before any work (use --force to re-run)"`.
     `main`'s `_summarize` prints this straight into the launchd log, which is where the operator
     will read it.

Add a short paragraph on `skip_if_complete` to `run_date`'s docstring, matching how `notify=False`
and `ingest=True` are already documented there. `read_run_log` and `RUN_LOG_PATH` are already
imported at line 79 — add no imports.

**E. Tests** — extend `engine/tests/test_daily_engine_idempotent.py`, which already has the
fully-stubbed harness this needs (the `patched` fixture at line 86, `repo` at line 118, the
`_stub_settings_env` autouse fixture, and the module-loading trick that binds `de`). Do not create a
new test module, and do not touch `engine/tests/test_daily_engine.py` — its tests are
`@pytest.mark.integration` and need live Postgres.

Cover every bullet in `<behavior>`:
  - Seed the OK row by calling `de.run_date(object(), day=DAY, repo_root=repo)` once (the existing
    `test_ok_run_writes_one_run_log_row` at line 124 proves this yields an OK row), snapshot
    `read_run_log(...)` and the git log, then call again with `skip_if_complete=True` and assert
    nothing moved — same row count, same `started_at`, same commit count.
  - Assert the notifier is NOT called on the guarded re-run, using the same
    `monkeypatch.setattr(de.notify_daily, "main", ...)` spy shape as `test_notify_fires_by_default`
    (line 309).
  - Assert ihsg is never reached: `monkeypatch.setattr(de, "_data_step_ihsg", <spy>)`, call with
    `skip_if_complete=True, ingest=True`, assert the spy recorded nothing.
  - For the non-OK cases, seed the row directly via `upsert_run_row` with a `RunLogRow` whose
    `status` is SKIPPED / PARTIAL / FAILED, then assert the run proceeds — the notifier spy IS
    called.
  - Pure unit tests for `_resolve_skip_if_complete` covering all five rows in `<behavior>`.
  </action>
  <verify>
    <automated>cd "$REPO_ROOT" && uv run pytest engine/tests/test_daily_engine_idempotent.py -q 2>&1 | tail -5</automated>
    <automated>cd "$REPO_ROOT" && uv run pytest engine/tests/ -q -m "not integration" 2>&1 | tail -5</automated>
    <automated>cd "$REPO_ROOT" && uv run python -c "
import importlib.util, sys, inspect, datetime as dt
spec = importlib.util.spec_from_file_location('de', 'scripts/daily_engine.py')
de = importlib.util.module_from_spec(spec); sys.modules['de'] = de; spec.loader.exec_module(de)
t = dt.date(2026, 9, 9); y = dt.date(2026, 9, 8)
assert de._resolve_skip_if_complete(False, dates=[t], dry_run=False, today=t) is True
assert de._resolve_skip_if_complete(True,  dates=[t], dry_run=False, today=t) is False
assert de._resolve_skip_if_complete(False, dates=[t], dry_run=True,  today=t) is False
assert de._resolve_skip_if_complete(False, dates=[y, t], dry_run=False, today=t) is False
assert de._resolve_skip_if_complete(False, dates=[y], dry_run=False, today=t) is False
assert inspect.signature(de.run_date).parameters['skip_if_complete'].default is False
print('resolver ok; guard defaults OFF')"</automated>
    <automated>cd "$REPO_ROOT" && uv run python scripts/daily_engine.py --help | grep -q -- "--force" && echo "--force flag present"</automated>
    <automated>cd "$REPO_ROOT" && test $(grep -c "skip_if_done=False" scripts/daily_engine.py) -eq 2 && echo "adjust/indicators skip_if_done=False untouched"</automated>
    <automated>cd "$REPO_ROOT" && uv run ruff check scripts/daily_engine.py engine/tests/test_daily_engine_idempotent.py && uv run mypy engine/ 2>&1 | tail -3</automated>
  </verify>
  <done>
`run_date` gains a `skip_if_complete: bool = False` keyword-only parameter whose guard sits before
the ihsg pre-gate, returns `_empty_outcome` without writing, triggers only on `status == "OK"`,
fails open on an unreadable log, and carries a diagnosable skip_reason. `_resolve_skip_if_complete`
and `--force` exist and are wired into `main`. Tests prove: an OK re-run makes no commit, sends no
notification and never reaches ihsg; a SKIPPED/PARTIAL/FAILED re-run still runs in full; default-off
behaviour is unchanged. Every pre-existing non-integration test is green. `skip_if_done=False` on
`_data_step_adjust`/`_data_step_indicators` is untouched.
  </done>
</task>

<task type="auto">
  <name>Task 2: Add the 22:00 fallback interval and realign the plist header, watchdog and RUNBOOK</name>
  <files>launchd/com.idxresearch.dailyengine.plist, .github/workflows/daily-watchdog.yml, engine/checks/watchdog_logic.py, RUNBOOK.md</files>
  <action>
Surgical edits. Keep every existing explanation intact — add the new fire and the new findings; do
not rewrite or reflow unrelated prose.

**A. `launchd/com.idxresearch.dailyengine.plist`.**

1. **`StartCalendarInterval`** — keep the five existing `Hour=20/Minute=0` dicts exactly as they are
   and APPEND five more: Weekday 1 through 5, `Hour=22`, `Minute=0`. Ten dicts total. Keep the
   `Minute` key present with an explicit `<integer>0</integer>` on every new dict — an omitted
   `Minute` means "every minute of that hour" to launchd, which would fire the job 60 times. Change
   nothing else: not `ProgramArguments`, not `EnvironmentVariables`, not the log paths, not
   `ProcessType`, not `RunAtLoad`.

2. **Header comment** — replace the existing "20:00 WIB is a PROVISIONAL FIRST EMPIRICAL
   ESTIMATE ..." paragraph (it ends "... must move with it.") with a paragraph in the same plain,
   evidence-citing voice stating:
   - Hour/Minute are system local time; launchd has no timezone key; 20:00 and 22:00 here mean WIB
     only if this Mac's timezone is Asia/Jakarta; convert otherwise. See RUNBOOK.md.
   - The job now fires TWICE per weekday: **20:00 is the primary fire, 22:00 is the fallback.**
   - Why a second fire replaced guessing a fourth fixed time: three real chart-timing observations,
     each showing the same-day chart unpublished at whatever hour was chosen — 2026-09-02 and
     2026-09-03 at 17:15 WIB (IHSG closed 6595.776 and 6667.891; data present by ~09:26 WIB the next
     morning), and **2026-09-09 at 20:00 WIB, where the fire correctly recorded SKIPPED but the
     chart WAS available by ~21:47 WIB on manual check — putting the publish window somewhere in
     20:00–21:47 WIB.** Two fires cover a window; one fixed time only covers a guess.
   - **The 22:00 fire is a safety-net retry, not a duplicate run**, and precisely why it is safe:
     `scripts/daily_engine.py::run_date`'s `skip_if_complete` guard (added by this same task) exits
     immediately — before any network call, recomputation, commit or notification — when the date's
     `ledger/run_log.jsonl` row is already `OK`. It deliberately does NOT skip a `SKIPPED`,
     `PARTIAL` or `FAILED` row, because retrying those is exactly what the fallback exists for.
   - Whenever either fire time changes, `.github/workflows/daily-watchdog.yml`'s cron must move
     behind the LATER one, and RUNBOOK's `pmset repeat` wake stays five minutes before the EARLIER
     one.

   **Leave the 2026-09-02 PATH-bug paragraph untouched**, including its
   `17:15:08 against a 17:15:00 target` sentence.

**B. `.github/workflows/daily-watchdog.yml`.** The cutoff must sit behind the LATER fire — at 21:20
WIB it would now run 40 minutes before the 22:00 fallback and fail OPS-04 on exactly the days this
change exists to rescue (20:00 skipped, 22:00 would have succeeded).
  - `cron: "20 14 * * 1-5"` → `cron: "20 16 * * 1-5"`.
  - Comment: `21:20 WIB (UTC+7) == 14:20 UTC` → `23:20 WIB (UTC+7) == 16:20 UTC`, and
    `80 minutes after the 20:00 WIB launchd trigger` → `80 minutes after the 22:00 WIB fallback
    launchd trigger (the later of the two daily fires)`. Keep the off-the-hour-boundary reasoning
    and the `07-RESEARCH.md Pitfall 4` citation verbatim. Keep the existing "this cutoff must move
    whenever the launchd fire time moves" sentence, extended to say it tracks the LATEST fire.

**C. `engine/checks/watchdog_logic.py`.** Docstring prose only — **no logic change; confirmed
necessary and sufficient in `<facts_established_during_planning>` item 2.** In `today_wib` (lines
28–32): `at the 21:20 WIB cutoff that is 14:20 UTC on the SAME date` → `at the 23:20 WIB cutoff that
is 16:20 UTC on the SAME date`. The "SAME date" claim still holds. Touch nothing else in the file.

**D. `RUNBOOK.md`.**
  1. **Phase 7 step 1** (line ~691): `convert 20:00 WIB into local wall-clock time and change the
     plist's five Hour/Minute pairs` → convert **both 20:00 and 22:00 WIB** and change the plist's
     **ten** Hour/Minute pairs.
  2. **Phase 7 step 3's provisional-estimate note** (lines ~707–713): replace the "20:00 WIB is a
     provisional first estimate ... may need to move later still (21:00/22:00)" framing with the
     two-fire description — **20:00 is the primary fire, 22:00 the fallback**; the fallback was
     added rather than moving a single time a third time, because three observations (2026-09-02,
     2026-09-03, 2026-09-09) have each shown the chart unpublished at whatever fixed hour was
     chosen. State that the second fire is safe because `run_date`'s `skip_if_complete` guard exits
     before any work on a date already recorded `OK`, and that it still retries a
     `SKIPPED`/`PARTIAL`/`FAILED` date. Keep the existing statement that `sudo pmset` is interactive
     and cannot be run by automation. **Correct the wake-time rule to read: five minutes before the
     EARLIEST fire — `MTWRF 19:55:00`, unchanged.** Do not change the
     `sudo pmset repeat wakeorpoweron MTWRF 19:55:00` command in the install block (line ~723).
  3. **Phase 7 step 4, the "Named risk — the Mac must be awake" bullets** (lines ~754–764): keep all
     three existing bullets and add the finding from `<facts_established_during_planning>` item 3,
     plainly:
     - the two fires are two independent launchd invocations, so each gets its own `caffeinate -s`
       for its own duration — there is no coverage gap *within* either run;
     - but nothing holds the Mac awake *between* them, and `pmset repeat` allows exactly one
       system-wide repeating pair, so a second 21:55 wake cannot be added alongside 19:55;
     - if the Mac idle-sleeps after the 20:00 run finishes, launchd defers the 22:00 fire to the
       next wake — 19:55 the following day, by which point `run_daily.sh` computes a different
       `$TODAY`, so the fallback silently does not happen;
     - the operator-side mitigation is to keep the Mac awake (mains power, automatic sleep disabled)
       from 19:55 through 22:00; OPS-04 catches the absence either way. **Do not soften this into
       "should be fine".**
  4. **`### Known limits (Phase 7)` table**: line ~807, `The 21:20 WIB cutoff absorbs this` →
     `The 23:20 WIB cutoff absorbs this`; and extend the `pmset repeat allows one system-wide pair`
     row (line ~806) with the between-fires sleep gap from item 3.
  5. **`### Known limits (Phase 11)`, the "A late IHSG chart publication looks like a market
     holiday" bullet** (lines ~468–480): keep the two-night 17:15 evidence intact and extend it with
     the **third** data point — on 2026-09-09 the 20:00 WIB fire also recorded SKIPPED
     (`ledger/run_log.jsonl` row `started_at: 2026-09-09T20:00:08.752569+07:00`,
     `status: SKIPPED`), yet the chart WAS available by ~21:47 WIB on manual check, putting the
     observed publish window at **20:00–21:47 WIB**. Replace the "may need to move later still
     (21:00/22:00)" sentence with the mitigation actually taken: a **second fire at 22:00 WIB**, made
     safe by `run_date`'s `skip_if_complete` guard. Keep the closing operational advice (a SKIPPED
     row does not alert under OPS-06, so check `reports/status.md` if briefs stop appearing on days
     the market was open).
  6. **Phase 11 catch-up preamble** (line ~410): `the unattended 20:00 job` → wording naming both
     fires, e.g. `the unattended 20:00/22:00 job`.
  7. **The OPS-04 troubleshooting row** (line ~785), which tells the operator to `Re-run manually
     with uv run python scripts/daily_engine.py --date <date>`: add that for **today's** date a
     completed-OK run is now short-circuited by the `skip_if_complete` guard and `--force` re-runs it
     anyway. A past date is unaffected.
  8. Run `grep -n "17:15" RUNBOOK.md` to confirm the previous quick task left none. If any survive,
     report them in the SUMMARY rather than silently rewriting prose outside this scope.
  </action>
  <verify>
    <automated>cd "$REPO_ROOT" && uv run python -c "
import plistlib
d = plistlib.load(open('launchd/com.idxresearch.dailyengine.plist','rb'))
s = d['StartCalendarInterval']
assert len(s) == 10, (len(s), s)
got = sorted((x['Weekday'], x['Hour'], x['Minute']) for x in s)
want = sorted([(w, h, 0) for w in (1,2,3,4,5) for h in (20,22)])
assert got == want, got
assert d['ProgramArguments'][0] == '/bin/sh'
assert '__UV_BIN_DIR__' in d['EnvironmentVariables']['PATH']
assert '__REPO_ROOT__' in d['WorkingDirectory']
print('plist ok: 10 intervals, weekdays 1-5 at 20:00 and 22:00, tokens intact')"</automated>
    <automated>cd "$REPO_ROOT" && test $(grep -c '17:15:08 against a 17:15:00 target' launchd/com.idxresearch.dailyengine.plist) -eq 1 && echo "historical PATH-bug record preserved"</automated>
    <automated>cd "$REPO_ROOT" && grep -q '21:47' launchd/com.idxresearch.dailyengine.plist && grep -q 'skip_if_complete' launchd/com.idxresearch.dailyengine.plist && echo "plist header cites the 2026-09-09 observation and the guard"</automated>
    <automated>cd "$REPO_ROOT" && uv run python -c "
from ruamel.yaml import YAML
d = YAML(typ='safe').load(open('.github/workflows/daily-watchdog.yml'))
assert d[True]['schedule'][0]['cron'] == '20 16 * * 1-5', d[True]['schedule']
assert d['permissions'] == {'contents': 'read'}, d['permissions']
assert 'engine.checks.watchdog_logic' in str(d['jobs']['check-heartbeat']['steps'])
print('watchdog cron ok: 20 16 * * 1-5 == 23:20 WIB, 80 min after the 22:00 fallback')"</automated>
    <automated>cd "$REPO_ROOT" && test $(grep -c "21:20\|14:20 UTC\|20 14 \* \*" RUNBOOK.md .github/workflows/daily-watchdog.yml engine/checks/watchdog_logic.py | awk -F: '{s+=$2} END {print s}') -eq 0 && echo "no stale 21:20/14:20 cutoff references remain"</automated>
    <automated>cd "$REPO_ROOT" && grep -q "23:20" RUNBOOK.md && grep -q "21:47" RUNBOOK.md && grep -q "skip_if_complete" RUNBOOK.md && grep -q -- "--force" RUNBOOK.md && grep -q "19:55:00" RUNBOOK.md && echo "runbook content ok"</automated>
    <automated>cd "$REPO_ROOT" && grep -n "17:15" RUNBOOK.md; test $(grep -c "17:15" RUNBOOK.md) -eq 0 && echo "no literal 17:15 remains in RUNBOOK (as expected after 260904-d60)"</automated>
    <automated>cd "$REPO_ROOT" && uv run pytest engine/tests/ -q -k "watchdog" 2>&1 | tail -5</automated>
  </verify>
  <done>
The versioned plist carries ten calendar intervals (weekdays 1-5 at Hour=20 and Hour=22, Minute=0
explicit on all ten) with the three install-time tokens intact, and a header that names the primary
and fallback fires, cites the 2026-09-09 20:00-SKIPPED / 21:47-available observation, and explains
that the second fire is safe because of the `skip_if_complete` guard. The watchdog cron reads
`20 16 * * 1-5` (23:20 WIB, still 80 minutes behind the latest fire and off the hour boundary) with
an updated comment; `watchdog_logic.py`'s docstring names 23:20 WIB / 16:20 UTC and its logic is
untouched. RUNBOOK describes both fire times and their roles, records the third chart-timing
observation and the 20:00-21:47 window, documents the `--force` escape hatch, states the
between-fires sleep gap as an unclosed risk, and leaves `MTWRF 19:55:00` unchanged.
  </done>
</task>

<task type="auto">
  <name>Task 3: Reinstall the live launchd agent and verify both fire times are loaded</name>
  <files>~/Library/LaunchAgents/com.idxresearch.dailyengine.plist (generated, not versioned)</files>
  <action>
Reinstall for real using RUNBOOK's own three-token install command. The agent is currently loaded
with only the five 20:00 intervals (verified at plan time), so it must be booted out first —
`bootstrap` over a loaded agent fails.

Run from the repo root. **Confirm `which uv` resolves before running the `sed`** — if it returns
nothing, `__UV_BIN_DIR__` substitutes to an empty string and produces a leading `:` in PATH, which
POSIX reads as "current directory". Abort and report rather than installing a broken PATH.

```bash
cd "$REPO_ROOT"
which uv                       # must print a path; abort if empty
launchctl bootout gui/$(id -u)/com.idxresearch.dailyengine
mkdir -p "$HOME/Library/Logs/idxresearch"
sed -e "s|__REPO_ROOT__|$(pwd)|g" \
    -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
    -e "s|__UV_BIN_DIR__|$(dirname "$(which uv)")|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
grep -A2 EnvironmentVariables ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl print gui/$(id -u)/com.idxresearch.dailyengine
```

`bootout` may print `Boot-out failed: 3: No such process` if the agent was already unloaded — benign,
continue. Any other bootout error, or any `bootstrap` error, is a real failure: report it and do not
claim the install succeeded.

**Do NOT run `sudo pmset`.** The wake schedule does not change (`pmset -g sched` already reports
`wakepoweron at 7:55PM weekdays only`, five minutes before the earliest fire). Run `pmset -g sched`
read-only and record its output in the SUMMARY as confirmation that no operator action is
outstanding this time.

**Do NOT `launchctl kickstart` the agent.** Today (2026-09-09) already has a SKIPPED row; a manual
kickstart would run the real pipeline against live IDX endpoints outside the intended schedule, and
this task's job is to install the schedule, not to exercise it. The 22:00 fire will exercise it on
its own — note in the SUMMARY that tonight's 22:00 fire is the first real test of both the fallback
and the guard, and that the expected outcome is either an OK row replacing the 20:00 SKIPPED row
(chart published) or a second SKIPPED row (chart still not published by 22:00).
  </action>
  <verify>
    <automated>test $(/usr/libexec/PlistBuddy -c "Print :StartCalendarInterval" ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist | grep -c "Hour = 20") -eq 5 && echo "installed: 5 entries at Hour=20"</automated>
    <automated>test $(/usr/libexec/PlistBuddy -c "Print :StartCalendarInterval" ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist | grep -c "Hour = 22") -eq 5 && echo "installed: 5 entries at Hour=22"</automated>
    <automated>test $(/usr/libexec/PlistBuddy -c "Print :StartCalendarInterval" ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist | grep -c "Minute = 0") -eq 10 && echo "all 10 entries carry an explicit Minute = 0"</automated>
    <automated>launchctl print gui/$(id -u)/com.idxresearch.dailyengine > /dev/null 2>&1 && echo "agent is loaded"</automated>
    <automated>test $(launchctl print gui/$(id -u)/com.idxresearch.dailyengine | grep -c '"Hour" => 20') -eq 5 && test $(launchctl print gui/$(id -u)/com.idxresearch.dailyengine | grep -c '"Hour" => 22') -eq 5 && echo "launchd reports 10 calendar intervals: 5 at Hour=20, 5 at Hour=22"</automated>
    <automated>grep -q "__" ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist && echo "FAIL: unsubstituted token remains" && exit 1 || echo "all three tokens substituted"</automated>
    <automated>pmset -g sched | grep -q "7:55PM" && echo "wake schedule unchanged at 19:55, five minutes before the earliest fire"</automated>
  </verify>
  <done>
`launchctl print gui/$(id -u)/com.idxresearch.dailyengine` shows the agent loaded with ten
`calendarinterval` descriptors — five reading `"Hour" => 20` and five reading `"Hour" => 22`, all
`"Minute" => 0`, across Weekdays 1-5. No `__TOKEN__` remains in the installed file and the
`EnvironmentVariables` PATH begins with a real uv directory. `pmset -g sched` still reports the
19:55 wake and no `sudo` command was run. The agent was NOT kickstarted.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| repo plist template → `~/Library/LaunchAgents/` | Install-time `sed` substitution crosses from versioned source into a live system agent |
| first fire's committed state → second fire's process | The 22:00 invocation reads state the 20:00 invocation wrote (`ledger/run_log.jsonl`) and decides whether to act on it |
| local launchd fires → GitHub Actions watchdog | Three independently-scheduled clocks that must stay ordered for OPS-04 to mean anything |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-ubs-01 | Spoofing (of operator intent) | `scripts/notify_daily.py` via a second `run_date` pass | mitigate | Without a guard the 22:00 fire re-composes and re-fires the day's banner (verified: `compose` returns None only for SKIPPED), and a click on the second banner hits `write_ack`'s re-acknowledge raise. Task 1's `skip_if_complete` guard exits before `notify` is reached on an already-OK day, preserving DELIV-01's one-notification-per-day contract; a test asserts the notifier spy is never called. |
| T-ubs-02 | Tampering | `reports/daily/<date>.md` + git history | mitigate | The brief's `generated_at` frontmatter differs between fires, so `git diff --cached --quiet` would not suppress a second `brief(BRIEF-01)` commit for the same date. The guard returns before the brief is rendered or staged; a test asserts commit count is unchanged. |
| T-ubs-03 | Denial of Service (self-inflicted) | `.github/workflows/daily-watchdog.yml` | mitigate | A cutoff at 21:20 WIB now precedes the 22:00 fallback, so it would fail OPS-04 on precisely the days the fallback rescues — daily alert fatigue destroying the dead-man's switch. Task 2 moves it to `20 16 * * 1-5` (23:20 WIB); the verify asserts the exact cron string. |
| T-ubs-04 | Denial of Service (budget) | `_llm_analysis_step` token spend | mitigate | A second fire on a day with fired triggers would re-dispatch analyst subprocesses and spend subscription tokens twice against the `IPS.md` monthly ceiling. The guard returns before the LLM step; the ihsg spy test also proves no network call is made at all. |
| T-ubs-05 | Denial of Service (missed run) | macOS idle sleep between 19:55 wake and the 22:00 fire | accept + document | `pmset repeat` allows exactly one system-wide repeating pair, so a second 21:55 wake cannot be added; `caffeinate -s` in `run_daily.sh` only covers each invocation's own duration. If the Mac sleeps after the 20:00 run, launchd defers the 22:00 fire to the next wake, when `$TODAY` has changed. Not closable in scope. Named explicitly in RUNBOOK Phase 7 step 4 and the Phase 7 known-limits table; OPS-04 detects the resulting absence. |
| T-ubs-06 | Repudiation | `ledger/run_log.jsonl` row for an already-OK day | mitigate | A naive guard that recorded its own skip would upsert a SKIPPED row over the day's real OK row and destroy the record OPS-04 reads off the remote. Task 1 mandates `_empty_outcome` with zero writes; a test asserts the existing row's `started_at` is byte-identical after the guarded re-run. |
| T-ubs-07 | Denial of Service (over-blocking) | the guard itself | mitigate | A guard that also skipped SKIPPED/PARTIAL/FAILED rows, or that failed closed on an unreadable log, would silently withhold briefs. Task 1 restricts the trigger to `status == "OK"`, fails OPEN on a read error, and adds `--force`; tests cover SKIPPED, PARTIAL and FAILED re-runs proceeding in full. |
| T-ubs-08 | Elevation of Privilege | install-time `sed` with an empty `__UV_BIN_DIR__` | mitigate | An empty substitution yields a leading `:` in PATH, which POSIX reads as the current working directory — a path-injection surface in a scheduled job. Task 3 requires `which uv` to resolve first, greps the installed file, and fails on any surviving `__` token. |
| T-ubs-09 | Tampering | installed plist `Minute` key | mitigate | An omitted `Minute` makes launchd fire every minute of hour 22. Tasks 2 and 3 both assert an explicit `Minute = 0` on all ten entries. |
</threat_model>

<verification>
1. `_resolve_skip_if_complete` returns True only for a single non-dry-run date equal to today with
   no `--force`; `run_date`'s `skip_if_complete` parameter defaults to False.
2. A guarded re-run on an OK date makes no commit, sends no notification, never reaches
   `_data_step_ihsg`, and leaves the run-log row byte-identical.
3. A guarded re-run on a SKIPPED, PARTIAL or FAILED date runs in full and notifies.
4. `uv run pytest engine/tests/ -q -m "not integration"` is green; `ruff` and `mypy engine/` clean.
5. The versioned plist parses with exactly ten intervals: weekdays 1-5 × {20:00, 22:00}, explicit
   `Minute = 0`, all three install tokens intact, and the 2026-09-02 historical sentence preserved
   exactly once.
6. The watchdog cron is `20 16 * * 1-5` (23:20 WIB), strictly after the 22:00 fire; zero `21:20` /
   `14:20 UTC` / `20 14 * *` strings survive in RUNBOOK, the workflow or `watchdog_logic.py`.
7. `watchdog_logic.py` has docstring-only changes — `watchdog_decision` and `today_wib` logic
   byte-identical apart from prose.
8. The installed agent reports ten calendar intervals via `launchctl print`, five at Hour 20 and
   five at Hour 22, with no unsubstituted token.
9. `pmset -g sched` still reads `wakepoweron at 7:55PM weekdays only`; no `sudo` was run.
10. `engine/etl/ihsg.py`, `.pre-commit-config.yaml` and the two `skip_if_done=False` arguments are
    untouched.
11. Pre-commit hooks pass on commit.
</verification>

<success_criteria>
- [ ] `run_date` has `skip_if_complete: bool = False`; the guard sits before the ihsg pre-gate,
      writes nothing, triggers only on `status == "OK"`, fails open, and names the reason
- [ ] `_resolve_skip_if_complete` and `--force` exist and are wired into `main`, resolved
      independently of `ingest`
- [ ] Tests prove: OK re-run is a total no-op (no commit, no notify, no ihsg, unchanged row);
      SKIPPED/PARTIAL/FAILED re-runs proceed; default-off behaviour unchanged
- [ ] Versioned plist has ten intervals: weekdays 1-5 at Hour=20 and Hour=22, explicit Minute=0
- [ ] Plist header names primary vs fallback, cites 2026-09-09 (SKIPPED at 20:00, chart available
      ~21:47, window 20:00-21:47), and states the guard is what makes the second fire safe
- [ ] Plist header's 2026-09-02 `17:15:08` observation preserved verbatim
- [ ] `daily-watchdog.yml` cron is `20 16 * * 1-5` with an updated, still-explained comment
- [ ] `watchdog_logic.py` docstring names 23:20 WIB / 16:20 UTC; no logic touched
- [ ] RUNBOOK: both fire times and roles; ten Hour/Minute pairs in the timezone note; third
      chart-timing data point in Known limits (Phase 11); 23:20 cutoff in Known limits (Phase 7);
      `--force` in the OPS-04 troubleshooting row
- [ ] RUNBOOK states the between-fires sleep gap plainly: independent caffeinate per invocation,
      but no wake coverage between 20:00 and 22:00 and only one `pmset repeat` pair available
- [ ] `sudo pmset repeat wakeorpoweron MTWRF 19:55:00` unchanged and NOT re-run
- [ ] `engine/etl/ihsg.py`, `.pre-commit-config.yaml`, `skip_if_done=False` untouched
- [ ] Live agent booted out, reinstalled, and verified at ten intervals; NOT kickstarted
- [ ] Test suite green; changes committed
</success_criteria>

<output>
After completion, create
`.planning/quick/260909-ubs-add-fallback-launchd-fire-time-at-22-00-/260909-ubs-SUMMARY.md`.

It MUST contain, prominently:

1. **The investigation result as the headline finding**, since it was the primary deliverable:
   `run_date` had NO already-done guard, so a second same-day fire on an already-OK day would have
   re-committed the brief (different `generated_at` defeats the `git diff --cached` check) and
   re-fired the notification (`compose` returns None only for SKIPPED) — a DELIV-01 violation — and
   re-spent LLM tokens. Cite the specific functions and line numbers. State that the guard was
   therefore added, not skipped, and describe its exact trigger condition and its four deliberate
   restrictions (no writes, OK-only, fails open, `--force`).

2. **What tonight tests.** The 22:00 fire on 2026-09-09 is the first real exercise of both the
   fallback and the guard. Expected outcomes: an OK row replacing the 20:00 SKIPPED row (chart
   published between 20:00 and 22:00, which is what ~21:47 manual availability predicts), or a
   second SKIPPED row (chart still unpublished at 22:00 — in which case the window is later than
   21:47 on some days and the next lever is a third fire or an early-morning next-day run, NOT
   another single-time guess).

3. **The unclosed residual risk, stated plainly, not softened:** the Mac can idle-sleep between the
   20:00 run finishing and the 22:00 fire; `pmset repeat` allows only one repeating wake pair
   (already at 19:55) and `caffeinate -s` only covers each invocation's own duration. If it sleeps,
   the 22:00 fire is deferred to the next wake, by which point `run_daily.sh` computes a different
   `$TODAY`. Operator mitigation: keep the Mac on mains with automatic sleep off from 19:55 to 22:00.

4. **The watchdog realignment as a required consequence** — leaving the cron at 21:20 WIB would have
   failed OPS-04 on exactly the days the fallback rescues; it is now `20 16 * * 1-5` (23:20 WIB).

5. **No operator action outstanding this time** — `pmset -g sched` already reports `wakepoweron at
   7:55PM weekdays only`, which stays correct because the wake tracks the EARLIEST fire. Say so
   explicitly so the operator does not re-run `sudo pmset` unnecessarily.

6. The verified `launchctl print` evidence showing five `"Hour" => 20` and five `"Hour" => 22`
   descriptors, plus any `grep -n "17:15" RUNBOOK.md` residue found in Task 2 item D8.
</output>
