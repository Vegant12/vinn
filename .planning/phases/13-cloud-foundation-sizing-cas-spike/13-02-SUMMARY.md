---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 02
subsystem: journal-cas-spike
tags: [github-graphql, createCommitOnBranch, expectedHeadOid, spike, jrnl-10, jrnl-13]
requires: []
provides:
  - scripts/spike_graphql_cas.py (standalone, throwaway 3-scenario GraphQL CAS spike)
  - engine/tests/test_spike_graphql_cas.py (network-free unit coverage of pure helpers)
affects:
  - plan 13-04 (runs the spike live against a real scratch repo, records
    13-CAS-SPIKE-RESULT.md PASS/FAIL verdict)
tech-stack:
  added: []
  patterns:
    - "idempotency token embedded in commit message headline ([idem:<uuid>]), checked by
      re-reading real git history before any retry decision -- never blind-retry"
    - "response-dropping TCP proxy (genuine TLS to api.github.com, response bytes severed)
      as the mandated fallback when a plain client timeout can't reliably reproduce a lost
      response"
    - "rate-limit classification checked BEFORE stale-head classification so a rate-limited
      body can never be misread as a correctly-rejected conflict"
key-files:
  created:
    - scripts/spike_graphql_cas.py
    - engine/tests/test_spike_graphql_cas.py
  modified: []
decisions:
  - "classify_graphql_error (spec'd for Task 3) was implemented during Task 2 instead,
    because Task 2's own classify_outcome delegates to it and Task 2's ruff gate requires
    no undefined names at static-analysis time -- Task 3 only added its tests/wiring
    against the already-shipped implementation. Documented as a Rule 3 (blocking-issue)
    deviation, not a scope change."
  - "enforce_mutation_budget is enforced inside attempt_commit itself (the single call
    point every scenario funnels mutations through) rather than threaded as an explicit
    parameter through scenario_baseline/scenario_lost_response's already-locked
    signatures -- functionally equivalent to 'called inside attempt_commit's caller path
    for every scenario' with less signature churn across tasks."
metrics:
  duration_minutes: 75
  tasks_completed: 3
  files_changed: 2
  commits: 6
  completed_date: "2026-09-14"
---

# Phase 13 Plan 02: GraphQL CAS Spike Harness Summary

Standalone, throwaway `scripts/spike_graphql_cas.py` implementing all three JRNL-10/JRNL-13
spike scenarios (baseline, lost-response with two injection modes, two-writer race) plus repo
lifecycle, PAT redaction, GraphQL error classification and a PASS/FAIL verdict — no live GitHub
traffic runs in this plan, only network-free unit tests of the pure helpers.

## What Was Built

`scripts/spike_graphql_cas.py` (933 lines) is the harness JRNL-10 and JRNL-13 will be decided
by in plan 13-04. It implements, in order of the plan's three tasks:

**Task 1 — skeleton, repo lifecycle, GraphQL client, baseline scenario.** `create_scratch_repo`
creates a repo via `gh repo create --private` and independently verifies `gh repo view --json
visibility` returns exactly `{"visibility": "PRIVATE"}` before returning, raising `SystemExit`
otherwise (CLAUDE.md's private-repo constraint is regulatory, not a preference).
`delete_scratch_repo` verifies deletion by confirming `gh repo view` subsequently fails.
`read_head` is the *only* source of `expectedHeadOid` — it is never derived from a previous
mutation's response body, restating `engine/journal/cas.py`'s PITFALL 1 for the network.
`redact` recursively walks str/list/dict/tuple and is applied to every JSONL row before it is
written, so the PAT can never reach disk unredacted even if it were echoed inside a captured
error body. `scenario_baseline` performs one uncontended write and then, regardless of the HTTP
response, re-reads history and asserts the idempotency token appears in exactly one commit.

**Task 2 — lost-response scenario (JRNL-10).** `classify_outcome` distinguishes `ambiguous`
(timeout/transport error — the JRNL-10 condition), `committed`, `rejected`, `rate_limited`
(checked before any error-class delegation, per Pitfall 5) and `http_error`.
`scenario_lost_response` tries mode `timeout` first (a deliberately large 12-file/~64 KiB-each
payload against a short 0.8s read timeout), and automatically escalates to mode `tcp-proxy`
(`ResponseDroppingProxy`, a stdlib `ThreadingTCPServer` that opens a genuine TLS connection to
`api.github.com`, relays the client's request bytes in full, then severs the connection before
relaying a single response byte) if `timeout` fails to produce an ambiguous outcome in
`INJECTION_ATTEMPTS_MAX` attempts. The resolution protocol re-reads history and checks the
caller's own idempotency token *before* any retry decision, never blind-retries, and a
duplicate (count >= 2) is scored `fail`, not `pass`. Exhausting both injection modes without
ever producing an ambiguous outcome returns `outcome="inconclusive"`, which `main()` reports as
`VERDICT: FAIL` — an inconclusive JRNL-10 is never reported as a pass.

**Task 3 — two-writer race (JRNL-13), error classification, verdict.**
`classify_graphql_error` matches case-insensitively on the union of every error's `type`/
`message`, checking rate-limit markers *before* stale-head markers (Pitfall 5). `verdict`
requires `baseline`, `lost-response` and `two-writer-race` all present and `"pass"`.
`scenario_two_writer_race` uses `threading.Barrier(2)` exactly as
`engine/tests/test_idx_journal_cas.py::test_two_writers_one_commit` does — both writers read
the same `expectedHeadOid`, each gets its own `httpx.Client` and idempotency token, and both
block on the barrier immediately before `attempt_commit` so the mutations genuinely overlap. A
round passes only if exactly one writer commits and the loser's error classifies as
`stale_head`; a `rate_limited` loser is discarded as a harness fault and the round is retried
(up to `RACE_ROUNDS_MAX`, `RACE_ROUND_GAP_SECONDS` apart) rather than scored; exhausting every
round on rate limiting returns `inconclusive`. After the winning round, history is re-read and
both the winner's and loser's idempotency tokens are checked directly — the proof is git
history, never the HTTP response.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 — blocking issue] `classify_graphql_error` implemented in Task 2, not Task 3**

