# Phase 3: Market Data Ingestion - Pattern Map

**Mapped:** 2026-08-14
**Files analyzed:** 24 (net-new/modified)
**Analogs found:** 20 / 24

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `engine/ingest/httpx_fetch.py` | service (HTTP client wrapper) | request-response | `engine/ingest/idx_fetch.py` | role-match (same Fetcher-shaped contract, different transport) |
| `engine/ingest/xbrl.py` | utility (parser/transform) | transform | `engine/ingest/remarks.py` | role-match (total, non-raising decode of an undocumented external format) |
| `engine/ingest/ca_ratio.py` | utility (parser/transform, confidence-gated) | transform | `engine/ingest/remarks.py` | role-match (decode + explicit "unmapped/ambiguous" bucket rather than guessing) |
| `engine/etl/__init__.py` | package init | — | `engine/ingest/__init__.py` | exact |
| `engine/etl/run_log.py` | service (DB idempotency gate) | CRUD | *(none — first Postgres-touching code)* | no analog |
| `engine/etl/ohlcv_flow.py` | etl job (fetch→transform→upsert) | CRUD (batch, date-walked) | `scripts/spike_idx_access.py` | role-match (paced date-walk over `Fetcher`, resumable via a log, `Ok`/`StaleData` branching) |
| `engine/etl/ihsg.py` | etl job (fetch→transform→upsert) | CRUD (batch, month-walked) | `scripts/spike_idx_access.py` | role-match (same date-walk/resumability shape, different endpoint + `httpx` instead of `Fetcher`) |
| `engine/etl/ticker_flags.py` | etl job (fetch→transform→upsert) | CRUD (daily) | `engine/ingest/remarks.py` + `scripts/spike_idx_access.py` | role-match (flag derivation + fetch loop) |
| `engine/etl/announcements.py` | etl job (fetch→transform→upsert, dedup) | CRUD (batch, content-hash dedup) | `scripts/manual_disclosure_entry.py` (`is_duplicate`) + `engine/schema/disclosure.py` | role-match (dedup-before-write + Pydantic record shape) |
| `engine/etl/corporate_actions.py` | etl job (multi-source cross-check + fallback) | CRUD + event-driven (fallback branch) | `scripts/lookup_ref_price.py` (yfinance usage) + `scripts/manual_disclosure_entry.py` (CLI fallback shape) | role-match (composite of two existing patterns) |
| `engine/etl/financials.py` | etl job (fetch→XBRL parse→upsert) | CRUD (batch) | `scripts/spike_idx_access.py` | partial (fetch/pace/resumability shape only; parsing itself is `xbrl.py`'s to define) |
| `engine/etl/ownership.py` | etl job (fetch ZIP→parse→upsert) | CRUD (monthly, file-I/O) | `scripts/spike_idx_access.py` (fetch/log shape) | partial (no existing ZIP/file-I/O analog in repo) |
| `engine/etl/macro.py` | etl job (fetch→transform→upsert) | CRUD (batch) | `scripts/spike_idx_access.py` (fetch/log shape); pagination sub-part has no analog | partial |
| `engine/etl/reconcile.py` | service (comparison/report) | batch/transform | `scripts/lookup_ref_price.py` (yfinance call pattern) | partial (no existing "compare two sources, report a number" analog) |
| `engine/schema/corporate_action.py` | model (Pydantic schema) | transform | `engine/schema/disclosure.py` | exact (frozen, `extra="forbid"`, `model_validator(mode="after")` coherence checks) |
| `engine/schema/tracked_universe.py` | model (Pydantic schema) | transform | `engine/schema/watchlist.py` / `engine/schema/disclosure.py` | role-match (small typed record, discriminated-union style not needed here) |
| `infra/schema.sql` | migration (DDL) | — | `IDX_RESEARCH_BLUEPRINT.md` §5.1 (design doc, not code) | role-match (existing target design requiring correction, not literal code to copy) |
| `universe/tracked.yml` | config | — | `universe/candidates.yml`, `universe/excluded.yml` | exact (same directory, same `schema_version` + list convention) |
| `scripts/manual_ca_entry.py` | script (CLI fallback) | request-response (interactive) | `scripts/manual_disclosure_entry.py` | exact — D-08 explicitly mandates "same shape" |
| `docker-compose.yml` (repo root or `infra/`) | config | — | *(none — first container config in repo)* | no analog |
| `engine/config.py` (modified: add DB connection settings) | config | — | itself (existing `Settings`/`load_settings` pattern) | exact (extend, do not replace) |
| `engine/tests/test_ohlcv_flow_etl.py`, `test_ihsg_etl.py`, `test_ticker_flags_etl.py`, `test_announcements_etl.py`, `test_macro_etl.py`, `test_ownership_etl.py`, `test_reconcile.py`, `test_xbrl_extract.py`, `test_ca_ratio.py`, `test_corporate_action_schema.py` | test | — | `engine/tests/test_idx_fetch.py`, `engine/tests/test_remarks.py`, `engine/tests/test_manual_disclosure_entry.py` | exact (fixture-based, no network, `Fake*`/`Scripted*` doubles) |
| `engine/tests/test_idempotency.py` | test (integration, live Postgres) | — | *(none — first live-DB test in repo)* | no analog |

## Pattern Assignments

### `engine/ingest/httpx_fetch.py` (service, request-response)

**Analog:** `engine/ingest/idx_fetch.py`

**Why this analog, not a fresh design:** BI/KSEI need the exact same shape the codebase already committed to — a `Fetcher`-protocol-satisfying object returning `FetchResult`/`TextFetchResult` (never raising past its own boundary), reusing `engine/ingest/classify.py` and `engine/ingest/result.py` unchanged. Do not invent a second result-type vocabulary for the non-IDX sources.

**Imports pattern** (`engine/ingest/idx_fetch.py` lines 1-33):
```python
from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping
from typing import Protocol, runtime_checkable

from tenacity import (
    RetryCallState, Retrying, retry_if_result,
    stop_after_attempt, stop_after_delay, wait_exponential, wait_random,
)

from engine.ingest.classify import HasHeadersAndText, classify_response, classify_text_response
from engine.ingest.result import (
    REASON_HTTP_ERROR, REASON_RETRIES_EXHAUSTED, FetchResult, StaleData, TextFetchResult,
)
```
Swap `curl_cffi.requests.Session` for `httpx.Client`; `HasHeadersAndText` (a `Protocol` with `status_code`/`headers`/`text`) is already transport-agnostic — `httpx.Response` satisfies it structurally with no adapter needed.

**Core pattern — Fetcher protocol + degrade-not-crash `_get`** (lines 50-63, 106-131):
```python
@runtime_checkable
class Fetcher(Protocol):
    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult: ...
    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult: ...

def _get(self, path: str, *, referer_page: str) -> HasHeadersAndText | StaleData:
    try:
        ...
        return resp
    except Exception as exc:
        # ACCESS-04: a socket timeout or DNS failure is a degraded feed, not a crash.
        return StaleData(feed=path, reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}", retriable=True)
```
**Adapt, do not copy verbatim:** `httpx_fetch.py` has no Cloudflare warm-up/session-pinning step (Pitfall 4 in RESEARCH.md — BI/KSEI need only a realistic `User-Agent` header, not TLS impersonation or a warmed Referer page). Keep the `try/except Exception -> StaleData(..., retriable=True)` shape and the `Fetcher` protocol; drop `_warm_up`/`_warmed_pages`.

**Error handling pattern:** identical `StaleData(feed=..., reason=..., retriable=...)` discriminated-union return, never an exception past the module boundary — this is a hard, load-bearing project convention (CLAUDE.md: "LLM pipelines abort rather than produce analysis they cannot persist" / ACCESS-04's "degrade to `STALE_DATA` rather than crash").

**Testing pattern:** `engine/tests/test_idx_fetch.py`'s `FakeSession`/`RaisingSession` doubles (lines 41-79) — build an equivalent `FakeHttpxClient` that records calls and returns scripted responses; no real network, no real sleeps (inject `sleep` callables per `pace()`'s existing signature at line 168-179).

---

### `engine/ingest/xbrl.py` and `engine/ingest/ca_ratio.py` (utility, transform)

**Analog:** `engine/ingest/remarks.py`

**Core pattern — total, non-raising decode with an explicit "didn't understand this" bucket** (`engine/ingest/remarks.py` lines 29-55):
```python
@dataclass(frozen=True)
class RemarksDecode:
    raw: str
    codes: frozenset[str]
    unmapped: tuple[tuple[int, str], ...]   # non-filler chars NOT in the known set

def decode_remarks(remarks: str | None) -> RemarksDecode:
    """Total, pure decode. Does not throw exceptions. `None`/`""` decode to an empty result."""
    if not remarks:
        return RemarksDecode(raw=remarks or "", codes=frozenset(), unmapped=())
    codes: list[str] = []
    unmapped: list[tuple[int, str]] = []
    for index, char in enumerate(remarks):
        if char == FILLER:
            continue
        if char in SPECIAL_NOTATION_CODES:
            codes.append(char)
        else:
            unmapped.append((index, char))
    return RemarksDecode(raw=remarks, codes=frozenset(codes), unmapped=tuple(unmapped))
```
**Why this is the right analog for `xbrl.py`:** same shape as `detect_format()`/`extract_inline_html()`/`extract_classic_instance()` in 03-RESEARCH.md's Pattern 4 — parse everything you can, and anything you cannot map goes into a visible bucket rather than being silently dropped (RESEARCH.md's Pitfall 3: a uniform `@name` list applied to bank vs. property-sector taxonomies must produce a visible gap, not empty output).

