---
phase: 1
slug: governance-policy-thesis-foundation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-08-06
updated: 2026-08-07
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Derived from `01-RESEARCH.md` § Validation Architecture. That section is the source of truth;
> this file is the execution-facing contract.
>
> **Updated 2026-08-07** after adopting the two-directory watchlist design (D-24…D-31).
> Added: STATE-09 (watchlist schema, 12 rows), STATE-10 (promotion/security_id continuity,
> 7 rows), STATE-11 (SOLD status, 9 rows), and one forward-compat row for Phase 5's
> RISK-01/TRIG-05 filter. `status`/`nyquist_compliant` reset to draft/false pending a fresh
> plan-checker pass against the expanded requirement set (23 requirements, was 20).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | `pytest` 9.1.1 |
| **Config file** | none yet — **Wave 0 creates it**. Lives in `pyproject.toml` `[tool.pytest.ini_options]`, `testpaths = ["engine/tests"]` |
| **Quick run command** | `uv run pytest -q` |
| **Full suite command** | `uv run pytest -q && uv run python -m engine.checks.repo_hygiene && uv run python -m engine.checks.validate_positions && uv run python -m engine.checks.validate_ledger` |
| **Estimated runtime** | ~20 seconds (no network, no remote; the git-integration tests use scratch repos in `tmp_path`) |
| **CI equivalent** | the six jobs in `.github/workflows/ci.yml` (RESEARCH §J.3) |

Everything is greenfield: no test infrastructure, no `pyproject.toml`, no CI. All of it is Wave 0.

---

## Sampling Rate

- **After every task commit:** `uv run pytest -q` — plus the `pre-commit` hooks, which fire automatically
- **After every plan wave:** full suite (`uv run pytest -q` + all four `engine.checks.*` modules + `gitleaks git .`)
- **Before `/gsd-verify-work`:** full suite must be green, **and** the four-step phase gate below must pass
- **Max feedback latency:** 20 seconds

### Phase gate (before verification — all four required)

1. Full suite green.
2. **Live negative smoke test against the real remote** — **owned by plan 01-07, task 4.** Every automated test runs against scratch repos, which proves the *logic* but not the *wiring*. On a throwaway `gov-smoke-*` branch: commit a 2 MB file → push → assert CI red on the `hygiene` job; commit a `.csv` → push → assert CI red on `hygiene`; commit `AKIAIOSFODNN7EXAMPLE` → push → assert CI red on `secrets`; delete the branch (trapped on `EXIT`, so it runs even on assertion failure). This is the only thing that proves the workflow YAML is wired rather than merely valid. Verifying the gate here now means confirming that task ran and recorded its three run IDs — not doing the work by hand.
3. **Human review gates** — both now owned by plan tasks rather than free-floating: STATE-03 falsifiability is **plan 01-08, task 3** and POL-02's grandfathering prose is **plan 01-03, task 4** (RESEARCH Pitfalls 5 and 6). Neither is automatable; both are blocking `checkpoint:human-verify` tasks that gate their own commit. Verifying the gate here means confirming each was recorded as approved in its summary.
4. `gh api repos/Vegant12/idx-research --jq .private` prints `true`.

---

## Per-Task Verification Map

Task IDs are assigned by the planner; the Requirement → Test mapping below is fixed by RESEARCH.md
and every plan task must trace to at least one row. **~20 of these are negative tests** — they assert
that a bad input is *rejected*. A phase whose checks only ever pass on good input has proven nothing.

