# Phase 6: Daily Brief & Ledger Automation - Research

**Researched:** 2026-08-22
**Domain:** Deterministic markdown report generation + append-only ledger automation over an
existing Postgres/git codebase (no new external dependencies)
**Confidence:** HIGH

## Summary

Phase 6 is pure composition, not new infrastructure. Every primitive this phase needs already
exists and is typed: `engine.triggers.engine.write_date` and `engine.risk.engine.write_date`
(Phase 5) populate `triggers`/`trigger_runs`/`risk_verdicts`; `engine.compute.grader.grade()`
(Phase 4) is a pure function waiting for two float inputs; `ledger/predictions.jsonl` already
carries `matures_at`/`graded_at` fields, all null. There is currently **no single daily
orchestrator** — `engine.triggers.engine` and `engine.risk.engine` are separate CLI entry points
(`python -m engine.triggers.engine --date`, `python -m engine.risk.engine --date`), each opening
its own `db.connect()`. Phase 6 is the first place in the codebase that must compose them into one
daily invocation, because that is where LEDGER-04's maturity scan and the brief-write step both
attach (per CONTEXT.md's integration-point note). This new orchestrator module/script is itself an
implicit deliverable of this phase even though no requirement ID names it directly — OPS-01
(Phase 7) then wraps it in a scheduler, it does not build it.

No markdown-templating library exists anywhere in this codebase (no Jinja2 in `pyproject.toml`,
no template usage found by search) — every generated artifact in this repo (position files via
`ruamel.yaml` + `python-frontmatter`, ledger rows via `model_dump_json()`) is built with typed
Python data structures serialized directly, never a templating engine. The brief renderer should
follow the same convention: plain f-strings / string-building functions over Pydantic-validated
row objects, not a new dependency.

The override log (`ledger/overrides.jsonl`) and grading wiring both have a strong, already-proven
precedent to copy nearly verbatim: `scripts/manual_ca_entry.py`'s
prompt → validate → duplicate-check → append → `git add` → `git commit` pipeline. This project's
JSONL append-only convention (documented in `ledger/README.md`) is well-established and specific:
LF-terminated, UTF-8, one JSON object per line, Pydantic-validated, immutable except for a
narrowly-scoped whitelist of "graded fields" (which is precisely LEDGER-04's use case for
`predictions.jsonl`).

One material conflict surfaced during research: CONTEXT.md's D-13 says the UNCALIBRATED
threshold is "a new dated value" to be declared in `policy/IPS.md` — but
`policy/conviction-scale.md` **already declares this exact threshold** ("20 graded (matured)
predictions") as part of POL-03, written in Phase 1. The planner must resolve this before writing
tasks: either LEDGER-06 reads the existing `conviction-scale.md` value (test
`test_conviction_prose_matches_yaml` already enforces a similar cross-file consistency pattern),
or IPS.md gets a new value and the two files must be reconciled/cross-referenced explicitly. This
is flagged as an Open Question below, not resolved unilaterally by this research.

**Primary recommendation:** Build one new orchestrator (e.g. `scripts/daily_engine.py` or
`engine/daily/run.py`) that composes, in order: trigger engine `write_date` → risk engine
`write_date` → LEDGER-04 maturity scan/grade → brief renderer (pure function over already-fetched
rows) → commit `reports/daily/{date}.md` (+`reports/scorecard.md` when it changed) in one commit,
mirroring the manual-entry scripts' `git add` + `git commit` pattern. Render with plain Python
string-building, not a templating library. Store overrides in `ledger/overrides.jsonl` using the
same schema/validate/append/commit shape as `manual_ca_entry.py`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Trigger/risk evaluation | Compute (existing `engine/triggers`, `engine/risk`) | — | Already built in Phase 5; Phase 6 reads their output, never recomputes |
| Prediction maturity scan + grading | Compute (new: LEDGER-04 wiring) | Database (Postgres `ohlcv`, `index_daily` reads) | Pure `grade()` function already exists; only the caller (fetch outcome_px/bench closes, iterate `predictions.jsonl`) is new |
| Data-gap tiering (structural/degraded/blocking) | Compute (new: brief renderer logic) | — | New classification logic per D-01..D-04; reads `unevaluable_count`/`STALE_DATA`/muted flags already computed upstream, adds no new data source |
| Brief rendering | Compute (new: pure function, no I/O except final write) | Filesystem/git (commit) | No LLM tier in this phase — deterministic string-building over typed rows |
| Override capture | State (new: `ledger/overrides.jsonl`, git-committed) | Compute (validation via Pydantic) | Mirrors `manual_ca_entry.py`'s prompt/validate/append/commit shape exactly |
| Scorecard regeneration | Compute (new, reads `predictions.jsonl`) | Filesystem/git (commit) | Pure aggregation over already-graded rows, no new data source |
| Orchestration (daily invocation order) | Compute (new: orchestrator script) | — | Genuinely new surface — no existing "run everything for today" entry point |

## User Constraints (from CONTEXT.md)

### Locked Decisions

**Data Gap Tiers (BRIEF-08, BRIEF-09)**
- D-01: STRUCTURAL (permanent, silent, omitted entirely): `T_COMMODITY` stub for non-mining
  tickers, any field sourced only from a paid vendor tier, KSEI monthly ownership staleness
  between publish dates.
- D-02: DEGRADED (stale-but-recoverable, visible inline caution marker, non-blocking):
  `STALE_DATA` from a failed IDX fetch (expected to recover tomorrow).
- D-03: BLOCKING / BRIEF-09 refusal rule: narrow and mechanical — trace the fired trigger's rule
  definition to the specific indicator/price/flow fields it directly reads; if any of those
  specific fields are unevaluable for this (ticker, date), refuse the rating change. A gap in an
  unrelated field does NOT block. Everything else in the brief renders normally even when one
  ticker is blocked.
- D-04: Rendering — structural gaps never shown; degraded gaps render as inline caution markers;
  blocking gaps render as explicit "RATING CHANGE REFUSED" blocks naming the specific missing
  field and the trigger it blocked.
- Note: no existing mechanism implements this taxonomy — Phase 5 only has binary
  evaluable/unevaluable (`unevaluable_count`). This is new specification surface, informed by but
  not equal to `unevaluable_count`/`STALE_DATA`.

**No-LLM Assessment Text (BRIEF-04)**
- D-05: For a TRIGGERED, NO ACTION row, render the trigger name plus specific evidence values
  from `TriggerRow.evidence` (JSONB) — no interpretation, no invented commentary. Replaces
  blueprint Appendix A.2's LLM-style prose example, which does not apply to this LLM-free phase.
- D-06: No separate reason code for "needing no action" — section placement (DECISIONS NEEDED vs
  TRIGGERED, NO ACTION) is itself the signal, derived from `always_escalates`/`muted`. No new
  field needed.

**Override Mechanism (OVR-01, OVR-02, OVR-03)**
- D-07: Storage: append-only JSONL at `ledger/overrides.jsonl`, mirroring `event_log.py`'s
  append-only, git-diffable pattern (established for STATE-07). One row per override event.
  Authoritative — no separate Postgres table for v1.
- D-08: Scope confirmed as all three categories in OVR-01 (do not narrow silently):
  1. A `risk_verdict` BLOCK → proceed anyway (anchor case, built first).
  2. A fired trigger's materiality/escalation classification override.
  3. BRIEF-09's rating-change refusal itself (highest-stakes type).
  All three share the same storage/schema.
- D-09: Relationship to `policy/muted_triggers.yml`: complementary, not overlapping. Muting is a
  standing policy edit (applies going forward). An override is a one-time, dated, reasoned event
  on one specific brief's output — logged, does not change the ruleset. Do not unify these.
- Reminder from OVR-02: every override requires free-text reason, never a menu selection —
  enforce at the schema/validation level (reject empty or enum-only reason fields).

**Ledger Automation & Scorecard (LEDGER-04, LEDGER-05, LEDGER-06)**
- D-10: Maturity detection — at the top of the daily engine invocation, scan
  `ledger/predictions.jsonl` for rows where `matures_at <= today AND graded_at IS NULL`. No new
  trigger type or schedule mechanism.
- D-11: `grade()` inputs — `outcome_px` = ticker OHLCV close on `matures_at`; `bench_start`/
  `bench_end` = IHSG `index_daily` close on `made_at` and `matures_at` respectively. Both are
  straightforward lookups against tables Phase 3/4 already populate — no change to the grader's
  pure-function contract.
- D-12: `reports/scorecard.md` content (all raw counts, no interpretation):
  1. Overall hit rate (excluding HOLD/null per Phase 4 D-05) + graded-prediction count vs
     UNCALIBRATED threshold.
  2. Breakdown by rating type (BUY/STRONG_BUY vs SELL/STRONG_SELL hit rates, separately).
  3. Breakdown by conviction level (1–5), cross-referencing `policy/conviction-scale.md`'s
     probability mapping against actual hit rate per bucket.
- D-13: The UNCALIBRATED threshold is declared in `policy/IPS.md` as a new dated value, matching
  the existing convention of dated operator-declared policy numbers — not hardcoded in generation
  code. **[See Open Questions — conflicts with existing conviction-scale.md value.]**

### Claude's Discretion
- Exact markdown structure/section ordering of the brief beyond what BRIEF-03..09 and Appendix
  A.1/A.2 already specify.
- File naming convention for `reports/daily/{date}.md` (Appendix A implies date-keyed filenames —
  exact format left to planner).
- Internal implementation of the "trace trigger to its rule's required fields" lookup for
  BRIEF-09 (e.g. a per-trigger_id field-dependency table).
- Exact JSONL schema field names for `ledger/overrides.jsonl` (categories and free-text-reason
  requirement are locked; field naming is planner's call, informed by `event_log.py`'s shape —
  note: see Pitfall below, `event_log.py` is a CI *validator*, not a writer template).

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope. One scope-narrowing attempt (limiting OVR-01 to
`risk_verdict` overrides only) was caught and reversed in-session (D-08), since it conflicted with
REQUIREMENTS.md's OVR-01 wording.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| BRIEF-01 | A brief is written and committed for every trading day | `scripts/manual_ca_entry.py`'s `git add`+`git commit` pattern; `calendar.is_trading_day`/`trading_days_between` (Phase 5 precedent) determines trading days |
| BRIEF-02 | Quiet-day format is primary, costs zero tokens | No LLM import anywhere in this phase's design; brief renderer is a pure function over Postgres/git-sourced rows |
| BRIEF-03 | Market context: index level, currency, market-wide foreign net | `index_daily` (COMPOSITE close), `macro` (USDIDR_SELL), `flow` table sum — **scoped to `universe/tracked.yml`, not the full ~963-ticker exchange**, see Open Questions |
| BRIEF-04 | Separate triggered-needing-decision vs needing-none | `TriggerRow.always_escalates`/`.muted` (D-06); section placement is the classification |
| BRIEF-05 | Risk breaches render with contributing positions | `RiskVerdictRow` (verdict, subject, limit_value/observed_value pre-formatted TEXT) |
| BRIEF-06 | Upcoming corporate-action calendar as standing section | `corporate_actions` table (ex_date/cum_date/record_date/payment_date), same lookahead query shape as `engine/triggers/engine.py::_upcoming_trading_days`/`_load_corporate_actions` |
| BRIEF-07 | Matured predictions surface for grading | `ledger/predictions.jsonl` `matures_at <= today AND graded_at IS NULL` scan (D-10) |
| BRIEF-08 | Data gaps in three tiers | New classification logic (D-01..D-04); no existing code implements this, informed by `unevaluable_count`/`STALE_DATA`/muted |
| BRIEF-09 | Rating change refused on blocking gap in triggering evidence | New per-trigger_id field-dependency trace (Claude's discretion); refusal renders as explicit block naming the field/trigger |
| LEDGER-04 | Grading runs automatically in daily engine when prediction matures | `engine.compute.grader.grade()` pure function (done); caller fetches `outcome_px`/`bench_start`/`bench_end` (D-11) |
| LEDGER-05 | `reports/scorecard.md` regenerates daily, raw counts, no interpretation | D-12 content spec; aggregate over graded `predictions.jsonl` rows |
| LEDGER-06 | UNCALIBRATED banner until declared threshold passed | Threshold already exists in `policy/conviction-scale.md` (20 graded predictions) — conflicts with D-13's "new value in IPS.md", see Open Questions |
| LEDGER-07 | CI warns when a HELD position has no open prediction | New CI check, mirrors existing `engine/checks/validate_ledger.py`/pre-commit hook pattern; cross-references `positions/*.md` (status=HOLDING) against `predictions.jsonl` |
| OVR-01 | Override an assessment, materiality judgment, or risk block | D-08 all three categories, one schema |
| OVR-02 | Free-text reason mandatory, never menu selection | Pydantic `Field(min_length=1)` pattern already used for `Mute.reason` in `engine/schema/mute.py` |
| OVR-03 | Overrides logged as labelled data for retuning | `ledger/overrides.jsonl`, JSONL append-only convention (`ledger/README.md`) |

</phase_requirements>

## Standard Stack

### Core

No new libraries are needed. Phase 6 is pure composition over the existing dependency set:

| Library | Version (pinned in pyproject.toml) | Purpose in Phase 6 | Why Standard (for this repo) |
|---------|---------|---------|--------------|
| `psycopg` | 3.3.4 | Read `triggers`, `trigger_runs`, `risk_verdicts`, `ohlcv`, `index_daily`, `macro`, `corporate_actions` for brief content and grading inputs | Already the single Postgres access path (`engine/etl/db.py`) — no ORM anywhere in this repo |
| `pydantic` | 2.13.4 | Validate new row types (override log entries), reuse existing `TriggerRow`/`RiskVerdictRow`/`PredictionRow` | One validation vocabulary across the whole system, per CLAUDE.md |
| stdlib `json` | — | Append-only JSONL writes (`ledger/overrides.jsonl`), mirroring `predictions.jsonl`/`manual_corporate_actions.jsonl` | `model_dump_json()` + manual line-append, exact existing pattern |
| stdlib `subprocess` | — | `git add` / `git commit` for the daily brief + scorecard + overrides + graded-ledger commits | Exact pattern in `scripts/manual_ca_entry.py::commit_entry`/`scripts/build_ledger.py::git()` |

**Version verification:** No new packages to verify — `uv view` / registry checks are unnecessary
here. Confirmed by reading `pyproject.toml` directly (2026-08-22): all four above are already
pinned dependencies.

### Supporting

| Library | Purpose | When to Use |
|---------|---------|-------------|
| `argparse` | CLI for the new orchestrator (`--date`, `--dry-run`, `--dsn`) | Mirrors `engine/triggers/engine.py::_parse_args` / `engine/risk/engine.py::_parse_args` exactly — same flag names, same defaults (DSN falls back to `IDX_POSTGRES_DSN`) |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Plain f-string / string-building markdown renderer | Jinja2 | Jinja2 is not a dependency anywhere in this repo and would be the first templating engine introduced. Rejected: adds a dependency for a document structure that is a handful of fixed sections over typed rows — string-building keeps the "no ORM, no unnecessary abstraction" discipline CLAUDE.md establishes for the rest of the stack. Only reconsider if the brief format grows genuinely complex (loops-within-loops, conditional partials) beyond what BRIEF-03..09 currently specify. |
| One JSONL file per override event (mirrors ledger/predictions/<uuid>.json future-migration note) | Single `ledger/overrides.jsonl` | `ledger/README.md`'s own "Future migration (not now)" section explicitly defers one-file-per-record until Phase 8's concurrent journal writers exist — Phase 6 has a single operator, single writer, so the current single-file-append convention is correct and should not be pre-optimized. |

**Installation:** None required — no `pyproject.toml` changes anticipated for this phase.

## Architecture Patterns

### System Architecture Diagram

```
                         ┌─────────────────────────────┐
                         │   New: daily orchestrator    │
                         │  (scripts/daily_engine.py    │
                         │   or engine/daily/run.py)    │
                         └──────────────┬────────────────┘
                                        │  --date YYYY-MM-DD
            ┌───────────────────────────┼───────────────────────────┐
            ▼                           ▼                           ▼
  ┌───────────────────┐     ┌──────────────────────┐    ┌─────────────────────┐
  │ engine.triggers    │     │ engine.risk.engine    │    │ LEDGER-04: maturity  │
  │ .engine.write_date │     │ .write_date            │    │ scan + grade()       │
  │ (Phase 5, done)    │     │ (Phase 5, done)        │    │ (new caller, pure    │
  │ → triggers,        │     │ → risk_verdicts        │    │ grade() done)        │
  │   trigger_runs     │     │                        │    │ → predictions.jsonl  │
  └─────────┬──────────┘     └───────────┬────────────┘    │   graded fields      │
            │                            │                 └──────────┬───────────┘
            └──────────────┬─────────────┘                            │
                            ▼                                         │
                  ┌───────────────────────┐                           │
                  │ Brief renderer (new)   │◄──────────────────────────┘
                  │ pure function:         │
                  │ TriggerRow[] +          │
                  │ RiskVerdictRow[] +      │
                  │ corporate_actions +     │
                  │ index_daily/macro +     │
                  │ matured PredictionRow[] │
                  │ + gap-tier classifier   │
                  │ → markdown string       │
                  └───────────┬─────────────┘
                              ▼
                  ┌────────────────────────┐        ┌──────────────────────────┐
                  │ reports/daily/{date}.md │        │ reports/scorecard.md     │
                  │ (committed, git add +   │        │ (regenerated daily from  │
                  │  git commit, one commit │        │  predictions.jsonl,      │
                  │  per BRIEF-01)          │        │  same commit or separate)│
                  └────────────────────────┘        └──────────────────────────┘

  Separate, human-triggered path (OVR-01..03):
  ┌──────────────────┐   validate    ┌────────────────────┐   append+commit  ┌──────────────────────┐
  │ Operator override │──(Pydantic)──▶│ OverrideEntry model │─────────────────▶│ ledger/overrides.jsonl│
  │ (free-text reason │               │ (new, mirrors        │                 │ (append-only, git-    │
  │  mandatory)       │               │  Mute/CorporateAction│                 │  diffable, D-07)      │
  └──────────────────┘               │  validator shape)     │                 └──────────────────────┘
                                      └────────────────────┘
```

### Recommended Project Structure

No new top-level directories — this repo's layout is fixed by
`engine/tests/test_repo_layout.py::EXPECTED_DIRECTORIES` (blueprint §4). New files land inside
existing directories:

```
engine/
├── brief/                    # NEW (or engine/reports/) — brief rendering, gap classification
│   ├── render.py             #   pure function: rows -> markdown string
│   ├── gaps.py                #   BRIEF-08/09 tier classification + field-dependency trace
│   └── scorecard.py           #   LEDGER-05 aggregation over predictions.jsonl
├── schema/
│   └── override.py            # NEW — OverrideEntry Pydantic model (mirrors mute.py shape)
├── checks/
│   └── ledger_coverage.py     # NEW — LEDGER-07 CI check (HELD position with no open prediction)
scripts/
├── daily_engine.py            # NEW — the orchestrator: triggers -> risk -> grading -> brief -> commit
└── record_override.py         # NEW — OVR-01..03 CLI, mirrors manual_ca_entry.py exactly
ledger/
└── overrides.jsonl            # NEW — append-only, D-07
reports/
├── daily/{date}.md            # target, currently .gitkeep only
└── scorecard.md                # NEW file, does not exist yet
```

### Pattern 1: Prompt → Validate → Append → Commit (for OVR-01..03)

**What:** The exact shape of `scripts/manual_ca_entry.py` and `scripts/manual_disclosure_entry.py`
— hand-parsed CLI flags (never `argparse` for interactive prompts, since `argparse`'s
`--help`/error paths call `sys.exit()` directly, breaking testability of `main()` as a plain
function), a `prompt_entry()` function that returns a validated Pydantic model, an
`append_entry()` that opens the target file in `"a"` mode with `newline="\n"`, and a
`commit_entry()` that runs `git add` then `git commit -m <structured subject>`.

**When to use:** OVR-01..03's override recording script.

**Example:**
```python
# Source: scripts/manual_ca_entry.py (this repo, verified 2026-08-22)
def append_entry(entry: OverrideEntry, store: Path) -> None:
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")

def commit_entry(entry: OverrideEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(["git", "add", str(rel_store)], cwd=repo_root, check=True,
                    capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", _commit_subject(entry)], cwd=repo_root,
                    check=True, capture_output=True, text=True)
    return git("rev-parse", "--short", "HEAD", cwd=repo_root)
```

### Pattern 2: Report header convention (GOV-05, mandatory)

**What:** `policy/report-conventions.md` (Phase 1, already committed) states explicitly: *"every
file under `reports/` carries a YAML header block containing at minimum `model_version:`,
`generated_at:`, and `pipeline:`. A quiet-day brief produced with no LLM in the loop carries
`model_version: deterministic`."* This is a pre-existing, locked convention from Phase 1 that
CONTEXT.md does not restate but the planner MUST honor — GOV-05 requires "every report and
position file carries the model version that produced it."

**When to use:** Every file this phase writes under `reports/` — `reports/daily/{date}.md` and
`reports/scorecard.md` both need this header.

**Example (inferred structure, following position-file frontmatter conventions elsewhere):**
```yaml
---
model_version: deterministic
generated_at: 2026-08-22T17:15:00+07:00
pipeline: daily-brief
---
```

### Pattern 3: Stale-row DELETE-before-upsert (for any new typed table this phase might add)

**What:** Both `engine/triggers/engine.py::write_date` and `engine/risk/engine.py::write_date`
DELETE stale rows for a date scoped narrowly (per-ticker, or via `unnest` over composite keys)
before upserting the new run's rows, so a rerun for the same date never leaves orphaned rows
behind (OPS-03: "a rerun overwrites rather than duplicates").

**When to use:** If Phase 6 adds any new Postgres table (unlikely — CONTEXT.md's design keeps
`overrides` in git-only JSONL, not Postgres, per D-07 "no separate Postgres table for v1"). Not
needed for the JSONL-only artifacts this phase produces, since JSONL is append-only by design
(overwrite is explicitly forbidden there, per `ledger/README.md`'s immutability rule).

### Anti-Patterns to Avoid

- **Introducing a templating library:** Would be the first templating dependency in the whole
  codebase. Every other generated-file surface in this repo uses typed models + direct
  serialization (`ruamel.yaml`, `model_dump_json()`). Follow that, not a new pattern.
- **Treating `engine/checks/event_log.py` as a template for the override log writer:** it is a CI
  *validator* (checks that markdown table rows in `positions/*.md` are never removed/reordered
  across a diff) — it contains no append/write logic at all. The actual append-only-JSONL writer
  pattern to copy is `scripts/manual_ca_entry.py`, not `event_log.py`. CONTEXT.md's D-07 says
  "mirroring the event_log.py ... append-only pattern" — read this as "mirror the *append-only
  discipline*", not "copy this file's code", since the code shapes are unrelated (markdown-table
  diff-checking vs. JSONL-line-appending).
- **Computing market-wide foreign net from the full ~963-ticker exchange:** the `flow` table (and
  `ohlcv`) is populated only for `universe/tracked.yml`'s tracked set (confirmed in
  `engine/etl/ohlcv_flow.py`), not the full exchange. "Market-wide foreign net" per BRIEF-03 can
  only mean "net across the tracked universe" unless a new full-universe ingestion job is added —
  which is out of this phase's scope. Flag this precisely in the brief's own text (e.g. "tracked
  universe" not "market") so the number is never misread as an exchange-wide statistic.
- **Re-deriving the UNCALIBRATED threshold or Brier probabilities in generation code:**
  `policy/conviction-scale.yml` is explicitly "authoritative for computation" per
  `conviction-scale.md` — the scorecard code must read the YAML, never hardcode the mapping or
  threshold, mirroring the existing `test_conviction_prose_matches_yaml` enforcement pattern.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Trigger/risk evaluation for a date | A new evaluator | `engine.triggers.engine.write_date(conn, day=day)` / `engine.risk.engine.write_date(conn, day=day)` | Already built, tested (Phase 5), and idempotent (DELETE-before-upsert). Calling them is the entire integration surface. |
| Grading math (raw_return/bench_return/alpha/hit) | A new formula | `engine.compute.grader.grade(prediction, outcome_px=..., bench_start=..., bench_end=...)` | Pure function, already tested (`engine/tests/test_grader.py`), direction-aware hit logic (alpha-relative, not raw-return-relative) already correct per D-04 of Phase 4. |
| "Is this a trading day?" / date-range iteration | A new weekday calculator | `engine.etl.calendar.is_trading_day(conn, day)` / `trading_days_between(conn, start, end)` | `index_daily` row presence is the trading-day oracle (DATA-08) — a weekday calculation would silently miss IDX holidays. |
| Fetching a position's HOLDING set from git | Re-implementing frontmatter parsing | `engine.triggers.positions.load_holdings()` or `engine.risk.engine.load_holdings()` | TRIG-05/RISK-01 already scope correctly to `status: HOLDING`, filtering `positions/*.md` via `read_thesis_file` + `PositionAdapter`. |
| Appending a validated JSON line to a ledger file | Custom file-locking/append logic | The exact `append_entry`/`commit_entry`/`is_duplicate` shape from `scripts/manual_ca_entry.py` | Already solved the newline discipline (`newline="\n"`), the git-add-then-commit two-step, and the operator-typo duplicate guard. Copy the shape for `ledger/overrides.jsonl`. |

**Key insight:** This phase's only genuinely new code is (1) the daily orchestrator that composes
existing pieces in the right order, (2) the brief's markdown rendering and gap-tier
classification logic, and (3) the override/scorecard schema+writers built on proven templates.
Nothing here should require a new library or a new architectural pattern the codebase doesn't
already use.

## Common Pitfalls

### Pitfall 1: No existing "run everything for today" entry point
**What goes wrong:** Assuming a daily orchestrator already exists somewhere and just needs a
brief-writing step bolted on.
**Why it happens:** `engine/triggers/engine.py` and `engine/risk/engine.py` both have `main()`
CLI entry points and read like top-level daily runners, but they are two *separate* invocations,
each opening its own DB connection, with no code that calls both in sequence.
**How to avoid:** Plan explicitly for a new orchestrator module. Decide up front whether it opens
one shared `psycopg.Connection` (cheaper, matches "the connection is opened once ... and reused
across every date" pattern documented in `engine/triggers/engine.py::main`'s docstring) or reuses
each engine's own `db.connect()` context manager per call.
**Warning signs:** A plan that has BRIEF tasks reading `triggers`/`risk_verdicts` without a task
that first calls `write_date` for that same date.

### Pitfall 2: `flow` table is tracked-universe-scoped, not exchange-wide
**What goes wrong:** BRIEF-03's "market-wide foreign net" gets computed as if `flow` covers the
whole ~963-ticker IDX universe (which the blueprint's original data source, `GetStockSummary`,
technically could support), when in fact this project's own DATA-01/DATA-03 scope `ohlcv`/`flow`
ingestion to `universe/tracked.yml` only.
**Why it happens:** CLAUDE.md's blueprint-verification table describes `GetStockSummary` as
returning "the entire ~963-ticker universe in a single request" — easy to conflate "the endpoint
can return the whole exchange" with "this project stores the whole exchange."
**How to avoid:** Confirm `universe/tracked.yml`'s actual ticker count during planning and word
the brief's market-context section precisely (e.g. "Tracked-universe foreign net" rather than
"Market-wide foreign net") — or explicitly descope to "sum over `positions/status=HOLDING`
tickers only" if `universe/tracked.yml` is broader than the current 3-position book.
**Warning signs:** A brief section titled "Market" showing a number that silently only covers
BBCA/BBRI/CBDK.

### Pitfall 3: UNCALIBRATED threshold already exists — do not silently duplicate it
**What goes wrong:** LEDGER-06 gets implemented by adding a *second* declaration of the graded-
prediction threshold to `policy/IPS.md` per D-13, while `policy/conviction-scale.md` already
states "20 graded (matured) predictions" as the UNCALIBRATED threshold (written in Phase 1, part
of POL-03). Two independently-editable threshold values is exactly the kind of drift
`test_conviction_prose_matches_yaml` exists to prevent for the probability mapping — the same
discipline should apply here.
**Why it happens:** The CONTEXT.md discussion session appears not to have cross-checked
`conviction-scale.md` before locking D-13.
**How to avoid:** See Open Questions — planner should decide whether IPS.md's new value
*supersedes* conviction-scale.md's (requiring an edit to remove/redirect the old one) or whether
`reports/scorecard.md` simply reads the existing conviction-scale.md/`.yml` value and D-13 is
narrowed to "no new value needed, cite the existing one."
**Warning signs:** Two different threshold numbers appearing in policy files, or scorecard
generation code hardcoding either number instead of reading a single canonical source.

### Pitfall 4: `RiskVerdictRow`/`TriggerRow` schema evolution requires a `ruleset_ver`/schema round-trip, not ad-hoc reads
**What goes wrong:** Brief-rendering code queries `triggers`/`risk_verdicts` with hand-written
column lists that drift from `TRIGGER_COLUMNS`/`RISK_VERDICT_COLUMNS`.
**Why it happens:** Copy-pasting a `SELECT` from an unrelated module without importing the
column-tuple constant.
**How to avoid:** Follow `engine/triggers/engine.py::_load_indicators`'s own idiom — build the
column list from `TRIGGER_COLUMNS`/`RISK_VERDICT_COLUMNS` (the schema module's own tuple), never
an independently-typed literal, so the query stays in sync with the schema for free.
**Warning signs:** A `SELECT ticker, ts, trigger_id, ...` literal in new brief-rendering code
instead of `", ".join(TRIGGER_COLUMNS)`.

### Pitfall 5: `Mute` vs `Override` are easy to conflate operationally
**What goes wrong:** An operator (or a future maintainer) reaches for `policy/muted_triggers.yml`
to record a one-time override, or reaches for `ledger/overrides.jsonl` to suppress a trigger going
forward — muddying the calibration signal OVR-03 depends on.
**Why it happens:** Both mechanisms touch "a human disagreeing with the engine," and their schemas
will look structurally similar (ticker, trigger_id/check_id, reason, date).
**How to avoid:** D-09 is explicit that these are complementary, not overlapping — enforce this at
the UX/CLI level (the override-recording script should never write to `muted_triggers.yml`, and
`record_override.py`'s help text/prompts should make clear this is a single dated event, not a
standing suppression).
**Warning signs:** A single script/model that tries to serve both purposes.

## Code Examples

### Building a psycopg column list from a schema constant
```python
# Source: engine/triggers/engine.py::_load_indicators (this repo, verified 2026-08-22)
column_list = ", ".join(INDICATOR_COLUMNS)
query = (
    "SELECT " + column_list + " FROM indicators "
    "WHERE ticker = %(ticker)s AND ts = ANY(%(days)s::date[])"
)
```

### Grading a matured prediction (LEDGER-04's exact call shape)
```python
# Source: engine/compute/grader.py + engine/schema/prediction.py (this repo, verified 2026-08-22)
from engine.compute.grader import grade

result = grade(
    prediction,               # PredictionRow, matures_at <= today, graded_at is None
    outcome_px=outcome_close,  # ohlcv.close WHERE ticker=prediction.ticker AND ts=prediction.matures_at
    bench_start=ihsg_close_at_made_at,   # index_daily.close WHERE index_code='COMPOSITE' AND ts=prediction.made_at
    bench_end=ihsg_close_at_matures_at,  # index_daily.close WHERE index_code='COMPOSITE' AND ts=prediction.matures_at
)
# result.raw_return, result.bench_return, result.alpha, result.hit (None for HOLD)
```

### Trading-day-bounded lookahead query (for BRIEF-06's corporate-action calendar)
```python
# Source: engine/triggers/engine.py::_upcoming_trading_days / _load_corporate_actions
# (this repo, verified 2026-08-22)
rows = conn.execute(
    "SELECT ts FROM trading_days WHERE ts > %(day)s ORDER BY ts LIMIT %(n)s",
    {"day": day, "n": n},
).fetchall()
upcoming_trading_days = tuple(row[0] for row in rows)
horizon = upcoming_trading_days[-1] if upcoming_trading_days else day

ca_rows = conn.execute(
    "SELECT id, action_type, ex_date, cum_date FROM corporate_actions "
    "WHERE ticker = %(ticker)s AND (cum_date = %(day)s "
    "OR ex_date BETWEEN %(day)s AND %(horizon)s)",
    {"ticker": ticker, "day": day, "horizon": horizon},
).fetchall()
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Blueprint Appendix A.2's LLM-generated assessment prose ("Thesis intact. Momentum extension...") | Mechanical evidence-value rendering pulled from `TriggerRow.evidence` | This phase (D-05, CONTEXT.md) | Brief renderer must never synthesize interpretive text — only render stored evidence fields verbatim/formatted |
| Binary evaluable/unevaluable data-gap model (`unevaluable_count`, Phase 5) | Three-tier structural/degraded/blocking model | This phase (D-01..D-04, new specification surface) | New classification logic entirely; Phase 5's `unevaluable_count` is an input signal, not the final tier |

**Deprecated/outdated:**
- Blueprint §5.1's `predictions` table DDL — superseded by `engine/schema/prediction.py`'s
  `PredictionRow` as current truth (per CONTEXT.md's canonical_refs). Do not reference the
  blueprint's raw DDL when planning Phase 6 tasks that touch predictions.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A new orchestrator module is required (no existing "run both engines for today" entry point) | Architecture Patterns, Pitfall 1 | LOW — directly verified by reading both `engine/triggers/engine.py` and `engine/risk/engine.py`'s `main()` functions; this is `[VERIFIED: codebase read]`, not assumed. Listed here only because the planner should double-check no third orchestrator file was missed in this search. |
| A2 | The header YAML block's exact field casing/format for `reports/*.md` (`model_version`, `generated_at`, `pipeline`) should mirror position-file frontmatter conventions | Architecture Patterns, Pattern 2 | LOW-MEDIUM — `policy/report-conventions.md` states the three required keys explicitly but does not show a worked example for a `reports/` file (only for `positions/`); the exact rendering (YAML frontmatter block vs. a markdown table) is inferred, not directly cited from an existing `reports/*.md` example, since none exist yet. |

**Note:** Both entries above are LOW risk and mostly a completeness formality — the vast majority
of this research is `[VERIFIED: codebase read 2026-08-22]` against actual files, not training-data
recall, because this phase's domain (this specific project's own schemas and scripts) has no
external documentation to consult in the first place.

## Open Questions (RESOLVED)

All three questions below were resolved during `/gsd-plan-phase` (2026-08-22), before task-writing —
see `06-CONTEXT.md` D-13 (revised) and D-14 (added).

1. **UNCALIBRATED threshold: one canonical source or two?** — **RESOLVED:** `policy/conviction-scale.md`/`.yml`'s existing "20 graded predictions" value is the single canonical source. No new value is added to `policy/IPS.md`; D-13 in `06-CONTEXT.md` was revised accordingly. Plan 06-04 reads `conviction-scale.yml` directly and asserts `policy/IPS.md` is left untouched (`git diff --stat policy/IPS.md` empty).
   - What we know: `policy/conviction-scale.md` already states "20 graded (matured) predictions"
     as the UNCALIBRATED threshold, written in Phase 1 as part of POL-03. CONTEXT.md's D-13 says
     the threshold is "a new dated value" to be declared in `policy/IPS.md`.
   - What's unclear: whether D-13 intends IPS.md to *supersede* conviction-scale.md's existing
     value (requiring conviction-scale.md to be edited to remove/redirect it, and a cross-file
     consistency test analogous to `test_conviction_prose_matches_yaml`), or whether this is an
     oversight and the scorecard should simply read the pre-existing value with no new IPS.md
     entry needed.
   - Recommendation: surface this to the operator before planning tasks that write a new IPS.md
     value — resolving it wrong either duplicates a policy number across two files (drift risk)
     or contradicts an explicit CONTEXT.md decision. This is exactly the kind of ambiguity that
     should be raised in `/gsd-plan-phase` before task-writing, not resolved by assumption.

2. **"Market-wide foreign net" — tracked universe or full exchange?** — **RESOLVED:** tracked-universe scope. `06-CONTEXT.md` D-14 (added) labels this "Tracked-universe foreign net", not "Market-wide". Plans 06-06/06-07 enforce this with a hard assertion that the string "Market-wide" never appears in rendered output. (Note: `REQUIREMENTS.md`/`ROADMAP.md`'s original "market-wide" wording was not itself amended — this is a documented, justified correction of imprecise original wording, not silent scope reduction; see `06-CONTEXT.md` D-14 for the full rationale.)
   - What we know: `ohlcv`/`flow` are ingested only for `universe/tracked.yml`'s tracked set
     (confirmed via `engine/etl/ohlcv_flow.py`), not IDX's full ~963-ticker universe, even though
     the underlying `GetStockSummary` endpoint could technically supply the whole exchange.
   - What's unclear: whether BRIEF-03's "market-wide foreign net" is intended as a true
     exchange-wide statistic (which would require a new, out-of-scope ingestion job) or was always
     meant as "net across the names this system actually tracks."
   - Recommendation: plan for tracked-universe scope (matches what data actually exists) and word
     the brief's label precisely to avoid the number being misread as exchange-wide. Flag to the
     operator if a true exchange-wide figure is actually wanted — that would be new ETL scope, not
     a Phase 6 rendering task.

3. **Does the daily orchestrator open one shared connection or reuse each engine's own `db.connect()`?** — **RESOLVED:** one shared connection. Plan 06-08's orchestrator `main()`/`run_date()` opens a single `conn` and threads it through every sub-step (trigger eval, risk eval, grading, brief render, commit), matching the existing single-connection-per-run idiom.
   - What we know: `engine.triggers.engine.main` documents opening one connection "once ... and
     reused across every date in the run." Both `write_date` functions accept an already-open
     `conn` parameter, so composition is straightforward either way.
   - What's unclear: whether LEDGER-04's grading queries (`ohlcv`, `index_daily` reads) and the
     brief renderer's own reads should share that same connection, or open a fresh one — a minor
     design choice with no correctness risk either way, but worth deciding once rather than
     per-task.
   - Recommendation: default to one shared connection opened by the new orchestrator's `main()`,
     passed down to every sub-step, matching the existing single-connection-per-run idiom.

## Environment Availability

Skipped — this phase has no external service/tool dependencies beyond what Phases 1-5 already
established (Postgres via `IDX_POSTGRES_DSN`, git, the existing Python/uv toolchain). No new
libraries, no new network calls, no new external accounts.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 (per `pyproject.toml`), config in `[tool.pytest.ini_options]` |
| Config file | `pyproject.toml` (`testpaths = ["engine/tests"]`, `addopts = "-q --strict-markers"`, `integration` marker for live-Postgres tests) |
| Quick run command | `uv run pytest engine/tests/test_<new_module>.py -x` |
| Full suite command | `uv run pytest` (unit); `uv run pytest --run-integration` for live-DB tests (marker convention inferred from `integration` marker + `test_phase5_coverage.py`'s skip-on-empty-table pattern) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| BRIEF-01/02 | Quiet-day brief written+committed, zero-token | unit (renderer) + integration (git commit side effect) | `uv run pytest engine/tests/test_brief_render.py -x` | ❌ Wave 0 |
| BRIEF-03..09 | Section content correctness per data-gap tier | unit, golden-file style (fixed inputs -> expected markdown) | `uv run pytest engine/tests/test_brief_render.py -x` | ❌ Wave 0 |
| LEDGER-04 | Grading wiring calls `grade()` correctly on matured rows | unit (mock `outcome_px`/bench inputs) + integration (real `ohlcv`/`index_daily` lookup) | `uv run pytest engine/tests/test_daily_grading.py -x` | ❌ Wave 0 |
| LEDGER-05/06 | Scorecard aggregation, UNCALIBRATED banner logic | unit, golden-file over a fixed `predictions.jsonl` fixture | `uv run pytest engine/tests/test_scorecard.py -x` | ❌ Wave 0 |
| LEDGER-07 | CI warns on HELD position with no open prediction | unit (pure function over fixture positions+ledger) | `uv run pytest engine/tests/test_ledger_coverage.py -x` | ❌ Wave 0 |
| OVR-01..03 | Override schema validation, append, commit, all 3 categories | unit (mirrors `test_manual_ca_entry.py`'s existing test shape) | `uv run pytest engine/tests/test_record_override.py -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** targeted `uv run pytest engine/tests/test_<module>.py -x`
- **Per wave merge:** `uv run pytest` (full unit suite; skip `integration`-marked tests unless a
  live DSN is set, matching existing CI job split between `schema`/`event-log`/other jobs)
- **Phase gate:** Full suite green (including a new phase-coverage test analogous to
  `engine/tests/test_phase5_coverage.py`, scoped to Phase 6's live-Postgres artifacts) before
  `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/test_brief_render.py` — covers BRIEF-01..09
- [ ] `engine/tests/test_daily_grading.py` — covers LEDGER-04
- [ ] `engine/tests/test_scorecard.py` — covers LEDGER-05/06
- [ ] `engine/tests/test_ledger_coverage.py` — covers LEDGER-07
- [ ] `engine/tests/test_record_override.py` — covers OVR-01..03 (mirror
  `engine/tests/test_manual_ca_entry.py`'s existing test structure, confirm file exists and
  reuse its `read=` injectable-input fixture pattern)
- [ ] Possibly `engine/tests/test_phase6_coverage.py` — live-DB assertions mirroring
  `test_phase5_coverage.py`'s "skip when table empty, assert real ROADMAP criteria when
  populated" pattern, if the planner wants an equivalent end-to-end gate for Phase 6

No new pytest fixtures/framework install needed — `engine/tests/conftest.py`'s existing `pg_conn`
fixture and the `integration` marker registration in `pyproject.toml` already cover what this
phase's tests will need.

## Security Domain

Per `.planning/config.json`, confirm `security_enforcement` status before treating this section as
required — assumed enabled (absent = enabled) per the standard instructions.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | Single-operator local CLI scripts, no auth surface introduced |
| V3 Session Management | No | N/A — no sessions |
| V4 Access Control | No | Local filesystem/git only, no new access boundary |
| V5 Input Validation | Yes | Pydantic models with `extra="forbid"` and `Field(min_length=1)` for free-text reasons — exact pattern already used by `Mute`/`CorporateAction`; override reason field must reject empty/whitespace-only strings per OVR-02 |
| V6 Cryptography | No | No new secrets, no new crypto surface |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via dynamically-built column lists in new brief-rendering queries | Tampering | Always build column lists from schema-module constants (`TRIGGER_COLUMNS`, `RISK_VERDICT_COLUMNS`), never from caller-supplied strings — `engine/etl/db.py`'s `_validate_identifier`/`_IDENT_RE` whitelist is the existing guard for any identifier that must be interpolated |
| Override reason field bypassed via a menu/enum masquerading as free text (violates OVR-02) | Tampering (of the calibration-retuning data OVR-03 depends on) | Enforce `Annotated[str, Field(min_length=1)]` with no `Literal`/enum constraint on the reason field, mirroring `Mute.reason`'s existing pattern; add a test asserting a purely-whitespace or empty string is rejected |

## Sources

### Primary (HIGH confidence — direct codebase reads, verified 2026-08-22)
- `engine/schema/trigger.py`, `engine/schema/risk_verdict.py`, `engine/schema/prediction.py`,
  `engine/schema/mute.py` — current row shapes and validation conventions
- `engine/compute/grader.py` — `grade()` pure-function contract
- `engine/checks/event_log.py`, `engine/checks/validate_ledger.py` — CI check patterns
- `engine/triggers/engine.py`, `engine/risk/engine.py` — daily evaluation orchestration shape,
  confirmed no combined daily entry point exists
- `scripts/build_ledger.py`, `scripts/manual_ca_entry.py` — git-commit and JSONL-append
  conventions
- `ledger/README.md` — JSONL format, immutability rule, "graded fields" mutation carve-out
- `policy/IPS.md`, `policy/conviction-scale.md`, `policy/conviction-scale.yml`,
  `policy/muted_triggers.yml` — policy-file conventions, UNCALIBRATED threshold conflict
- `policy/report-conventions.md` — GOV-05 report-header convention for `reports/`
- `infra/schema.sql` — `ohlcv`, `flow`, `index_daily`, `corporate_actions`, `macro`, `triggers`,
  `risk_verdicts` table definitions
- `pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml` — dependency set, CI/
  pre-commit hook conventions
- `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md` — requirement text,
  phase goals/success criteria, project decision history
- `.planning/phases/06-daily-brief-ledger-automation/06-CONTEXT.md` — locked decisions (D-01..
  D-13), discretion areas, canonical references

### Secondary (MEDIUM confidence)
None — no external web sources were needed for this phase; the entire domain is this project's
own codebase and policy documents.

### Tertiary (LOW confidence)
None.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new libraries; every dependency confirmed present in `pyproject.toml`
- Architecture: HIGH — every integration point (schema shapes, function signatures, table columns)
  read directly from source, not inferred
- Pitfalls: HIGH for codebase-derived pitfalls (verified by direct read); MEDIUM for the
  UNCALIBRATED-threshold conflict and market-wide-scope ambiguity, both flagged as Open Questions
  requiring an operator/planner decision rather than resolved unilaterally here

**Research date:** 2026-08-22
**Valid until:** Stable — this research is scoped to a fixed, already-committed codebase state.
Re-verify only if Phase 5's schemas (`TriggerRow`, `RiskVerdictRow`) or `ledger/predictions.jsonl`'s
shape change before Phase 6 planning begins.
