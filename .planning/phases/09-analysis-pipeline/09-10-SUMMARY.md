---
phase: 09-analysis-pipeline
plan: 10
subsystem: analysis-pipeline / daily-brief
tags: [pending-decision, event-log, brief-rendering, PIPE-12, PIPE-13]
requires:
  - engine/checks/event_log.py (STATE-07 section parser)
  - engine/brief/contracts.py, engine/brief/load.py, engine/brief/render.py (Phase 6 brief)
  - mcp_servers/idx_journal/tools/writes.py (PENDING_DECISION/DECISION/REVIEW event types, plan 09-08)
provides:
  - engine/analysis/pending.py (open-pending-decision query)
  - BriefInputs.pending_decisions field
  - render_brief's "## Open pending decisions" section
affects:
  - scripts/daily_engine.py (passes repo_root through to load_brief_inputs)
tech-stack:
  added: []
  patterns:
    - "order-based resolution query (most-recent-X-with-no-later-resolving-Y), mirroring engine/ledger/store.py::open_predictions"
key-files:
  created:
    - engine/analysis/pending.py
    - engine/tests/test_pending_decision.py
  modified:
    - engine/brief/contracts.py
    - engine/brief/load.py
    - engine/brief/render.py
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py
decisions:
  - "An open pending decision renders on every brief including quiet days (D-08) but does NOT flip is_quiet or the notifier's decisions count -- pinned by a test so a later change can't silently reintroduce a daily action-day push (alert fatigue guard, Phase 7)."
  - "load_brief_inputs raises on an unreadable positions directory rather than swallowing it into an empty tuple, which would render as a false 'nothing pending'."
metrics:
  duration: "~55min"
  completed: "2026-08-26"
---

# Phase 9 Plan 10: Open pending decisions in the daily brief Summary

Built D-08's open-items query (`engine/analysis/pending.py`) and wired it into every daily brief
so a thesis-status change R3 parked as `PENDING_DECISION` keeps surfacing until the operator
resolves it with a `commit_decision` call, and proved PIPE-13's other half: a `REVIEW` event
changes no rating and leaves position frontmatter byte-identical.

## What Was Built

**Task 1 -- `engine/analysis/pending.py`.** Reuses `engine.checks.event_log.event_rows` (the same
STATE-07 section scan) rather than re-implementing the `## Event log` table slice. Three layers:

- `parse_position_events(markdown)` -- splits each row string on an unescaped `|` (restoring
  `\|` to a literal pipe), skips any row that doesn't yield exactly four cells or whose date
  cell doesn't parse, and returns ordered, typed `EventRow` tuples. Returns `()` on markdown with
  no `## Event log` section rather than raising.
- `open_pending_decisions(ticker, markdown)` -- walks rows in table order, tracking the most
  recent unresolved `PENDING_DECISION` and clearing it on any `RESOLVING_EVENT_TYPES` row
  (`frozenset({"DECISION"})` only -- a `REVIEW` or `OVERRIDE` does not resolve). Order is
  authoritative, not date, because the log is append-only and two events can share a date.
- `load_open_pending_decisions(repo_root=...)` -- the only I/O in the module; globs
  `positions/*.md`, raises on an unreadable file, sorts by `(raised_on, ticker)`.

13 tests (12 plan behaviors + a module-constants check) cover the escaped-pipe round-trip, the
empty-report-cell parse, the missing-section no-raise case, a malformed row being skipped without
crashing its siblings, and every resolution-ordering case (resolver after / before / between two
pending rows, `REVIEW` not resolving).

