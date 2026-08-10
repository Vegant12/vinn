---
phase: 01-governance-policy-thesis-foundation
verified: 2026-08-10T05:31:12Z
status: passed
score: 6/6 roadmap success criteria verified (1 via override)
overrides_applied: 1
overrides:
  - must_have: "main rejects force-push and history rewriting"
    reason: "GitHub Free does not support branch protection on private repos (verified live, HTTP 403 'Upgrade to GitHub Pro...'). Detect-and-recover via the CI history-integrity job + local pre-push hook is the accepted v1 control; GitHub Pro upgrade path ($4/mo) documented in RUNBOOK.md for later if a preventive guarantee becomes worth the cost."
    accepted_by: "Vegant12"
    accepted_at: "2026-08-10T05:43:55.259Z"
gaps:
  - truth: "main rejects force-push and history rewriting"
    status: partial
    reason: >
      GitHub branch protection / rulesets for a private repository require GitHub Pro,
      Team, or Enterprise Cloud. This account is on GitHub Free (confirmed live:
      `gh api repos/.../branches/main/protection` returns HTTP 403 "Upgrade to GitHub Pro
      or make this repository public to enable this feature", both by this verifier and
      independently by the 01-09 plan's own live probe on 2026-08-08). Consequently there
      is no server-side control that actually rejects a force-push or history rewrite to
      `main`. What exists instead: (1) a local pre-push git hook
      (`scripts/hooks/no-force-push.sh`) that refuses a non-fast-forward push, but is
      trivially bypassed with `git push --no-verify` and only runs on a machine where
      `pre-commit install --hook-type pre-push` has been run; (2) a CI `history-integrity`
      job that detects a forced push after it has already landed on `main` and prints a
      recovery command, but cannot block it. The roadmap's literal wording -- "main
      rejects force-push and history rewriting" -- describes a preventive/blocking
      guarantee that does not exist today; the actual guarantee is detect-and-recover.
    artifacts:
      - path: "scripts/hooks/no-force-push.sh"
        issue: "Client-side only; bypassable with --no-verify; not installed on any machine by default"
      - path: ".github/workflows/ci.yml (history-integrity job)"
        issue: "Detects a forced push after the ref has already moved; cannot reject it"
    missing:
      - "Either: upgrade the GitHub account to Pro ($4/mo) and enable branch protection with allow_force_pushes: false / allow_deletions: false (the exact API payload is already written and tested in RUNBOOK.md, just returns 403 on Free), or explicitly accept the detect-and-recover posture as the v1 control via a verification override, updating ROADMAP.md's success-criteria wording to match reality."
deferred: []
human_verification:
  - test: "Confirm 2FA is enabled on the Vegant12 GitHub account (https://github.com/settings/security)"
    expected: "2FA enabled -- RUNBOOK.md's Account security section names this as the root of the entire confidentiality story and states it cannot be verified programmatically (OAuth token used by gh lacks the `user` scope)"
    why_human: "No API scope available to check this from the CLI session used for this verification; requires the account owner to check the settings page directly"
---

# Phase 1: Governance, Policy & Thesis Foundation Verification Report

**Phase Goal:** The repository is a private, schema-validated home for written investment reasoning — every current holding carries a falsifiable rationale and a backdated prediction row, and the rules the system will later enforce exist in writing.
**Verified:** 2026-08-10T05:31:12Z
**Status:** passed (1 override)
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (Roadmap Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1a | A push that would make the repo public, add a binary >1MB, commit `.csv/.pdf/.png/.parquet`, or leak a secret fails CI before it lands | ✓ VERIFIED | `repo-visibility.yml` fires on `public`/`push`/schedule and confirmed the repo is `PRIVATE` via `gh repo view` (own probe). `repo_hygiene.py` denylist = `.csv,.pdf,.png,.parquet` + 9 more, wired into pre-commit AND CI `hygiene` job. `gitleaks` wired into pre-commit AND CI `secrets` job. Live negative smoke tests for all four cases documented in 01-09-SUMMARY.md turned CI red on the real remote (runs cited: oversize blob, forbidden `.csv`, deleted `watchlist/`, planted secret). Live CI run on current `main` (31358211689) shows `hygiene`, `secrets` jobs green. |
| 1b | `main` rejects force-push and history rewriting | ⊘ PASSED (override) | GitHub Free cannot enforce branch protection on a private repo (verified live, HTTP 403). Client-side pre-push hook + after-the-fact CI detection accepted as the v1 control — see `overrides` in frontmatter, accepted by Vegant12 2026-08-10. GitHub Pro upgrade path ($4/mo) documented in RUNBOOK.md if a preventive guarantee is wanted later. |
| 2 | Every current holding has a thesis file whose invalidators name an observable event that would prove the thesis wrong, and CI rejects any position file whose frontmatter breaks the Pydantic schema | ✓ VERIFIED | `positions/BBCA.md`, `BBRI.md`, `CBDK.md` each carry 3-4 invalidators phrased as observable events (e.g. "NIM below 5.0% for two consecutive quarters", "Gross NPL above 3.5%"). `engine/schema/position.py` is a `Literal`-discriminated `PositionHolding \| PositionSold` union with `extra="forbid"`; `validate_positions` wired into pre-commit + CI `schema` job; 13 negative fixtures (`position_invalid_*.md`) exercise each rejection path; `pytest engine/tests -q` passes with 0 failures (exit 0). |
| 3 | Changing one frontmatter field produces a one-line diff, the position's event log shows history appended rather than overwritten, and each position carries `analyst_coverage` and a stable internal security id distinct from its display ticker | ✓ VERIFIED | `test_frontmatter_diff.py::test_single_field_change_is_a_one_line_diff` asserts `git diff --numstat == (1,1)` via the ruamel handler (`engine/journal/frontmatter_io.py`). `event_log.py`'s `is_order_preserving_superset` enforces append-only (STATE-07), with 9 dedicated tests. All three position files carry `analyst_coverage: BROAD/BROAD/THIN` and a UUID `security_id` distinct from `ticker`. `security_identity.py` enforces uniqueness + first-appearance continuity, 10 tests. |
| 4 | `policy/IPS.md` and `policy/conviction-scale.md` state size limits, grandfathered breaches + exit path, turnover ceiling + response, and conviction-to-probability mapping | ✓ VERIFIED | `policy/IPS.md` read in full: Position Sizing table (30%/15%/50%/90%), `## Grandfathered Breaches` dated table (BBCA/BBRI/Financials-sector breaches with an explicit "freeze only" exit condition), `## Turnover Ceiling` (≤30%/yr, pre-committed pause response). `policy/conviction-scale.md` maps conviction 1-5 to probabilities 55/62/70/78/87%, cross-checked against `conviction-scale.yml` by `test_conviction_prose_matches_yaml`. |
| 5 | The prediction ledger holds one honestly backdated row per existing position, each carrying rating, conviction, horizon, reference price, and the thesis hash at decision time | ✓ VERIFIED | `ledger/predictions.jsonl` has exactly 3 rows (BBCA, CBDK, BBRI), each with `rating`, `conviction`, `horizon_days`, `ref_price`, `thesis_hash`, `thesis_hash_commit`, `backdated: true`, and a `note` documenting the backdating honestly. `validate_ledger.py` wired into pre-commit + CI `schema` job. `test_ledger.py` (10 tests) includes real-git integration tests resolving `thesis_hash_commit` against the actual repo. |
| 6 | A parallel `watchlist/` directory exists with its own Pydantic-validated schema (`WATCHLIST \| REJECTED`), CI rejects malformed watchlist files, a documented `git mv` promotion procedure exists checked for `security_id` continuity, and zero entries are required | ✓ VERIFIED | `watchlist/` contains only `.gitkeep` (0 entries, correct per D-28). `engine/schema/watchlist.py` is a `WatchlistActive \| WatchlistRejected` discriminated union, deliberately distinct field set from `Position`. `validate_watchlist.py` hard-fails if the directory is missing (tested), wired into pre-commit + CI. 10 negative fixtures. `RUNBOOK.md` documents the exact `git mv watchlist/X.md positions/X.md` recipe and honestly states git mv is not itself checkable (no rename record) — `security_identity.py`'s content-based check (`security_id` uniqueness + first-appearance continuity) is the actual enforcement, with 10 tests. |

**Score:** 6/6 truths verified (5 fully verified, 1 via accepted override — the force-push/history-rewrite half of criterion 1)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `.github/workflows/repo-visibility.yml` | GOV-01 CI gate | ✓ VERIFIED | Exists, wired, live-green on `main` |
| `.github/workflows/ci.yml` | 6-job CI (hygiene/secrets/schema/event-log/history-integrity/tests) | ✓ VERIFIED | All 6 jobs present, all green on latest `main` run (31358211689) |
| `engine/checks/repo_hygiene.py` | GOV-02 | ✓ VERIFIED | 13-extension denylist + 1MiB size cap, whole-tree scan |
| `.gitleaks.toml` + `engine/checks/test_gitleaks.py` | GOV-03 | ✓ VERIFIED (with WARNING) | Detection works end-to-end; one allowlist entry has an `matchCondition` scope gap (see Anti-Patterns) |
| `scripts/hooks/no-force-push.sh` | GOV-04 preventive layer | ⚠️ PARTIAL | Exists, tested (4 tests), but only a client-side, bypassable control — see gap above |
| `policy/IPS.md` | POL-01, POL-02 | ✓ VERIFIED | Sizing, grandfathering, turnover ceiling all present |
| `policy/conviction-scale.md` + `.yml` | POL-03 | ✓ VERIFIED | Probabilities stated, prose/YAML consistency enforced by test |
| `policy/lessons.md` | POL-04 | ✓ VERIFIED | Empty file exists (6 lines, all comment/header) |
| `policy/rubrics/{delta,earnings,initial,risk-sweep,screener}.md` | POL-05 | ✓ VERIFIED | All 5 rubric files present |
| `engine/schema/position.py` | STATE-01..08, STATE-11 | ✓ VERIFIED | `PositionHolding \| PositionSold` discriminated union, `extra="forbid"`, cross-field validators |
| `engine/schema/watchlist.py` | STATE-09 | ✓ VERIFIED | Sibling schema, deliberately non-reused |
| `engine/checks/security_identity.py` | STATE-08, STATE-10 | ✓ VERIFIED | Two-layer check (uniqueness + first-appearance continuity), 10 tests |
| `engine/checks/event_log.py` | STATE-07 | ✓ VERIFIED (with WARNING) | Append-only enforcement works; escape-hatch trailer scoped too broadly (see Anti-Patterns) |
| `engine/journal/frontmatter_io.py` | STATE-05 | ✓ VERIFIED | ruamel round-trip handler, one-line-diff test passes |
| `positions/BBCA.md`, `BBRI.md`, `CBDK.md` | STATE-02, STATE-03, STATE-06 | ✓ VERIFIED | All present, schema-valid, invalidators observable |
| `engine/schema/prediction.py` + `engine/checks/validate_ledger.py` | LEDGER-02 | ✓ VERIFIED (with WARNING) | Schema works; `fair_value`/`stop`/`targets` missing the `gt=0` constraint applied to `ref_price` (see Anti-Patterns WR-01) |
| `ledger/predictions.jsonl` | LEDGER-01, LEDGER-02 | ✓ VERIFIED | 3 backdated rows, all required fields present |
| `watchlist/.gitkeep` | STATE-09 (zero entries) | ✓ VERIFIED | Directory scaffolded, correctly empty |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `.pre-commit-config.yaml` | `engine.checks.*` modules | `entry: uv run python -m engine.checks.X` | ✓ WIRED | All 5 checks (`repo_hygiene`, `validate_positions`, `validate_watchlist`, `security_identity`, `validate_ledger`) wired identically to CI, confirmed by reading the file |
| `.github/workflows/ci.yml` `schema` job | `engine.checks.validate_positions/validate_watchlist/validate_ledger` | `run: uv run python -m engine.checks.X` | ✓ WIRED | Confirmed live-green on `main` |
| `.github/workflows/ci.yml` `event-log` job | `engine.checks.event_log` / `security_identity` | direct invocation with `github.event.before`/`github.sha` | ✓ WIRED | Confirmed live-green; guarded correctly against `created`/`forced` events |
| `.github/workflows/ci.yml` `history-integrity` job | force-push detection | `github.event.forced` conditional | ✓ WIRED (detective only) | Fires and prints recovery command; cannot prevent the push (see gap) |
| `policy/conviction-scale.md` | `policy/conviction-scale.yml` | `test_conviction_prose_matches_yaml` | ✓ WIRED | Test exists and passes |
| `ledger/predictions.jsonl` rows | git blob history | `thesis_hash_commit` resolved via `git show` | ✓ WIRED | `test_ledger.py` integration tests resolve real commits against the actual repo, not mocks |
| `RUNBOOK.md` `git mv` recipe | `engine/checks/security_identity.py` | content-based continuity check | ✓ WIRED | Documented procedure + enforced invariant, honestly scoped (git records no rename) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite passes | `uv run pytest engine/tests -q` | Exit 0, 193 tests collected across 14 files, no failures | ✓ PASS |
| Lint clean | `uv run ruff check engine/` | "All checks passed!" | ✓ PASS |
| Strict type-check clean | `uv run mypy --strict engine/` | "Success: no issues found in 30 source files" | ✓ PASS |
| Repo is actually private | `gh repo view --json visibility` | `{"visibility":"PRIVATE"}` | ✓ PASS |
| Branch protection actually enforced | `gh api repos/.../branches/main/protection` | HTTP 403 "Upgrade to GitHub Pro..." | ✗ FAIL (confirms the gap) |
| CI is green on real `main` | `gh run list --workflow=ci.yml --branch main` | Latest run 31358211689: all 6 jobs `success` | ✓ PASS |
| repo-visibility workflow green on `main` | `gh run list --workflow=repo-visibility.yml --branch main` | Latest run: `success` | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| GOV-01 | 01-01 | ✓ SATISFIED | `repo-visibility.yml`; live `gh repo view` confirms PRIVATE |
| GOV-02 | 01-02, 01-09 | ✓ SATISFIED | `repo_hygiene.py`, wired both layers, live-green |
| GOV-03 | 01-02, 01-09 | ✓ SATISFIED | gitleaks wired both layers, live-green (WARNING: allowlist scope gap, non-blocking) |
| GOV-04 | 01-09 | ⊘ SATISFIED (override) | Detect-and-recover accepted as v1 control — see override in frontmatter, accepted by Vegant12 2026-08-10 |
| GOV-05 | 01-03, 01-06, 01-10 | ✓ SATISFIED | `model_version: human` present on all 3 position files |
| POL-01 | 01-03 | ✓ SATISFIED | `policy/IPS.md` |
| POL-02 | 01-03 | ✓ SATISFIED | Grandfathered Breaches table with dated exit condition |
| POL-03 | 01-03 | ✓ SATISFIED | `policy/conviction-scale.md` + `.yml` |
| POL-04 | 01-03 | ✓ SATISFIED | `policy/lessons.md` empty file exists |
| POL-05 | 01-03 | ✓ SATISFIED | 5 rubric files present |
| STATE-01 | 01-01 | ✓ SATISFIED | Directory layout matches blueprint §4, `test_repo_layout.py` (26 tests) |
| STATE-02 | 01-10 | ✓ SATISFIED | 3 thesis files present |
| STATE-03 | 01-10 | ✓ SATISFIED | Invalidators are observable events |
| STATE-04 | 01-06, 01-09 | ✓ SATISFIED | `validate_positions` in CI `schema` job |
| STATE-05 | 01-04 | ✓ SATISFIED | One-line-diff test passes |
| STATE-06 | 01-06, 01-10 | ✓ SATISFIED | `analyst_coverage` field present and typed |
| STATE-07 | 01-08, 01-09, 01-10 | ✓ SATISFIED (WARNING) | Append-only enforced; escape-hatch scope issue noted below |
| STATE-08 | 01-06, 01-08, 01-10 | ✓ SATISFIED | UUID `security_id` distinct from `ticker`, uniqueness enforced |
| STATE-09 | 01-01, 01-07, 01-09 | ✓ SATISFIED | `watchlist/` scaffolded, schema + CI wired, 0 entries |
| STATE-10 | 01-08, 01-09 | ✓ SATISFIED | Content-based continuity check, documented `git mv` procedure |
| STATE-11 | 01-06 | ✓ SATISFIED | `PositionSold` variant with all 5 exit fields, negative fixtures for each violation. **Note:** REQUIREMENTS.md's checkbox for STATE-11 is still unchecked and its traceability table still says "Pending" — this is a stale tracking document, not a code gap; the code, tests, and 01-06-SUMMARY.md's `requirements-completed` all confirm STATE-11 is implemented. |
| LEDGER-01 | 01-11 | ✓ SATISFIED | 3 backdated rows, one per position |
| LEDGER-02 | 01-05, 01-09, 01-11 | ✓ SATISFIED (WARNING) | All required fields present; price-field positivity constraint gap noted below |

No orphaned requirements — all 23 IDs mapped to Phase 1 in REQUIREMENTS.md's traceability table appear in at least one plan's `requirements` field and are accounted for above.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `engine/schema/prediction.py` | 27-30 | `fair_value`, `stop`, `targets` lack the `gt=0` constraint that `position.py`'s parallel `Price` alias applies to the same fields | ⚠️ Warning | A negative/zero price could be locked into the immutable ledger with no schema-level catch. Carried forward from `01-REVIEW.md` (WR-01); does not block current data (none of the 3 rows have non-null values in these fields today). |
| `engine/checks/event_log.py` | 50-57 | `Allow-event-log-rewrite:` trailer is matched against the whole `base..head` commit range and disables the STATE-07 check for every file changed in the push, not just the file the trailer's commit corrects | ⚠️ Warning | A legitimate single-file correction trailer would also silently permit an unrelated accidental row deletion elsewhere in the same push. Carried forward from `01-REVIEW.md` (WR-02). |
| `.gitleaks.toml` | (per deferred-items.md) | Second `[[allowlists]]` entry omits `matchCondition = "AND"`, so its `paths` restriction is not actually enforced (gitleaks default is OR) | ℹ️ Info | Confirmed empirically by the 01-09 plan's own live smoke test. Exempts one specific 40-char synthetic string repo-wide instead of path-scoped. Low practical risk, already logged in `deferred-items.md` and `RUNBOOK.md`. |
| `engine/checks/security_identity.py` | 21-22 | Git command failures raise uncaught `CalledProcessError` rather than a clean `::error` annotation | ℹ️ Info | CI still fails, just with a stack trace instead of the codebase's usual operator-facing format. Carried forward from `01-REVIEW.md` (IN-02). |

No TODO/FIXME/XXX/HACK/placeholder markers found in `engine/`, `scripts/`, `policy/`, or `RUNBOOK.md`. No bare `except`, no `eval`/`exec`, no hardcoded secrets found in a fresh sweep of these directories.

### Human Verification Required

### 1. GitHub account 2FA

**Test:** Visit https://github.com/settings/security on the `Vegant12` account and confirm two-factor authentication is enabled.
**Expected:** 2FA enabled.
**Why human:** `RUNBOOK.md`'s Account security section states this explicitly cannot be checked via `gh api` (the local OAuth token lacks the `user` scope), and it is named as the root of the entire confidentiality story this phase depends on — every other control in Phase 1 (private repo, secret scanning, no dual-write) assumes the account itself has not been compromised.

### Gaps Summary

Phase 1 is executed to an unusually high standard: 193 passing tests, clean `ruff`/`mypy --strict`, live-verified CI on the real `main` branch (all 6 jobs + the visibility workflow green), three fully-fleshed thesis files with genuinely falsifiable invalidators, a working one-line-diff frontmatter mechanism, a correctly backdated 3-row prediction ledger with resolvable git-blob thesis hashes, and a scaffolded, schema-validated `watchlist/` directory with a documented (if honestly-scoped) promotion procedure. Five of the six roadmap success criteria are fully met outright; the sixth is met via an accepted override.

**Override accepted (2026-08-10, Vegant12):** roadmap success criterion 1's clause "`main` rejects force-push and history rewriting" describes a preventive, server-side guarantee that does not exist on this GitHub Free-plan private repository. What exists is a client-side pre-push hook (bypassable with `--no-verify`) plus a CI job that detects — after the fact — that a force-push happened and prints a recovery command. This is not a hidden or accidental gap: the implementer (01-09-SUMMARY.md, `RUNBOOK.md`) discovered it via a live API probe, documented it honestly, named the exact upgrade path ($4/mo GitHub Pro), and made a considered decision not to take it. The operator reviewed this and explicitly accepted detect-and-recover as the v1 posture rather than upgrading to GitHub Pro. See `overrides` in this file's frontmatter for the formal record.

**Phase 1 status: PASSED (6/6, 1 via override).** No gap-closure plan is needed.

---

_Verified: 2026-08-10T05:31:12Z_
_Verifier: Claude (gsd-verifier)_