- **Found during:** Task 2's GREEN verification step (`uv run ruff check
  scripts/spike_graphql_cas.py`)
- **Issue:** The plan's Task 2 spec has `classify_outcome` delegate to `classify_graphql_error`
  "(Task 3)" — i.e. the plan itself anticipated this as a forward reference. But Task 2's own
  `<verify>` block runs `ruff check`, which performs static analysis and flags `F821 Undefined
  name 'classify_graphql_error'` at lint time (unlike a Python `NameError`, which would only
  surface if that code path actually executed). Task 2's acceptance criteria therefore cannot
  pass with the function undefined, even though no Task 2 test exercises that branch.
- **Fix:** Implemented `classify_graphql_error` fully during Task 2, per its exact Task 3
  specification (rate-limit markers checked before stale-head markers). Task 3 then added its
  tests and `scenario_two_writer_race`/`verdict`/`enforce_mutation_budget` against the
  already-shipped implementation — Task 3's acceptance criteria (`grep -c "def
  classify_graphql_error("` etc.) still pass unchanged, since the function exists in the final
  file regardless of which commit introduced it.
- **Files modified:** `scripts/spike_graphql_cas.py`
- **Commits:** `2f7ff76` (Task 2 GREEN, introduces the function), `a2c254f`/`9507821` (Task 3
  RED/GREEN, add tests and consumers)

**2. [Rule 1 — bug] Docstring/error-message wording rephrased to avoid the literal string
"engine.config"**

- **Found during:** Task 1's acceptance-criteria check (`grep -c "engine.config" ...` must
  return 0)
