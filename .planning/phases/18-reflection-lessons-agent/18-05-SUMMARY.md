---
phase: 18-reflection-lessons-agent
plan: 05
subsystem: reflection
tags: [ci, lessons, policy, REFL-05, REFL-06, REFL-07]
requires: ["18-01", "18-02"]
provides:
  - "Code-rendered honest-empty policy/lessons.md (banner 0)"
  - "CI guard over the real lessons file"
affects: [policy/lessons.md]
key-files:
  created: [engine/tests/test_lessons_policy.py]
  modified: [policy/lessons.md]
decisions:
  - "Floor-violation fixture uses explicit floor=2 so it does not depend on the live IPS value"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-03
---

# Phase 18 Plan 05: Lessons policy CI guard Summary

policy/lessons.md re-rendered by code (banner 0, no entries) and guarded by a 30-item CI test covering banner==ledger, banned-term ban per class, floor, and citation resolution (shallow clone fails as unverifiable).

## Tasks

| Task | Commit |
|------|--------|
| 1. Render honest-empty lessons.md | 13d538f |
| 2. CI guard test | 41107e0 |

## Deviations from Plan

None. Verification used `uv run python -m pytest/ruff/mypy` per the tooling note; 30 tests pass, test_policy_docs.py passes, ruff and mypy clean on the new file.

## Known Stubs

None.

## Self-Check: PASSED