**Why this is the right analog for `ca_ratio.py`:** the module docstring's own framing — "Everything a position-based decode cannot account for is surfaced in `unmapped` rather than silently dropped, because a silently-dropped flag is exactly the failure mode ... cannot tolerate" — is word-for-word the same posture D-08 requires for CA-ratio parsing (ambiguous/low-confidence → visible fallback via `scripts/manual_ca_entry.py`, never a silent guess). Model `RatioCandidate`/`resolve()` (03-RESEARCH.md Pattern 5) as a `RemarksDecode`-shaped frozen dataclass with an explicit `confidence`/`evidence` field, same "pure function over string input, no I/O" discipline.

**Testing pattern:** `engine/tests/test_remarks.py` — one test per behavior bullet, parametrized edge cases (`None`, empty string, case sensitivity), plus a `@pytest.mark.skipif(not FIXTURE.exists())`-guarded test that runs the decoder over a real captured payload and asserts it never raises (lines 99-105). Reuse this exact style for `test_xbrl_extract.py` (over the captured BBCA/CBDK fixtures) and `test_ca_ratio.py` (over captured/synthesized rights-issue text).

---

### `engine/etl/ohlcv_flow.py`, `engine/etl/ihsg.py`, `engine/etl/ticker_flags.py`, `engine/etl/financials.py`, `engine/etl/ownership.py`, `engine/etl/macro.py` (etl jobs)