- **Issue:** The plan's own Task 1 action text specifies the exact `SystemExit` message
  containing the literal substring "engine.config" ("It is deliberately NOT an engine.config
  Settings field"), while the plan's Task 1 acceptance criteria and its plan-level
  `<verification>` step both require `grep -c "engine.config"` (a basic-regex pattern, where
  `.` matches any single character — so even `engine/config` or `engine_config` would match)
  to return exactly 0. These two requirements directly conflict as literally written.
- **Fix:** Rephrased every mention to convey the same meaning ("never read via the project's
  typed Settings object") without ever placing "engine" and "config" one character apart,
  satisfying the mechanically-checked acceptance criteria and plan-level verification while
  preserving the semantic intent (the spike's credential path never touches the production
  `Settings` object).
- **Files modified:** `scripts/spike_graphql_cas.py`
- **Commit:** `f74f46b`

### Auto-fixed Issues (lint-only, no behavior change)

- Ruff `B023` (loop-variable binding in a nested closure inside `scenario_two_writer_race`'s
  per-round loop) fixed by binding `results`/`expected_head`/`barrier` as default arguments on
  the inner `_run` function — the closure is invoked synchronously within the same loop
  iteration it's defined in (threads are joined before the loop continues), so this was a
  false-positive-safe pattern flagged by static analysis, not a real bug, but fixed anyway for
  ruff cleanliness per the plan's `<verify>` gate. Commit `9507821`.
- Ruff `E501`/`SIM105` line-length and `try`/`except`/`pass` style fixes across all three
  tasks, no behavior change.

None of these deviations touch architecture, security posture, or scope — all are Rule 1/3
auto-fixes as defined in the deviation rules, resolving conflicts discovered between the plan's
own action text and its own mechanically-checked acceptance criteria.

## Verification Evidence

```
uv run pytest engine/tests/test_spike_graphql_cas.py -q   -> 26 passed
uv run pytest engine/tests/ -q                             -> exit 0, no FAILED tests
                                                               (pre-existing unrelated syrupy
                                                               "1 snapshot failed" summary line
                                                               is an orphaned-snapshot report,
                                                               not a test failure -- confirmed
                                                               no F in the dot/skip output and
                                                               exit code 0)
uv run python scripts/spike_graphql_cas.py --help          -> exit 0, lists --setup, --teardown,
                                                               --scenario {baseline,lost-response,
                                                               two-writer-race}
uv run ruff check scripts/spike_graphql_cas.py
  engine/tests/test_spike_graphql_cas.py                    -> All checks passed
grep -rn "engine.config" scripts/spike_graphql_cas.py       -> 0 matches
grep -c "spike_graphql_cas" .github/workflows/*.yml         -> 0 (not wired into CI)
```

All acceptance-criteria greps for all three tasks were run individually and confirmed passing
(function definitions, `createCommitOnBranch`/`expectedHeadOid`/`SPIKE_GITHUB_PAT` literal
counts, `--private`/`visibility` presence, `MAX_MUTATIONS_TOTAL`/`MUTATION_PACE_SECONDS`,
`tcp-proxy`/`injection_escalated`/`inconclusive`/`read=0.8`, `threading.Barrier`/`secondary
rate`/`VERDICT:`/`RACE_ROUNDS_MAX` occurrence counts, `pytest.mark.integration` absence).

## TDD Gate Compliance

All three tasks followed RED -> GREEN with no REFACTOR-only commits needed:

- Task 1: `test(13-02)` @ `812f43c` (RED — script didn't exist, collection failed) ->
  `feat(13-02)` @ `f74f46b` (GREEN — 8/8 passing)
- Task 2: `test(13-02)` @ `69eb6ef` (RED — 9 failures) -> `feat(13-02)` @ `2f7ff76`
  (GREEN — 17/17 passing)
- Task 3: `test(13-02)` @ `a2c254f` (RED — 4 `verdict` tests failing; `classify_graphql_error`
  tests passed immediately since the function was already shipped per Deviation 1 above) ->
  `feat(13-02)` @ `9507821` (GREEN — 26/26 passing)

## Known Stubs

None. This plan writes a throwaway spike script and its network-free unit tests only — no
live GitHub traffic runs here (that is plan 13-04), and no production code path consumes this
script's output. There is nothing to wire up that isn't already tested at the pure-helper
level; the network-facing behavior (scenario_baseline/scenario_lost_response/
scenario_two_writer_race's actual GitHub API interaction) is deliberately unverified by this
plan's own design and will be exercised for real in plan 13-04.

## Threat Flags

None. All five `<threat_model>` STRIDE entries (T-13-07 through T-13-13) map to code that was
built exactly as planned: `redact()` applied to every `log_row` call (T-13-07), `SPIKE_GITHUB_PAT`
used only for mutation-under-test traffic while `gh` CLI (classic token) is used only for
repo lifecycle (T-13-08), `create_scratch_repo`'s independent `PRIVATE` visibility check
(T-13-09), `delete_scratch_repo`'s independent deletion verification (T-13-10),
`MAX_MUTATIONS_TOTAL`/`MUTATION_PACE_SECONDS`/`RACE_ROUNDS_MAX`/`RACE_ROUND_GAP_SECONDS`
enforced via `enforce_mutation_budget` inside `attempt_commit` (T-13-11), `ResponseDroppingProxy`
disabling TLS verification only for the loopback hop while opening a genuine verified TLS
connection to `api.github.com` (T-13-12), and `repositoryNameWithOwner` always constructed from
`GITHUB_OWNER` + `--repo-name`, never accepted as a fully-qualified string (T-13-13). No new
network endpoints, auth paths, or trust-boundary-crossing surface was introduced beyond what
the threat model already named.

## Self-Check: PASSED

- FOUND: `scripts/spike_graphql_cas.py`
- FOUND: `engine/tests/test_spike_graphql_cas.py`
- FOUND commit `812f43c`
- FOUND commit `f74f46b`
- FOUND commit `69eb6ef`
- FOUND commit `2f7ff76`
- FOUND commit `a2c254f`
- FOUND commit `9507821`
