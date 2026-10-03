---
phase: 18-reflection-lessons-agent
plan: 02
subsystem: reflection
tags: [lessons, render, validate, ruamel]
requires: [18-01]
provides:
  - render_lessons/parse_lessons with code-owned count-only banner
  - floor_violations and select_active (5 lessons / 2000 chars)
  - resolve_citation (single resolver), check_lessons_file, check_lessons_update
affects: [18-03, 18-04, 18-05]
key-files:
  created:
    - engine/reflection/render.py
    - engine/reflection/select.py
    - engine/reflection/validate.py
    - engine/tests/lesson_factory.py
    - engine/tests/test_lessons_render.py
    - engine/tests/test_lessons_select.py
    - engine/tests/test_lessons_validate.py
key-decisions:
  - "Missing commit on a local clone is disambiguated via git cat-file because git show reports 'path does not exist in <rev>' for absent objects too"
requirements-completed: [REFL-05, REFL-06, REFL-07]
duration: 15min
completed: 2026-10-03
---

# Phase 18 Plan 02: Render, Select, Validate Summary

Byte-stable ruamel rendering of policy/lessons.md with a count-only banner, code-computed floor/injection selection, and one citation resolver plus update validator (deletion and superseded-immutability refused).

## Tasks
1. render + select + tests (commit see git log: "feat(18-02): render/parse lessons.md ...")
2. validate + tests ("feat(18-02): single citation resolver ...")

## Deviations from Plan
**1. [Rule 1 - Bug] "unverifiable" unreachable via read_file alone**
- Issue: `LocalCloneBackend.read_file` returns None (not CalledProcessError) for a missing sha, because `git show` says "path ... does not exist in <rev>" for unknown objects. A fake sha would be reported "unresolved", not "unverifiable".
- Fix: on None, `resolve_citation` checks `git cat-file -e <sha>^{commit}` when the backend exposes `repo_root`; absent commit -> "unverifiable". CalledProcessError still maps to "unverifiable". Backends without a local repo keep None -> "unresolved".
- Files: engine/reflection/validate.py

Also added shared test helper engine/tests/lesson_factory.py (not in plan file list).

## Verification
28 new tests pass; mypy engine/reflection and ruff on touched files clean. Pre-existing failures unchanged.

## Known Stubs
None.

## Self-Check: PASSED
