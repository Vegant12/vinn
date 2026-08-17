# Phase 2: IDX Access & Host Foundation - Pattern Map

**Mapped:** 2026-08-10
**Files analyzed:** 11
**Analogs found:** 9 / 11

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `engine/ingest/__init__.py` | package-init | — | `engine/journal/__init__.py`, `engine/schema/__init__.py`, `engine/checks/__init__.py` | exact (all empty) |
| `engine/ingest/result.py` | model | transform | `engine/schema/prediction.py` (typed-record style, no Protocol precedent exists) | role-match |
| `engine/ingest/classify.py` | utility | transform | `engine/checks/repo_hygiene.py` (`violations()` — pure function classifying raw input into named outcomes) | role-match |
| `engine/ingest/idx_fetch.py` | service | request-response | `scripts/lookup_ref_price.py` (only existing external-HTTP-fetch code) + `engine/checks/security_identity.py` (subprocess/session-style helper with `_prefixed` internals) | partial — no analog does paced/retried HTTP; nearest precedent for "external I/O with an assert/fail-loud discipline" is `lookup_ref_price.py` |
| `engine/config.py` (or `engine/settings.py` — location undecided, see below) | config | request-response | `engine/schema/position.py` (Pydantic v2 model conventions: `ConfigDict(extra="forbid")`, `Annotated[...,Field(...)]`) | role-match (schema style only; no settings-loader precedent exists) |
| `scripts/manual_disclosure_entry.py` | utility/CLI | event-driven (operator-triggered) + file-I/O | `scripts/build_ledger.py` | **exact** — RESEARCH.md already names this analog explicitly and the skeleton in RESEARCH.md was derived from it |
| `engine/tests/test_idx_fetch.py` | test | request-response (mocked) | `engine/tests/test_ledger.py` (fixture/assertion style, `_load_*` helpers) | role-match |
| `engine/tests/test_classify.py` | test | transform (fixture-based) | `engine/tests/test_repo_hygiene.py` (pure-function-over-fixture-input test style) | role-match |
| `engine/tests/test_manual_disclosure_entry.py` | test | file-I/O + git integration | `engine/tests/conftest.py` (`scratch_repo`/`scratch_remote` fixtures) + `engine/tests/test_ledger.py` (real-git assertion style) | exact (fixtures), role-match (assertions) |
| `engine/tests/test_settings.py` | test | config-loading | `engine/tests/test_position_schema.py` (Pydantic validation-failure test style — not read in full but follows same repo convention as `test_watchlist_schema.py`) | role-match |
| `.env.example` (if created) | config | — | `.gitignore` (pattern for what stays out of git) | no direct analog — new file type for this repo |

## Pattern Assignments

### `engine/ingest/idx_fetch.py` (service, request-response)

**Analog:** `scripts/lookup_ref_price.py` (external HTTP conventions) — thin analog; RESEARCH.md's Pattern 1/3 are the primary source since no in-repo Fetcher/retry precedent exists.

**Fail-loud discipline to copy** (`scripts/lookup_ref_price.py`, lines 13-16):
```python
assert not df.empty, f"{ticker}: empty frame -- yfinance fails silently, never trust this"
rows = df[df.index.date == d.date()]          # exact date match; index is tz-aware 00:00+07:00
assert len(rows) == 1, f"{ticker}: {day} is not a trading day, or duplicate bars"
```
Apply the same "never trust a silent empty/degraded response" discipline in `CurlCffiFetcher` — this is exactly what ACCESS-03's content-type check exists to enforce, just at the HTTP layer instead of the dataframe layer.