**Analog:** `scripts/spike_idx_access.py`

This is the strongest available analog for "walk a date/period range, call a paced `Fetcher`, classify the outcome, persist incrementally, be safely resumable" — even though it was written as a one-off spike script, not a production job, its shape is exactly what DATA-17's resumability requirement needs.

**Resumability pattern** (lines 44-56, 91-103):
```python
def already_ok(log_path: Path) -> set[str]:
    if not log_path.exists():
        return set()
    ok: set[str] = set()
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("outcome") == "ok" and "date" in row:
                ok.add(row["date"])
    return ok
```
**Adapt for Phase 3:** replace the JSONL `already_ok()` set with a `run_log`/`etl_run_log` query keyed `(source, date)` per 03-RESEARCH.md Pattern 1 — same "check before fetch, only re-fetch what's missing" idea, backed by Postgres instead of a JSONL sidecar. The `--resume` CLI flag and per-line-flush discipline (Ctrl-C safe) is worth keeping verbatim for any long-running backfill entrypoint (`ohlcv_flow.py`, `financials.py` especially, given the 5-year backfill scale named in D-01's note).

**Outcome classification pattern** (lines 160-171):
```python
def _classify_outcome(result: FetchResult) -> tuple[str, str]:
    if isinstance(result, Ok):
        return "ok", "ok"
    reason = result.reason
    if reason == REASON_RETRIES_EXHAUSTED:
        return "exhausted", reason
    if reason == REASON_CHALLENGE:
        return "challenge", reason
    if reason.startswith(REASON_HTTP_ERROR):
        return "http_error", reason
    return "hard_block", reason
```
Reuse this `isinstance(result, Ok)` branch-then-classify shape directly in every `engine/etl/*.py` job before attempting the upsert — never assume `Ok` and let a `StaleData` value crash on `.data` access.

**Settings/Fetcher wiring pattern** (lines 199-207):
```python
def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)

# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep
```
Reuse this exact "module-level factory + sleep seam" pattern in every ETL job's tests — it is how `test_idx_fetch.py`-style fixture-based tests avoid real network/real sleeps without needing a DI framework.

**Departure from analog:** `spike_idx_access.py` writes fixtures and a JSONL log, not Postgres rows. `engine/etl/*.py` jobs need `ON CONFLICT DO UPDATE` upserts (03-RESEARCH.md Pattern 2) as the terminal step instead of `_write_summary_fixture`. `ihsg.py`/`macro.py`/`ownership.py` use `httpx_fetch.py` instead of `CurlCffiFetcher` per the Architectural Responsibility Map (RESEARCH.md line 83) — do not force BI/KSEI/IHSG traffic through the IDX-specific fetcher.

---

### `engine/etl/announcements.py` (etl job, content-hash dedup)

**Analog:** `scripts/manual_disclosure_entry.py` (`is_duplicate`, lines 62-76) + `engine/schema/disclosure.py`

**Dedup-before-write pattern** (`scripts/manual_disclosure_entry.py` lines 62-76):
```python
def is_duplicate(entry: ManualDisclosureEntry, store: Path) -> bool:
    """Operator-typo guard only -- NOT DATA-14 content-hash deduplication."""
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        ...
```
The docstring itself flags that this is *not* DATA-14's real dedup mechanism — DATA-14 wants `id = sha256(url + title)` as a Postgres primary key with `ON CONFLICT (id) DO NOTHING` (03-RESEARCH.md Pattern 3, matching `IDX_RESEARCH_BLUEPRINT.md` §5.1's `announcements.id` column exactly). Use this file only for the "check-then-skip" *shape*, not its JSONL storage mechanism.

