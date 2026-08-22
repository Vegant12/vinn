# Phase 6: Daily Brief & Ledger Automation - Pattern Map

**Mapped:** 2026-08-22
**Files analyzed:** 10
**Analogs found:** 10 / 10 (all role-match or better; no pure "no analog" files)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `scripts/daily_engine.py` | controller/orchestrator (CLI) | request-response (batch, per-date) | `engine/triggers/engine.py::main`/`write_date` + `engine/risk/engine.py::main`/`write_date` (composed) | role-match (composition of two exact analogs, no single existing "run everything" file) |
| `engine/brief/render.py` | service (pure function) | transform (typed rows -> markdown string) | `scripts/build_ledger.py` (typed-model -> serialized-artifact discipline); no markdown precedent exists, so also lean on `policy/report-conventions.md`'s header spec | role-match — genuinely new surface, closest precedent is "no templating library, plain string-building over Pydantic rows" |
| `engine/brief/gaps.py` | service (pure function, classifier) | transform | `engine/triggers/context.py::unevaluable` / `TriggerRunRow.unevaluable_count` (binary precedent to extend into 3 tiers) | partial match — new classification logic, informed by not equal to existing binary signal |
| `engine/brief/scorecard.py` | service (aggregation) | batch/transform | `scripts/build_ledger.py` (reads `positions/*.md` + git, writes one artifact) combined with `engine/checks/validate_ledger.py` (JSONL row iteration/validation over `predictions.jsonl`) | role-match |
| `engine/schema/override.py` | model (Pydantic schema) | CRUD (single-append) | `engine/schema/mute.py` (`Mute`/`MuteFile`, free-text `reason` field, `model_validator` coherence checks) | exact |
| `engine/checks/ledger_coverage.py` | CI check (validator) | request-response (CI exit-code) | `engine/checks/validate_ledger.py` (JSONL line-by-line validation, `::error title=` printf, `main(argv)` -> int exit code shape) | exact |
| `scripts/record_override.py` | controller (interactive CLI) | event-driven (human-triggered, one event per invocation) | `scripts/manual_ca_entry.py` (prompt → validate → duplicate-check → append → commit) | exact |
| `ledger/overrides.jsonl` | data file (append-only log) | event-driven / append-only | `ledger/manual_corporate_actions.jsonl` / `ledger/predictions.jsonl` (JSONL, LF-terminated, one Pydantic-validated line per event) | exact |
| `reports/daily/{date}.md` | report artifact | transform (rendered output) | none exist yet under `reports/` — spec lives in `policy/report-conventions.md`'s header convention + blueprint Appendix A.1/A.2 structure | partial match (spec exists, no worked example file) |
| `reports/scorecard.md` | report artifact | batch/transform | same as above; content spec is CONTEXT.md D-12, aggregation shape follows `engine/brief/scorecard.py` | partial match |

## Pattern Assignments

### `scripts/daily_engine.py` (orchestrator, request-response/batch)

**Analogs:** `engine/triggers/engine.py` (CLI `main`, arg parsing, per-date try/except loop) and `engine/risk/engine.py` (identical shape, `write_date` composition)

**Imports pattern** (from `engine/triggers/engine.py` lines 17-27, adapt to compose both engines):
```python
from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import Any

import psycopg

from engine.etl import calendar, db
from engine.triggers.engine import write_date as write_triggers
from engine.risk.engine import write_date as write_risk
```

**CLI arg pattern** (`engine/triggers/engine.py` lines 535-556, `engine/risk/engine.py` lines 277-296 — identical shape, copy verbatim, same flag names/defaults):
```python
def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.daily_engine",
        description="Compose trigger eval -> risk eval -> LEDGER-04 maturity/grade -> "
        "brief render -> commit, for one trading date.",
    )
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD, a single date")
    parser.add_argument("--dry-run", action="store_true",
                         help="evaluate and print a summary, writing nothing")
    parser.add_argument("--dsn", type=str, default=None,
                         help="Postgres DSN, default: IDX_POSTGRES_DSN")
    return parser.parse_args(argv)
```

