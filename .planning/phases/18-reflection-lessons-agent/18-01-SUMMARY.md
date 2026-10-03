---
phase: 18-reflection-lessons-agent
plan: 01
subsystem: reflection
tags: [pydantic, policy, lessons, frontmatter]
requires: []
provides:
  - Lesson model with citation discriminated union and LessonAdapter
  - load_lesson_floor reading IPS frontmatter min_lesson_occurrences
  - Tunable banned-term policy and banned_term_hits scanner
  - parse_override_rows shared parser
affects: [18-02, 18-03, 18-04, 18-05, 18-06]
tech-stack:
  added: []
  patterns: [code-owned counts forced by model validator, policy values in tunable files]
key-files:
  created:
    - engine/schema/lesson.py
    - engine/reflection/__init__.py
    - engine/reflection/loaders.py
    - policy/lessons_banned_terms.yml
    - engine/tests/test_lesson_schema.py
    - engine/tests/test_lessons_loaders.py
  modified:
    - policy/IPS.md
    - engine/tests/test_policy_docs.py
key-decisions:
  - "Floor is not enforced in the Lesson model; it lives in policy and is checked by code in later plans"
requirements-completed: [REFL-05, REFL-06, REFL-07]
duration: 15min
completed: 2026-10-03
---

# Phase 18 Plan 01: Lesson Schema and Policy Loaders Summary

Frozen `Lesson` Pydantic model whose validator forces instance_count and first/last_seen from its citations, plus an IPS-frontmatter floor loader and a 20-class tunable banned-term policy.

## Tasks
1. Lesson schema and tests (commit c1b6460)
2. IPS floor, banned-terms yml, loaders, tests (commit 1bf28f2)

## Deviations from Plan
None to the plan's content. Environment note: `.venv/bin/*` shims point at a stale `idx-research` path, so tests and mypy were run via `uv run python -m pytest` / `python -m mypy`.

## Deferred Issues (pre-existing, out of scope)
- Full suite has 3 failures unrelated to this plan, which also fail without my changes: `test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan`, `::test_every_validation_md_test_file_exists`, and `test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`.
- `uv run mypy` (whole repo) reports ~379 pre-existing errors and `ruff check engine/ mcp_servers/` reports 6 pre-existing errors; none are in files touched by this plan (new files are clean under both).

## Known Stubs
None.

## Self-Check: PASSED