**Retention-window handling:** per RESEARCH.md Pattern 3, `announcements.py` must treat `GetAnnouncement` results before ~2023-07 as absent-by-feed-limitation, not absent-in-reality — surface this the same way `engine/ingest/remarks.py` surfaces `unmapped` chars: as a visible, logged gap, never silently interpreted as "nothing happened."

---

### `engine/etl/corporate_actions.py` (etl job, multi-source cross-check + fallback)

**Analog:** `scripts/lookup_ref_price.py` (yfinance call shape) + `scripts/manual_disclosure_entry.py` (CLI fallback shape, reused directly per D-08)

**yfinance access pattern** (`scripts/lookup_ref_price.py` lines 1-19):
```python
import yfinance as yf
import pandas as pd
...
df = yf.Ticker(f"{ticker}.JK").history(start=..., end=..., auto_adjust=False)
assert not df.empty, f"{ticker}: empty frame -- yfinance fails silently, never trust this"
```
**Load-bearing lesson to carry forward:** yfinance returns an empty frame silently on failure — `corporate_actions.py` must assert/check `len(df) > 0` (or equivalent) exactly like this script does, per CLAUDE.md's Free-tier-limits table ("Empty dataframes returned silently ... Assert `len(df) > 0` on every fetch"). This script is currently a Phase-1 throwaway (`Do NOT add yfinance to project deps` in its own header) — Phase 3 is where `yfinance` graduates to a real dependency; update `pyproject.toml` accordingly and do not leave the throwaway warning in place once it does.

**Fallback CLI pattern:** `scripts/manual_ca_entry.py` is D-08's direct reuse target — see the dedicated section below.