**Subprocess/session helper style to copy** (`engine/checks/security_identity.py`, lines 21-22, showing the repo's convention for a small internal helper function that wraps an external call):
```python
def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout
```
Mirror this shape for `_warm_up`/session-management internals in `CurlCffiFetcher` — private, single-purpose, typed return.

**Primary pattern source is RESEARCH.md itself** (already synthesized against this repo's conventions — `Protocol` + dataclass results, matching `engine/schema/`'s `Annotated`/`Literal` typing style): see RESEARCH.md "Pattern 1: Fetcher Protocol with a Wired-But-Unimplemented Fallback" and "Pattern 3: Tenacity Retry with Jitter and a Hard Cap" — copy those verbatim as the starting skeleton, not `lookup_ref_price.py`, which is explicitly marked "throwaway, Phase 1 only. Do NOT add yfinance to project deps" and must not be imported from.

**Docstring/module-header convention** (every module in this repo opens with a one-line purpose + requirement-ID docstring, e.g. `engine/journal/frontmatter_io.py` line 1, `engine/checks/security_identity.py` lines 1-10). Apply the same to `idx_fetch.py`: state ACCESS-01/02 and point at `CLAUDE.md §3.1` as the source recipe, the way `frontmatter_io.py` points at its own verification note.

---

### `engine/ingest/classify.py` (utility, transform)

**Analog:** `engine/checks/repo_hygiene.py`

**Core pattern — pure function classifying raw input into named outcomes** (lines 36-44):
```python
def violations(rows: list[tuple[str, int]]) -> Iterator[str]:
    for path, size in rows:
        suffix = PurePosixPath(path).suffix.lower()
        if suffix in FORBIDDEN_SUFFIXES:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02)"
        elif suffix in ALSO_FORBIDDEN:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02, extended denylist D-22)"
        if size > MAX_BYTES:
            yield f"{path}: {size} bytes exceeds {MAX_BYTES} (GOV-02)"
```
`classify_response()` (RESEARCH.md Pattern 2) should follow this same "walk the input, branch on named conditions, return/yield a typed outcome — never raise mid-walk" shape. No network calls, no side effects, fully unit-testable against fixture input — exactly like `violations()` is tested against fixture `rows` tuples in `test_repo_hygiene.py`, not against a real git repo.

**Named-constant-at-module-top convention** (`repo_hygiene.py` lines 9-18):
```python
MAX_BYTES = 1_048_576  # 1 MiB, GOV-02
FORBIDDEN_SUFFIXES = frozenset({".csv", ".pdf", ".png", ".parquet"})
```
Apply to `classify.py`: define the `"Just a moment"` challenge-page marker string and the `application/json` content-type expectation as named module-level constants (not inline literals), each with an ACCESS-03 comment, matching this style.

---

### `engine/ingest/result.py` (model, transform)

**Analog:** `engine/schema/prediction.py` (typed-record discipline) — the *shape* (dataclass sum type, not Pydantic) is new to this repo; RESEARCH.md Pattern 2 is the direct source. What to copy from `prediction.py` is the **discipline**, not the base class:

**Discriminated/exhaustive typing convention** (`engine/schema/position.py`, lines 105-107):
```python
Position = Annotated[PositionHolding | PositionSold, Field(discriminator="status")]
PositionAdapter: TypeAdapter[Position] = TypeAdapter(Position)
PositionListAdapter: TypeAdapter[list[Position]] = TypeAdapter(list[Position])
```
`FetchResult = Ok | StaleData` (RESEARCH.md Pattern 2) is this repo's first **non-Pydantic** discriminated union, but should still expose an equally explicit, named module-level type alias exactly like this — do not leave `Ok | StaleData` as an inline annotation scattered across call sites; name it once in `result.py` and import the alias everywhere else (matches how every caller of `Position`/`PositionAdapter` imports from `engine/schema/position.py` rather than re-deriving the union).

**`frozen=True` / immutable-record convention** — every schema model in this repo (`position.py` line 21, implicitly via `frozen=True`) treats a record as an immutable fact once constructed. Apply `@dataclass(frozen=True)` to both `Ok` and `StaleData` (already shown correctly in RESEARCH.md Pattern 2) — this is the load-bearing repo-wide convention to preserve, not a RESEARCH.md invention.

---

### `engine/config.py` — Settings for OPS-08 (config, no direct analog)

**No analog found in this repo** — there is no existing `pydantic-settings` usage anywhere in `engine/`. Nearest available convention is the Pydantic v2 `BaseModel` style from `engine/schema/position.py` / `engine/schema/prediction.py`, which should still govern field style even though the base class differs (`BaseSettings` from `pydantic_settings`, not `BaseModel`):

**Style to copy** (`engine/schema/prediction.py`, lines 13-16):
```python
class PredictionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
```
Mirror `extra="forbid"` on the new `Settings(BaseSettings)` class so an unrecognized `.env` key fails loudly at startup (OPS-08's explicit "a missing required var fails loudly at startup, not at first use" requirement, RESEARCH.md Validation Architecture table) — same failure-mode philosophy as every other schema in this repo, just enforced at load time instead of git-commit time.

**Planner note:** RESEARCH.md's "Recommended Project Structure" does not name a location for this file. `engine/config.py` (sibling to `engine/ingest/`, `engine/journal/`, `engine/schema/`) is the natural placement matching this repo's flat `engine/<concern>/` layout, but the planner should confirm before implementation — this is a genuine gap between CONTEXT.md/RESEARCH.md and the existing tree, not a hidden decision already made.

---

### `scripts/manual_disclosure_entry.py` (utility/CLI, event-driven + file-I/O)

**Analog:** `scripts/build_ledger.py` — **exact match**, already the basis for RESEARCH.md's own skeleton.

**`git()` subprocess helper to copy verbatim in shape** (lines 42-45):
```python
def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
```

**Module header / usage-docstring convention** (lines 1-9):
```python
"""scripts/build_ledger.py -- LEDGER-01/02. Mechanically build ledger/predictions.jsonl.

Reads thesis_hash straight from the committed git object (never hand-transcribed), discovers
tickers from positions/*.md rather than hardcoding them (positions/ is ever-held, not
currently-held -- see D-26), and writes one honestly-backdated PredictionRow per HOLDING position.

Usage: uv run python scripts/build_ledger.py [commit-ish]
    commit-ish defaults to HEAD.
"""
```
Copy this shape for `manual_disclosure_entry.py`: one-line purpose + requirement ID (ACCESS-06), a note on *why* the script exists (per Pitfall 5 in RESEARCH.md — do not guess Phase 3's `announcements` schema), and a `Usage:` line.

**REPO_ROOT / target-path convention** (lines 23-24):
```python
REPO_ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = REPO_ROOT / "ledger" / "predictions.jsonl"
```
Use the identical `Path(__file__).resolve().parents[1]` idiom; per RESEARCH.md's Anti-Patterns section, point the target constant at a **new, self-contained path** (e.g. `disclosures/manual/entries.jsonl`), not at a guessed `announcements` table shape.

**Validate-then-write-then-commit shape** (lines 59-130, condensed) — the script: (1) computes/discovers input, (2) builds one or more Pydantic-validated rows via `model_validate(...)` with every field explicit (not `**kwargs` splatting), (3) serializes with `model_dump_json()`, (4) writes with `encoding="utf-8", newline="\n"` (repo-wide convention also seen in `frontmatter_io.py` line 61), (5) prints a one-line confirmation per row. Apply the same five-step shape; the RESEARCH.md skeleton (`ManualDisclosureEntry` Pydantic model in the Code Examples section) already follows this — the missing piece to add from `build_ledger.py` is steps 4-5 (write + commit + confirmation print), which the RESEARCH.md skeleton stops short of (`# ... append + git add + git commit ...`).

**`main(argv)` / `raise SystemExit(main(sys.argv))` entrypoint convention** (lines 59, 133-134) — identical in both `build_ledger.py` and `lookup_ref_price.py`'s absence of one (note: `lookup_ref_price.py` is the one script that does *not* follow this convention — it's plain top-level script code, marked throwaway). Follow `build_ledger.py`'s `main(argv)`/`SystemExit` shape for `manual_disclosure_entry.py`, not `lookup_ref_price.py`'s shape, since the manual-entry script is a reusable operator tool, not a throwaway.

---

### Test files

**Analog for `test_idx_fetch.py`, `test_manual_disclosure_entry.py`:** `engine/tests/test_ledger.py`

**`_load_*` helper + module-level constants convention** (lines 21-33):
```python
REPO_ROOT = Path(__file__).resolve().parents[2]
LEDGER_PATH = REPO_ROOT / "ledger" / "predictions.jsonl"

pytestmark = pytest.mark.skipif(
    not LEDGER_PATH.exists(), reason="ledger/predictions.jsonl not built yet"
)
```
If `test_manual_disclosure_entry.py` needs a similar "skip until the target exists" guard (unlikely, since it uses `scratch_repo`), this is the pattern; otherwise the `scratch_repo`/`scratch_remote` fixtures below are the primary pattern.

**Analog for `test_manual_disclosure_entry.py`'s git integration:** `engine/tests/conftest.py`

**Fixture to reuse directly (not re-derive)** (lines 18-27):
```python
@pytest.fixture
def scratch_repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.invalid")
    git(tmp_path, "config", "user.name", "test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8", newline="\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path
```
RESEARCH.md's Validation Architecture table already flags this: "can reuse the existing `scratch_repo`/`scratch_remote` fixtures from `engine/tests/conftest.py` directly, no new fixture infrastructure needed." Import from `conftest.py` (pytest auto-discovers it) rather than duplicating a scratch-git setup.

**Analog for `test_classify.py`:** `engine/tests/test_repo_hygiene.py` (fixture-driven pure-function test, not read in full this session but confirmed to exist at `engine/tests/test_repo_hygiene.py` and named directly in RESEARCH.md's Wave 0 Gaps table as the sibling-style precedent for fixture-based, no-network classification tests). Two new fixture files are needed per RESEARCH.md: a saved real `GetStockSummary` JSON response and a saved Cloudflare challenge-page HTML body, captured live during Spike 1 execution — **do not fabricate these fixtures**, per RESEARCH.md's explicit instruction.

---

## Shared Patterns

### Module docstring / requirement-ID header
**Source:** Every file in `engine/` (`engine/journal/frontmatter_io.py` lines 1-11, `engine/checks/security_identity.py` lines 1-10, `engine/schema/prediction.py` line 1)
**Apply to:** All new files in `engine/ingest/`, `engine/config.py`, `scripts/manual_disclosure_entry.py`
```python
"""<module path> -- <REQ-ID(s)>. <one-line purpose>.

<optional: why this exists / what it must never do / cross-reference to another module>
"""
from __future__ import annotations
```
Every existing module opens with this shape; `from __future__ import annotations` is present in 100% of files read this session.

### `subprocess.run(["git", ...], check=True, capture_output=True, text=True)` git helper
**Source:** `scripts/build_ledger.py` lines 42-45, `engine/checks/security_identity.py` lines 21-22, `engine/tests/conftest.py` lines 12-15
**Apply to:** `scripts/manual_disclosure_entry.py`'s git commit step
```python
def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
```
Three independent files already implement this identical helper — treat it as the canonical repo idiom, not a coincidence. (No shared `engine/git_utils.py` exists yet; each file re-defines it locally. Follow the existing precedent of local re-definition rather than introducing a new shared module unless the planner explicitly decides to consolidate — that would be a scope decision beyond this phase.)

### Pydantic v2 model discipline: `extra="forbid"`, `Annotated[..., Field(...)]`, `model_validator(mode="after")`
**Source:** `engine/schema/position.py` lines 18-76, `engine/schema/prediction.py` lines 13-57, `engine/schema/watchlist.py` lines 22-60
**Apply to:** `ManualDisclosureEntry` in `scripts/manual_disclosure_entry.py` (already shown in RESEARCH.md's Code Examples using `ConfigDict(extra="forbid")` — confirmed as the correct repo convention), and `engine/config.py`'s `Settings` class
```python
class PredictionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ...
    @model_validator(mode="after")
    def _coherent(self) -> PredictionRow:
        if self.matures_at != self.made_at + dt.timedelta(days=self.horizon_days):
            raise ValueError("matures_at must equal made_at + horizon_days")
        return self
```
Cross-field validation always lives in a `@model_validator(mode="after")` method, never scattered `field_validator`s — apply the same if `ManualDisclosureEntry` or `Settings` needs cross-field checks (e.g. "URL required for certain announcement types" if the planner adds that rule).

### File-write encoding convention
**Source:** `engine/journal/frontmatter_io.py` lines 60-62, `scripts/build_ledger.py` line 128
**Apply to:** Any new file this phase writes (manual-entry JSONL, saved test fixtures)
```python
Path(path).write_text(text, encoding="utf-8", newline="\n")
```
Always explicit `encoding="utf-8", newline="\n"` — never bare `write_text(text)`. This is what keeps diffs clean across OSes and is called out explicitly in `frontmatter_io.py`'s comments as load-bearing, not incidental.

### `main(argv) -> int` / `raise SystemExit(main(sys.argv))` entrypoint
**Source:** `scripts/build_ledger.py` lines 59, 133-134; `engine/checks/repo_hygiene.py` lines 47, 60-61; `engine/checks/security_identity.py` lines 89, 100-101
**Apply to:** `scripts/manual_disclosure_entry.py`
```python
def main(argv: list[str]) -> int:
    ...
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```
Universal across every operator-facing/CI-facing script in this repo — three independent files confirm it.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `engine/ingest/idx_fetch.py`'s `Fetcher` `Protocol` + `tenacity`-wrapped retry | service | request-response | No existing code in this repo performs external paced/retried HTTP against a third party, and no existing code uses `typing.Protocol`. RESEARCH.md Patterns 1 & 3 are the authoritative source for this file — use them directly rather than searching further; nothing closer exists in-repo. |
| `engine/ingest/classify.py`'s content-type/challenge-page detection logic | utility | transform | Genuinely new problem domain (HTTP response classification) with no repo precedent beyond the general "pure function returns named outcomes" shape borrowed from `repo_hygiene.py`. RESEARCH.md Pattern 2 is authoritative. |
| `engine/config.py` `Settings(BaseSettings)` | config | — | No `pydantic-settings` usage exists anywhere in the repo yet (confirmed: `pyproject.toml` has no such dependency). Only the sibling `pydantic.BaseModel` conventions transfer; the `.env`-loading mechanics themselves have no in-repo precedent. |
| Playwright stub (`PlaywrightFetcher`) | service | request-response | By design (D-05) this is a one-method `NotImplementedError` stub with no real logic — no analog needed or useful; RESEARCH.md Pattern 1 shows the ~6-line shape in full. |

## Metadata

**Analog search scope:** `engine/` (all subpackages), `scripts/`, `engine/tests/`, `.gitignore`, `pyproject.toml`, `RUNBOOK.md`
**Files scanned:** `engine/schema/position.py`, `engine/schema/prediction.py`, `engine/schema/watchlist.py`, `engine/journal/frontmatter_io.py`, `engine/checks/repo_hygiene.py`, `engine/checks/security_identity.py`, `engine/checks/event_log.py`, `scripts/build_ledger.py`, `scripts/lookup_ref_price.py`, `engine/tests/conftest.py`, `engine/tests/test_ledger.py`, all `engine/*/__init__.py`, `.gitignore`, `pyproject.toml`, `RUNBOOK.md` (Account security section)
**Pattern extraction date:** 2026-08-10
**Note:** This phase's core access-engineering patterns (Fetcher protocol, content-type classifier, tenacity retry) have **no in-repo analog** — RESEARCH.md's own Architecture Patterns section (Patterns 1-3) is the authoritative source for those three files, already written in this repo's idiom (Protocol/dataclass typing style, docstring conventions). The planner should treat RESEARCH.md Patterns 1-3 as load-bearing code to copy, with this document's "Shared Patterns" section layered on top for cross-cutting conventions (module headers, git helper, Pydantic discipline, file-write encoding, entrypoint shape) that RESEARCH.md's patterns don't fully specify.