**Orchestration/connection pattern** (per RESEARCH Open Question 3 and `engine/triggers/engine.py::main` docstring lines 566-578 — one shared connection, opened once, reused across every step):
```python
def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    if not args.date:
        print("--date is required")
        return 1
    day = dt.date.fromisoformat(args.date)

    with db.connect(args.dsn) as conn:
        if not calendar.is_trading_day(conn, day):
            print(f"{day.isoformat()} is not a trading day; nothing to do")
            return 0
        trigger_outcome = write_triggers(conn, day=day)
        risk_rows = write_risk(conn, day=day)
        # LEDGER-04 maturity scan + grade() call, then brief render, then commit
        ...
    return 0
```

**Error handling pattern** (`engine/triggers/engine.py` lines 594-604 and `engine/risk/engine.py` lines 325-333 — one bad date/step must not silently abort; both files use identical `except Exception as exc:  # noqa: BLE001` + printed summary + `had_error` flag):
```python
try:
    outcome = evaluate_date(conn, day=day) if args.dry_run else write_date(conn, day=day)
    print(_summarize(day, outcome))
except Exception as exc:  # noqa: BLE001 -- one bad date must not abort the rest
    print(f"{day.isoformat()}: ERROR {exc}")
    had_error = True
```

**Commit pattern for the brief output** (compose with `scripts/manual_ca_entry.py::commit_entry`, see below): one `git add` + one `git commit` covering `reports/daily/{date}.md` (+`reports/scorecard.md` when changed), per RESEARCH's Primary Recommendation.

---

### `engine/brief/render.py` (service, pure function, transform)

**Analog:** No direct precedent file (first markdown-rendering module in the repo). Follow the **anti-pattern warning** in RESEARCH: no Jinja2, no templating library — plain f-strings / string-building functions over already-validated Pydantic row objects, exactly as `scripts/build_ledger.py` builds `PredictionRow` objects and serializes with `model_dump_json()` rather than a template.

**Core pattern — pure function over typed rows, no I/O inside**:
```python
# Mirrors scripts/build_ledger.py's discipline: gather typed rows first (git/DB reads happen
# in the caller / daily_engine.py), then a pure function turns rows into the final artifact.
def render_brief(
    *,
    day: dt.date,
    trigger_rows: tuple[TriggerRow, ...],
    risk_rows: tuple[RiskVerdictRow, ...],
    matured_predictions: tuple[GradedPrediction, ...],
    corporate_actions: tuple[CorporateActionRef, ...],
    market_context: MarketContext,
    gap_report: GapReport,
    model_version: str = "deterministic",
) -> str:
    ...
    return "\n".join(sections)
```

**Header convention** (mandatory, from `policy/report-conventions.md` lines 16-18, GOV-05 — every file under `reports/` needs this; quiet-day brief uses `model_version: deterministic`):
```yaml
---
model_version: deterministic
generated_at: 2026-08-22T17:15:00+07:00
pipeline: daily-brief
---
```

**Evidence-rendering pattern (D-05)** — pull straight from `TriggerRow.evidence` (JSONB dict), no invented prose, e.g.:
```python
# TriggerRow.evidence is dict[str, object] (engine/schema/trigger.py line 58) — render its
# values verbatim/formatted, never synthesize interpretive text.
f"{row.trigger_id}: " + ", ".join(f"{k}={v}" for k, v in row.evidence.items())
```

**Risk-verdict rendering** — `RiskVerdictRow.limit_value`/`observed_value` are already pre-formatted display TEXT (`engine/schema/risk_verdict.py` lines 44-48) specifically so the brief never re-derives units — render them directly, do not reformat.

**Error handling:** none needed inside — this is a pure function; the orchestrator's own per-step try/except (see `daily_engine.py` above) is the only error boundary.

---

### `engine/brief/gaps.py` (service, pure function, classifier — BRIEF-08/09)

**Analog:** `engine/triggers/context.py::unevaluable` (binary precedent) and `TriggerRunRow.unevaluable_count` (`engine/schema/trigger.py` lines 89-105) — extend, do not replace.

**Core pattern (new logic, no direct copy exists)** — three-tier classification per CONTEXT.md D-01..D-04:
```python
GapTier = Literal["STRUCTURAL", "DEGRADED", "BLOCKING"]

# D-03: BLOCKING is narrow and mechanical -- trace the fired trigger's rule definition to
# the specific fields it reads (a per-trigger_id field-dependency table, Claude's discretion
# per CONTEXT.md), then check those specific fields for unevaluable/STALE_DATA status.
```