---

### `engine/schema/corporate_action.py` (model, transform)

**Analog:** `engine/schema/disclosure.py` — exact match

**Full pattern to copy** (`engine/schema/disclosure.py` lines 1-38):
```python
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class ManualDisclosureEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    date: dt.date
    ...

    @model_validator(mode="after")
    def _coherent(self) -> ManualDisclosureEntry:
        if self.date > self.entered_at.date():
            raise ValueError("date cannot be in the future relative to entered_at")
        ...
        return self


ManualDisclosureAdapter: TypeAdapter[ManualDisclosureEntry] = TypeAdapter(ManualDisclosureEntry)
```
**Apply directly to the ratio requirement (DATA-05):** per RESEARCH.md's "Don't Hand-Roll" table, the ratio MUST be two `SMALLINT`/`int` fields (`ratio_old_shares`, `ratio_new_shares`), never a `TEXT` column holding `"5:1"` — this is exactly the kind of structural constraint `model_validator(mode="after")` already enforces elsewhere in this schema family (e.g. `WatchlistBase._coherent_base`'s `buy_zone` low/high check in `engine/schema/watchlist.py` lines 49-59). Add a coherence check that both ratio fields are positive integers, mirroring that style.

---

### `engine/schema/tracked_universe.py` and `universe/tracked.yml` (model + config)

**Analog (schema):** `engine/schema/watchlist.py` for the Pydantic-model conventions; **analog (file):** `universe/candidates.yml`/`universe/excluded.yml` for the YAML shape.

**YAML file convention to match exactly** (`universe/candidates.yml`, full file):
```yaml
# Engine-generated weekly by the Phase 6+ screener pipeline (M6). Empty until that pipeline
# exists. Not human-maintained -- do not hand-edit once the screener is live.
schema_version: 1
tickers: []
```
`universe/tracked.yml` should follow the identical `schema_version` + top-level list convention, with a header comment stating its own provenance (operator-authored, decoupled from `watchlist/*.md` per D-02) instead of "engine-generated." Load it through `ruamel.yaml`'s round-trip mode (already a project dependency, already used for frontmatter diff hygiene in `engine/journal/frontmatter_io.py`) if D-02's discretion adds any metadata fields beyond a bare ticker list, to preserve the "a one-ticker add is a one-line diff" property this project already treats as load-bearing.

**Pydantic model pattern:** small, frozen, `extra="forbid"`, ticker validated with the same `Annotated[str, Field(pattern=r"^[A-Z]{4}$")]` used in both `disclosure.py` and `watchlist.py` — do not invent a new ticker-format regex.

---

### `scripts/manual_ca_entry.py` (script, interactive CLI fallback)

**Analog:** `scripts/manual_disclosure_entry.py` — exact match, explicitly mandated by D-08 ("same shape as `scripts/manual_disclosure_entry.py`")

**Full pattern to copy** (`scripts/manual_disclosure_entry.py`, structure):
```python
def prompt_entry(read: Callable[[str], str], *, now: dt.datetime) -> ManualDisclosureEntry:
    ticker = read("Ticker (4 letters, e.g. BBCA): ").strip().upper()
    ...
    return ManualDisclosureAdapter.validate_python({...})

def is_duplicate(entry: ..., store: Path) -> bool: ...
def append_entry(entry: ..., store: Path) -> None: ...
def commit_entry(entry: ..., *, repo_root: Path, store: Path) -> str: ...

def main(argv: list[str]) -> int:
    try:
        entry = prompt_entry(input, now=dt.datetime.now(dt.UTC))
    except ValidationError as exc:
        print(exc)
        return 1
    if is_duplicate(entry, STORE_PATH):
        print("refused: ...")
        return 1
    append_entry(entry, STORE_PATH)
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
    print(f"recorded ... @ {sha}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```