**Task 2 -- wiring into the brief.** `BriefInputs` gains `pending_decisions: tuple[PendingDecision,
...] = ()` at the end of the field list (no positional call site breaks). `load_brief_inputs`
gained a `repo_root: Path = REPO_ROOT` parameter (matching the `engine/etl/db.py`
`parents[2]`-from-`__file__` convention) and populates the field via
`load_open_pending_decisions(repo_root=repo_root)`, deliberately NOT wrapped in a try/except.
`render_brief` gained `_section_pending_decisions`, called between `_section_decisions_needed`
and `_section_no_action`: renders nothing when empty, otherwise a `## Open pending decisions`
table (ticker/raised/note/report) naming `commit_decision` as the resolution path, escaping `|`
and collapsing whitespace in the note cell exactly as `_render_event_row` does at write time
(T-09-50). A pinned test (`test_pending_decision_does_not_flip_is_quiet_or_decisions_count`)
asserts the planner decision holds: an open item never flips `is_quiet` and never adds to the
`decisions_needed + breaches` count `scripts/daily_engine.py` derives for the notifier.

`scripts/daily_engine.py`'s `load_brief_inputs` call site now passes `repo_root=repo_root`
through explicitly.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Two monkeypatch stubs in `test_daily_engine_idempotent.py` broke when the
call site started passing `repo_root`**
- **Found during:** Task 2, running `uv run pytest engine/tests/ -q -k "... or daily_engine"`
  after wiring `scripts/daily_engine.py`'s call site.
- **Issue:** `patched()`'s fixture stub and `test_blocking_gap_true_when_inputs_gaps_blocking_nonempty`'s
  override both defined `load_brief_inputs` fakes with a fixed keyword-only signature
  (`day, generated_at, grading, rule_results`) and no `repo_root` parameter. Passing
  `repo_root=repo_root` from the real call site raised `TypeError: got an unexpected keyword
  argument 'repo_root'` inside `step()`, which this suite treats as a captured step failure --
  turning an expected `OK`/assertion into `PARTIAL`/a swallowed exception rather than a crash,
  which is precisely why the failure showed as an assertion mismatch, not a traceback.
- **Fix:** Added `repo_root=None` to both fake lambdas' keyword-only parameter list.
- **Files modified:** `engine/tests/test_daily_engine_idempotent.py`
- **Commit:** `2b52bb5`

### Notes (not a deviation, documented for the record)

`uv run pytest engine/tests/ -q` shows one pre-existing syrupy snapshot failure in
`engine/tests/test_indicators.py`, reproduced identically by stashing this plan's changes and
re-running against the unmodified HEAD -- unrelated to this plan's files and left untouched.
Similarly, `uv run mypy engine/` reports pre-existing errors in seven `engine/tests/test_*.py`
files unrelated to this plan (`test_analysis_artifact.py`, `test_artifact_io.py`,
`test_budget_gate.py`, `test_citation_resolver.py`, `test_cli_result.py`,
`test_mcp_tier_configs.py`, `test_miscalibration.py`) -- none of the four files this plan's
acceptance criteria target (`engine/brief/contracts.py`, `engine/brief/load.py`,
`engine/brief/render.py`, `engine/analysis/pending.py`) appear in that list; `mypy` on those four
plus `scripts/daily_engine.py` and this plan's own test file is clean.

## Known Stubs

None.

## Threat Flags

None -- both threats this plan introduces surface (`T-09-50` note-pipe escaping, `T-09-52`
`RESOLVING_EVENT_TYPES` scope) were already named in the plan's own threat model and mitigated
as designed; no new surface was introduced beyond it.

## Verification

- `uv run pytest engine/tests/test_pending_decision.py -x -q` -- 22 passed
- `uv run pytest engine/tests/ -q` -- full suite green except the pre-existing, unrelated
  `test_indicators.py` snapshot noted above
- `git diff --stat engine/tests/__snapshots__/test_brief_render.ambr` -- empty; the existing
  golden snapshots are byte-for-byte unchanged, confirming `_section_pending_decisions` emits
  nothing when `pending_decisions` is empty
- `uv run ruff check engine/` -- clean
- `uv run mypy engine/brief/contracts.py engine/brief/load.py engine/brief/render.py
  engine/analysis/pending.py` -- clean

## Self-Check: PASSED

- FOUND: engine/analysis/pending.py
- FOUND: engine/tests/test_pending_decision.py
- FOUND: commit b4d0a2e (feat(09-10): add engine/analysis/pending.py open-pending-decision query)
- FOUND: commit 2b52bb5 (feat(09-10): surface open pending decisions in every daily brief)