**Trigger-to-field dependency lookup** — build as a `Mapping[TriggerId, tuple[str, ...]]` module-level constant, mirroring `TRIGGER_CLASS: Mapping[TriggerId, TriggerClass]` in `engine/schema/trigger.py` lines 35-41 (same dict-keyed-by-`TriggerId` idiom):
```python
# Same idiom as TRIGGER_CLASS (engine/schema/trigger.py) -- one canonical mapping, never
# re-derived ad hoc per call site.
TRIGGER_REQUIRED_FIELDS: Mapping[TriggerId, tuple[str, ...]] = {
    "T_STOP": ("bar.close",),
    "T_RSI": ("indicators.rsi14",),
    ...
}
```

---

### `engine/brief/scorecard.py` (service, aggregation — LEDGER-05/06)

**Analog:** `scripts/build_ledger.py` (discover holdings from `positions/*.md`, iterate, aggregate) + `engine/checks/validate_ledger.py` (JSONL line-by-line read/validate pattern for `predictions.jsonl`)

**Reading predictions.jsonl pattern** (`engine/checks/validate_ledger.py` lines 33-65 — read raw text, split lines, `json.loads` + `PredictionRow.model_validate` per line):
```python
raw = target.read_text(encoding="utf-8")
rows: list[PredictionRow] = []
for line in raw.splitlines():
    if not line.strip():
        continue
    row = PredictionRow.model_validate(json.loads(line))
    rows.append(row)
```

**Reading the canonical UNCALIBRATED threshold** — per CONTEXT.md D-13 (revised) and RESEARCH's Pitfall 3: read `policy/conviction-scale.md`/`.yml` as the single source, never hardcode, mirroring the existing `test_conviction_prose_matches_yaml` cross-file consistency enforcement. Do NOT duplicate the number into a new `policy/IPS.md` entry.

**Aggregation shape** — plain Python over `PredictionRow` objects filtered to `graded_at is not None` and `hit is not None` (excludes HOLD/null per Phase 4 D-05, `engine/compute/grader.py` lines 29/63-64):
```python
graded = [r for r in rows if r.graded_at is not None and r.hit is not None]
hit_rate = sum(1 for r in graded if r.hit) / len(graded) if graded else None
```

---

### `engine/schema/override.py` (model — OVR-01..03)

**Analog:** `engine/schema/mute.py` — near-exact structural match: `BaseModel`, `extra="forbid"`, `frozen=True`, mandatory free-text reason, `model_validator(mode="after")` coherence checks.

**Imports pattern** (`engine/schema/mute.py` lines 20-27):
```python
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
```