| Requirement | Behavior | Test Type | Automated Command | File Exists |
|-------------|----------|-----------|-------------------|-------------|
| GOV-01 | Workflow fails when `.private != true` | unit + manual (live) | `uv run pytest engine/tests/test_visibility_assert.py -x` | ❌ W0 |
| GOV-01 | `on: public` trigger present on default branch | static | `grep -q '^\s*public:' .github/workflows/repo-visibility.yml` | ❌ W0 |
| GOV-02 | Tracked `.csv` is rejected | **negative** unit | `uv run pytest engine/tests/test_repo_hygiene.py::test_rejects_csv -x` | ❌ W0 |
| GOV-02 | Tracked `.pdf` is rejected | **negative** unit | `…::test_rejects_pdf -x` | ❌ W0 |
| GOV-02 | Tracked `.png` is rejected | **negative** unit | `…::test_rejects_png -x` | ❌ W0 |
| GOV-02 | Tracked `.parquet` is rejected | **negative** unit | `…::test_rejects_parquet -x` | ❌ W0 |
| GOV-02 | Extended denylist (D-22) rejected: `.xlsx` `.xls` `.zip` `.jpg` `.jpeg` `.gif` `.webp` `.db` `.sqlite` | **negative** unit | `…::test_rejects_extended_denylist -x` | ❌ W0 |
| GOV-02 | Blob >1 MiB is rejected | **negative** unit | `…::test_rejects_oversize_blob -x` | ❌ W0 |
| GOV-02 | 1,048,576 B passes; 1,048,577 B fails | **boundary** unit | `…::test_size_boundary -x` | ❌ W0 |
| GOV-02 | A clean tree passes | positive unit | `…::test_accepts_clean_tree -x` | ❌ W0 |
| GOV-03 | Planted fake AWS key fails the scan | **negative** integration | `engine/tests/test_gitleaks.sh` (skipped if gitleaks absent) | ❌ W0 |
| GOV-03 | Real repo history scans clean | integration | `gitleaks git . --no-banner --redact --exit-code 1` | ❌ W0 |
| GOV-04 | `github.event.forced` job condition present | static | `grep -q 'github.event.forced' .github/workflows/ci.yml` | ❌ W0 |
| GOV-04 | `pre-push` hook rejects non-fast-forward to `main` | integration | `uv run pytest engine/tests/test_no_force_push.py -x` (scratch repo + scratch bare remote) | ❌ W0 |
| GOV-04 | Protection state matches, **or** plan is Free and that is documented (D-21) | manual + static | `gh api repos/$OWNER/$REPO/branches/main/protection --jq …` / `grep -q 'GOV-04' RUNBOOK.md` | ❌ W0 |
| GOV-05 | `model_version` missing → schema rejects | **negative** unit | `uv run pytest engine/tests/test_position_schema.py::test_requires_model_version -x` | ❌ W0 |
| POL-01 | IPS states all seven required items | static | `uv run pytest engine/tests/test_policy_docs.py::test_ips_sections -x` | ❌ W0 |
| POL-02 | Each breach row has a date and a resolution clause | static | `…::test_ips_breach_table -x` | ❌ W0 |
| POL-03 | Conviction 1–5 each map to a probability, monotone increasing | unit | `…::test_conviction_scale_complete -x` | ❌ W0 |
| POL-04 | `policy/lessons.md` exists | static | `test -f policy/lessons.md` | ❌ W0 |
| POL-05 | `policy/rubrics/{delta,earnings}.md` exist, non-empty | static | `…::test_rubrics_present -x` | ❌ W0 |
| STATE-01 | Every blueprint §4 directory exists | static | `…::test_repo_layout -x` | ❌ W0 |
| STATE-02 | All three position files validate | positive integration | `uv run python -m engine.checks.validate_positions` | ❌ W0 |
| STATE-03 | `invalidators: []` is rejected | **negative** unit | `test_position_schema.py::test_rejects_empty_invalidators -x` | ❌ W0 |
| STATE-03 | Invalidators are genuinely falsifiable | **manual gate** | human review at phase verification (Pitfall 5) — **not automatable** | n/a |
| STATE-04 | `conviction: 9` rejected | **negative** unit | `…::test_rejects_conviction_out_of_range -x` | ❌ W0 |
| STATE-04 | Unknown frontmatter key rejected (`extra="forbid"`) | **negative** unit | `…::test_rejects_unknown_key -x` | ❌ W0 |
| STATE-04 | `rating: MAYBE` rejected | **negative** unit | `…::test_rejects_bad_rating -x` | ❌ W0 |
| STATE-04 | `stop` above `buy_zone` low rejected | **negative** unit | `…::test_rejects_incoherent_levels -x` | ❌ W0 |
| **STATE-05** | One-field change → `git diff --numstat` == `(1, 1)` | **integration (real git)** | `test_frontmatter_diff.py::test_single_field_change_is_a_one_line_diff -x` | ❌ W0 |
| **STATE-05** | No-op round trip is byte-identical | integration | `…::test_noop_roundtrip_is_byte_identical -x` | ❌ W0 |
| **STATE-05** | A >80-char invalidator does not reflow (the `width` guard) | **integration** | `…::test_long_invalidator_does_not_reflow -x` | ❌ W0 |
| **STATE-05** | Swapping in PyYAML **fails** the suite | **meta-test** | `…::test_pyyaml_handler_would_fail -x` | ❌ W0 |
| STATE-06 | `analyst_coverage: MEDIUM` rejected | **negative** unit | `test_position_schema.py::test_rejects_bad_coverage -x` | ❌ W0 |
| STATE-07 | Deleting an event row fails | **negative** integration | `test_event_log.py::test_rejects_row_deletion -x` | ❌ W0 |
| STATE-07 | Editing an existing event row fails | **negative** integration | `…::test_rejects_row_mutation -x` | ❌ W0 |
| STATE-07 | Reordering rows fails | **negative** integration | `…::test_rejects_reorder -x` | ❌ W0 |
| STATE-07 | Appending at bottom passes | positive integration | `…::test_accepts_append -x` | ❌ W0 |
| STATE-07 | Prepending at top passes (blueprint newest-first) | positive integration | `…::test_accepts_prepend -x` | ❌ W0 |
| STATE-07 | `Allow-event-log-rewrite:` trailer permits a rewrite | positive integration | `…::test_trailer_escape_hatch -x` | ❌ W0 |
| STATE-08 | `security_id` is a valid UUID, unique across positions | unit | `test_position_schema.py::test_security_id_unique -x` | ❌ W0 |
| STATE-08 | `security_id` never changes once set (D-23) | **negative** integration | `test_security_id_stable.py::test_rejects_regenerated_id -x` | ❌ W0 |
| **LEDGER-01** | Exactly one row per HELD position; `backdated == true` for all three | integration | `test_ledger.py::test_one_row_per_holding -x` | ❌ W0 |
| **LEDGER-02** | Every blueprint §5.1 field present and typed on every row | unit | `uv run python -m engine.checks.validate_ledger` | ❌ W0 |
| **LEDGER-02** | Row missing `thesis_hash` is rejected | **negative** unit | `test_prediction_schema.py::test_requires_thesis_hash -x` | ❌ W0 |
| **LEDGER-02** | `matures_at != made_at + horizon_days` is rejected | **negative** unit | `…::test_rejects_inconsistent_maturity -x` | ❌ W0 |
| **LEDGER-02** | `backdated` disagreeing with the dates is rejected | **negative** unit | `…::test_rejects_dishonest_backdating -x` | ❌ W0 |
| **LEDGER-02** | Every `thesis_hash` resolves to a real blob at the right path | **integration (real git)** | `test_ledger.py::test_thesis_hash_resolves -x` | ❌ W0 |
| **LEDGER-02** | `thesis_hash` is reproducible from the commit | **integration** | `…::test_thesis_hash_reproducible -x` | ❌ W0 |
| **STATE-09** | `watchlist/` exists as a directory (missing dir must not pass vacuously) | **negative** integration | `test_validate_watchlist.py::test_fails_when_watchlist_dir_missing -x` | ❌ W0 |
| **STATE-09** | An empty `watchlist/` passes — zero entries required (D-28) | positive integration | `…::test_passes_on_empty_watchlist_dir -x` | ❌ W0 |
| **STATE-09** | A clean `WATCHLIST` fixture validates | positive unit | `test_watchlist_schema.py::test_accepts_valid -x` | ❌ W0 |
| **STATE-09** | A clean `REJECTED` fixture validates | positive unit | `…::test_accepts_valid_rejected -x` | ❌ W0 |
| **STATE-09** | Watchlist file missing a required field (`sector`) is rejected | **negative** unit | `…::test_rejects_missing_field -x` | ❌ W0 |
| **STATE-09** | `status: REJECTED` without `rejected_date` is rejected | **negative** unit | `…::test_rejects_rejected_without_date -x` | ❌ W0 |
| **STATE-09** | `status: REJECTED` without `rejection_reason` is rejected | **negative** unit | `…::test_rejects_rejected_without_reason -x` | ❌ W0 |
| **STATE-09** | `status: WATCHLIST` illegally carrying `rejected_date` is rejected | **negative** unit | `…::test_rejects_active_with_rejected_date -x` | ❌ W0 |
| **STATE-09** | `watch_priority: URGENT` is rejected | **negative** unit | `…::test_rejects_bad_priority -x` | ❌ W0 |
| **STATE-09** | `invalidators: []` rejected on a watchlist file too (D-27 shares STATE-03's bar) | **negative** unit | `…::test_rejects_empty_invalidators -x` | ❌ W0 |
| **STATE-09** | A `positions/`-only field (`current_weight_pct`) leaking in is rejected | **negative** unit | `…::test_rejects_position_field -x` | ❌ W0 |
| **STATE-09** | `status: SOLD` is rejected in `watchlist/` (cross-directory tag isolation) | **negative** unit | `…::test_rejects_sold_status -x` | ❌ W0 |
| **STATE-09** | An `## Event log` section in a watchlist file is rejected (D-27: positions-only) | **negative** unit | `…::test_rejects_event_log_section -x` | ❌ W0 |
| **STATE-09/STATE-05** | One-field change in `watchlist/*.md` → `git diff --numstat` == `(1, 1)` | **integration (real git)** | `test_frontmatter_diff.py::test_watchlist_single_field_change -x` | ❌ W0 |
| **STATE-10** | Real `git mv` promotion with `security_id` preserved passes | positive **integration (real git)** | `test_security_identity.py::test_promotion_preserving_security_id_passes -x` | ❌ W0 |
| **STATE-10** | `git mv` promotion that regenerates `security_id` fails | **negative integration (real git)** | `…::test_promotion_regenerating_security_id_fails -x` | ❌ W0 |
| **STATE-10** | Copy without delete (file exists in both directories) fails | **negative integration** | `…::test_copy_without_delete_fails -x` | ❌ W0 |
| **STATE-10** | Promotion split across two commits with a fresh id fails | **negative integration** | `…::test_promotion_split_across_two_commits_with_fresh_id_fails -x` | ❌ W0 |
| **STATE-10** | Two tickers sharing one `security_id` fails | **negative integration** | `…::test_duplicate_security_id_across_tickers_fails -x` | ❌ W0 |
| **STATE-10** | A promotion + heavy body rewrite (git rename detection defeated) is still checked | **integration (regression guard)** | `…::test_heavy_rewrite_still_checked -x` | ❌ W0 |
| **STATE-10** | The `git mv` promotion recipe is documented (the *check* is content-based, not rename-based — D-31) | static | `grep -q 'git mv watchlist/' RUNBOOK.md` | ❌ W0 |
| **STATE-11** | A clean `status: SOLD` position fixture validates | positive unit | `test_position_schema.py::test_accepts_valid_sold -x` | ❌ W0 |
| **STATE-11** | `status: SOLD` missing `exit_reason` is rejected | **negative** unit | `…::test_rejects_sold_without_exit_reason -x` | ❌ W0 |
| **STATE-11** | `status: SOLD` missing any of the other four exit fields is rejected | **negative** unit (parametrized) | `…::test_rejects_sold_missing_exit_field -x` | ❌ W0 |
| **STATE-11** | `status: HOLDING` illegally carrying `exit_date` is rejected | **negative** unit | `…::test_rejects_holding_with_exit_date -x` | ❌ W0 |
| **STATE-11** | `status: HOLDING` carrying `exit_date: null` is rejected (discriminated union, not a nullable field) | **negative** unit | `…::test_rejects_holding_with_null_exit_date -x` | ❌ W0 |
| **STATE-11** | `status: SOLD` with `current_weight_pct != 0` is rejected | **negative** unit | `…::test_rejects_sold_with_nonzero_weight -x` | ❌ W0 |
| **STATE-11** | `thesis_outcome: PARTIAL` is rejected | **negative** unit | `…::test_rejects_bad_thesis_outcome -x` | ❌ W0 |
| **STATE-11** | `rating`/`conviction` still required on `SOLD` (D-29 — not cleared on sale) | **negative** unit | `…::test_sold_requires_rating_and_conviction -x` | ❌ W0 |
| **STATE-11** | A coherence rule (inverted `buy_zone`) is rejected on both HOLDING and SOLD (catches a validator-override footgun) | **negative** unit (parametrized) | `…::test_base_validator_runs_on_both_variants -x` | ❌ W0 |
| RISK-01/TRIG-05 *(Phase 5 forward-compat)* | The loader returns typed variants so `isinstance(p, PositionHolding)` is a valid `status == HOLDING` filter | unit | `…::test_holding_filter_is_type_based -x` | ❌ W0 |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky — all rows are ⬜ pending until Wave 0 lands.*

---

## Wave 0 Requirements

Everything. The repository has no Python project at all.

- [ ] `pyproject.toml` — metadata, `requires-python = ">=3.13,<3.14"`, deps, `[tool.pytest.ini_options]`, `[tool.ruff]`, `[tool.mypy]`
- [ ] `.python-version` → `3.13` (system Python is 3.14, which CLAUDE.md forbids)
- [ ] `uv.lock` — committed
- [ ] `uv add --dev pytest ruff mypy`
- [ ] `engine/__init__.py` and package skeleton
- [ ] `engine/tests/conftest.py` — fixtures: `scratch_repo` (init + config + `.gitattributes` + commit), `scratch_remote` (bare repo for the pre-push test), `position_fixture`
- [ ] `engine/tests/fixtures/position_valid.md` — **must contain an invalidator longer than 80 characters**, or the `width` regression guard is inert
- [ ] `engine/tests/fixtures/position_invalid_*.md` — one per rejection mode: bad conviction, bad rating, unknown key, empty invalidators, bad coverage, missing `model_version`, incoherent levels
- [ ] `engine/tests/fixtures/ledger_invalid_*.jsonl` — missing `thesis_hash`, inconsistent `matures_at`, dishonest `backdated`
- [ ] `engine/tests/test_frontmatter_diff.py` (STATE-05, incl. the PyYAML meta-test)
- [ ] `engine/tests/test_position_schema.py` (STATE-02/03/04/06/08, GOV-05)
- [ ] `engine/tests/test_prediction_schema.py` (LEDGER-02)
- [ ] `engine/tests/test_repo_hygiene.py` (GOV-02, incl. the 1 MiB boundary and D-22 denylist)
- [ ] `engine/tests/test_event_log.py` (STATE-07, all six cases)
- [ ] `engine/tests/test_ledger.py` (LEDGER-01/02, incl. real-git `thesis_hash` resolution)
- [ ] `engine/tests/test_no_force_push.py` (GOV-04 hook)
- [ ] `engine/tests/test_policy_docs.py` (POL-01…05)
- [ ] `engine/tests/test_security_id_stable.py` (STATE-08 immutability)
- [ ] `engine/tests/test_visibility_assert.py` (GOV-01)
- [ ] `.pre-commit-config.yaml` + `pre-commit install --hook-type pre-commit --hook-type pre-push`
- [ ] `.github/workflows/ci.yml`, `.github/workflows/repo-visibility.yml`

**Added 2026-08-07 by the watchlist delta (research §L):**

- [ ] `engine/schema/position.py` — **restructured** as a `HOLDING|SOLD` `Literal`-discriminated union (research §L.1.3); the old 3-value `HELD|WATCHING|EXITED` enum is deleted, not extended
- [ ] `engine/schema/watchlist.py` — new `WATCHLIST|REJECTED` discriminated union (research §L.4)
- [ ] `engine/checks/validate_watchlist.py` — STATE-09; must hard-fail on a missing `watchlist/` dir and pass on an empty one
- [ ] `engine/checks/security_identity.py` — STATE-08 **and** STATE-10 together (research recommends merging; **supersedes** the previously planned `engine/checks/security_id_stable.py` as a separate module)
- [ ] `watchlist/.gitkeep` — committed with the rest of the §4 scaffold; `.gitkeep` has no extension so GOV-02's denylist doesn't need a change
- [ ] **Remove** `universe/watchlist.yml` from the scaffold — superseded by `watchlist/*.md`, would otherwise be a second holdings list (CLAUDE.md's no-dual-write rule)
- [ ] `.gitleaks.toml` — widen the `security_id` allowlist path regex to `^(positions|watchlist)/.*\.md$`
- [ ] `engine/tests/fixtures/watchlist_valid.md`, `watchlist_valid_rejected.md` — positive fixtures
- [ ] `engine/tests/fixtures/watchlist_invalid_*.md` — one per STATE-09 rejection mode (7 modes)
- [ ] `engine/tests/fixtures/position_valid_sold.md` — positive SOLD fixture
- [ ] `engine/tests/fixtures/position_invalid_sold_*.md` — one per STATE-11 rejection mode (6 modes)
- [ ] `engine/tests/test_watchlist_schema.py` (STATE-09)
- [ ] `engine/tests/test_security_identity.py` (STATE-08 + STATE-10, real-git scratch repo scenarios)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Invalidators name a genuinely observable, falsifiable event | STATE-03 | "Falsifiable" is a semantic property. A regex can prove an invalidator is non-empty, never that it is refutable (RESEARCH Pitfall 5). | Read each of the 3 positions' `invalidators`. For each, ask: *what specific published number or event would make this true, and where would I read it?* If the answer is "it depends how you feel about the stock", rewrite it. |
| The three draft invalidator sets match reality | D-01/D-02/D-03 | CONTEXT.md flags these as Claude-proposed defaults needing user sanity-check against actual BCA/BRI/CBDK filings. | User reviews each invalidator against the latest filing before the position file is finalized. |
| `ref_price` values are correct | D-07 | yfinance is structurally blind to rights issues; the raw closes were retrieved but not cross-checked against a second source. | Confirm BBCA 2025-12-19 = 8,050 · BBRI 2026-06-10 = 2,880 · CBDK 2026-03-02 = 5,350 against a broker statement or IDX. ~30 seconds. |
| `horizon`, `fair_value`, `buy_zone`, `stop`, `targets` per position | D-06 | Not captured in discussion; must not be invented. | Executor surfaces these as required user input while authoring `positions/*.md`. Default `horizon_days: 365` (D-23) applies only if the user does not specify. |
| Grandfathering prose reads as a decision, not an omission | POL-02 | Tone and reasoning are not machine-checkable (RESEARCH Pitfall 6). | **Encoded as plan 01-03, task 4** (`checkpoint:human-verify`, blocking, gates the `policy/IPS.md` commit). The operator is shown the literal text of `## Grandfathered Breaches` and `### Resolution policy — freeze only`, and answers per breached row (BBCA / BBRI / Financials): does it carry (a) a date, (b) a stated reason for choosing "freeze only" over a forced trim (D-10), and (c) a closing condition — or does it read as an unnoticed violation? |
| Workflow YAML is actually wired correctly | GOV-01/02/03 | Every automated test runs against scratch repos. Scratch repos cannot prove the real workflow triggers fire. | **Encoded as plan 01-07, task 4** (`type: auto` — fully scriptable via `git` + `gh`, so it is executed, not delegated to the operator). Three known-bad commits on a throwaway branch, each asserted red on its intended job, branch deleted under an `EXIT` trap. No longer a free-floating phase-gate item. |
| Branch protection outcome | GOV-04 | Depends on an account entitlement that could not be read (`gh api user --jq .plan` → null, tokens lack `user` scope). | Run the protection API call. 403 → Free path, document it in RUNBOOK.md. 200 → enforcement achieved, upgrade the criterion wording. |
| Promotion procedure is `git mv`, not a check the CI can enforce as "was this a rename" | STATE-10 | Research §L.2 found `git mv` and copy+delete produce identical tree state — no rename record survives to be checked. The *procedure* is a documented human/agent convention; the *check* (security_id continuity) is content-based, not procedure-based. | `RUNBOOK.md` documents the `git mv watchlist/<T>.md positions/<T>.md` recipe as the required promotion procedure. The automated check (STATE-10 rows above) verifies the outcome (`security_id` continuity), not the git mechanics used to get there. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 20s
- [ ] Every one of the ~50 negative tests is present and *observed failing* against its bad fixture before being counted green
- [ ] `nyquist_compliant: true` set in frontmatter

> The negative-test box, when re-approved, should again be signed off as a **strategy** commitment,
> not an execution record — plans carry acceptance criteria requiring each negative test to be
> *observed failing* against its bad fixture, with the observation recorded in the plan summary.
> Execution evidence lives in the summaries, not here.

**Approval:** pending — reset 2026-08-07 after the watchlist delta expanded the requirement set from 20 to 23 (STATE-09/10/11 added); re-approve after the plan-checker passes on the replanned Phase 1.