**Copy this file structure almost verbatim**, swapping `ManualDisclosureEntry`/`ManualDisclosureAdapter` for the new `ManualCaRatioEntry` schema (old_shares/new_shares fields, ticker, ex_date, evidence-snippet-shown-to-operator field so they can sanity-check what the automated parser saw before it gave up, per RESEARCH.md Pattern 5's `evidence` field). Keep the `read: Callable[[str], str]`-injected prompt function (testable without real stdin), the `is_duplicate` typo guard, and the `git add` + `git commit` pattern with a scoped commit message prefix (swap `ACCESS-06` for this phase's requirement ID, e.g. `DATA-05`).

**Testing pattern:** `engine/tests/test_manual_disclosure_entry.py` — loads the script by file path via `importlib.util.spec_from_file_location` because `scripts/` is intentionally not a package (lines 18-24). Reuse this exact loader boilerplate for `test_manual_ca_entry.py`.

---

### `infra/schema.sql` (migration, DDL)

**Analog:** `IDX_RESEARCH_BLUEPRINT.md` §5.1 (design reference, not existing code — `infra/` currently holds only `.gitkeep`)

The blueprint's DDL is the starting point but has three call sites requiring correction, already flagged in RESEARCH.md's "State of the Art" table:

1. `corporate_actions.ratio TEXT` (blueprint line `ratio TEXT, -- e.g. "5:2"`) → must become two integer columns per DATA-05 (see `corporate_action.py` section above).
2. `run_log` (blueprint: `pipeline`, `tickers[]`, `status`, no `(source, date)` uniqueness) was designed for the daily-brief pipeline (Phase 6/7), not per-source ETL idempotency — add a purpose-built table or a `run_date DATE` column with a unique index, per RESEARCH.md Pattern 1.
3. `ticker_flags.special_notation TEXT` (blueprint: single string) → must become `TEXT[]` per DATA-10.