**Free-text-reason-mandatory pattern** (`engine/schema/mute.py` line 38, exact copy target for OVR-02's "never a menu selection" requirement):
```python
reason: Annotated[str, Field(min_length=1)]
```
Do NOT constrain `reason` with a `Literal`/enum — that is precisely the violation OVR-02 forbids (see Security Domain note in RESEARCH: `Field(min_length=1)` with no `Literal` constraint, plus a test asserting whitespace-only is rejected).

**Model shape** (adapt `Mute`'s frozen/forbid config; three OVR categories per D-08 share one schema — a `category: Literal["RISK_BLOCK_OVERRIDE", "MATERIALITY_RECLASSIFICATION", "GAP_REFUSAL_OVERRIDE"]` discriminator field is a reasonable per-D-08 shape, planner's exact field naming is discretion per CONTEXT.md):
```python
class OverrideEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    category: Literal["RISK_BLOCK", "MATERIALITY", "GAP_REFUSAL"]
    ts: dt.date
    reason: Annotated[str, Field(min_length=1)]
    ...

    @model_validator(mode="after")
    def _coherent(self) -> OverrideEntry:
        ...
        return self
```

**Column-tuple-from-schema idiom** (`engine/schema/trigger.py` line 108, `engine/schema/mute.py` has no direct column-tuple use since Mute is YAML-stored — but if `overrides.jsonl` ever needs a fixed key order, mirror `TRIGGER_COLUMNS: tuple[str, ...] = tuple(TriggerRow.model_fields)`).

---

### `engine/checks/ledger_coverage.py` (CI check — LEDGER-07)

**Analog:** `engine/checks/validate_ledger.py` — exact shape: read file(s), validate, collect `errors: list[str]`, print `::error title=<ID>::{msg}` lines, `main(argv) -> int`.

**Imports pattern** (`engine/checks/validate_ledger.py` lines 13-21):
```python
from __future__ import annotations

import json
import sys
from pathlib import Path

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.prediction import PredictionRow
```

**GitHub Actions error-annotation pattern** (`engine/checks/validate_ledger.py` lines 67-70, also `engine/checks/event_log.py` lines 72-73 — identical `::error title=` convention across both check modules):
```python
if errors:
    for msg in errors:
        print(f"::error title=LEDGER-07::{msg}")
    return 1
print(f"LEDGER-07 OK: {len(holdings)} HELD position(s) checked.")
return 0
```

**Cross-artifact check pattern** — glob `positions/*.md` filtered to `status: HOLDING` (mirror `scripts/build_ledger.py::discover_holdings`, lines 48-56) and cross-reference against `predictions.jsonl` rows with `graded_at is None` (an "open" prediction):
```python
for path in sorted(Path("positions").glob("*.md")):
    post = read_thesis_file(path)
    position = PositionAdapter.validate_python(post.metadata)
    if isinstance(position, PositionHolding):
        # check position.security_id has >=1 open (graded_at is None) prediction row
        ...
```

**Note:** `engine/checks/event_log.py` is explicitly NOT a template for writer logic (RESEARCH anti-pattern) — it is a pure CI diff-checker with no append/write. Its `::error title=` print convention IS worth copying; its markdown-table-row-diffing logic is not relevant here.

---

### `scripts/record_override.py` (interactive CLI — OVR-01..03)

**Analog:** `scripts/manual_ca_entry.py` — this is the file to copy almost verbatim per RESEARCH's Primary Recommendation. Same five-function shape: `prompt_entry`, `is_duplicate`, `append_entry`, `commit_entry`, `main`.

**Full imports pattern** (`scripts/manual_ca_entry.py` lines 22-38, adapt target schema):
```python
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from engine.schema.override import OverrideEntry, OverrideEntryAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = REPO_ROOT / "ledger" / "overrides.jsonl"
```

**Hand-parsed CLI, never argparse, for interactive prompts** (`scripts/manual_ca_entry.py` lines 45-53 comment + `188-194` — `argparse`'s `--help`/error paths call `sys.exit()` directly, which breaks `main()`'s testability as a plain function):
```python
def main(argv: list[str], *, read: Callable[[str], str] | None = None) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0
    reader = read or input
    ...
```

**Prompt → validate pattern** (`scripts/manual_ca_entry.py` lines 62-119 — `ask()` helper with prefill fallback, then a single `*Adapter.validate_python(...)` call at the end so validation errors surface in one place):
```python
def prompt_entry(read: Callable[[str], str], *, now: dt.datetime) -> OverrideEntry:
    def ask(prompt: str) -> str:
        return read(prompt).strip()

    ticker = ask("Ticker (4 letters, e.g. BBRI): ").upper()
    category = ask("Category [RISK_BLOCK|MATERIALITY|GAP_REFUSAL]: ").upper()
    reason = ask("Reason (free text, required -- never a menu selection): ").strip()
    ...
    return OverrideEntryAdapter.validate_python({...})
```

**Duplicate-guard pattern** (`scripts/manual_ca_entry.py` lines 122-136 — operator-typo guard on a natural key, NOT content dedup):
```python
def is_duplicate(entry: OverrideEntry, store: Path) -> bool:
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("ticker") == entry.ticker and row.get("ts") == entry.ts.isoformat() \
                and row.get("category") == entry.category:
            return True
    return False
```

**Append pattern** (`scripts/manual_ca_entry.py` lines 139-142, exact copy — `newline="\n"` discipline is load-bearing per `ledger/README.md`'s JSONL format spec):
```python
def append_entry(entry: OverrideEntry, store: Path) -> None:
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")
```

**Commit pattern** (`scripts/manual_ca_entry.py` lines 145-167, exact copy target):
```python
def _commit_subject(entry: OverrideEntry) -> str:
    return f"ovr(OVR-0{...}): {entry.ticker} {entry.category} — {entry.reason[:60]}"

def commit_entry(entry: OverrideEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(["git", "add", str(rel_store)], cwd=repo_root, check=True,
                    capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", _commit_subject(entry)], cwd=repo_root,
                    check=True, capture_output=True, text=True)
    return git("rev-parse", "--short", "HEAD", cwd=repo_root)
```

**Main entry point** (`scripts/manual_ca_entry.py` lines 188-216, exact copy target — validate, duplicate-check, append, commit, print confirmation with short SHA):
```python
def main(argv: list[str], *, read: Callable[[str], str] | None = None) -> int:
    reader = read or input
    try:
        entry = prompt_entry(reader, now=dt.datetime.now(dt.UTC))
    except (ValidationError, ValueError) as exc:
        print(exc)
        return 1
    if is_duplicate(entry, STORE_PATH):
        print(f"refused: duplicate override for {entry.ticker}")
        return 1
    append_entry(entry, STORE_PATH)
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
    print(f"recorded override for {entry.ticker} -> {STORE_PATH.relative_to(REPO_ROOT)} @ {sha}")
    return 0
```

---

### `ledger/overrides.jsonl` (data file — append-only)

**Analog:** `ledger/manual_corporate_actions.jsonl` / `ledger/predictions.jsonl` (per `ledger/README.md`)

**Format convention** (`ledger/README.md` lines 9-22): one JSON object per line, LF-terminated, UTF-8, fixed key order matching the Pydantic model's declaration order, JSONL not CSV (GOV-02 bans `.csv`).

**Immutability convention** (`ledger/README.md` lines 24-30): append-only. Unlike `predictions.jsonl`'s narrow "graded fields" mutation carve-out, `overrides.jsonl` per D-07/D-08 has **no mutation carve-out at all** — every row is a one-time, dated, reasoned event and stays as-written forever.

**README documentation pattern to follow** — `ledger/README.md` documents each JSONL file's writer script, schema module, and validation status in its own `##` section (see `manual_disclosures.jsonl` lines 147-168 and `manual_corporate_actions.jsonl` lines 170-211 as the two worked examples). Add a matching `## overrides.jsonl (OVR-01..03)` section documenting: written only by `scripts/record_override.py`, schema in `engine/schema/override.py`, not validated by `validate_ledger.py` (scoped to `predictions.jsonl` by exact path, same carve-out `manual_disclosures.jsonl` gets).

---

### `reports/daily/{date}.md` and `reports/scorecard.md` (report artifacts)

**Analog:** No worked example exists yet (target directories are `.gitkeep`-only per CONTEXT.md's Integration Points). Spec source is `policy/report-conventions.md` (GOV-05 header) + blueprint Appendix A.1/A.2 (structure, with D-05's LLM-prose correction).

**Mandatory header** (`policy/report-conventions.md` lines 16-18 — every file under `reports/` needs this, both files):
```yaml
---
model_version: deterministic
generated_at: 2026-08-22T17:15:00+07:00
pipeline: daily-brief
---
```
For `reports/scorecard.md`, use `pipeline: scorecard`.

**Writing/commit pattern**: same `git add` + `git commit` two-step as `scripts/manual_ca_entry.py::commit_entry` — the orchestrator (`scripts/daily_engine.py`) commits `reports/daily/{date}.md` (+`reports/scorecard.md` when it changed) in one commit per BRIEF-01, mirroring the manual-entry scripts' commit shape (not a per-file commit).

## Shared Patterns

### Prompt → Validate → Append → Commit (OVR-01..03)
**Source:** `scripts/manual_ca_entry.py` (full file, 220 lines)
**Apply to:** `scripts/record_override.py`
Hand-parsed CLI (never `argparse` for interactive prompts — `sys.exit()` breaks testability), a `prompt_entry()` returning a validated Pydantic model via a single `*Adapter.validate_python(...)` call, `is_duplicate()` as an operator-typo guard (not content dedup) on a natural key, `append_entry()` opening in `"a"` mode with `newline="\n"`, `commit_entry()` running `git add` then `git commit -m <structured subject>`.

### Column-list-from-schema-constant idiom
**Source:** `engine/triggers/engine.py::_load_indicators` (lines 92-110), `TRIGGER_COLUMNS`/`RISK_VERDICT_COLUMNS` in `engine/schema/trigger.py`/`engine/schema/risk_verdict.py`
**Apply to:** any brief-rendering query against `triggers`/`risk_verdicts`/`indicators`/etc.
```python
column_list = ", ".join(TRIGGER_COLUMNS)
query = "SELECT " + column_list + " FROM triggers WHERE ts = %(day)s"
```
Never hand-write a `SELECT` column literal — always build from the schema module's own `tuple(RowModel.model_fields)` constant, so the query stays in sync with the schema for free (Pitfall 4 in RESEARCH).

### DELETE-before-upsert idiom (stale-row cleanup)
**Source:** `engine/triggers/engine.py::write_date` (lines 461-527), `engine/risk/engine.py::write_date` (lines 211-269)
**Apply to:** only if Phase 6 adds a new Postgres table (unlikely — `overrides` stays git-only JSONL per D-07). Not needed for `ledger/overrides.jsonl` or `reports/*.md`, which are append-only/regenerate-in-place artifacts, not upserted tables. Included here for completeness in case the planner decides a `graded_predictions_cache` or similar typed table is warranted.
```python
conn.execute(
    "DELETE FROM triggers WHERE ts = %(day)s AND ticker = ANY(%(tickers)s::text[]) "
    "AND NOT (trigger_id = ANY(%(fired)s::text[]))",
    {"day": day, "tickers": [ticker], "fired": fired_ids},
)
```

### Report header YAML convention (GOV-05)
**Source:** `policy/report-conventions.md` lines 6-22
**Apply to:** `reports/daily/{date}.md`, `reports/scorecard.md`
```yaml
---
model_version: deterministic
generated_at: 2026-08-22T17:15:00+07:00
pipeline: daily-brief
---
```
`model_version: deterministic` for any report produced with no LLM in the loop (this entire phase, per D-05).

### `::error title=<ID>::` CI-annotation convention
**Source:** `engine/checks/validate_ledger.py` lines 67-70, `engine/checks/event_log.py` lines 72-73
**Apply to:** `engine/checks/ledger_coverage.py`
```python
print(f"::error title=LEDGER-07::{msg}")
```

### grade() call shape (LEDGER-04)
**Source:** `engine/compute/grader.py` (68 lines, full file) + `engine/schema/prediction.py`
**Apply to:** the maturity-scan step inside `scripts/daily_engine.py`
```python
from engine.compute.grader import grade

result = grade(
    prediction,
    outcome_px=outcome_close,            # ohlcv.close WHERE ticker=... AND ts=matures_at
    bench_start=ihsg_close_at_made_at,   # index_daily.close WHERE index_code='COMPOSITE' AND ts=made_at
    bench_end=ihsg_close_at_matures_at,  # index_daily.close WHERE index_code='COMPOSITE' AND ts=matures_at
)
# result.raw_return, result.bench_return, result.alpha, result.hit (None for HOLD)
```
`grade()` is a pure function — no DB handle inside it. The maturity-scan caller (new code) does the `ohlcv`/`index_daily` lookups and passes plain floats in. Per `ledger/README.md`'s immutability rule, only the graded fields (`graded_at`, `outcome_px`, `raw_return`, `bench_return`, `alpha`, `hit`) may be mutated on an existing `predictions.jsonl` row — nothing else.

## No Analog Found

None outright — every file has at least a role-match or partial-match analog. The two weakest matches (`reports/daily/{date}.md`, `reports/scorecard.md`) have no worked example file to copy structure from, but their conventions are fully specified in `policy/report-conventions.md` and CONTEXT.md D-12, so the planner should treat those as the authoritative spec rather than search further for a codebase analog.

## Metadata

**Analog search scope:** `scripts/`, `engine/schema/`, `engine/checks/`, `engine/triggers/`, `engine/risk/`, `engine/compute/`, `ledger/`, `policy/` (all read directly, per RESEARCH.md's own verified-2026-08-22 codebase reads — this PATTERNS.md performed no new search, it reads the same files RESEARCH.md already names and extracts line-numbered excerpts from them)
**Files scanned:** 13 (scripts/manual_ca_entry.py, engine/triggers/engine.py, engine/risk/engine.py, engine/compute/grader.py, engine/schema/mute.py, engine/schema/trigger.py, engine/schema/risk_verdict.py, engine/schema/prediction.py, engine/checks/event_log.py, engine/checks/validate_ledger.py, policy/report-conventions.md, ledger/README.md, scripts/build_ledger.py)
**Pattern extraction date:** 2026-08-22
