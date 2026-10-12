---
phase: 25-a2-integration-with-ta-evidence
reviewed: 2026-10-12T00:00:00Z
depth: standard
files_reviewed: 11
files_reviewed_list:
  - engine/ta/finding_grammar.py
  - engine/ta/catalog.py
  - engine/schema/analysis_artifact.py
  - mcp_servers/envelope.py
  - mcp_servers/idx_data/tools/technical.py
  - mcp_servers/idx_data/server.py
  - engine/analysis/ta_evidence_check.py
  - engine/analysis/citation_resolver.py
  - engine/analysis/dispatch.py
  - scripts/daily_engine.py
  - .claude/agents/a2.md
findings:
  critical: 0
  warning: 3
  info: 5
  total: 8
status: issues_found
---

# Phase 25: Code Review Report

**Reviewed:** 2026-10-12
**Depth:** standard
**Files Reviewed:** 11
**Status:** issues_found

## Summary

The phase-25 design is sound: one grammar module, catalog rows shared by the MCP tools and the
verifier, exact Decimal equality, fail-closed dispatch guard. No critical or security issues found
(tools are read-only, Ticker is regex-constrained, no SQL in the new module, no free-text values).
The warnings are gaps where the PIPE-20 guarantee can be bypassed or does not reach R3.

## Warnings

### WR-01: A2 artifact that fails the PIPE-20 check stays committed and readable by R3

**File:** `engine/analysis/dispatch.py:330-338` (with `mcp_servers/idx_journal/tools/reads.py:459-491`)
**Issue:** On a failed check the call is marked `ok=False`, so the A2 id is dropped from
`analysts_run` in the R3 prompt. But the artifact is already committed, and
`read_analysis_artifacts` returns every `.md` in `analysis/<ticker>/<date>/` (no agent_ids filter
is applied unless R3 passes one). R3 can therefore read and cite unverified/mismatched A2 TA
figures; `verify_synthesis` only compares R3's citations to the A2 artifact itself, so a wrong
number resolves OK. The "R3 is not pointed at the artifact" comment is a prompt hint, not an
enforcement.
**Fix:** Pass the verified analyst ids into the R3 prompt as the explicit `agent_ids` to read
("call read_analysis_artifacts with agent_ids=[...]") and/or have the check path move/tombstone the
failed artifact, or make `verify_synthesis` callers reject citations to agents not in the succeeded
set.

### WR-02: TA-ness is decided by raw `label.startswith("TA ")`, so a label with leading whitespace or different case escapes grammar, verification and zero-tolerance

**File:** `engine/ta/finding_grammar.py:29-30`; used at `engine/schema/analysis_artifact.py:262,312`,
`engine/analysis/ta_evidence_check.py:29`, `engine/analysis/citation_resolver.py:186`
**Issue:** A finding labelled `" TA daily close"` (leading space) or `"ta daily close"` is not a TA
finding: it skips `TA_LABEL_RE`, the scalar/source checks, the A4/A5 ban and `verify_ta_findings`,
yet reads as a TA figure. Duplicate detection and `resolve_citations` match labels via `_collapse`
(whitespace-normalised), so R3 can cite it; there `is_ta_label(citation.label)` is also False, so
the 1e-6 relative tolerance applies instead of exact equality (D-25-04). An LLM drifting on a label
silently opts out of PIPE-20.
**Fix:** Normalise before testing and reject near-misses:
```python
def is_ta_label(label: str) -> bool:
    return label.strip().casefold().startswith("ta ")
```
and in `_a2_discipline`/`Finding` reject labels where `label != label.strip()` or where
`is_ta_label(label)` but `not label.startswith("TA ")`. In `resolve_citations` use
`is_ta_label(_collapse(citation.label))`.

### WR-03: Data-condition ValueErrors are masked or unguarded, contradicting D-25-02

**File:** `engine/analysis/ta_evidence_check.py:70-72`; `mcp_servers/idx_data/tools/technical.py:96-106,121`
**Issue:** (a) `verify_ta_findings_live` wraps `full_catalog(...)` in `except (StalePivotsError,
ValueError)` and continues; a catalog label collision or grammar break (`_row`/`full_catalog` raise
ValueError) is reported as "UNVERIFIABLE: stale pivots or no bars", hiding an engine/catalog bug.
(b) In the tools, only `compute_ta_evidence_for` is inside the try in `_evidence`; `setup_rows` and
`levels_rows` can raise `ValueError` (`_row` grammar/scalar guard, `_tf` raises StopIteration) and
would surface as a tool error rather than the documented gap envelope.
**Fix:** Catch only `StalePivotsError`/no-bars around compute; log the ValueError from catalog
building at error level and give it a distinct problem string (e.g. `PIPE-20 CATALOG-ERROR`). In the
tools, build rows inside a guard that logs and returns the gap envelope.

## Info

### IN-01: `$` in grammar regexes accepts a trailing newline

**File:** `engine/ta/finding_grammar.py:17-22`
**Issue:** `re.compile(...$)` with `.match` matches `"TA daily close\n"` and `"123\n"`. Harmless
today (unresolved/numeric-equal), but it weakens "one scalar" and a label that differs from the
catalog.
**Fix:** Use `\Z` or `fullmatch`.

### IN-02: Private helper imported across modules

**File:** `engine/analysis/ta_evidence_check.py:21`
**Issue:** imports `_collapse` from `citation_resolver`.
**Fix:** Rename to public `collapse_ws` or move into `finding_grammar`.

### IN-03: `assert isinstance` used for type narrowing in production code

**File:** `engine/ta/catalog.py:204-207`
**Issue:** `_zone_slot(z: object)` with a function-local import and an `assert` (stripped under
`python -O`). The signature should simply be `z: SetupZone`, imported at module top.
**Fix:** Type the parameter and import `SetupZone` alongside the other `engine.ta.types` imports.

### IN-04: Inconsistent parameter order between the two TA tools

**File:** `mcp_servers/idx_data/tools/technical.py:85-86,111-113`
**Issue:** `get_technical_setup(ticker, ctx, date, timeframe)` vs
`get_technical_levels(ticker, ctx, timeframe, date)`; positional callers/tests can swap them.
**Fix:** Use the same order in both.

### IN-05: Long-lived DB connection reused across 15-minute LLM subprocesses

**File:** `scripts/daily_engine.py:384-405,755`
**Issue:** `_a2_ta_check` closes over the run's `conn`, used after potentially long agent runs. A
dropped connection fails closed (acceptable) but would mark every A2 call failed with a generic
"check could not run" message.
**Fix:** Open a short-lived connection inside `check` (or reconnect on `OperationalError`).

---

_Reviewed: 2026-10-12_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