Also drop every `SELECT create_hypertable(...)` call behind a feature check (CLAUDE.md §4's "the `create_hypertable()` upgrade path stays one SQL statement away") — Postgres 18 plain tables for this phase, TimescaleDB extension not installed.

---

### `docker-compose.yml` and `engine/config.py` (DB settings)

**No existing docker-compose analog** — this is the first container config in the repo. Match CLAUDE.md's own naming: "Docker Compose: Postgres 18, `idx-data`, `idx-journal`, cron" — Phase 3 only needs the Postgres 18 service (MCP servers are Phase 8).

**`engine/config.py` extension pattern** (existing file, lines 21-45) — add fields the same way `egress_label`/`base_url`/`pace_min_seconds` were added, not a parallel settings class:
```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", env_prefix="IDX_",
        extra="forbid", frozen=True,
    )
    egress_label: str
    base_url: str = "https://www.idx.co.id"
    ...
```
Add `postgres_dsn: SecretStr` (or a non-secret DSN string if the local Docker Compose Postgres has no real credential) following the existing `SecretStr` precedent already used for `github_token` (line 44) — do not create a second `Settings`-like class or a second `.env`-loading mechanism.

## Shared Patterns

### Degrade-not-crash fetch results
**Source:** `engine/ingest/result.py`, `engine/ingest/classify.py`
**Apply to:** every new fetch adapter (`httpx_fetch.py`) and every `engine/etl/*.py` job that consumes a fetch result — never call `.data` on a value without first checking `isinstance(result, Ok)`.
```python
FetchResult = Ok | StaleData
TextFetchResult = TextOk | StaleData
```

### Paced, jittered, bounded retry
**Source:** `engine/ingest/idx_fetch.py` `default_retrying()` (lines 196-209) and `pace()` (lines 168-179)
**Apply to:** IDX-sourced ETL jobs unchanged (reuse `default_retrying`/`fetch_with_retry` directly, per RESEARCH.md's "no new HTTP client should be introduced" for IDX). For BI/KSEI, reuse the *shape* (bounded attempts + wall-clock cap via `tenacity`) with source-appropriate pacing — RESEARCH.md notes no evidence BI/KSEI need the 2-5s IDX floor, but bounded retry is still required project-wide.

### Total, non-raising parse with a visible "unmapped/ambiguous" escape hatch
**Source:** `engine/ingest/remarks.py`
**Apply to:** `xbrl.py` (unknown/sector-mismatched tags), `ca_ratio.py` (ambiguous ratio candidates → D-08's manual fallback), and any future parser touching untrusted external text. Never let "couldn't parse this" collapse into either an exception or a silently-empty result — always a typed, inspectable bucket.

### Frozen, `extra="forbid"` Pydantic schemas with `model_validator(mode="after")` coherence checks
**Source:** `engine/schema/disclosure.py`, `engine/schema/watchlist.py`
**Apply to:** `engine/schema/corporate_action.py`, `engine/schema/tracked_universe.py`, and any Pydantic model wrapping XBRL facts or KSEI ownership rows before they reach Postgres (V5 Input Validation requirement in RESEARCH.md's Security Domain section — validate before any raw-SQL write, never string-format scraped values into SQL).

### `ON CONFLICT DO UPDATE` / `DO NOTHING` upserts, keyed correctly per table
**Source:** RESEARCH.md Pattern 2 (new — no existing DB code in repo to copy from; this is the first Postgres-writing code in this project)
**Apply to:** every `engine/etl/*.py` job's terminal write step. Natural keys: `(ticker, ts)` for `ohlcv`/`flow`/`ticker_flags`/`indicators`; `id` (sha256) for `announcements`; `(ticker, period, statement)` for `financials`; `(ticker, period)` for `ownership`; `(series_id, ts)` for `macro`.

### Module-level factory + injectable sleep seam for offline-testable network code
**Source:** `scripts/spike_idx_access.py` lines 199-207
**Apply to:** every `engine/etl/*.py` job — expose `FETCHER_FACTORY`/`SLEEP` (or equivalent) as monkeypatchable module attributes so tests never touch the network or real wall-clock time.

## No Analog Found

Files with no close match in the codebase (planner should design fresh, informed by RESEARCH.md's patterns rather than an existing file):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `engine/etl/run_log.py` | service | CRUD | First Postgres-touching code in the repo — no existing DB access module to pattern-match. Design per RESEARCH.md Pattern 1 (`(source, date)` idempotency gate); the planner must choose between extending the blueprint's `run_log` table or adding a purpose-built `etl_run_log` table, since neither exists yet. |
| `infra/schema.sql` (as executable DDL, not design doc) | migration | — | `infra/` currently holds only `.gitkeep`. The blueprint's §5.1 SQL is a design reference requiring the three corrections listed above, not literal copy-paste-ready code. |
| `docker-compose.yml` | config | — | First container config in the repo. CLAUDE.md names the target shape ("Postgres 18, `idx-data`, `idx-journal`, cron") but no file exists to copy structure from. |
| `engine/etl/reconcile.py` | service | batch/transform | No existing "compare two independent sources and report a divergence number" module in this codebase. `scripts/lookup_ref_price.py` only supplies the yfinance call convention, not the comparison logic. |
| `engine/tests/test_idempotency.py` | test (integration) | — | First test in the repo requiring a live Postgres connection (`--run-integration` marker per RESEARCH.md's Sampling Rate section). No existing pytest marker/fixture for "requires live Postgres" — must be built from scratch, informed by the existing `scratch_repo`/`scratch_remote` git-fixture pattern in `engine/tests/conftest.py` as a structural (not literal) analog for "spin up disposable real infrastructure per test." |
| `engine/etl/ownership.py` (KSEI ZIP unpacking specifically) | etl job | CRUD + file-I/O | No existing ZIP-extraction code in the repo (Phase 2's `notasi_khusus_page.html` fixture work is HTML, not ZIP). Follow RESEARCH.md's live-verified pipe-delimited-TXT-inside-ZIP shape directly; there is no internal precedent to reconcile it against. |

## Metadata

**Analog search scope:** `engine/ingest/`, `engine/schema/`, `engine/journal/`, `engine/checks/`, `scripts/`, `engine/tests/`, `universe/`, `infra/`, `IDX_RESEARCH_BLUEPRINT.md` §5
**Files scanned:** ~45 (all tracked `.py` files under `engine/` and `scripts/`, both `universe/*.yml`, `engine/config.py`, `pyproject.toml`, blueprint §5.1)
**Pattern extraction date:** 2026-08-14
