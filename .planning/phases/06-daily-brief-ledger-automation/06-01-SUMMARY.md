---
phase: 06-daily-brief-ledger-automation
plan: 01
subsystem: override-ledger
tags: [pydantic, cli, ledger, ovr]
dependency-graph:
  requires: []
  provides: [OverrideEntry, OverrideEntryAdapter, record_override.py, overrides.jsonl]
  affects: [engine/schema, scripts, ledger]
tech-stack:
  added: []
  patterns:
    - "prompt -> validate -> duplicate-check -> append -> git-commit CLI (copied from scripts/manual_ca_entry.py)"
    - "TypeAdapter module-level export convention (engine/schema/*.py)"
key-files:
  created:
    - engine/schema/override.py
    - scripts/record_override.py
    - ledger/overrides.jsonl
    - engine/tests/test_record_override.py
  modified:
    - ledger/README.md
decisions:
  - "BOOK_CHECKS re-derived locally in engine/schema/override.py rather than importing risk_verdict.py's private _BOOK_SUBJECT_CHECKS, per plan instruction"
  - "Docstring in scripts/record_override.py mentions muted_triggers.yml exactly once so the Pitfall-5 guard test (count == 1) is meaningful"
metrics:
  duration: ~45min
  completed: 2026-08-22
---

# Phase 6 Plan 01: Runtime Human Override Mechanism Summary

One-liner: Pydantic `OverrideEntry` schema plus a `record_override.py` CLI that lets an operator
log a risk-BLOCK override, a trigger materiality reclassification, or a BRIEF-09 rating-refusal
override as one JSON line in `ledger/overrides.jsonl`, with a mandatory free-text reason and no
path that ever touches `policy/muted_triggers.yml`.

## What was built

**Task 1 — `engine/schema/override.py`.** `OverrideEntry` (Pydantic, `extra="forbid"`,
`frozen=True`) covers all three OVR-01 categories (`RISK_BLOCK`, `MATERIALITY`, `GAP_REFUSAL`).
`reason` is `Annotated[str, Field(min_length=1)]` with no Literal/enum constraint — a test asserts
`typing.get_origin(annotation) is not Literal` so a future "tidy-up" into a dropdown fails CI
(OVR-02). A `_coherent` model validator enforces: non-blank reason, category/check_id/trigger_id
coherence (exactly one of check_id/trigger_id set per category), `GAP_REFUSAL` requires
`blocked_field`, subject/check_id coherence against the whole-book checks
(`top5_concentration`, `correlated_cluster`), and `ts <= recorded_at`. `TriggerId` and `CheckId`/
`BOOK_SUBJECT` are imported from `engine/schema/trigger.py` and `engine/schema/risk_verdict.py`
respectively — never re-declared. `OVERRIDE_COLUMNS` and `OverrideEntryAdapter` follow the
established `*Adapter: TypeAdapter[...]` module-footer convention.

**Task 2 — `scripts/record_override.py` + `ledger/overrides.jsonl`.** Copies
`scripts/manual_ca_entry.py`'s five-function shape (`prompt_entry`, `is_duplicate`,
`append_entry`, `commit_entry`, `main`) almost verbatim, changing only the schema and prompts.
`is_duplicate` uses the natural key `(ts, category, subject, check_id, trigger_id)` as an
operator-typo guard, not content dedup. Commit subjects are prefixed `ovr(OVR-01):`.
`ledger/overrides.jsonl` was created as a zero-byte file and is tracked in git so a fresh clone
has it. The module docstring names `muted_triggers.yml` exactly once (in the "edit that file
instead" sentence) — a test enforces this count so a future edit cannot accidentally add a write
path to the mute file.

**Task 3 — `ledger/README.md`.** Added a `## overrides.jsonl (OVR-01..03)` section documenting
the writer, schema, the no-mutation-carve-out immutability rule (stricter than
`predictions.jsonl`, which permits six graded fields to be filled in later), the
`validate_ledger.py` scope carve-out, and a mute-vs-override contrast table (D-09).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Reduced `muted_triggers.yml` mention count in script docstring from 2 to 1**
- **Found during:** Task 2 (running the test suite)
- **Issue:** The plan's action block's suggested docstring text mentioned `policy/muted_triggers.yml`
  twice (once explaining what a mute is, once telling the operator to edit it for a standing
  suppression). The plan's own acceptance criteria for this task requires the test to assert
  `count("muted_triggers.yml") == 1` (docstring only), which only holds with a single mention.
- **Fix:** Reworded the first sentence to reference D-09 in `engine/schema/override.py` instead of
  naming the file a second time, keeping exactly one literal occurrence of `muted_triggers.yml`.
- **Files modified:** scripts/record_override.py
- **Commit:** 01ec5ba

No other deviations — plan executed as written otherwise.

## Verification

```
uv run pytest engine/tests/test_record_override.py -q   # 24 passed
uv run mypy engine/schema/override.py                    # Success: no issues found
uv run ruff check engine/schema/override.py scripts/record_override.py  # All checks passed
uv run python -m engine.checks.repo_hygiene               # GOV-02 OK
uv run python -m engine.checks.validate_ledger             # LEDGER-02 OK (unaffected — overrides.jsonl out of scope)
git ls-files ledger/overrides.jsonl                        # prints the path
uv run pytest engine/tests/test_policy_docs.py -q          # 35 passed
```

## Known Stubs

None. The CLI is fully wired end to end (append + commit), tested on a scratch git repo.

## Threat Flags

None beyond what the plan's threat model already covers. `commit_entry` uses `subprocess.run`
with an argv list (never `shell=True`), matching T-06-02's mitigation, copied verbatim from
`manual_ca_entry.py`.

## Self-Check: PASSED

- FOUND: engine/schema/override.py
- FOUND: scripts/record_override.py
- FOUND: ledger/overrides.jsonl (tracked, 0 bytes)
- FOUND: engine/tests/test_record_override.py
- FOUND: e32c0bf (feat schema commit)
- FOUND: 01ec5ba (feat CLI commit)
- FOUND: 3123676 (docs README commit)
