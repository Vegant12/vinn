# Phase 7: Scheduling, Delivery & Operations - Pattern Map

**Mapped:** 2026-08-23
**Files analyzed:** 9 (new) + 1 (modified)
**Analogs found:** 9 / 9

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `engine/schema/run_log.py` | model | CRUD (append) | `engine/schema/override.py` | exact |
| `ledger/run_log.jsonl` | model (data file) | event-driven (append-only) | `ledger/overrides.jsonl` | exact |
| `ledger/README.md` (append a `run_log.jsonl` section) | config/doc | — | `ledger/README.md`'s existing `overrides.jsonl` section | exact |
| `scripts/notify_daily.py` | utility/service | request-response (shell out to `alerter`) | `scripts/record_override.py` (CLI shape + subprocess pattern) | role-match |
| `scripts/ack_callback.py` | utility/service | CRUD (patch one field) | `engine/ledger/store.py::write_graded_fields` (mutation-guard pattern) + `scripts/record_override.py` (CLI/commit wrapper) | exact (logic) / role-match (CLI) |
| `scripts/daily_engine.py` (MODIFIED — add run-log append + notify steps) | controller/orchestrator | batch/event-driven | itself (existing `step()`/commit pattern) | exact |
| `engine/checks/watchdog_logic.py` (pure decision function, per research's Wave-0 gap) | utility (CI check) | transform (pure function over JSONL) | `engine/checks/ruleset_lock.py` (`verify_current`-style pure function + thin `main()` CLI wrapper) | exact |
| `.github/workflows/daily-watchdog.yml` | config (CI workflow) | event-driven (scheduled) | `.github/workflows/ci.yml` (job structure, `actions/checkout`, `permissions:` block, `uv sync --frozen`) | role-match |
| `launchd/com.idxresearch.dailyengine.plist` | config | event-driven (OS scheduler) | none in-repo (external OS config) | no analog |
| `engine/tests/test_run_log_schema.py`, `test_ack_callback.py`, `test_watchdog_logic.py`, `test_daily_engine_idempotent.py`, `test_alert_gate.py` | test | — | `engine/tests/test_record_override.py`, `engine/tests/test_ledger_store.py` | exact |

## Pattern Assignments

### `engine/schema/run_log.py` (model, CRUD/append)

**Analog:** `engine/schema/override.py` (full file read — `/Volumes/Samsung SSD 990 EVO Plus Media/Documents/GitHub/idx-research/engine/schema/override.py`)

**Imports pattern** (lines 13-23 of override.py):
```python
from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
```
Mirror exactly — `RunLogRow` needs no cross-schema imports (`TriggerId`/`CheckId` etc. are override-specific), just `pydantic` + stdlib.

**Core schema pattern** (lines 25-30, 40-55 — Literal enums declared as module constants + `BaseModel` with `extra="forbid", frozen=True`):
```python
OverrideCategory = Literal["RISK_BLOCK", "MATERIALITY", "GAP_REFUSAL"]
OperatorDecision = Literal[
    "PROCEED", "ESCALATE", "DOWNGRADE_TO_NO_ACTION", "FORCE_RATING_CHANGE"
]
OVERRIDE_CATEGORIES: tuple[OverrideCategory, ...] = get_args(OverrideCategory)

class OverrideEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    id: UUID
    ts: dt.date
    category: OverrideCategory
    ...
```
Apply directly to `RunLogRow`: `schema_version: Literal[1]`, `date: dt.date`, `status: Literal["OK", "PARTIAL", "FAILED"]` (see research's `run_status()` derivation, `07-RESEARCH.md` lines 438-449), `tickers_covered: tuple[str, ...]` or `int`, `token_usage: Annotated[int, Field(ge=0)]`, `blocking_gap: bool`, `committed: bool`, `commit_sha: str | None`, `errors: tuple[str, ...] = ()`, `ack_at: dt.datetime | None = None`. **Do not** make `RunLogRow` `frozen=True` if `ack_callback.py` needs `model_copy(update=...)` — follow `PredictionRow`'s un-frozen convention instead (see `engine/schema/prediction.py`, no `frozen=True` in its `ConfigDict`) since `ack_at` is a single mutable-once field, exactly like `PredictionRow`'s six graded fields.

**Validator pattern** (lines 57-124, `@model_validator(mode="after")`):
```python
@model_validator(mode="after")
def _coherent(self) -> OverrideEntry:
    if not self.reason.strip():
        raise ValueError(...)
    ...
    return self
```
Use the same shape for `RunLogRow._coherent`: enforce `status == "OK" or errors` (a PARTIAL/FAILED row must carry at least one error string — mirrors `GAP_REFUSAL requires blocked_field` at line 77-80), and `ack_at is None or status != "FAILED"` style coherence checks as needed.

**Module-level export pattern** (lines 127-128):
```python
OVERRIDE_COLUMNS: tuple[str, ...] = tuple(OverrideEntry.model_fields)
OverrideEntryAdapter: TypeAdapter[OverrideEntry] = TypeAdapter(OverrideEntry)
```
Mirror as `RUN_LOG_COLUMNS` / `RunLogRowAdapter`.

---

### `ledger/run_log.jsonl` (append-only data file)

**Analog:** `ledger/overrides.jsonl` (format) + `ledger/predictions.jsonl` (mutation-once precedent for `ack_at`)

**Format precedent** (`ledger/README.md` lines 9-22, `overrides.jsonl` section lines 213-242):
- One JSON object per line, LF-terminated, UTF-8, fixed key order matching the Pydantic model's declaration order.
- Sample row shape from `ledger/overrides.jsonl` (read directly):
```json
{"schema_version":1,"id":"...","ts":"2026-08-20","category":"RISK_BLOCK",...}
```
- **Immutability rule to add to `ledger/README.md`:** run_log.jsonl is append-only with **one narrow mutation carve-out** — only `ack_at` may ever be patched after the row is written, once, going from `null` to a timestamp. This is closer to `predictions.jsonl`'s "six graded fields, mutate once" precedent (`ledger/README.md` lines 24-31) than to `overrides.jsonl`'s "no mutation carve-out at all" (lines 222-226). State this explicitly in the new README section so future readers don't assume `overrides.jsonl`'s stricter rule applies.

**Writer:** `scripts/daily_engine.py` itself (analogous to how `overrides.jsonl` is written only by `scripts/record_override.py`, README lines 215-217) — one designated writer, no Postgres mirror (git-only JSONL is authoritative for v1, same D-07 rationale).

**Patcher:** `scripts/ack_callback.py`, whose only allowed mutation is `ack_at` — directly modeled on `write_graded_fields`'s allow-list guard (see below).

---

### `scripts/notify_daily.py` (utility, request-response to `alerter` subprocess)

**Analog:** `scripts/record_override.py` (CLI shape, `subprocess.run` usage, `main(argv, ...)` testable signature)

**Subprocess pattern** (record_override.py lines 42-45, 139-165):
```python
def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()
```
Mirror this exact shape for invoking `alerter`:
```python
def run_alerter(*args: str) -> str:
    return subprocess.run(
        ["alerter", *args], check=True, capture_output=True, text=True
    ).stdout.strip()
```
Use the research's own worked example (`07-RESEARCH.md` lines 316-331) for the actual flag set (`-title`, `-message`, `-actions "Acknowledge"`, `-timeout`, `-open`).

**Testable-CLI pattern** (record_override.py lines 182-210, `main(argv, *, read: Callable | None = None) -> int`): give `notify_daily.py` a `main(argv, *, run: Callable[..., str] | None = None) -> int` so tests can inject a fake `alerter` invocation without shelling out — same dependency-injection shape used for `read` in `record_override.py`.

**Do not** follow `record_override.py`'s interactive `input()`-prompt UX — `notify_daily.py` is called non-interactively from `daily_engine.py`, so it should take structured arguments (day, quiet/action, decisions count, brief path) directly, closer to a pure function wrapped by a thin CLI, per `engine/checks/ruleset_lock.py`'s `main(argv) -> int` shape (lines 169-179).

---

### `scripts/ack_callback.py` (utility, CRUD patch)

**Analog:** `engine/ledger/store.py::write_graded_fields` (mutation-allow-list guard — this is the load-bearing pattern) + `scripts/record_override.py` (commit-wrapper shape)

**Mutation-guard pattern** (`engine/ledger/store.py` lines 82-124, read in full above):
```python
GRADED_FIELDS: tuple[str, ...] = (
    "graded_at", "outcome_px", "raw_return", "bench_return", "alpha", "hit",
)

def write_graded_fields(path: Path, updates: Mapping[UUID, Mapping[str, object]]) -> int:
    rows = read_predictions(path)
    by_id: dict[UUID, PredictionRow] = {row.id: row for row in rows}

    for row_id, patch in updates.items():
        unknown = set(patch) - set(GRADED_FIELDS)
        if unknown:
            raise ValueError(
                f"only the graded fields {GRADED_FIELDS} may be mutated; refused "
                f"{sorted(unknown)} (ledger/README.md immutability rule)"
            )
        row = by_id.get(row_id)
        if row is None:
            raise KeyError(f"no prediction with id {row_id} in {path}")
        if row.graded_at is not None:
            raise ValueError(f"prediction {row_id} is already graded ...")
    ...
    lines = [row.model_dump_json() for row in new_rows]
    content = "\n".join(lines) + "\n" if lines else ""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    return changed
```
This is **exactly** the shape `ack_callback.py` needs: a `write_ack(path, updates: Mapping[date_or_id, Mapping[str, object]])` function with `ALLOWED_ACK_FIELDS = ("ack_at",)`, validate-then-write-whole-file, reject any row already carrying a non-null `ack_at` (mirrors the `already graded` re-mutation guard), and the identical `"\n".join(lines) + "\n" if lines else ""` empty-file-safe join idiom. Read the whole function (lines 82-124) directly when implementing — don't paraphrase the validate-first/write-second ordering, it's a correctness property (a rejected update must leave the file byte-identical).

**Commit-wrapper pattern** (`scripts/record_override.py` lines 153-165, `commit_entry`):
```python
def commit_entry(entry: OverrideEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(["git", "add", str(rel_store)], cwd=repo_root, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", _commit_subject(entry)], cwd=repo_root, check=True, capture_output=True, text=True)
    return git("rev-parse", "--short", "HEAD", cwd=repo_root)
```
`ack_callback.py` should commit its one-line diff the same way, with its own `_commit_subject` (e.g. `f"ack(DELIV-04): {day.isoformat()} acknowledged at {ack_at.isoformat()}"`).

---

### `scripts/daily_engine.py` (MODIFIED — controller/orchestrator)

**Analog:** itself — extend the existing `step()`/outcome/commit pattern, do not introduce a parallel mechanism.

**Existing step-wrapping pattern** (`scripts/daily_engine.py` lines 150-156, 157-204):
```python
def step(name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
        errors.append(f"{name}: {exc}")
        return None
```
Add two new steps in this exact style after the existing commit block (lines 245-270): `step("run-log", lambda: append_run_log_row(...))` and `step("notify", lambda: notify_daily.main([...]))`. Both must be wrapped identically — a notification failure or run-log write failure must never cost the day its brief, same rationale as every other step in this file (see module docstring lines 22-25).

**Status derivation** — use research's own worked function verbatim (`07-RESEARCH.md` lines 438-449), built from the existing `DailyRunOutcome` dataclass fields (`skipped`, `committed`, `errors`) already returned by `run_date()` (lines 57-71, 272-286). Do not parse `reports/daily/*.md` to recover status — `DailyRunOutcome` already has everything needed (Pitfall 5, research lines 417-433).

**`add_paths`/commit pattern to extend** (lines 239-247):
```python
add_paths = [str(brief_path.relative_to(repo_root))]
if scorecard_md and scorecard_path.exists():
    add_paths.append(str(scorecard_path.relative_to(repo_root)))
if ledger_path.exists():
    add_paths.append(str(ledger_path.relative_to(repo_root)))

subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True, capture_output=True, text=True)
```
Add `ledger/run_log.jsonl`'s path to this same `add_paths` list so the run-log row lands in the **same commit** as the brief — this satisfies OPS-07's "committed status file" without a second commit, consistent with the file's existing single-commit-per-day contract.

---

### `engine/checks/watchdog_logic.py` (pure decision function for the GH Actions watchdog)

**Analog:** `engine/checks/ruleset_lock.py::verify_current` (pure function returning `list[str]` problems) + its thin `main(argv) -> int` CLI wrapper

**Pattern** (ruleset_lock.py lines 64-126, 169-179):
```python
def verify_current(lock: list[dict[str, str]] | None = None) -> list[str]:
    """Problems with the lock as it stands, as a list of human-readable strings (empty == OK)"""
    ...
    return problems

def main(argv: list[str]) -> int:
    problems = verify_current()
    ...
    for problem in problems:
        print(f"::error title=ruleset_lock::{problem}", file=sys.stderr)
    return 1 if problems else 0
```
Apply directly: `watchdog_decision(rows: Sequence[RunLogRow], *, today: dt.date) -> list[str]` returns human-readable problems (empty == all clear) given `today`'s row (missing row, `status != "OK"`, or `blocking_gap is True`); `main(argv)` reads `ledger/run_log.jsonl` via `engine.ledger.store`-style JSONL parsing (see `read_predictions`, `engine/ledger/store.py` lines 42-79, for the exact "trailing-newline / blank-line / bad-JSON raises with line number" discipline to reuse) and exits 1 with `::error` annotations when `watchdog_decision` is non-empty. This is the unit-testable core the research's Wave-0 gap (`test_watchdog_logic.py`) requires — keep `.github/workflows/daily-watchdog.yml` as a thin wrapper calling `python -m engine.checks.watchdog_logic`, exactly as `ruleset_lock.py` is invoked from `ci.yml` line 109 (`uv run python -m engine.checks.ruleset_lock`).

---

### `.github/workflows/daily-watchdog.yml` (CI workflow)

**Analog:** `.github/workflows/ci.yml` (job/step structure, `permissions:` block, `actions/checkout` + `astral-sh/setup-uv` + `uv sync --frozen` boilerplate)

**Job skeleton pattern** (`ci.yml` lines 1-19, 41-59):
```yaml
name: ci
on: [push, pull_request, workflow_dispatch]
permissions:
  contents: read

jobs:
  hygiene:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v9.0.0
        with:
          enable-cache: true
      - run: uv sync --frozen
      - name: GOV-02 repo hygiene (extensions + size)
        run: uv run python -m engine.checks.repo_hygiene
```
`daily-watchdog.yml` should follow this exactly: `on: schedule:` (per research's cron `"35 11 * * 1-5"`, `07-RESEARCH.md` lines 456-458), `permissions: contents: read` (no PAT needed, research finding 3), `actions/checkout@v7` + `astral-sh/setup-uv@v9.0.0` + `uv sync --frozen`, then a single step running `uv run python -m engine.checks.watchdog_logic` (not inline `grep`, contrary to the research's minimal illustrative example at lines 468-480 — use the pure Python module above so the same logic is unit-tested and CI-invoked identically, per the research's own Wave-0 gap and `ruleset_lock.py`'s precedent of a real module rather than inline shell parsing).

---

## Shared Patterns

### Append-only JSONL + Pydantic schema (the dominant cross-cutting pattern for this phase)
**Source:** `engine/ledger/store.py` (reader/writer), `engine/schema/override.py` (model), `ledger/README.md` (documented contract)
**Apply to:** `engine/schema/run_log.py`, `ledger/run_log.jsonl`, `scripts/ack_callback.py`, `engine/checks/watchdog_logic.py`
```python
# Read-with-line-numbered-errors idiom (engine/ledger/store.py lines 42-79) — reuse verbatim
# for reading ledger/run_log.jsonl in watchdog_logic.py and ack_callback.py.
raw = path.read_text(encoding="utf-8")
lines = raw.split("\n")
if lines and lines[-1] == "":
    content_lines = lines[:-1]
else:
    raise LedgerFormatError(f"{path}: file must end with exactly one trailing newline")
```

### Subprocess-driven git commit wrapper
**Source:** `scripts/record_override.py::commit_entry` / `scripts/daily_engine.py` (inline `git add` + conditional `git diff --cached --quiet` + `git commit`)
**Apply to:** `scripts/ack_callback.py`, and the run-log append inside `scripts/daily_engine.py` (which should ride the *existing* commit, not create a second one — see daily_engine.py section above)
```python
diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True)
committed = False
if diff_check.returncode != 0:
    subprocess.run(["git", "commit", "-m", subject], cwd=repo_root, check=True, capture_output=True, text=True)
    committed = True
```

### Pure-function-plus-thin-CLI-wrapper (for anything CI calls)
**Source:** `engine/checks/ruleset_lock.py` (`verify_current`/`verify_append_only` vs. `main`)
**Apply to:** `engine/checks/watchdog_logic.py`; also recommended for `scripts/notify_daily.py`'s body-composition logic (compose the notification text as a pure function, shell out to `alerter` only in `main`)

### `::error title=...` GitHub annotation convention
**Source:** `engine/checks/event_log.py` line 73, `engine/checks/ruleset_lock.py` line 177
**Apply to:** `engine/checks/watchdog_logic.py`'s `main()` — keep the same `::error title=<CheckName>::<message>` format so failures render consistently in the Actions UI alongside every other CI gate in this repo.

### Testable `main(argv, *, <injectable> : Callable | None = None) -> int` CLI signature
**Source:** `scripts/record_override.py::main` (lines 182-210)
**Apply to:** `scripts/notify_daily.py`, `scripts/ack_callback.py` — never call `sys.exit()` or hard-code `input()`/`subprocess` inside logic that must be unit-tested; inject the side-effecting callable as a keyword-only parameter defaulting to the real one.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `launchd/com.idxresearch.dailyengine.plist` | config | event-driven (OS scheduler) | No prior OS-level scheduler config exists in this repo (Phase 2-6 are all Postgres/git/CI-only). Use `07-RESEARCH.md` Pattern 1 (lines 244-285) as the template directly — it was assembled from the `launchd.plist(5)` man page, not from repo precedent. |
| `pmset repeat wakeorpoweron` setup (likely documented in a `launchd/README.md` or `docs/ops.md`, not a versioned config file since `pmset` state lives in system config, not a file) | config/doc | — | Same reason — no in-repo precedent for host power-management config; this is an operator runbook step, not application code. Follow `07-RESEARCH.md` Pattern 2 (lines 292-308). |

## Metadata

**Analog search scope:** `engine/schema/`, `engine/ledger/`, `engine/checks/`, `scripts/`, `.github/workflows/`, `ledger/`
**Files scanned:** `engine/schema/override.py`, `engine/schema/prediction.py`, `engine/ledger/store.py`, `ledger/README.md`, `ledger/overrides.jsonl`, `ledger/predictions.jsonl`, `scripts/record_override.py`, `scripts/daily_engine.py`, `engine/checks/event_log.py`, `engine/checks/ruleset_lock.py`, `.github/workflows/ci.yml`, `engine/tests/test_record_override.py`
**Pattern extraction date:** 2026-08-23
