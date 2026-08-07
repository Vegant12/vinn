# Phase 1: Governance, Policy & Thesis Foundation - Research

**Researched:** 2026-08-06
**Domain:** Git/GitHub repository governance, GitHub Actions CI, YAML frontmatter round-tripping, Pydantic schema design, prediction-ledger file format
**Confidence:** HIGH on the load-bearing mechanics (all empirically tested in this session); MEDIUM on GitHub plan entitlements (could not read the account's plan — token lacks `user` scope)

> **UPDATED 2026-08-07 — delta appended, nothing rewritten.** The two-directory watchlist design (CONTEXT.md D-24…D-28; requirements STATE-09/10/11) was adopted after this document was written. **§A–§K below remain correct and load-bearing.** All new material is in **§L. Watchlist Lifecycle Delta**, which also lists (in §L.6) exactly which existing sections apply unchanged so the planner need not re-derive them. Two items are superseded and corrected there: the `Status` literal in §E.3 (`HELD|WATCHING|EXITED` → the `HOLDING|SOLD` discriminated union, §L.1.4) and `universe/watchlist.yml` in §J.1 (removed, §L.7). The `## Validation Architecture` → `Phase Requirements → Test Map` table and `Wave 0 Gaps` have STATE-09/10/11 entries added in place.

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

Copied verbatim from `01-CONTEXT.md`.

**Current Holdings (source data for positions/*.md and the prediction ledger).** Total book: equities 80.5%, cash 19.5%. Three positions, all first coverage:

- **D-01: BBCA** — first_covered 2025-12-19, rating HOLD, conviction 3, current_weight_pct 28.7.
  Thesis: Good underlying fundamentals; foreign sentiment is not currently positive, which causes price fluctuation.
  Draft invalidators (Claude-proposed defaults per user request — **flag for user sanity-check against actual BCA filings before the position file is finalized**):
  - NIM falls below 5.0% for two consecutive quarters
  - CASA ratio drops below 75%
  - Credit cost rises above 1.5% ex-restructuring
  - Foreign outflow persists alongside actual earnings deterioration (not merely price/sentiment noise)

- **D-02: BBRI** — first_covered 2026-06-10, rating BUY, conviction 4, current_weight_pct 42.2.
  Thesis: Undervalued relative to fundamentals; attractive dividend yield (~12%).
  Draft invalidators (same caveat as above — user sanity-check needed):
  - Dividend is cut or guided down
  - Gross NPL ratio rises above 3.5%
  - NIM compresses meaningfully below current level

- **D-03: CBDK** — first_covered 2026-03-02, rating HOLD, conviction 3, current_weight_pct 9.6.
  Thesis: Stock undervalued, company performance strong; property sector currently unattractive to foreign investors (sentiment headwind, not a fundamentals problem).
  Draft invalidators (same caveat as above — user sanity-check needed):
  - Marketing sales / pre-sales growth turns negative for two consecutive quarters
  - Net gearing rises materially above current level
  - Property-sector demand conditions deteriorate structurally (not just sentiment)

- **D-04:** The three price/technical exit rules the user originally gave ("sell at take-profit target or when chart shows a downtrend") are NOT thesis invalidators — they map to the frontmatter's mechanical `stop`/`targets` fields (already handled by the Phase 5 trigger engine's `T_STOP`/`T_TARGET`), not `invalidators`. Invalidators must be fundamental/evidence-based per STATE-03.

- **D-05:** `current_weight_pct` values (28.7 / 42.2 / 9.6) are percent of total **equity portfolio**, not total net worth. Cash is a separate 19.5% outside the equity sleeve.

- **D-06: Open item for planning/execution — NOT resolved in this discussion:** `horizon`, `fair_value`/`fv_method`, `buy_zone`, `stop`, and `targets` per position (required by the §5.2 frontmatter and the `predictions` table's `horizon_days`, `ref_price`, `fair_value`, `stop`, `targets` columns) were not captured here — they need concrete numbers from the user during position-file authoring. **Claude's discretion for now:** assume a default 365-day (12-month) horizon unless the user specifies otherwise per ticker when the plan/execute phase gets to writing the actual files; flag `fair_value`/`buy_zone`/`stop`/`targets` as required user input at that time, not something to invent.

- **D-07: Open item for planning/execution:** `ref_price` for each backdated prediction-ledger row must be sourced from actual historical OHLCV close on the `first_covered` date (2025-12-19 for BBCA, 2026-06-10 for BBRI, 2026-03-02 for CBDK). This requires a data lookup (e.g. yfinance backfill) during execution — not fabricated here.

**IPS Policy Numbers (`policy/IPS.md`)**

- **D-08: Position sizing caps** (deliberately looser than the blueprint's defaults, set by the user):
  - Single position cap: 30%
  - Single position cap when conviction ≤ 3: 15%
  - Sector cap: 50%
  - Top-5 concentration cap: 90%

- **D-09: Current breach status against those caps (compute this table into IPS.md as of 2026-08-06):**
  - BBCA: 28.7% weight, conviction 3 → conviction≤3 cap is 15% → **BREACHED** (grandfathered)
  - BBRI: 42.2% weight, conviction 4 → single-position cap is 30% → **BREACHED** (grandfathered)
  - CBDK: 9.6% weight, conviction 3 → under 15% cap → compliant
  - Sector (BBCA + BBRI as Financials, pending confirmation of GICS/IDX sector classification): 70.9% → sector cap 50% → **BREACHED** (grandfathered)
  - Top-5 concentration: 80.5% → cap 90% → compliant

- **D-10: Grandfather resolution policy: "Freeze only."** No forced or scheduled trims for the three breaches above. No new purchases are permitted in BBCA, BBRI, or any name that would deepen the Financials sector breach, until each is back under its respective cap. The breach stays open-ended in writing — this is a deliberate, explicit exception, not silent tolerance (POL-02 requires it be dated and documented, even though there's no forced exit path).

- **D-11: Turnover ceiling:** ≤ 30% per year. Pre-committed response on breach: pause all new position entries for the remainder of the period (existing positions may still be trimmed or exited).

- **D-12: Minimum holding period:** None. The only exit gates are the stop-loss level and always-escalating risk triggers (`T_STOP`, `T_FLAG`) — no additional cooling-off period beyond what the trigger engine already enforces.

- **D-13: Monthly token/LLM budget:** $20/month (separate line from the $50/month infra budget in CLAUDE.md — this one is Claude API/subscription spend, checked per PIPE-15 before expensive pipelines).

- **D-14: Exclusions (`universe/excluded.yml`):** None beyond the project-wide equities-only rule already in PROJECT.md/blueprint (no options, bonds, derivatives). Leave the file empty/scaffolded; exclusions get added later with a dated reason if they come up.

**Conviction Scale & Calibration (`policy/conviction-scale.md`)**

- **D-15: Conviction → probability mapping (POL-03):**
  - Conviction 1 → 55%
  - Conviction 2 → 62%
  - Conviction 3 → 70%
  - Conviction 4 → 78%
  - Conviction 5 → 87%

  These are the probabilities a thesis plays out within its stated horizon — the basis for Brier-score computation once predictions mature.

- **D-16: UNCALIBRATED banner (LEDGER-06):** `reports/scorecard.md` carries the UNCALIBRATED banner until **20 graded (matured) predictions** have accumulated. Below that threshold, hit-rate/Brier numbers are shown for information only and must not be used to adjust the conviction-to-probability mapping.

- **D-17: Calibration review cadence:** The first formal calibration review happens after **50 graded predictions**, preferably spanning at least one year. This is a documentation note for `policy/conviction-scale.md` — no engine work required in this phase, but the number should be written down now since POL-03 requires the probabilities to be stated in writing today.

**Security ID & Repo Mechanics**

- **D-18: Internal security ID (STATE-08):** Generate a UUID v4 at `first_covered` time, stored as `security_id` in each position's frontmatter. No external lookup dependency (rejected ISIN-lookup alternative — adds a data dependency on IDX profile coverage that isn't confirmed).

- **D-19: Secret-scanning tool (GOV-03) and other CI tooling choices:** Claude's discretion — pick a standard free tool (e.g. gitleaks) during planning/execution. No user preference expressed. CLAUDE.md already locks in GitHub Actions, `ruamel.yaml`, `python-frontmatter`, and Pydantic schema validation for the rest of the CI surface.

### Claude's Discretion

- Exact horizon/fair_value/buy_zone/stop/targets per position (D-06) — surface these as required inputs when actually authoring `positions/*.md`, don't invent numbers.
- Historical `ref_price` lookup mechanics for backdated ledger rows (D-07) — use whatever backfill source is already planned for Phase 3 (yfinance), pulled forward just for these three dates if the full pipeline isn't built yet.
- Secret-scanning tool selection (D-19).
- Exact sector taxonomy source for classifying BBCA/BBRI as "Financials" for the sector-cap check (D-09) — use IDX's own `GetCompanyProfiles` `Industri`/`SubIndustri` fields if available by execution time; otherwise a reasonable manual classification is fine for this phase.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope. No todos existed to review.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

> **⚠ Requirement-ID correction.** The research brief's question headers use a GOV numbering that is shifted by one relative to `.planning/REQUIREMENTS.md`. `REQUIREMENTS.md` is authoritative and is used throughout this document. The brief labelled the force-push requirement "GOV-05" (it is GOV-04) and the file-type ban "GOV-02/GOV-04" (it is GOV-02 only). Question F was labelled "STATE-06" but the append-only event log is STATE-07.
>
> **Consequence — coverage gap:** the real **GOV-05 ("Every report and position file carries the model version that produced it")** has *no* research question in the brief and *no* corresponding phase success criterion in ROADMAP.md. The planner must add a task for it. See §GOV-05 below.

| ID | Description (from REQUIREMENTS.md) | Research Support |
|----|-------------------------------------|------------------|
| GOV-01 | CI fails the build if the repository is not private | §A — `on: public` event + daily scheduled `gh api` assertion. **Detection only; no preventive control exists on a personal account.** |
| GOV-02 | CI rejects commits containing binaries over 1 MB or `.pdf`/`.png`/`.csv`/`.parquet` files under version control | §B — whole-tree `git ls-tree -r -l HEAD` scan, empirically verified. Mirrored as a pre-commit hook (the only true "before it lands" gate). |
| GOV-03 | CI runs secret scanning on every push and blocks on detection | §C — gitleaks v8.30.1 (MIT) CLI invoked directly; free for personal accounts. |
| GOV-04 | `main` is protected against force-push and history rewriting | §D — **branch protection and rulesets are unavailable on GitHub Free private repos.** Two-part fallback: local `pre-push` hook (preventive) + `github.event.forced` CI detector (post-hoc). GitHub Pro at $4/mo removes the constraint. |
| GOV-05 | Every report and position file carries the model version that produced it | §GOV-05 — `model_version` frontmatter field, validated by the Pydantic schema. **Not covered by any phase success criterion — planner must add.** |
| POL-01 | `policy/IPS.md` declares sizing, sector caps, liquidity rule, exclusions, turnover ceiling + response, min holding period, token budget | All numbers locked in D-08, D-11, D-12, D-13, D-14. Liquidity rule from blueprint §7.3. Pure authoring task. |
| POL-02 | `policy/IPS.md` records current breaches as dated, grandfathered exceptions with a documented path back inside the limit | D-09 table + D-10 "freeze only" policy. §Pitfall 6 — "no forced exit" must still read as a decision, not an omission. |
| POL-03 | `policy/conviction-scale.md` maps conviction 1–5 to explicit probabilities | D-15 mapping. Machine-readable mirror recommended (§POL-03) so the Phase 6 Brier computation reads a file, not prose. |
| POL-04 | `policy/lessons.md` exists as an empty file from day one | Trivial. Note: git does not track truly empty files well in some tooling — write a one-line header comment. |
| POL-05 | Rubric files exist for the pipelines in scope (delta, earnings) | Blueprint §4 lists `policy/rubrics/{initial,delta,earnings,screener,risk-sweep}.md`. Scope says delta + earnings; scaffold the rest as stubs. |
| STATE-01 | Repository is structured per blueprint §4 | §J — tree reproduced verbatim, plus two documented additions (`ledger/`, `.github/workflows/`). |
| STATE-02 | Every current holding has a thesis file with frontmatter matching the §5.2 schema | §E — full field list, types, and required/optional status. Three schema deviations from §5.2 flagged (§E.2). |
| STATE-03 | Every thesis states falsifiable, observable invalidators | Draft invalidators in D-01…D-03. `min_length=1` on the Pydantic field. Falsifiability itself is not machine-checkable — §Pitfall 5. |
| STATE-04 | CI validates every position file's frontmatter against a Pydantic schema on every commit | §E.1 — verified: Pydantic 2.13.4 validates ruamel-loaded metadata directly and rejects out-of-range values. |
| STATE-05 | Frontmatter edits produce minimal diffs — a one-field change does not reflow the file | §E.3 — **empirically verified in this session.** PyYAML default handler: 49 changed lines. ruamel `typ='rt'` with `width=4096`: exactly 1. Full working handler code below. |
| STATE-06 | Position files record `analyst_coverage` as NONE / THIN / BROAD | `Literal["NONE","THIN","BROAD"]` field. All three holdings are large/mid caps — BBCA/BBRI BROAD, CBDK likely THIN (user to confirm). |
| STATE-07 | Every position carries an event log that appends rather than overwrites | §F — order-preserving-superset check over the `## Event log` table rows, computed from `git show <before>:<path>`. Escape hatch via commit trailer. |
| STATE-08 | A stable internal security identifier exists, distinct from the display ticker | D-18: UUID v4 in `security_id`. Generate once, never regenerate. §Pitfall 7. |
| LEDGER-01 | Every existing position has a prediction row, honestly backdated | §G — `ledger/predictions.jsonl`. "Honestly" requires `recorded_at` ≠ `made_at` plus a `backdated: true` flag. |
| LEDGER-02 | A prediction row records ticker, date, rating, conviction, horizon, reference price, and the thesis hash at decision time | §G (row schema) + §H (thesis_hash = git blob SHA, per blueprint §5.1) + §I (verified historical closes). |
</phase_requirements>

---

## Summary

This phase has one genuinely hard technical problem, one genuinely hard *platform* problem, and about fifteen writing tasks.

**The technical problem — the one-line-diff property (STATE-05) — is solved and verified.** I built a scratch project with the exact locked stack (`python-frontmatter` 1.3.0, `ruamel.yaml` 0.19.1, `pydantic` 2.13.4 on CPython 3.13.9 via `uv`) and measured real `git diff --numstat` output. The default PyYAML handler turns a one-field change into a **49-line diff** (it alphabetises keys, converts flow sequences to block sequences, strips quotes, and reflows long strings). A `ruamel.yaml` round-trip handler wired into `python-frontmatter` produces a **1-line diff** and a byte-identical no-op round trip — *but only if `yaml.width` is raised above its default of 80 and the trailing newline `frontmatter.dumps()` strips is restored*. Both of those are silent failure modes: with `width=80` the diff was 5 lines instead of 1, and without the newline fix the diff was 2 lines instead of 1 plus a `\ No newline at end of file` marker. Working code and the exact pytest that would catch a PyYAML regression are in §E.

**The platform problem is that GitHub Free on a private repository gives you almost none of the enforcement the phase's success criteria assume.** Branch protection and rulesets are paid features for private repos, so GOV-04 ("`main` rejects force-push") cannot be enforced server-side on the current plan. Native secret scanning and push protection are also paid for private repos, so GOV-03 must use gitleaks. And GitHub Actions runs *after* a push lands on `main`, so "fails CI before it lands" is only literally true if you adopt a PR-based workflow behind required status checks — which itself requires branch protection. The honest architecture on GitHub Free is a **two-layer gate**: local `pre-commit`/`pre-push` hooks are the preventive layer, CI is the authoritative detective layer, and the two run *the same Python script* so they cannot drift. GitHub Pro at $4/month collapses this back to one layer and is worth surfacing to the user as an explicit decision, not assumed either way.

Two secondary findings change the plan's shape. First, **there is no git remote yet** — `git remote -v` is empty, and two GitHub accounts (`vegant-enzy`, `Vegant12`) are authenticated locally while `git config user.name` is `Vegant12`. Creating the remote *as private, under the right account* is task zero, and it is irreversible in the sense that content pushed to a public repo stays cached and forked. Second, the prediction ledger has no home in blueprint §4 and its natural format (`.csv`) is banned by GOV-02 — `ledger/predictions.jsonl` resolves this cleanly and imports into Postgres in one `jsonb_populate_recordset` call in Phase 3.

**Primary recommendation:** Build a single `engine/checks/` Python package that CI and `pre-commit` both invoke, gate the whole repo on it, and treat every "protection" in this phase as detection-plus-runbook unless the user upgrades to GitHub Pro — then say so in writing rather than letting the plan imply a guarantee the platform does not provide.

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Repo visibility enforcement (GOV-01) | GitHub platform (account settings) | CI (detect + fail loud) | No API or workflow can *prevent* a visibility change on a personal account; the platform owns the setting, CI owns the alarm |
| Forbidden file types / size (GOV-02) | Local pre-commit hook (prevent) | CI (authoritative gate) | The hook is the only thing that runs before bytes reach the remote; CI is the thing that cannot be bypassed with `--no-verify` |
| Secret scanning (GOV-03) | CI (gitleaks, full history) | Local pre-commit (staged only) | Full-history scan belongs where it can run for 30s; staged-only scan belongs where latency matters |
| Force-push / history rewrite protection (GOV-04) | GitHub platform (branch protection — **paid**) | Local `pre-push` hook + CI `github.event.forced` detector | Only the server can refuse a ref update; on Free that server-side control does not exist |
| Frontmatter schema validation (STATE-04) | Python engine (`engine/schema/`) | CI runner invokes it | Pure function over file bytes; belongs in the compute plane per the four-plane rule |
| Frontmatter serialisation / diff hygiene (STATE-05) | Python engine (`engine/journal/frontmatter_io.py`) | — | Single choke point; every writer in every later phase must go through it |
| Event-log append-only (STATE-07) | CI (needs two git revisions) | — | Requires `git show <before>:<path>`; not expressible in a schema |
| Thesis hash (LEDGER-02) | Git object store | Python engine (reads `git rev-parse`) | Git *is* the content-addressed store; do not reimplement hashing |
| Prediction ledger persistence | Git (flat file, Phase 1) | Postgres (Phase 3+) | Blueprint §5.1 puts it in Postgres, but Postgres does not exist yet; git is the interim single authoritative home (no dual-write) |
| Policy authority (IPS, conviction scale) | Git markdown (human-authored) | Python engine reads it (Phase 5) | Judgment plane writes it, compute plane reads it — never the reverse |

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.13.9 | Runtime for the schema validator and CI checks | Locked by CLAUDE.md. **The local machine has 3.14.0, which CLAUDE.md explicitly warns against.** `uv` resolved 3.13.9 automatically in my scratch test — pin with `.python-version`. [VERIFIED: `uv init` output, this session] |
| `uv` | 0.12.1 (2026-07-31) | Dependency + venv management, Python version pinning | Locked by CLAUDE.md. Already installed at `/Users/hovegant/.local/bin/uv`. [VERIFIED: `uv --version`] |
| `pydantic` | 2.13.4 (2026-05-06) | Position frontmatter schema, prediction-row schema | Locked by CLAUDE.md §5. Verified to validate ruamel-loaded metadata (both as `dict()` and as the raw mapping) and to reject `conviction: 9` with `ValidationError`. [VERIFIED: PyPI + executed] |
| `python-frontmatter` | 1.3.0 (2026-05-20) | Read/write `positions/*.md` YAML frontmatter | Locked by CLAUDE.md. **Must be wrapped** — see §E for two mandatory workarounds. [VERIFIED: PyPI + executed] |
| `ruamel.yaml` | 0.19.1 (2026-01-02) | Round-trip YAML handler for frontmatter | Locked by CLAUDE.md ("PyYAML rejected"). Measured: 1-line diff vs PyYAML's 49. [VERIFIED: executed] |
| `pytest` | 9.1.1 (2026-06-19) | Test framework | Locked by CLAUDE.md. [VERIFIED: PyPI] |
| `ruff` | 0.16.1 (2026-07-30) | Lint + format | Locked by CLAUDE.md. [VERIFIED: PyPI] |
| `gitleaks` | v8.30.1 (2026-03-21) | Secret scanning (GOV-03) | MIT-licensed, 28.5k stars, pushed 2026-07-29. Run the CLI directly to avoid the gitleaks-*action* proprietary EULA. [VERIFIED: GitHub API] |
| `pre-commit` | 4.6.1 | Local hook manager — the only true pre-push gate on GitHub Free | Standard; provides `check-added-large-files` out of the box. [VERIFIED: PyPI] |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `yfinance` | 1.5.2 (2026-07-23) | One-off historical close lookup for the three backdated `ref_price` values (D-07) | **This phase only, as a throwaway script.** Do not add it to the project's runtime dependencies — it belongs to Phase 3. Run it via `uvx`/a scratch venv. [VERIFIED: executed against live Yahoo] |
| `pre-commit/pre-commit-hooks` | v6.0.0 | `check-added-large-files`, `end-of-file-fixer`, `trailing-whitespace`, `check-yaml` | `end-of-file-fixer` and `trailing-whitespace` are load-bearing for thesis_hash reproducibility, not cosmetics. [VERIFIED: GitHub API] |
| `actions/checkout` | v7.0.1 (2026-07-20) | CI checkout, `fetch-depth: 0` for gitleaks full-history | [VERIFIED: GitHub API] |
| `astral-sh/setup-uv` | v9.0.0 (2026-07-21) | Install `uv` on the runner with caching | Faster and simpler than `actions/setup-python` + pip. [VERIFIED: GitHub API] |
| `mypy` | latest | Strict typing on `engine/` per CLAUDE.md | Optional in Phase 1 (very little code); wire the config now so Phase 4 does not have to retrofit. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| gitleaks CLI in a `run:` step | `gitleaks/gitleaks-action@v3` | Convenient (SARIF upload, PR comments) and **free for personal accounts** (org accounts need a key). But since v2.0.0 the action is under a proprietary EULA, and it pulls a moving target. Direct CLI invocation is MIT, version-pinned, and identical locally and in CI. [VERIFIED: gitleaks-action README] |
| gitleaks | GitHub native secret scanning + push protection | **Not available.** Free/Pro personal plans get push protection on *public* repos only; private repos require GitHub Secret Protection at ~$19/active committer/month. Disqualified by budget and by the private-repo requirement. [VERIFIED: GitHub docs + 2026 changelog coverage] |
| gitleaks | `trufflehog` | TruffleHog's differentiator is live credential *verification* (it calls the provider API to check if a key is active). That means outbound calls from CI carrying candidate secrets — unnecessary risk for a repo whose only secrets will be a DB URL and an API token. gitleaks is regex+entropy, offline, faster. [ASSUMED — based on tool design, not benchmarked this session] |
| `ledger/predictions.jsonl` | `ledger/predictions.yml` | YAML reuses the ruamel vocabulary already required, and is more human-readable. But YAML's implicit typing (dates, `NO`→bool, sexagesimals) is a liability for a numeric ledger, and a mid-file edit can shift indentation. JSONL's line == row invariant is the stronger property. |
| `ledger/predictions.jsonl` | One file per prediction (`ledger/predictions/<uuid>.json`) | Maximum diff isolation and zero write contention — genuinely better once Phase 8's concurrent journal writers exist. Migration is a 20-line script. Start with JSONL; revisit at Phase 8. |
| Whole-tree hygiene scan | `git diff` against merge base | Diff-based scanning has four edge cases (initial commit, force push, `before` = all-zeros on branch creation, merge commits). Whole-tree scanning has none, is idempotent, and also catches pre-existing violations. At this repo's size (~50 files) it costs milliseconds. |
| GitHub Free | GitHub Pro ($4/mo) | Pro unlocks protected branches on private repos + 3,000 Actions min/mo. It converts GOV-04 from "documented + detected" to "enforced", and makes required status checks — hence a literal "fails CI before it lands" — possible. **Decision for the user.** [VERIFIED: GitHub plans docs] |

**Installation:**

```bash
# Pin the interpreter (local machine has 3.14.0 — CLAUDE.md warns against it)
uv python install 3.13
echo "3.13" > .python-version

# Runtime deps
uv add pydantic python-frontmatter "ruamel.yaml"

# Dev deps
uv add --dev pytest ruff mypy

# Local hook manager (not a project dependency)
uv tool install pre-commit

# gitleaks (local, for the pre-commit hook and manual runs)
brew install gitleaks   # macOS; CI downloads the pinned release binary instead
```

**Version verification note:** every version above was read from the PyPI JSON API or the GitHub releases API during this session (2026-08-06), not recalled. `ruamel.yaml` is at **0.19.1**, a major-version step past what most tutorials assume — the `YAML(typ='rt')` API used below was verified working on 0.19.1, not inferred.

---

## A. GOV-01 — Enforcing "the repository must never become public"

### A.0 The finding that reorders the plan: there is no remote yet

```
$ git remote -v
(empty)
$ gh auth status
✓ Logged in to github.com account vegant-enzy (ACTIVE)
✓ Logged in to github.com account Vegant12
$ git config user.name
Vegant12
```

[VERIFIED: executed this session]

The repository exists only locally. **Nothing has ever been pushed.** This is the best possible starting position for GOV-01 and it makes task zero unambiguous:

```bash
gh repo create <OWNER>/idx-research --private --source=. --remote=origin --push
```

Two things the planner must resolve before that command runs:

1. **Which account owns it.** `vegant-enzy` is the *active* gh account; `Vegant12` is the git commit identity. These are different. Getting this wrong means either a repo under the wrong identity or a push that fails auth. **Flag as a required user confirmation.**
2. **Confirm `--private` landed.** `gh repo create --private` is reliable, but the whole phase's catastrophic-downside argument rests on it, so verify immediately: `gh api repos/<OWNER>/idx-research --jq .private` must print `true`.

I could not read either account's plan tier — the gh OAuth tokens lack the `user` scope, so `gh api user --jq .plan` returned `null` for both. **Whether this account is Free or Pro is UNKNOWN and materially changes §D.** [VERIFIED: executed, returned null]

### A.1 What is actually enforceable

| Control | Available? | Latency | Notes |
|---------|-----------|---------|-------|
| Prevent visibility change | **No** | — | GitHub offers no per-repo "lock visibility" setting. The org-level "Members can change repository visibilities" toggle exists but is meaningless for a single-user account where you are the owner. [VERIFIED: absence across GitHub repository-settings docs; MEDIUM confidence on the negative — see §Pitfall 1] |
| `on: public` workflow trigger | **Yes** | Seconds | *"Runs your workflow when your workflow's repository changes from private to public."* Fires the instant the flip happens. Workflow file must exist on the default branch. [VERIFIED: GitHub Actions events-that-trigger-workflows docs] |
| Scheduled `gh api` assertion | **Yes** | Up to the cron interval | Backstop for the case where Actions itself was disabled or the `public` event was missed. |
| `repository_visibility_change` as a trigger | **Does not exist** | — | Not in the event list. `public` is the only visibility-related trigger. [VERIFIED: same doc] |
| Auto-revert to private from a workflow | **Only with a PAT** | Seconds | `GITHUB_TOKEN` has no `administration` scope — the workflow `permissions:` key accepts only `actions, artifact-metadata, attestations, checks, code-quality, contents, deployments, discussions, id-token, issues, packages, pages, pull-requests, security-events, statuses, vulnerability-alerts`. `administration` is absent. [VERIFIED: GitHub workflow-syntax docs] |

**Bottom line:** GOV-01 is a **detection** requirement, not a prevention requirement, and the plan should say so in `policy/` rather than implying a guarantee. The fastest achievable detection latency is *seconds*, via `on: public`.

### A.2 Recommended implementation

Two workflows, both cheap.

`.github/workflows/repo-visibility.yml`:

```yaml
name: repo-visibility

on:
  public:                     # fires within seconds of private -> public
  push:                       # every push re-asserts the invariant
  workflow_dispatch:
  schedule:
    - cron: "17 1 * * *"      # 01:17 UTC daily backstop; off-the-hour avoids GitHub's peak-load delay

permissions:
  contents: read

jobs:
  assert-private:
    runs-on: ubuntu-latest
    steps:
      - name: Repository must be private
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -euo pipefail
          visibility=$(gh api "repos/${GITHUB_REPOSITORY}" --jq '.private')
          echo "private=${visibility}"
          if [ "${visibility}" != "true" ]; then
            echo "::error title=REPOSITORY IS PUBLIC::POJK 6/2026 exposure. Revert to private NOW: gh repo edit ${GITHUB_REPOSITORY} --visibility private"
            exit 1
          fi

      - name: Fail hard if reached via the public event
        if: github.event_name == 'public'
        run: |
          echo "::error title=VISIBILITY CHANGED TO PUBLIC::The 'public' event fired. This repo was made public."
          exit 1
```

Notes that matter:

- `gh` is preinstalled on `ubuntu-latest`; `GITHUB_TOKEN` with default `contents: read` can read `.private` on the repo it runs in. [ASSUMED — standard behaviour, not re-verified this session]
- The `public` job step is belt-and-braces: if the repo is public, the first step already fails; if GitHub's API is briefly stale, the second step still fails.
- The `::error title=` annotation surfaces at the top of the run summary and in the failure email — which, for a personal account with default notification settings, is the actual alerting channel. There is no external alerting in Phase 1 (that is OPS-04, Phase 7).

**Actions-minutes cost.** GitHub bills private-repo Actions in whole minutes, rounded up per job. This job takes ~10 seconds → **1 minute billed per run**. Daily cron = ~31 min/month. Plus one run per push. Against the 2,000 min/month free allowance this is negligible; an *hourly* cron would be ~730 min/month (37%) for essentially no gain over the `public` event, so **do not schedule hourly**.

**Known decay risk:** GitHub auto-disables scheduled workflows after 60 days with no new commits. Widely reported to apply to private repos as well as public. [CITED: github.com/orgs/community discussions #57858, #86087 — MEDIUM confidence on the private-repo case]. Mitigated from Phase 6 onward (a brief is committed every trading day); during Phases 1–5 development commits are frequent enough. Worth one sentence in the runbook.

### A.3 Optional hardening — auto-revert

If the user wants the repo flipped back automatically, it requires a **fine-grained PAT scoped to this single repository with `Administration: write`**, stored as a repo secret, and:

```yaml
      - name: Force back to private
        if: failure()
        env:
          GH_TOKEN: ${{ secrets.REPO_ADMIN_PAT }}
        run: gh repo edit "${GITHUB_REPOSITORY}" --visibility private --accept-visibility-change-consequences
```

**Recommendation: do not do this in Phase 1.** It stores a repo-administration credential inside the repository's own CI, which enlarges the blast radius of any other compromise, to save a 30-second manual action on an event that should never occur. Document the manual revert command in `policy/` instead. Revisit only if the user asks.

**Also document the uncomfortable truth in the runbook:** reverting to private does not un-publish. Forks, GitHub's event firehose, and third-party mirrors retain whatever was visible. The recovery procedure for an accidental publication is *not* "flip it back" — it is "flip it back, then assess what was exposed."

---

## B. GOV-02 — Blocking large binaries and forbidden file extensions

### B.1 Verified git mechanics

```
$ git diff --numstat HEAD~1 HEAD
-	-	big.bin          # binary files render as literal "-"
2	0	data.csv
2	0	small.png

$ git ls-tree -r -l HEAD
100644 blob 45b983be…       3	a.md
100644 blob 6cabb7c4… 1500000	big.bin
100644 blob cfa20f81…       8	data.csv
100644 blob 59e21fba…     100	small.png

$ git hash-object -t tree /dev/null
4b825dc642cb6eb9a060e54bf8d69288fbee4904   # the empty-tree SHA, for first-push diffs
```

[VERIFIED: executed this session]

`git ls-tree -r -l` gives exact blob size in bytes for every tracked file in one call. **Use it. Do not use `git diff`.** Diff-based scanning has to special-case the initial commit, `github.event.before == 0000…`, force pushes, and merge commits; whole-tree scanning has none of those cases, is idempotent, and additionally catches violations that predate the check.

### B.2 The check — one Python module, two call sites

`engine/checks/repo_hygiene.py`:

```python
"""Reject forbidden file types and oversized blobs. Used by CI and pre-commit."""
from __future__ import annotations

import subprocess
import sys
from pathlib import PurePosixPath

MAX_BYTES = 1_048_576  # 1 MiB, GOV-02
FORBIDDEN_SUFFIXES = frozenset({".csv", ".pdf", ".png", ".parquet"})
# Extensions that would smuggle the same payload in. Add deliberately, with a reason.
ALSO_FORBIDDEN = frozenset({".xlsx", ".xls", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".db", ".sqlite"})


def tracked_blobs(rev: str = "HEAD") -> list[tuple[str, int]]:
    out = subprocess.run(
        ["git", "ls-tree", "-r", "-l", rev],
        check=True, capture_output=True, text=True,
    ).stdout
    rows = []
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        _mode, objtype, _sha, size = meta.split()
        if objtype != "blob":
            continue
        rows.append((path, int(size)))
    return rows


def violations(rows):
    for path, size in rows:
        suffix = PurePosixPath(path).suffix.lower()
        if suffix in FORBIDDEN_SUFFIXES:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02)"
        elif suffix in ALSO_FORBIDDEN:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02, extended denylist)"
        if size > MAX_BYTES:
            yield f"{path}: {size} bytes exceeds {MAX_BYTES} (GOV-02)"


def main(argv: list[str]) -> int:
    rev = argv[1] if len(argv) > 1 else "HEAD"
    found = list(violations(tracked_blobs(rev)))
    for v in found:
        print(f"::error title=GOV-02::{v}", file=sys.stderr)
    if found:
        print(f"\n{len(found)} GOV-02 violation(s).", file=sys.stderr)
        return 1
    print(f"GOV-02 OK: {len(tracked_blobs(rev))} tracked blobs clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

Note the **extended denylist**. The four extensions in the requirement are the ones the user named, but a `.xlsx` of the same portfolio data has identical regulatory and repo-hygiene properties. Adding them is cheap; the planner should confirm with the user rather than assume. `.jsonl` is deliberately *not* on the list — see §G.

**Local (preventive) — `.pre-commit-config.yaml`:**

```yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: check-added-large-files
        args: ["--maxkb=1024"]
      - id: end-of-file-fixer          # load-bearing for thesis_hash, see §H
      - id: trailing-whitespace        # same
      - id: check-merge-conflict
      - id: mixed-line-ending
        args: ["--fix=lf"]

  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.30.1
    hooks:
      - id: gitleaks

  - repo: local
    hooks:
      - id: repo-hygiene
        name: GOV-02 repo hygiene (extensions + size)
        entry: uv run python -m engine.checks.repo_hygiene
        language: system
        pass_filenames: false
      - id: validate-positions
        name: STATE-04 position frontmatter schema
        entry: uv run python -m engine.checks.validate_positions
        language: system
        files: ^positions/.*\.md$
```

The gitleaks pre-commit hook definition is real — `https://raw.githubusercontent.com/gitleaks/gitleaks/v8.30.1/.pre-commit-hooks.yaml` returns HTTP 200 and defines `gitleaks`, `gitleaks-docker`, and `gitleaks-system` hooks with entry `gitleaks git --pre-commit --redact --staged --verbose`. [VERIFIED: fetched this session]

**CI (authoritative) — `.github/workflows/ci.yml`, job `hygiene`:**

```yaml
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v9
        with:
          enable-cache: true
      - run: uv sync --frozen
      - run: uv run python -m engine.checks.repo_hygiene
```

### B.3 `.gitattributes` — required, and required *first*

```
# Normalise line endings so blob SHAs (thesis_hash) are reproducible across machines.
* text=auto eol=lf
*.md   text eol=lf
*.yml  text eol=lf
*.yaml text eol=lf
*.jsonl text eol=lf
*.py   text eol=lf
```

This is not cosmetic. §H shows that a CRLF working-tree copy of the same file produces a **completely different blob SHA** (`91026eec…` vs `341239f1…`), which would silently break `thesis_hash` reproducibility. `.gitattributes` must be committed **before** any `positions/*.md` file, because changing normalisation later rewrites blob SHAs. See §K.

**Do not use `.gitattributes` for the size/type gate** — `binary` / `-diff` attributes change *how git diffs* a file, not whether it can be committed. They are the wrong tool for GOV-02.

---

## C. GOV-03 — Secret scanning

### C.1 Recommendation: gitleaks v8.30.1, CLI invoked directly

| Option | Verdict |
|--------|---------|
| **GitHub native secret scanning + push protection** | **Unavailable.** Free on public repos and activated by default there; private/internal repos require GitHub Secret Protection (split out of Advanced Security), billed per active committer at ~$19/seat. On a personal Free/Pro plan, push protection is public-repos-only. [VERIFIED: GitHub docs + 2026 changelogs] |
| **`gitleaks/gitleaks-action@v3`** | Works and needs **no license key for personal accounts** (org accounts need a free key; >1 org repo needs a paid one). But since v2.0.0 the action is proprietary-licensed, not MIT. [VERIFIED: gitleaks-action README] |
| **gitleaks CLI, pinned release binary** ← **recommended** | The CLI itself is **MIT**, 28,496 stars, last pushed 2026-07-29, latest release v8.30.1 (2026-03-21). Identical invocation locally and in CI. No EULA, no license-key branch, exact version pin. [VERIFIED: GitHub API] |
| `trufflehog` | Its distinguishing feature is live credential verification — outbound API calls from CI carrying candidate secrets. Unnecessary attack surface for this repo. Reject. |

### C.2 Verified v8 CLI surface

Gitleaks v8 has three commands: `gitleaks git` (scans `git log -p`), `gitleaks dir` (scans the filesystem, aliases `files`/`directory`), `gitleaks stdin`. Relevant flags: `--exit-code int` (default 1), `--redact uint[=100]`, `--no-banner`, `--baseline-path string`, `--config`/`-c`, `--report-format {json,csv,junit,sarif,template}`, `--report-path`, `--log-opts` (passes through to `git log -p`), `--staged`. Config resolution order: `--config` → `GITLEAKS_CONFIG` → `GITLEAKS_CONFIG_TOML` → `.gitleaks.toml` in the target path → built-in default. [VERIFIED: gitleaks v8.30.1 README]

### C.3 Workflow job

```yaml
  secrets:
    runs-on: ubuntu-latest
    env:
      GITLEAKS_VERSION: "8.30.1"
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0          # full history: gitleaks git scans every commit

      - name: Install gitleaks (pinned)
        run: |
          set -euo pipefail
          curl -fsSL -o gitleaks.tar.gz \
            "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
          tar -xzf gitleaks.tar.gz gitleaks
          sudo install -m 0755 gitleaks /usr/local/bin/gitleaks
          gitleaks version

      - name: Scan full history
        run: |
          gitleaks git . \
            --no-banner \
            --redact \
            --exit-code 1 \
            --report-format sarif \
            --report-path gitleaks.sarif
```

> **Verify the asset filename at execution time.** I did not enumerate the v8.30.1 release assets, so `gitleaks_8.30.1_linux_x64.tar.gz` is [ASSUMED] from gitleaks' historical naming (`x64`, not `amd64`). One `gh release view v8.30.1 --repo gitleaks/gitleaks` call during execution settles it. If it 404s the whole job fails loudly, so the failure mode is safe.

Do **not** upload the SARIF to code scanning — `github/codeql-action/upload-sarif` on a private repo requires GitHub Advanced Security. Keep the report as a build artifact or just let the non-zero exit be the signal.

### C.4 Baseline / allowlist — avoiding a red first run

The repository is greenfield and contains only markdown, so a clean first run is likely. Plan for it anyway, in this order of preference:

1. **Best: nothing.** Run gitleaks in the very first CI-enabling commit, before any content that could trip it. If it is green, no baseline file is ever needed, and no allowlist can rot into a blind spot.
2. **If a false positive appears** (most likely candidates in this repo: a UUID `security_id` misread as a token, or an example API key inside `IDX_RESEARCH_BLUEPRINT.md`): add a **narrow, commented allowlist** to `.gitleaks.toml` — never a blanket baseline file.

```toml
# .gitleaks.toml — extend, do not replace, the built-in ruleset
[extend]
useDefault = true

[[allowlists]]
description = "Position security_id fields are UUID v4, not credentials (STATE-08 / D-18)"
regexTarget = "line"
regexes = ['''^\s*security_id:\s*[0-9a-f-]{36}\s*$''']
paths = ['''^positions/.*\.md$''']
```

3. **Avoid `--baseline-path`.** A baseline pins a *findings report*, so it silently suppresses anything that matches an already-known finding — including a real secret committed later that happens to look similar. An explicit allowlist rule is auditable in a diff; a baseline file is not.

**Also add a `.gitignore` before the first push** covering `.env`, `.env.*`, `*.pem`, `*.key`, `secrets/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `*.sqlite`. GOV-03 catches what got committed; `.gitignore` prevents the common accident. They are complementary, not redundant.

---

## D. GOV-04 — `main` rejects force-push and history rewriting

### D.1 The blocking finding

**Branch protection and rulesets are not available on GitHub Free for private repositories.**

- Rulesets: *"A ruleset is a named list of rules that applies to a repository or to multiple repositories in an organization for customers on GitHub Team and GitHub Enterprise plans."* [VERIFIED: docs.github.com about-rulesets]
- Classic branch protection: available in public repos on GitHub Free, and in public **and private** repos on Pro / Team / Enterprise. [VERIFIED: GitHub plans docs — "Protected branches" and "Required pull request reviewers" are listed as GitHub Pro features for private repositories]
- The account tier is **UNKNOWN** — `gh api user --jq .plan` returned `null` for both authenticated accounts because the OAuth tokens lack the `user` scope. [VERIFIED: executed]

There is a second-order consequence the planner must internalise: **GitHub Actions cannot block a push.** A workflow runs *after* the ref has already moved. The only mechanism that rejects a push server-side before the ref updates is branch protection's required-status-checks (which in practice forces a PR workflow, because a directly-pushed commit has no passing checks yet) or a ruleset. Both are paid on private repos.

**Therefore, on GitHub Free, phase success criterion 1's phrase "fails CI before it lands" is not literally achievable for pushes to `main`.** The plan must either (a) restate it as "the local hook prevents it and CI fails loudly if the hook was bypassed", or (b) depend on a GitHub Pro upgrade. Say which, in writing.

### D.2 Decision the planner must surface to the user

| Path | Cost | GOV-04 outcome | Criterion-1 "before it lands" |
|------|------|----------------|-------------------------------|
| **Stay on Free** | $0 | Local `pre-push` hook (bypassable with `--no-verify`) + CI post-hoc detection | Only via `pre-commit`; CI is detective |
| **GitHub Pro** | $4/mo (8% of the $50 infra budget; Actions allowance rises 2,000 → 3,000 min/mo) | Server-side enforced: block force pushes, restrict deletions, require linear history | Achievable via PR + required status checks |

I recommend the planner **write the plan for Free** (the constraint says free tiers) and add an explicit, clearly-labelled task: *"Confirm GitHub plan; if Pro, additionally apply branch protection via the API and change the acceptance criterion from detection to enforcement."* Do not build a plan that silently assumes an entitlement the account may not have.

### D.3 If protection IS available — exact commands

Apply (classic branch protection; works on Pro):

```bash
gh api -X PUT "repos/${OWNER}/${REPO}/branches/main/protection" \
  --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["hygiene", "secrets", "schema", "tests"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_linear_history": true,
  "block_creations": false,
  "required_conversation_resolution": false
}
JSON
```

`enforce_admins: true` is essential — without it the repo owner (the only user) is exempt and the protection is decorative.

Verify — this is the grep-able acceptance criterion:

```bash
gh api "repos/${OWNER}/${REPO}/branches/main/protection" \
  --jq '{force_push: .allow_force_pushes.enabled,
         deletions: .allow_deletions.enabled,
         linear: .required_linear_history.enabled,
         admins: .enforce_admins.enabled}'
# MUST print: {"force_push":false,"deletions":false,"linear":true,"admins":true}
```

If the plan is Free, this call returns **HTTP 403 `Upgrade to GitHub Pro or make this repository public to enable this feature.`** — which is itself a clean, scriptable plan probe. [ASSUMED — the specific error string is from GitHub's documented behaviour, not observed this session, since running it would require creating the remote.]

Ruleset equivalent (if the account turns out to be Team/Enterprise):

```bash
gh api -X POST "repos/${OWNER}/${REPO}/rulesets" --input - <<'JSON'
{
  "name": "protect-main",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "required_linear_history"}
  ]
}
JSON
```

`non_fast_forward` is the rule name for "block force pushes". Note also that **push rulesets** natively support `file_extension_restriction` and `max_file_size` — a server-side GOV-02 — but those are Enterprise-tier push rules. Do not plan around them.

### D.4 The Free-plan fallback (plan for this)

**Layer 1 — local `pre-push` hook (preventive).** `pre-commit` supports the `pre-push` stage:

```yaml
  - repo: local
    hooks:
      - id: no-force-push-main
        name: GOV-04 refuse force-push / non-fast-forward to main
        entry: scripts/hooks/no-force-push.sh
        language: script
        stages: [pre-push]
        pass_filenames: false
        always_run: true
```

`scripts/hooks/no-force-push.sh` — git passes `<local ref> <local sha> <remote ref> <remote sha>` on stdin:

```bash
#!/usr/bin/env bash
# GOV-04: refuse any push to main that is not a fast-forward, and refuse deletion.
set -euo pipefail
ZERO=0000000000000000000000000000000000000000
status=0
while read -r _local_ref local_sha remote_ref remote_sha; do
  [ "${remote_ref}" = "refs/heads/main" ] || continue
  if [ "${local_sha}" = "${ZERO}" ]; then
    echo "GOV-04: refusing to delete main." >&2; status=1; continue
  fi
  if [ "${remote_sha}" != "${ZERO}" ] && ! git merge-base --is-ancestor "${remote_sha}" "${local_sha}"; then
    echo "GOV-04: refusing non-fast-forward push to main (${remote_sha} is not an ancestor of ${local_sha})." >&2
    status=1
  fi
done
exit ${status}
```

Install with `pre-commit install --hook-type pre-commit --hook-type pre-push`. **This is bypassable with `git push --no-verify`** — say so in the runbook rather than pretending otherwise. For a single disciplined operator that is an acceptable control; it is not a control against an adversary.

**Layer 2 — CI detection (authoritative, post-hoc).** The `push` webhook payload carries `forced` (*"Whether this push was a force push of the ref"*), plus `created`, `deleted`, `before`, `after`, `base_ref`. [VERIFIED: GitHub webhook-events-and-payloads docs]

```yaml
  history-integrity:
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - name: Force push to main is a GOV-04 violation
        if: github.event_name == 'push' && github.event.forced
        run: |
          echo "::error title=GOV-04 VIOLATION::main was force-pushed. Prior head was ${{ github.event.before }}."
          echo "Recover with: git push --force-with-lease origin ${{ github.event.before }}:main"
          exit 1
```

This does not prevent the rewrite, but it (a) fails loudly and mails the owner, and (b) **prints the pre-rewrite SHA**, which is the thing you actually need to recover. On a repo where `thesis_hash` values point at historical blobs, an unnoticed history rewrite is the one failure that silently invalidates the prediction ledger — so the recovery SHA in the log is worth more than the alarm.

**Layer 3 — documentation.** `policy/` (or a `RUNBOOK.md`) states: the plan tier, which controls are enforced vs detected, the bypass, and the recovery command. POL-02's ethos — an explicit exception beats silent tolerance — applies to governance gaps too.

---

## GOV-05 — Model version on every report and position file

**This requirement has no research question in the brief and no phase success criterion. The planner must not drop it.**

Requirement text: *"Every report and position file carries the model version that produced it."*

Recommendation — one required frontmatter field on `positions/*.md`:

```yaml
model_version: human            # or e.g. "claude-opus-5" when an LLM authored/edited the file
```

Design notes:

- **Type:** `str`, required, no enum. An enum would need bumping every time a model ships; the value is provenance metadata, not a control input.
- **Value for Phase 1 files:** `human` if the user writes the thesis prose; `claude-opus-5` (or whatever model actually runs) if Claude drafts it. The three theses in D-01…D-03 are the *user's* reasoning transcribed, with Claude-proposed invalidators — the honest value is a decision for the planner to surface, and it should probably be `human` with an event-log entry noting Claude-assisted invalidator drafting.
- **Reports:** Phase 6 owns `reports/`. Phase 1 should still write the *convention* into `policy/` (a `model_version:` line in the report header block) so Phase 6 inherits it rather than inventing it.
- **Do not** make this the same field as `engine_ver` (blueprint §5.1 `indicators.engine_ver`) — that is the deterministic-compute version and belongs to Phase 4.

---

## E. STATE-04 / STATE-05 — Pydantic schema + one-line-diff frontmatter

This is the load-bearing technical question of the phase, and it was fully verified by execution rather than reasoning.

### E.1 The measured result

I created a scratch `uv` project on CPython 3.13.9 with `python-frontmatter==1.3.0`, `ruamel.yaml==0.19.1`, `pydantic==2.13.4`, loaded a realistic 25-field position frontmatter, changed `conviction: 3` → `4`, wrote it back, and diffed.

| Serialiser | Changed lines | What went wrong |
|-----------|--------------:|-----------------|
| `python-frontmatter` default (PyYAML) | **49** | Keys alphabetised; `buy_zone: [8900, 9350]` expanded to a block sequence; double-quotes stripped from invalidators; the long invalidator string reflowed onto two lines |
| ruamel `YAML(typ='rt')`, `width=4096` | **1** | — (`-conviction: 3` / `+conviction: 4`) |
| ruamel `typ='rt'`, no-op round trip | **0** | byte-identical |
| ruamel `typ='rt'`, **default `width=80`** | **5** | The 96-char invalidator string reflowed onto two lines |

[VERIFIED: executed 2026-08-06, real `difflib` and real `git diff --numstat`]

**The `width` finding is the one that would have shipped as a latent bug.** ruamel's default line width is 80. Position invalidators are prose sentences that routinely exceed it (D-01's first invalidator is 96 characters). At `width=80` the property holds for short fields and silently breaks on the long ones — which is exactly the field STATE-03 cares most about.

### E.2 The handler — copy this

`engine/journal/frontmatter_io.py`:

```python
"""The single choke point for reading and writing position frontmatter.

STATE-05: a one-field change must produce a one-line git diff.
Every writer in every later phase MUST go through read_position/write_position.
Verified against python-frontmatter 1.3.0 / ruamel.yaml 0.19.1 / CPython 3.13.
"""
from __future__ import annotations

import io
from pathlib import Path

import frontmatter
from frontmatter.default_handlers import YAMLHandler
from ruamel.yaml import YAML


class RuamelYAMLHandler(YAMLHandler):
    """python-frontmatter handler backed by ruamel round-trip mode.

    PyYAML (the library default) alphabetises keys, expands flow sequences,
    strips quotes and reflows long scalars -- measured at 49 changed lines for a
    single-field edit. This handler measures at 1.
    """

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        y = YAML(typ="rt")
        y.preserve_quotes = True                       # keep "..." around invalidators
        y.indent(mapping=2, sequence=4, offset=2)      # match the authored style
        y.width = 4096                                 # CRITICAL: default 80 reflows long
        self.yaml = y                                  #   invalidator strings -> 5-line diff

    def load(self, fm: str, **kwargs: object):
        return self.yaml.load(fm)

    def export(self, metadata, **kwargs: object) -> str:
        buf = io.StringIO()
        self.yaml.dump(metadata, buf)
        return buf.getvalue().rstrip("\n")


HANDLER = RuamelYAMLHandler()


def read_position(path: str | Path) -> frontmatter.Post:
    return frontmatter.load(Path(path), handler=HANDLER)


def write_position(post: frontmatter.Post, path: str | Path) -> None:
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"                                   # CRITICAL: dumps() strips the final
    Path(path).write_text(                             #   newline -> "\ No newline at end
        text, encoding="utf-8", newline="\n"           #   of file" + a spurious diff line
    )
```

**Three non-obvious facts, each verified:**

1. **`frontmatter.dumps()` drops the trailing newline.** Measured: a no-op round trip produced `1 1 BBCA.md` in `--numstat` and a `\ No newline at end of file` marker, purely from the missing `\n`. A one-field change measured `2 2` instead of `1 1`. The `if not text.endswith("\n")` line is not defensive style — it is the difference between passing and failing STATE-05.

2. **`frontmatter.dump(post, fd)` writes `str`.** Passing a binary file handle raises `TypeError: a bytes-like object is required, not 'str'`. Open in text mode with `newline="\n"`, or use `dumps()` + `Path.write_text()` as above. [VERIFIED: reproduced the TypeError]

3. **YAML comments are destroyed.** `python-frontmatter`'s `loads()` ends with `Post(content, handler, **metadata)` — the `**` explodes the mapping into keyword arguments, so ruamel's `CommentedMap` (and every comment it carries) is discarded before the `Post` is built. Measured: an inline `# display ticker` comment vanished on round trip. Key *order* survives (Python dicts are insertion-ordered) and quote style survives (it is re-derived from the scalar), but comments do not.

   → **Prescription: no comments inside position frontmatter.** Document it, and add a validator that rejects a `#` comment line in the frontmatter block so a human who adds one gets an error instead of a silent deletion. If comment preservation is ever genuinely needed, the escape hatch is to bypass `Post` entirely: split on the `---` fences and hand the frontmatter text straight to ruamel — ~25 lines, keeps the `CommentedMap`. Not needed now.

4. **There *is* a global handler registry** — `frontmatter.handlers` is a module-level list `[YAMLHandler(), JSONHandler(), TOMLHandler()]` consulted by `detect_format()`. You *can* do `frontmatter.handlers[0] = RuamelYAMLHandler()` to make bare `frontmatter.load(path)` use it. **Do not.** Monkey-patching a global makes correctness depend on import order; passing `handler=` explicitly through a single wrapper module is the version that cannot regress silently. [VERIFIED: read the installed `frontmatter/__init__.py`]

5. **Adding a new key appends it at the end** of the mapping, and a `str` value gets quoted (`last_reviewed: '2026-08-06'`) while a `datetime.date` value does not. Pass real `date` objects. ruamel loads `first_covered: 2025-12-19` as `datetime.date` already, and Pydantic accepts it directly. [VERIFIED]

### E.3 The Pydantic model

Field list reproduced faithfully from blueprint §5.2, plus the three fields the requirements add (STATE-06 `analyst_coverage`, STATE-08 `security_id`, GOV-05 `model_version`).

```python
"""engine/schema/position.py — STATE-04. The frontmatter is the interface contract."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Rating = Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]   # blueprint 5.1 CHECK
Status = Literal["HELD", "WATCHING", "EXITED"]                          # blueprint 5.2
ThesisStatus = Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"]  # blueprint 5.2
Coverage = Literal["NONE", "THIN", "BROAD"]                             # STATE-06

Price = Annotated[float, Field(gt=0)]


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)  # unknown key => CI failure

    # --- identity ---
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID                       # STATE-08 / D-18, UUID v4, stable forever
    name: str
    sector: str                             # free string in v1; taxonomy is Phase 3 (D-09)

    # --- lifecycle ---
    status: Status
    first_covered: dt.date
    last_reviewed: dt.date
    model_version: str                      # GOV-05

    # --- judgment ---
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    thesis_status: ThesisStatus
    analyst_coverage: Coverage              # STATE-06

    # --- horizon (see E.4 deviation #1) ---
    horizon_days: Annotated[int, Field(ge=1)]
    horizon_label: str | None = None        # human form, e.g. "12-24m"

    # --- valuation (nullable until the user supplies numbers, D-06) ---
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None

    # --- levels ---
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None
    stop: Price | None = None
    targets: list[Price] = Field(default_factory=list)

    # --- sizing / liquidity ---
    position_cap_pct: Annotated[float, Field(gt=0, le=100)]
    current_weight_pct: Annotated[float, Field(ge=0, le=100)]
    adtv20_idr: Annotated[int, Field(ge=0)] | None = None   # null until Phase 3/4 (E.4 #2)

    # --- risk ---
    flags: list[str] = Field(default_factory=list)
    invalidators: Annotated[list[str], Field(min_length=1)]  # STATE-03

    @model_validator(mode="after")
    def _coherent(self) -> "Position":
        if self.buy_zone and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.last_reviewed < self.first_covered:
            raise ValueError("last_reviewed precedes first_covered")
        if self.fv_updated and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value")
        if self.stop and self.buy_zone and self.stop >= self.buy_zone[0]:
            raise ValueError("stop must sit below the buy zone")
        return self
```

`extra="forbid"` is deliberate and matches the blueprint's `[HARD RULE]`: *"The frontmatter is the interface contract."* A typo'd key must fail CI, not be silently ignored.

Verified: `Position.model_validate(dict(post.metadata))` succeeds on ruamel-loaded metadata with `first_covered` arriving as a real `datetime.date`; `conviction: 9` raises `ValidationError`. [VERIFIED: executed]

### E.4 Three schema deviations from blueprint §5.2 — the planner must decide and record

1. **`horizon` string vs `horizon_days` int.** §5.2 shows `horizon: 12-24m` (a human range). §5.1's `predictions` table requires `horizon_days INT NOT NULL`, and `matures_at` is computed from it. A range string cannot produce a maturity date without an arbitrary rule. Recommendation: make **`horizon_days: int` authoritative** (D-06 default 365) and keep `horizon_label` optional for humans. This honours the architectural rule that LLMs never compute what code can compute. **Flag as a documented deviation.**

2. **`adtv20_idr` must be nullable in Phase 1.** §5.2 shows a concrete value; there is no data plane until Phase 3. Set it `null`, record it under `## Data gaps` in the body, and note that RISK-02's "fail closed when ADTV is derived rather than reported" must treat `null` as a hard block on new entries — which is consistent with D-10's "no new purchases" anyway.

3. **`position_cap_pct` is the *applicable* cap, not the position's weight target.** Per D-08, it is 30 for conviction ≥ 4 and 15 for conviction ≤ 3. For the three holdings: BBCA 15, BBRI 30, CBDK 15. A `model_validator` cross-checking `position_cap_pct` against `conviction` and the IPS numbers would be nice — but it would hardcode policy into the schema. **Leave it out of Phase 1's schema; it belongs in the Phase 5 risk engine, which reads `IPS.md`.** Note it so Phase 5 does not re-litigate.

### E.5 Making the property testable (this is criterion 3 and needs a test, not a claim)

`engine/tests/test_frontmatter_diff.py`:

```python
"""STATE-05: a one-field change must be a one-line git diff.

This test FAILS if someone swaps the ruamel handler back to PyYAML,
raises yaml.width back to the 80 default, or drops the trailing-newline fix.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from engine.journal.frontmatter_io import read_position, write_position

FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    (tmp_path / ".gitattributes").write_text("* text=auto eol=lf\n*.md text eol=lf\n")
    (tmp_path / "BBCA.md").write_bytes(FIXTURE.read_bytes())
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "fixture")
    return tmp_path


def _numstat(repo: Path) -> tuple[int, int]:
    out = _git(repo, "diff", "--numstat").strip()
    if not out:
        return (0, 0)
    added, removed, _path = out.split("\t")
    return (int(added), int(removed))


def test_noop_roundtrip_is_byte_identical(repo: Path) -> None:
    f = repo / "BBCA.md"
    before = f.read_bytes()
    write_position(read_position(f), f)
    assert f.read_bytes() == before, "read+write must not change a single byte"
    assert _numstat(repo) == (0, 0)


def test_single_field_change_is_a_one_line_diff(repo: Path) -> None:
    f = repo / "BBCA.md"
    post = read_position(f)
    assert post["conviction"] == 3
    post["conviction"] = 4
    write_position(post, f)
    assert _numstat(repo) == (1, 1), (
        "STATE-05 violated. Check: (a) RuamelYAMLHandler is wired in, "
        "(b) yaml.width is 4096 not 80, (c) the trailing newline is restored.\n"
        + _git(repo, "diff")
    )


def test_long_invalidator_does_not_reflow(repo: Path) -> None:
    """Regression guard for yaml.width. The fixture MUST contain a >80-char invalidator."""
    f = repo / "BBCA.md"
    longest = max(len(s) for s in read_position(f)["invalidators"])
    assert longest > 80, "fixture no longer exercises the width bug; lengthen an invalidator"
    post = read_position(f)
    post["conviction"] = 4
    write_position(post, f)
    assert _numstat(repo) == (1, 1)
```

`test_long_invalidator_does_not_reflow` is the important one — it is the test that would have caught the `width=80` failure, and it self-guards against someone shortening the fixture and quietly disarming it.

---

## F. STATE-07 — Append-only event log inside the position file

### F.1 Format

Blueprint §5.2 defines it as a markdown table under `## Event log`, with columns `| Date | Type | Note | Report |` and rows shown **newest-first** (2026-08-04 above 2026-07-15).

Keep the blueprint's format and its newest-first ordering — but note that "append" then means *prepend*, which a naive "the file only gains lines at the bottom" check would reject. The check below is ordering-agnostic and therefore correct for either convention. If the planner prefers, switching to oldest-first is also defensible; either way, **write the chosen convention into `policy/`** so Phase 9's synthesis agent does not guess.

Recommended `Type` vocabulary (write it down now, in `policy/`, so it does not drift): `COVERAGE` (initial), `DELTA`, `EARNINGS`, `RATING`, `RISK`, `OVERRIDE`, `NOTE`, `CORRECTION`.

### F.2 The check

"Appends rather than overwrites" is precisely: **the old version's event rows are an order-preserving subsequence of the new version's event rows.** That single predicate catches deletion, mutation, and reordering, and permits both append-at-bottom and prepend-at-top.

`engine/checks/event_log.py`:

```python
"""STATE-07: the event log appends; it never rewrites history."""
from __future__ import annotations

import re
import subprocess
import sys

SECTION = re.compile(r"^##\s+Event log\s*$", re.MULTILINE)
NEXT_H2 = re.compile(r"^##\s+", re.MULTILINE)


def event_rows(markdown: str) -> list[str]:
    m = SECTION.search(markdown)
    if not m:
        return []
    rest = markdown[m.end():]
    nxt = NEXT_H2.search(rest)
    body = rest[: nxt.start()] if nxt else rest
    rows = []
    for line in body.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s|:-]+\|", s):     # separator row
            continue
        if s.lower().startswith("| date "):      # header row
            continue
        rows.append(re.sub(r"\s+", " ", s))      # normalise inner whitespace
    return rows


def is_order_preserving_superset(old: list[str], new: list[str]) -> bool:
    it = iter(new)
    return all(row in it for row in old)          # classic subsequence test


def show(rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None   # None == file did not exist at rev


def main(base: str, head: str = "HEAD") -> int:
    changed = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", base, head, "--", "positions/"],
        check=True, capture_output=True, text=True,
    ).stdout.split()

    # Documented escape hatch: an explicit, recorded exception (POL-02 ethos).
    msgs = subprocess.run(
        ["git", "log", "--format=%B", f"{base}..{head}"],
        check=True, capture_output=True, text=True,
    ).stdout
    if "Allow-event-log-rewrite:" in msgs:
        print("STATE-07: rewrite explicitly authorised by commit trailer; skipping.")
        return 0

    failures = []
    for path in changed:
        old_text = show(base, path)
        if old_text is None:
            continue                                  # newly created file
        new_text = show(head, path) or ""
        old_rows, new_rows = event_rows(old_text), event_rows(new_text)
        if not is_order_preserving_superset(old_rows, new_rows):
            missing = [r for r in old_rows if r not in new_rows]
            failures.append(f"{path}: event log rows removed or reordered: {missing or 'reordered'}")

    for f in failures:
        print(f"::error title=STATE-07::{f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
```

Wiring in CI:

```yaml
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - name: STATE-07 event log is append-only
        if: github.event_name == 'push' && !github.event.created && !github.event.forced
        run: uv run python -m engine.checks.event_log "${{ github.event.before }}" "${{ github.sha }}"
```

Three edge cases, all handled: `github.event.created` (first push, no `before`), `github.event.forced` (already a GOV-04 failure — do not double-report), and a newly created position file (`show()` returns `None`).

**The escape hatch matters.** A typo in a historical event row is a legitimate correction. Requiring the commit trailer `Allow-event-log-rewrite: <reason>` makes the exception permanent, greppable, and attributable — which is exactly the pattern D-10 already applies to grandfathered risk breaches.

---

## G. LEDGER-01 / LEDGER-02 — Where the prediction ledger lives in Phase 1

### G.1 The conflict, stated plainly

- Blueprint §5.1 defines `predictions` as a **Postgres table**. Postgres does not exist until Phase 2/3.
- The roadmap says the ledger is *"unbackfillable if skipped"* — the rows must be written now.
- `.csv`, the obvious flat format, is **banned by GOV-02**. Real conflict, correctly spotted.
- **`.planning/ROADMAP.md` does not name a ledger home anywhere.** Phase 2 is IDX access + hosting; Phase 3 is ingestion; Phase 4's LEDGER-03 requires the grader to be *"a pure function a test can call with no database"*; Phase 6's LEDGER-04/05 add automatic grading and `reports/scorecard.md`. **Nothing downstream is contradicted by choosing a git-tracked flat file now.** [VERIFIED: read ROADMAP.md in full]
- Blueprint §4's repo layout has no `ledger/` directory — this is a documented addition to §4.

### G.2 Recommendation: `ledger/predictions.jsonl`

One JSON object per line, LF-terminated, sorted by `made_at` then `ticker`, with a fixed key order.

Why JSONL over the alternatives:

| Property | JSONL | YAML list | CSV | Markdown table |
|---|---|---|---|---|
| One prediction == one git diff line | ✅ | ~ (block) | ✅ | ✅ |
| GOV-02 compliant | ✅ | ✅ | ❌ **banned** | ✅ |
| Unambiguous numeric/null types | ✅ | ❌ (implicit typing, date coercion, `NO`→bool) | ❌ (all strings) | ❌ |
| Nested `targets` array | ✅ | ✅ | ❌ | ❌ |
| One-line Postgres import | ✅ | ~ | ✅ | ❌ |
| Pydantic-validatable per line | ✅ | ✅ | ~ | ❌ |
| Grader readable with no DB (LEDGER-03) | ✅ | ✅ | ✅ | ❌ |

Postgres import in Phase 3 is genuinely one statement:

```sql
CREATE TEMP TABLE _stage (doc jsonb);
\copy _stage FROM 'ledger/predictions.jsonl'
INSERT INTO predictions
SELECT (jsonb_populate_record(NULL::predictions, doc)).*
FROM _stage
ON CONFLICT (id) DO NOTHING;
```

**No dual-write violation:** git is the single authoritative home *until* Phase 3 imports it, at which point Postgres becomes authoritative for `predictions` and the JSONL becomes an immutable historical artifact (or is deleted, with the import commit as the record). The planner should write that hand-off rule into `policy/` now so Phase 3 does not create a live mirror.

### G.3 Row schema

Every §5.1 column, plus five honesty/provenance fields.

```python
"""engine/schema/prediction.py — LEDGER-02."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Rating = Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]


class PredictionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    id: UUID
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID                        # ties to the position, survives a ticker change

    # --- decision (blueprint 5.1) ---
    made_at: dt.date
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    horizon_days: Annotated[int, Field(ge=1)]
    ref_price: Annotated[float, Field(gt=0)]
    fair_value: float | None = None
    stop: float | None = None
    targets: list[float] = Field(default_factory=list)
    thesis_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]   # git blob sha-1
    matures_at: dt.date

    # --- honesty / provenance (LEDGER-01 "honestly backdated") ---
    recorded_at: dt.date                     # when this ROW was written (2026-08-06)
    backdated: bool                          # true => made_at precedes recorded_at
    thesis_hash_commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]  # commit the blob came from
    ref_price_source: str                    # e.g. "yfinance==1.5.2 raw Close, .JK, unadjusted"
    note: str | None = None

    # --- graded later (Phase 4/6); null now, explicitly present ---
    graded_at: dt.date | None = None
    outcome_px: float | None = None
    raw_return: float | None = None
    bench_return: float | None = None
    alpha: float | None = None
    hit: bool | None = None

    @model_validator(mode="after")
    def _coherent(self) -> "PredictionRow":
        if self.matures_at != self.made_at + dt.timedelta(days=self.horizon_days):
            raise ValueError("matures_at must equal made_at + horizon_days")
        if self.backdated != (self.made_at < self.recorded_at):
            raise ValueError("backdated flag disagrees with made_at vs recorded_at")
        if self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        return self
```

The `backdated` / `recorded_at` pair is what converts LEDGER-01's *"honestly backdated"* from an adverb into a machine-checkable property. Without it, a backdated row is indistinguishable from a fabricated one. This is the single most important design choice in §G, and it costs two fields.

Note also `security_id` on the row: it links the prediction to the position through the stable identifier rather than the display ticker (STATE-08's whole point), so an IDX ticker change does not orphan history.

Write a `ledger/README.md` alongside it stating the format, the sort order, the immutability rule (rows are appended; only the `graded_*` fields may ever be mutated in place), and the Phase 3 hand-off.

**Add a CI check** (`engine/checks/validate_ledger.py`): every line parses as JSON, validates against `PredictionRow`, `id` values are unique, and the file is sorted. Same shape as the position validator.

---

## H. `thesis_hash` — precise definition

### H.1 The blueprint already answers this — do not invent

Blueprint §5.1, line 328:

```sql
thesis_hash  TEXT NOT NULL,   -- git blob sha of positions/<T>.md at decision time
```

So: **the SHA-1 git blob object ID of the entire `positions/<TICKER>.md` file** — frontmatter *and* body, exactly as committed.

### H.2 Why "the whole file" is right

- Reproducible forever with no custom code: `git cat-file -p <thesis_hash>` returns the exact bytes the decision was made on, as long as the blob is reachable from a commit (which it is).
- Hashing only the body would make a conviction change invisible to the hash; hashing only the frontmatter would make a thesis-prose rewrite invisible. The prediction is about *the whole written argument*, so the whole file is the right unit.
- A frontmatter change **should** change the hash. A new decision produces a new position-file state, a new blob, a new hash, and a new prediction row. Old rows keep pointing at the blob that was true when they were made. That is the desired semantics, not a bug.

### H.3 Normalisation — verified, and it matters

```
$ git rev-parse HEAD:pos.md                            = 91026eecf6141434d6b9245cdb1053c17646abcc
$ git hash-object pos.md                               = 91026eecf6141434d6b9245cdb1053c17646abcc
$ python sha1(b"blob %d\0" % len(b) + b)               = 91026eecf6141434d6b9245cdb1053c17646abcc

# same file, CRLF working-tree copy:
$ git hash-object pos.md                               = 341239f1240f17d72cb69541b18ebe3752babf36
```

[VERIFIED: executed this session]

The three computations agree exactly, and **CRLF produces a completely different hash**. Therefore:

1. `.gitattributes` with `* text=auto eol=lf` must be committed **before** any position file (§B.3, §K).
2. `end-of-file-fixer` and `trailing-whitespace` pre-commit hooks are load-bearing, not cosmetic — a stray trailing space changes the hash.
3. **Compute the hash from the committed object, not the working tree:** `git rev-parse HEAD:positions/BBCA.md`. `git hash-object <file>` gives the same answer when the working tree matches the index, but it does not apply `.gitattributes` filters, so it can diverge on a machine with different checkout settings. `rev-parse` is filter-independent and unambiguous.
4. It is SHA-1, not SHA-256. That is fine — this is a content pointer, not a security boundary — but say so in `ledger/README.md` so nobody later "upgrades" it and breaks every stored value. The 40-hex-char regex in the Pydantic model pins it.

### H.4 The backdating wrinkle — and how to be honest about it

The three thesis files are being **written today**. There is no historical blob from 2025-12-19. So `thesis_hash` cannot mean "the thesis as it stood at the moment of decision" — that document never existed.

Honest resolution, and the reason `recorded_at`/`backdated`/`thesis_hash_commit` exist in the row schema:

- `made_at` = the decision date (2025-12-19 / 2026-06-10 / 2026-03-02)
- `recorded_at` = 2026-08-06 (when the row was written)
- `backdated` = `true`
- `thesis_hash` = blob SHA of `positions/<T>.md` as committed on 2026-08-06
- `thesis_hash_commit` = that commit's SHA
- `note` = e.g. *"Backdated at first ledger construction. The thesis text was written 2026-08-06 from the operator's recollection of the original rationale; the file is not a contemporaneous record."*

That note is the difference between an honest ledger and a flattering one, and it is exactly what LEDGER-01's word "honestly" is doing.

### H.5 Ordering consequence

**`thesis_hash` cannot be computed until the position files are final and committed.** The sequence is:

1. Commit `positions/*.md` (all three, final, user-approved).
2. `git rev-parse HEAD:positions/BBCA.md` → hash; likewise BBRI, CBDK; `git rev-parse HEAD` → `thesis_hash_commit`.
3. Write `ledger/predictions.jsonl` and commit it as a **second** commit.

Two commits, not one. A helper script (`engine/checks/…` or `scripts/build_ledger.py`) that does step 2–3 mechanically is worth the twenty lines, because doing it by hand invites a transcription error in a 40-character hex string that nothing else in the system would catch.

---

## I. D-07 — Historical `ref_price` for the three backdated rows

### I.1 Verified closes (live yfinance 1.5.2, queried 2026-08-06)

| Ticker | `first_covered` | Raw **Close** | Adj Close | Notes |
|---|---|---:|---:|---|
| BBCA.JK | 2025-12-19 | **8,050** | 7,712.38 | Open 8,200 / High 8,225 / Low 8,050; volume 131,069,800 |
| BBRI.JK | 2026-06-10 | **2,880** | 2,880.00 | Open 2,790 / High 2,910 / Low 2,730; volume 704,423,000 |
| CBDK.JK | 2026-03-02 | **5,350** | 5,342.89 | Open 5,350 / High 5,500 / Low 5,300; volume 5,561,900 |

[VERIFIED: `yf.Ticker(t).history(..., auto_adjust=False)` executed 2026-08-06; all three dates are confirmed trading days with surrounding bars present]

### I.2 Corporate actions between `first_covered` and today (as yfinance sees them)

| Ticker | Actions since `first_covered` |
|---|---|
| BBCA | Dividends **281.00** on 2026-03-30 and **20.00** on 2026-06-17. No splits. (301 IDR total = 3.74% of 8,050 — material for total-return grading.) |
| BBRI | **None.** |
| CBDK | Dividend **5.00** on 2026-06-15. (0.09% — immaterial.) |

[VERIFIED: `yf.Ticker(t).actions` executed 2026-08-06]

No splits or reverse splits fall in any of the three windows. The BBCA 1:5 split of 2021-10-13 predates every `first_covered` date, so it is irrelevant here — the CLAUDE.md caution about it does not apply.

### I.3 Recommendation: use the **raw, unadjusted Close**

Three reasons, in order of force:

1. **A stored `ref_price` must be immutable; `Adj Close` is not.** Adjusted close is recomputed every time a new dividend goes ex. BBCA's Adj Close for 2025-12-19 has *already* moved twice since the decision date, and will move again. Storing it would mean the ledger's historical record silently changes — the exact failure the whole project is designed to prevent.
2. **It is the price actually observable on the day.** 8,050 is what the screen said. That is what "reference price" means.
3. **Unit consistency.** `stop`, `targets`, `buy_zone`, and `fair_value` in the frontmatter are all quoted in raw, current-screen prices. Mixing an adjusted `ref_price` with raw levels is an apples-to-oranges error that computes without complaint.

The adjustment belongs in the **grader**, not the ledger. DATA-06 (Phase 4) explicitly requires that *"Adjustment factors are computed and stored by this system, never copied from a source"* — so the Phase 4 grader applies the project's own `adj_factor` between `made_at` and `matures_at`. Storing an adjusted number now would pre-empt and contradict that.

Set `ref_price_source: "yfinance==1.5.2, .JK, raw Close (auto_adjust=False), retrieved 2026-08-06"` so Phase 3 can re-derive it against IDX `GetStockSummary` once the real data plane exists.

### I.4 Lookup procedure the planner can turn into a task

```python
# scripts/lookup_ref_price.py — throwaway, Phase 1 only. Do NOT add yfinance to project deps.
import yfinance as yf
import pandas as pd

TARGETS = {"BBCA": "2025-12-19", "BBRI": "2026-06-10", "CBDK": "2026-03-02"}

for ticker, day in TARGETS.items():
    d = pd.Timestamp(day)
    df = yf.Ticker(f"{ticker}.JK").history(
        start=(d - pd.Timedelta(days=6)).date().isoformat(),
        end=(d + pd.Timedelta(days=6)).date().isoformat(),
        auto_adjust=False,
    )
    assert not df.empty, f"{ticker}: empty frame -- yfinance fails silently, never trust this"
    rows = df[df.index.date == d.date()]          # exact date match; index is tz-aware 00:00+07:00
    assert len(rows) == 1, f"{ticker}: {day} is not a trading day, or duplicate bars"
    print(ticker, day, "close=", float(rows["Close"].iloc[0]))
```

Two gotchas encoded above, both from CLAUDE.md's own research and both confirmed in my run:
- The index is timezone-aware at `00:00:00+07:00`. Compare `.index.date`, never a naive timestamp, and never use "nearest available bar" — a silently shifted date would corrupt `ref_price` invisibly.
- yfinance returns an **empty DataFrame** rather than raising when throttled. `assert not df.empty` is mandatory.

### I.5 User sanity-check: REQUIRED

Flag all three numbers for user confirmation before they are committed. Reasons:

- **yfinance cannot see rights issues.** CLAUDE.md documents this empirically (BBRI's September 2021 HMETD produced zero recorded actions and a flat `Close/AdjClose` ratio straight through the ex-date). So "no rights issue in `t.actions`" is **not evidence of absence** for any of the three windows. A web search during this session surfaced a Stockbit article on a BBRI rights issue at Rp 3,400, ratio ~23:100 — the price and ratio match the **2021** HMETD, not a 2026 one, and BBRI trading at 2,880 makes a 3,400 rights price implausible. **LOW confidence, probably a stale article, but it is precisely the class of event that would invalidate a raw close.** The user holds these three names and would know.
- The user's actual entry price may differ from the close on `first_covered` if `first_covered` means "date I started covering it" rather than "date I bought it". Worth one question.
- Verifying three numbers against a broker statement costs the user thirty seconds and removes the only fabrication risk in the ledger.

### I.6 Derived `matures_at` (with D-06's 365-day default)

| Ticker | `made_at` | `horizon_days` | `matures_at` |
|---|---|---:|---|
| BBCA | 2025-12-19 | 365 | **2026-12-19** |
| BBRI | 2026-06-10 | 365 | **2027-06-10** |
| CBDK | 2026-03-02 | 365 | **2027-03-02** |

Worth surfacing to the user: **BBCA's prediction matures 2026-12-19 — about 4.5 months away.** The very first graded row arrives before the data plane has been running a full year, which is a useful early test of the Phase 4 grader.

---

## J. Repo scaffolding and Python project setup

### J.1 Directory tree

Blueprint §4 verbatim, with two documented additions and Phase-1 population marked.

```
idx-research/
├── .github/workflows/         # ADDITION to §4 (§4 predates the CI design)
│   ├── ci.yml                 # hygiene, secrets, schema, tests, history-integrity
│   └── repo-visibility.yml    # GOV-01, needs the `public` trigger in its own file
├── .gitattributes             # PHASE 1 — MUST be the first content commit (§H.3)
├── .gitignore                 # PHASE 1
├── .gitleaks.toml             # PHASE 1, only if an allowlist proves necessary
├── .pre-commit-config.yaml    # PHASE 1
├── .python-version            # PHASE 1 -> "3.13"
├── pyproject.toml             # PHASE 1
├── uv.lock                    # PHASE 1, committed
├── .claude/
│   ├── agents/                # Phase 9 — leave empty with a .gitkeep
│   └── CLAUDE.md              # exists at repo root today; §4 wants it here (see note)
├── policy/
│   ├── IPS.md                 # PHASE 1 — POL-01, POL-02
│   ├── lessons.md             # PHASE 1 — POL-04, header line only
│   ├── conviction-scale.md    # PHASE 1 — POL-03
│   ├── conviction-scale.yml   # PHASE 1 — machine-readable mirror (see below)
│   └── rubrics/
│       ├── initial.md         # stub
│       ├── delta.md           # PHASE 1 — POL-05
│       ├── earnings.md        # PHASE 1 — POL-05
│       ├── screener.md        # stub
│       └── risk-sweep.md      # stub
├── universe/
│   ├── watchlist.yml          # PHASE 1 — the three holdings
│   ├── candidates.yml         # empty, engine-generated later
│   └── excluded.yml           # PHASE 1 — empty per D-14, with a header comment
├── positions/
│   ├── BBCA.md                # PHASE 1
│   ├── BBRI.md                # PHASE 1
│   └── CBDK.md                # PHASE 1
├── ledger/                    # ADDITION to §4 — see §G
│   ├── predictions.jsonl      # PHASE 1 — three backdated rows
│   └── README.md              # PHASE 1 — format, immutability rule, Phase 3 hand-off
├── analysis/                  # .gitkeep
├── reports/                   # .gitkeep (daily/, weekly/, earnings/, calibration/)
├── engine/
│   ├── __init__.py
│   ├── schema/
│   │   ├── position.py        # PHASE 1 — STATE-04
│   │   └── prediction.py      # PHASE 1 — LEDGER-02
│   ├── journal/
│   │   └── frontmatter_io.py  # PHASE 1 — STATE-05
│   ├── checks/
│   │   ├── repo_hygiene.py    # PHASE 1 — GOV-02
│   │   ├── validate_positions.py  # PHASE 1 — STATE-04
│   │   ├── validate_ledger.py     # PHASE 1 — LEDGER-02
│   │   └── event_log.py       # PHASE 1 — STATE-07
│   ├── ingest/ indicators/ triggers/ risk/   # .gitkeep, Phases 3-5
│   └── tests/
│       ├── fixtures/
│       │   ├── position_valid.md
│       │   └── position_invalid_*.md   # one per rejection mode
│       ├── test_frontmatter_diff.py
│       ├── test_position_schema.py
│       ├── test_prediction_schema.py
│       ├── test_repo_hygiene.py
│       └── test_event_log.py
├── mcp/                       # .gitkeep, Phase 8
├── infra/                     # .gitkeep, Phase 2+
├── scripts/
│   ├── hooks/no-force-push.sh # PHASE 1 — GOV-04
│   └── build_ledger.py        # PHASE 1 — computes thesis_hash and writes the JSONL
├── CLAUDE.md
├── IDX_RESEARCH_BLUEPRINT.md
└── RUNBOOK.md                 # PHASE 1 — plan tier, enforced-vs-detected, recovery commands
```

Note on `.claude/CLAUDE.md`: §4 places the orchestrator instructions there, but the repo's `CLAUDE.md` is currently at root and `.claude/settings.local.json` already exists. Leave `CLAUDE.md` at root (that is where Claude Code reads it) and treat §4's placement as descriptive rather than binding. Flag if the planner disagrees.

`policy/conviction-scale.yml` is a small addition worth making: POL-03 requires the mapping *in writing*, and Phase 6's Brier computation will need it *in code*. A five-line YAML mirror beside the markdown avoids a future agent parsing prose for numbers. State in the markdown that the YAML is authoritative for computation.

### J.2 `pyproject.toml`

```toml
[project]
name = "idx-research"
version = "0.1.0"
description = "Semi-automated equity research for IDX. Private, single-user."
requires-python = ">=3.13,<3.14"
dependencies = [
    "pydantic>=2.13.4,<3",
    "python-frontmatter>=1.3.0,<2",
    "ruamel.yaml>=0.19.1,<0.20",
]

[dependency-groups]
dev = ["pytest>=9.1.1", "ruff>=0.16.1", "mypy>=1.11"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["engine"]

[tool.pytest.ini_options]
testpaths = ["engine/tests"]
addopts = "-q --strict-markers"

[tool.ruff]
line-length = 100
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]

[tool.mypy]
files = ["engine"]
strict = true
```

`requires-python = ">=3.13,<3.14"` is deliberate: the local machine runs **CPython 3.14.0**, which CLAUDE.md explicitly warns against. Without the upper bound, `uv` would happily use it. With `.python-version` = `3.13`, `uv` fetched 3.13.9 automatically in my scratch test. [VERIFIED]

Test path is `engine/tests` (not a top-level `tests/`) to match blueprint §4.

**Keep it minimal.** This phase is "mostly writing". Do not scaffold `ingest/`, `indicators/`, `triggers/`, `risk/` beyond `.gitkeep` — creating empty packages with `__init__.py` invites Phase 3 to inherit a structure nobody designed.

### J.3 CI workflow shape

`.github/workflows/ci.yml`, one job per concern so the failure is legible in the checks list — and so the job names can be used as required-status-check contexts if the account turns out to be Pro.

```yaml
name: ci
on: [push, pull_request, workflow_dispatch]
permissions:
  contents: read

jobs:
  hygiene:        # GOV-02 — repo_hygiene.py over the whole tree
  secrets:        # GOV-03 — gitleaks, fetch-depth: 0
  schema:         # STATE-04 + LEDGER-02 — validate_positions.py, validate_ledger.py
  event-log:      # STATE-07 — event_log.py, push events only
  history-integrity:  # GOV-04 — github.event.forced detector
  tests:          # pytest, incl. the STATE-05 diff tests
```

Estimated Actions consumption: 6 jobs × ~1 billed minute × ~40 pushes/month ≈ **240 min/month**, plus ~31 for the visibility cron. Roughly **14% of the 2,000-minute free allowance.** Comfortable. If it ever tightens, collapse `hygiene`/`schema`/`event-log`/`tests` into one job (they share the same `uv sync`), which would cut it to ~120 min/month.

---

## K. Ordering and risk

### K.1 Hard ordering constraints

| # | Must happen before | Why it is painful to reorder |
|---|---|---|
| 1 | **Create the GitHub remote as PRIVATE, under the confirmed account** — before *any* push | Publication is not reversible. Forks, the GitHub events firehose, and third-party mirrors retain public content permanently. Also: the remote does not exist yet, and two accounts are authenticated. |
| 2 | **`.gitattributes` (LF normalisation) + `.gitignore`** — before any content commit | Changing eol normalisation later rewrites every blob SHA, invalidating every `thesis_hash` in the ledger. Verified: CRLF vs LF gives a completely different blob SHA. |
| 3 | **GOV-02 hygiene check + gitleaks + `.pre-commit-config.yaml`** — before any content that could trip them | A `.pdf` or a secret committed *before* the gate exists is in history forever; removing it requires the history rewrite that GOV-04 forbids. Also gives a green first gitleaks run, so no baseline file is ever needed. |
| 4 | **`repo-visibility.yml` on the default branch** | The `public` event only fires if the workflow file exists on the default branch. |
| 5 | **Pydantic `Position` schema + `frontmatter_io.py` + their tests** — before writing position files | Authoring three files by hand against an unvalidated schema means fixing three files. Write the schema, write a fixture, make CI green on the fixture, *then* author the real positions. |
| 6 | **`policy/IPS.md` + `conviction-scale.md`** — before or alongside position files | `position_cap_pct` per position (15 / 30 / 15) is derived from D-08's caps; the numbers should exist in one authoritative place first. Otherwise independent of position files and safe to parallelise. |
| 7 | **Position files final, user-approved, and COMMITTED** — before ledger rows | `thesis_hash` is the blob SHA of the committed file. Any later edit to a position file makes the stored hash point at a superseded blob. |
| 8 | **Ledger rows** — last content task | Depends on #7 (hashes), on D-06 (`horizon_days`, `stop`, `targets`, `fair_value` — user input), and on D-07 (`ref_price` — user sanity-check). |
| 9 | **Branch protection / plan confirmation** — any time after #1 | Needs the remote. Its *outcome* changes how success criterion 1 is worded, so resolve it before the phase is verified rather than at the end. |

### K.2 Blocking user inputs — surface these early, not at execution time

| Item | Needed for | Why the plan cannot proceed without it |
|---|---|---|
| Which GitHub account owns the repo (`vegant-enzy` vs `Vegant12`) | Task 1 | Two authenticated accounts; git identity is a third data point |
| GitHub plan tier (Free vs Pro) | GOV-04 wording | `gh api user --jq .plan` returned `null` — token lacks `user` scope. Cannot be determined programmatically with the current auth. |
| `horizon_days`, `fair_value`/`fv_method`, `buy_zone`, `stop`, `targets` per position (D-06) | Position files + ledger | Explicitly "do not invent" per D-06. 365-day horizon is the only sanctioned default. |
| Confirmation of the three `ref_price` values (§I.5) | Ledger | yfinance cannot see rights issues; user is the authoritative source |
| Sanity-check of the draft invalidators against actual filings (D-01…D-03) | Position files | CONTEXT.md flags this explicitly |
| `analyst_coverage` per position (STATE-06) | Position files | BBCA/BBRI plausibly BROAD, CBDK plausibly THIN — but this is a judgment, not a lookup |
| Extended forbidden-extension list (`.xlsx`, `.zip`, images) — accept or reject | GOV-02 | Cheap to add now, awkward to add after a violating file is committed |
| Auto-revert PAT for GOV-01 — yes or no (§A.3) | GOV-01 hardening | Recommended NO for Phase 1; needs an explicit decision either way |

### K.3 Non-obvious risks

- **`.claude/settings.local.json` already exists and may contain machine-local state.** Check it before the first push; add `.claude/settings.local.json` to `.gitignore` if it is not meant to be shared. (It is a personal-settings file by convention.)
- **The repo currently has 5 commits of `.planning/` history and a `IDX_RESEARCH_BLUEPRINT.md` at ~59 KB.** All under 1 MB, all markdown — the GOV-02 check will pass on existing content. Confirmed by inspection.
- **A green first gitleaks run is not guaranteed** — `IDX_RESEARCH_BLUEPRINT.md` and `CLAUDE.md` contain URLs, endpoint paths and example values. If a false positive appears, use a narrow allowlist (§C.4), never a baseline.
- **Phase 6/7 will need to auto-commit daily briefs to `main`.** If branch protection is applied in Phase 1 with `enforce_admins: true`, the Phase 7 automation will be blocked. Note it in `RUNBOOK.md` now so Phase 7 plans a bypass (a deploy key with a ruleset bypass actor, or a `claude/`-prefixed branch plus auto-merge) rather than discovering it at 17:15 WIB.

---

## L. Watchlist Lifecycle Delta (added 2026-08-07)

> **Scope.** This section covers *only* what changed when the two-directory watchlist design was
> adopted (CONTEXT.md D-24…D-28; requirements STATE-09, STATE-10, STATE-11). Everything in §A–§K
> above still holds — §L.6 lists exactly which sections apply unchanged, so the planner does not
> re-derive them. Two items in §A–§K are **superseded** and are corrected in §L.1.4 and §L.7.
>
> **Verification environment.** All measurements below were executed 2026-08-07 in a fresh `uv`
> project on CPython **3.13.9** with `pydantic` **2.13.4**, `python-frontmatter` **1.3.0**,
> `ruamel.yaml` **0.19.1**, `git` **2.39.5** — i.e. the same locked stack as the 2026-08-06 pass.
> Versions re-confirmed against the PyPI JSON API on 2026-08-07: all three are unchanged.
> [VERIFIED: PyPI JSON API + local execution]

### L.0 Executive summary of the delta

Three findings drive the plan.

1. **Use a `Literal`-discriminated union, not a `model_validator`, for status-conditional fields.**
   Both work. The union is strictly better because `extra="forbid"` — which the schema already
   sets — makes *"forbidden when not applicable"* fall out for free, with a precisely located
   error (`HOLDING.exit_date [extra_forbidden]`). The `model_validator` version needs a
   hand-written rule for the same thing, reports the error at the model root with no field
   location, **and lets `exit_date: null` through on a `HOLDING` file** — schema-legal dead keys
   in a repo whose entire value proposition is readable diffs. Measured, both ways. §L.1.

2. **`git mv` and `cp`+`git rm` in one commit produce a byte-identical tree SHA.** Verified:
   `394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8` for both. Git stores no rename record; rename
   detection is a *diff-time similarity heuristic*, not a stored fact. **STATE-10's literal
   wording — "never a copy" — is therefore not checkable at all as stated**, and worse, on a
   *realistic* promotion (adding `## Levels logic`, `## Event log` and seven frontmatter fields)
   the similarity index measured **R055 — five points above git's default 50% threshold**, and
   **18%** once the body is substantially expanded, at which point detection silently stops
   firing. The check must be content-based, keyed on `security_id`. §L.2.

3. **The one-line-diff property (STATE-05) extends to `watchlist/*.md` unchanged** — measured
   `(0,0)` on a no-op round trip and `(1,1)` on a one-field change with the *existing* §E.2
   handler, no modification. Bare `fair_value:` loads as Python `None`, so D-27's nullable fields
   validate as `Optional` without ceremony. §L.3.

**Primary recommendation for the delta:** two discriminated-union models
(`engine/schema/position.py`, `engine/schema/watchlist.py`), one shared `engine/checks/security_identity.py`
that subsumes the previously-planned `security_id_stable.py`, and a validator that hard-fails on a
*missing* `watchlist/` directory while passing on an *empty* one.

---

### L.1 Status-conditional validation — the pattern, and why

#### L.1.1 The two candidates, measured

Both were built and run against the same 19-case matrix. [VERIFIED: executed 2026-08-07]

| Behaviour | `model_validator(mode="after")` | `Literal`-discriminated union |
|---|---|---|
| `SOLD` missing `exit_reason` | rejected, `loc=''`, `value_error` | rejected, **`loc='SOLD.exit_reason'`**, `missing` |
| `HOLDING` carrying `exit_date` | rejected — **only because a rule was hand-written for it** | rejected by `extra="forbid"`, **zero extra code** |
| `HOLDING` carrying `exit_date: null` | **PASSES** — indistinguishable from absent | rejected, `extra_forbidden` |
| `status: EXITED` (stale enum value) | rejected, `literal_error` | rejected, `union_tag_invalid`, message names the valid tags |
| `status` absent | rejected, `missing` | rejected, `union_tag_not_found` |
| Static type of `exit_date` after validation | `date \| None` — every consumer must narrow | `date` on the `SOLD` variant — real type |
| Shared coherence rules (`buy_zone` ordering, date ordering) | one validator | inherited from the base class by **both** variants [VERIFIED] |
| Variant-specific rules (`exit_date >= first_covered`) | needs a `status ==` branch inside the shared validator | a validator on the variant only |
| Phase 5 `status == HOLDING` filter (RISK-01 / TRIG-05) | `p.status == "HOLDING"` string compare | `isinstance(p, PositionHolding)` — type-checked by mypy |

**Decision: use the discriminated union.** The deciding line is row 3. The `model_validator` version
accepts `exit_date: null` on a live holding, which means a promoted or archived file can accumulate
null placeholder keys that pass CI forever. In a repo where "a thesis change should be readable as a
commit" is the product (blueprint §3.3, and the whole reason CLAUDE.md rejects PyYAML), silently
tolerating dead keys is the wrong default. `extra="forbid"` already exists in the schema
(§E.3) and gives the correct behaviour with no additional rule to maintain.

The pattern is the one Pydantic itself documents for this shape. [CITED: `docs/concepts/unions.md`,
`docs/concepts/performance.md` via Context7 `/pydantic/pydantic` — `Field(discriminator=...)` over
`Literal`-tagged models, and `TypeAdapter` for validating a union that is not itself a `BaseModel`]

#### L.1.2 One footgun, verified

A `model_validator` in a subclass that reuses the **base class's method name silently replaces it** —
the base rule never runs, with no warning:

```
class C(B):  @model_validator(mode="after") def _check(self): ...   ->  only child _check ran
class D(B):  @model_validator(mode="after") def _other(self): ...   ->  base _check ran, then _other
```

[VERIFIED: executed]. Prescription: name the base validator `_coherent_base` and every variant
validator distinctly (`_coherent_sold`, `_coherent_rejected`). Add a test that a base-class rule
(e.g. inverted `buy_zone`) is rejected **on both variants** — that test is what catches an
accidental override. It is one parametrized test and it guards a silent failure.

#### L.1.3 `positions/*.md` — the model (copy this)

Replaces the single `Position` class in §E.3. Everything §E.3 established about field types,
`extra="forbid"`, `frozen=True`, `Price`, and the coherence rules is carried forward unchanged —
only the status handling differs.

```python
"""engine/schema/position.py — STATE-04, STATE-11. The frontmatter is the interface contract."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

Rating = Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]   # blueprint 5.1 CHECK
ThesisStatus = Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] # running state
ThesisOutcome = Literal["SUCCEEDED", "FAILED", "MIXED"]                # terminal verdict, STATE-11
Coverage = Literal["NONE", "THIN", "BROAD"]                            # STATE-06

Price = Annotated[float, Field(gt=0)]


class PositionBase(BaseModel):
    """Every field that is true whether the position is open or closed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # --- identity ---
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID                       # STATE-08 / D-18; carried forward on promotion (D-25)
    name: str
    sector: str

    # --- lifecycle ---
    first_covered: dt.date
    last_reviewed: dt.date
    model_version: str                      # GOV-05

    # --- judgment (the record of the call, preserved after exit) ---
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    thesis_status: ThesisStatus
    analyst_coverage: Coverage              # STATE-06

    # --- horizon (E.4 deviation #1) ---
    horizon_days: Annotated[int, Field(ge=1)]
    horizon_label: str | None = None

    # --- valuation ---
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None

    # --- levels ---
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None
    stop: Price | None = None
    targets: list[Price] = Field(default_factory=list)

    # --- sizing / liquidity ---
    position_cap_pct: Annotated[float, Field(gt=0, le=100)]
    current_weight_pct: Annotated[float, Field(ge=0, le=100)]
    adtv20_idr: Annotated[int, Field(ge=0)] | None = None   # null until Phase 3/4 (E.4 #2)

    # --- risk ---
    flags: list[str] = Field(default_factory=list)
    invalidators: Annotated[list[str], Field(min_length=1)]  # STATE-03

    @model_validator(mode="after")
    def _coherent_base(self) -> "PositionBase":
        # NOTE: never reuse this method name in a subclass -- it would silently replace it (L.1.2)
        if self.buy_zone and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.last_reviewed < self.first_covered:
            raise ValueError("last_reviewed precedes first_covered")
        if self.fv_updated and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value")
        if self.stop and self.buy_zone and self.stop >= self.buy_zone[0]:
            raise ValueError("stop must sit below the buy zone")
        return self


class PositionHolding(PositionBase):
    """Currently held. RISK-01 / TRIG-05 read exactly this variant."""

    status: Literal["HOLDING"]
    # The five STATE-11 exit fields are absent by construction; extra="forbid" rejects them.


class PositionSold(PositionBase):
    """Ever-held, now closed. Stays in positions/ -- no third directory (D-26)."""

    status: Literal["SOLD"]
    exit_date: dt.date                                          # STATE-11
    exit_reason: Annotated[str, Field(min_length=1)]            # STATE-11
    final_return_pct: float                                     # STATE-11; may be negative
    thesis_outcome: ThesisOutcome                               # STATE-11
    lessons_learned: Annotated[str, Field(min_length=1)]        # STATE-11

    @model_validator(mode="after")
    def _coherent_sold(self) -> "PositionSold":
        if self.exit_date < self.first_covered:
            raise ValueError("exit_date precedes first_covered")
        if self.current_weight_pct != 0:
            raise ValueError("a SOLD position must carry current_weight_pct: 0.0")
        return self


Position = Annotated[Union[PositionHolding, PositionSold], Field(discriminator="status")]
PositionAdapter = TypeAdapter(Position)
PositionListAdapter = TypeAdapter(list[Position])
```

Usage note: `Position` is an annotated union, not a class, so `Position.model_validate(...)` does
not exist. Validate through `PositionAdapter.validate_python(dict(post.metadata))`. Both adapters
were exercised, including `PositionListAdapter.validate_python([])` → `[]`. [VERIFIED]

#### L.1.4 Supersedes §E.3

`Status = Literal["HELD", "WATCHING", "EXITED"]` in §E.3 is **dead**. `HELD` → `HOLDING`,
`EXITED` → `SOLD`, and `WATCHING` no longer exists in `positions/` at all — a watched name lives in
`watchlist/` with `status: WATCHLIST`. Add a **regression test** asserting
`status: WATCHING` and `status: HELD` are both rejected on a `positions/` file; the old vocabulary
appears in the superseded plans 01-04/01-05/01-08 and in blueprint §5.2 history, so it will be
re-typed by accident at some point. Cost: two lines.

Knock-on wording (planner must fix, none of it is technical work):
- LEDGER-01's *"one row per HELD position"* → *per `HOLDING` position*.
- §E.3's `Status` import in any downstream file.
- STATE-02's *"every current holding"* → the three files are all `status: HOLDING`; no `SOLD` file
  is authored in Phase 1.

#### L.1.5 Two schema decisions the planner must make (not settled by D-24…D-28)

| # | Question | Recommendation | Why it is a decision, not a fact |
|---|---|---|---|
| L-a | Does a `SOLD` position keep `rating`/`conviction`? | **Yes — keep them at their last values.** They are the record of the call the prediction ledger grades; blanking them would orphan the Brier computation from the rating it scored. Set `current_weight_pct: 0.0` (enforced above) and leave `stop`/`targets` as the historical record. | Blueprint §5.2's commented `SOLD` block is silent on what happens to the HOLDING fields. |
| L-b | Does `watchlist/*.md` carry `model_version` (GOV-05)? | **Yes, add it.** GOV-05's literal text says "every report and position file", and a watchlist file is neither — but D-27 says the AI continuously improves these files, which is exactly the provenance GOV-05 exists to capture. Cost: one required `str` field. | Adding a field beyond D-27's enumerated list. Flag it to the user rather than slipping it in. **The model in §L.4 includes it — remove it if the user says no.** |

Deliberately *not* added to `watchlist/`, following D-27 literally: `analyst_coverage` (STATE-06 says
"position files"), `thesis_status`, `flags`, `position_cap_pct`, `adtv20_idr`. If the planner
disagrees on any of these it is a user question, not a research gap.

---

### L.2 STATE-10 — the `security_id`-continuity check for promotion

#### L.2.1 The finding that determines the design

STATE-10 says promotion "is a `git mv` … never a copy". **The `git mv` half of that is not
enforceable, because git does not record it.**

```
CASE 1  git mv watchlist/ASII.md positions/ASII.md ; <edit> ; git commit
CASE 2  cp watchlist/ASII.md positions/ASII.md ; rm watchlist/ASII.md ; <same edit> ; git commit

tree(case 1) = 394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8
tree(case 2) = 394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8    <- identical
```

[VERIFIED: executed 2026-08-07, git 2.39.5]. `git mv` is `mv` + `git add` + `git rm` — a working-tree
convenience. Nothing in the commit object distinguishes it. Any check claiming to enforce "used
`git mv`" would be theatre.

**And rename detection is not a safe substitute.** `-M` similarity, measured on this exact operation:

| Promotion shape | src → dst bytes | `git diff --raw -M` | Fires at default 50%? |
|---|---|---|---|
| Frontmatter only: status flip + 7 fields added | 793 → 1 116 | `R078` | yes |
| **Realistic**: + `## Levels logic` + `## Event log` (both required by §5.2, both absent from §5.2b) | 870 → 1 327 | **`R055`** | **yes, by 5 points** |
| Promotion + a substantive body rewrite | 793 → 3 507 | `R018` — needs `-M05%` to appear at all | **no.** `--no-renames`-style `A`+`D` even with `-M20%` and `--find-copies-harder` |

[VERIFIED: all four measured]. A promotion is *exactly* the moment the file grows the most, and the
realistic case clears the threshold by five points. Betting a governance control on that is not
acceptable. **Do not build the check on `--find-renames` / `--follow`.**

#### L.2.2 What is actually checkable — three layers, two of them worth building

Reframe STATE-10 to what it materially requires: *a security's identity survives the move, and the
research is never duplicated.* Both are content properties, and both are checkable exactly.

**Layer 1 — whole-tree invariant. No history needed, no push-event edge cases, idempotent.**
Same architectural argument §B.2 already makes for `git ls-tree` over `git diff`.

> Across `positions/` ∪ `watchlist/` at any revision: every `security_id` appears **exactly once**,
> and every `<TICKER>.md` basename appears in **at most one** directory.

Catches: copy-without-delete (file in both directories), a duplicated `security_id` across two
different tickers, and any hand-edit that clones a research file.

**Layer 2 — first-appearance continuity. Closes the split-commit and split-push cases.**

> For every `<TICKER>.md` at `HEAD`, take the oldest commit that touched **either**
> `positions/<TICKER>.md` **or** `watchlist/<TICKER>.md`, read `security_id` there, and require it
> to equal the value at `HEAD`.

This is the check that actually implements STATE-10, and it **subsumes the STATE-08 immutability
check** already planned as `engine/checks/security_id_stable.py` (D-23c) — same predicate, widened
to span the directory boundary. **Recommendation: merge them into one module**
(`engine/checks/security_identity.py`) rather than shipping two checks that disagree at the boundary.

**Layer 3 (optional) — diff-range promotion check.** Nicer error text ("`watchlist/X.md` →
`positions/X.md` changed `security_id` A → B") but strictly weaker: it needs
`github.event.before`, and it inherits the four push-event edge cases §B.2 already enumerates
(initial commit, all-zeros `before`, force push, merge commits). Layer 2 catches everything Layer 3
catches, from `HEAD` alone. **Build Layers 1 and 2. Skip Layer 3** unless the planner wants the
friendlier message, in which case it is additive and non-blocking.

#### L.2.3 The module (verified against six scratch repositories)

```python
"""engine/checks/security_identity.py — STATE-08 immutability + STATE-10 promotion continuity.

Supersedes the narrower engine/checks/security_id_stable.py (D-23c): the same predicate, widened
to span the watchlist/ <-> positions/ boundary.

Both checks are whole-tree / whole-history over a repo of ~50 files. Neither needs
github.event.before, so neither has the initial-commit / force-push / merge-commit edge cases
that a diff-based check has (see RESEARCH B.2 for the same argument applied to GOV-02).
Requires full history in CI: actions/checkout with fetch-depth: 0.
"""
from __future__ import annotations

import re
import subprocess
import sys

SEC_ID = re.compile(r"^security_id:\s*([0-9a-fA-F-]{36})\s*$", re.MULTILINE)
DIRS = ("positions/", "watchlist/")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def _security_id(rev: str, path: str) -> str | None:
    """security_id of <rev>:<path>, or None if the file did not exist there."""
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    parts = r.stdout.split("---", 2)            # only look inside the frontmatter block
    m = SEC_ID.search(parts[1] if len(parts) > 2 else "")
    return m.group(1).lower() if m else None


def _thesis_files(rev: str) -> list[str]:
    return [p for p in _git("ls-tree", "-r", "--name-only", rev).split()
            if p.startswith(DIRS) and p.endswith(".md")]


def check_tree(rev: str = "HEAD") -> list[str]:
    """Layer 1: security_id unique, ticker in at most one directory."""
    by_id: dict[str, list[str]] = {}
    by_ticker: dict[str, list[str]] = {}
    fails: list[str] = []
    for path in _thesis_files(rev):
        sid = _security_id(rev, path)
        if sid is None:
            fails.append(f"{path}: no parseable security_id in the frontmatter block")
            continue
        by_id.setdefault(sid, []).append(path)
        by_ticker.setdefault(path.rsplit("/", 1)[1], []).append(path)
    for sid, paths in sorted(by_id.items()):
        if len(paths) > 1:
            fails.append(
                f"security_id {sid} appears in {len(paths)} files {sorted(paths)} — "
                "STATE-10: a promotion moves the file, it never copies it"
            )
    for ticker, paths in sorted(by_ticker.items()):
        if len(paths) > 1:
            fails.append(
                f"{ticker} exists in both directories {sorted(paths)} — "
                "a security lives in positions/ OR watchlist/, never both"
            )
    return fails


def check_first_appearance(rev: str = "HEAD") -> list[str]:
    """Layer 2: security_id equals its value when the ticker first appeared in either directory."""
    fails: list[str] = []
    for path in _thesis_files(rev):
        ticker_file = path.rsplit("/", 1)[1]
        commits = _git("log", "--format=%H", rev, "--",
                       f"positions/{ticker_file}", f"watchlist/{ticker_file}").split()
        if not commits:
            continue
        first = commits[-1]                      # git log is newest-first
        original = (_security_id(first, f"watchlist/{ticker_file}")
                    or _security_id(first, f"positions/{ticker_file}"))
        current = _security_id(rev, path)
        if original and original != current:
            fails.append(
                f"{path}: security_id changed since first appearance in commit {first[:12]} "
                f"({original} -> {current}). STATE-08/STATE-10: it is generated once and carried "
                "forward unchanged, including across a watchlist -> positions promotion."
            )
    return fails


def main() -> int:
    fails = check_tree() + check_first_appearance()
    for f in fails:
        print(f"::error title=STATE-10::{f}", file=sys.stderr)
    if fails:
        print(f"\n{len(fails)} security-identity violation(s).", file=sys.stderr)
        return 1
    print(f"STATE-08/10 OK: {len(_thesis_files('HEAD'))} thesis files, identities stable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

**Measured behaviour across six scratch repositories** [VERIFIED: executed 2026-08-07]:

| Scenario | `check_tree` | `check_first_appearance` | Correct? |
|---|---|---|---|
| `git mv`, `security_id` preserved | pass | pass | ✓ |
| `cp` + `git rm`, `security_id` preserved (indistinguishable from `git mv`) | pass | pass | ✓ — same content, same outcome, which is the honest answer |
| `git mv` + `security_id` regenerated | pass | **FAIL**, names both ids | ✓ |
| Promotion + heavy body rewrite (rename detection dead at `R018`) | pass | pass | ✓ — content-based, so the rewrite is irrelevant |
| Copy **without** delete (file in both directories) | **FAIL** ×2 (dup id + dup ticker) | pass | ✓ |
| Promotion split across two commits, fresh id in the second | pass | **FAIL** | ✓ — the case a diff-range check misses if the two commits land in different pushes |
| Two different tickers sharing one `security_id` | **FAIL** | pass | ✓ |

#### L.2.4 CI wiring

```yaml
  # .github/workflows/ci.yml -- extend the existing `event-log` job
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }        # check_first_appearance walks git log
      - name: STATE-08/STATE-10 security identity
        run: uv run python -m engine.checks.security_identity
```

No `if:` guard is needed — unlike `event_log.py` this runs on any event, including the initial push
and a pull_request, because it reads only `HEAD` and its history. That is the whole point of
choosing the whole-tree form.

#### L.2.5 What remains documentation, not enforcement — say so in writing

Because `git mv` is unobservable (§L.2.1), the *procedure* half of STATE-10 is a runbook item, not a
control. `RUNBOOK.md` (already a Phase 1 deliverable, §J.1) must carry the literal promotion recipe,
and `policy/` must state that CI enforces `security_id` continuity and non-duplication, **not** the
mechanism:

```bash
# Promotion: watchlist -> holding. ONE commit.
git mv watchlist/ASII.md positions/ASII.md
$EDITOR positions/ASII.md   # status: WATCHLIST -> HOLDING; date_added -> first_covered;
                            # drop watch_priority/reasons_not_buying; ADD rating, thesis_status,
                            # analyst_coverage, position_cap_pct, current_weight_pct, stop, targets,
                            # flags, adtv20_idr; ADD "## Levels logic" and "## Event log" sections.
                            # DO NOT touch security_id.
git add -A && git commit -m "[promote] ASII watchlist -> holding"
# Then, separately (thesis_hash needs the committed blob -- see H.5):
#   record the prediction-ledger row.  A promotion is the moment LEDGER-01 applies (D-27).
```

This mirrors §D's honest framing of GOV-04: name what is enforced, name what is merely documented,
and do not let the plan imply a guarantee the tooling does not provide.

---

### L.3 Does the §E.2 frontmatter handler work unchanged on `watchlist/*.md`?

**Yes, with no modification.** Question asked because STATE-05 nowhere mentions watchlist files,
yet the guarantee should obviously extend to them. Confirmed rather than assumed.

A realistic 19-key watchlist fixture (three bare-key nullables, a 95-character invalidator, a
quoted `reasons_not_buying`) was run through the *existing* `RuamelYAMLHandler` from §E.2 in a real
git repository. [VERIFIED: executed 2026-08-07, real `git diff --numstat`]

| Operation | `--numstat` | Notes |
|---|---:|---|
| No-op read → write | `(0, 0)` | byte-identical |
| `conviction: 3` → `4` | `(1, 1)` | |
| `fair_value:` (null) → `fair_value: 7200` | `(1, 1)` | the watchlist-specific workflow: research fills a null in over time |
| `status: WATCHLIST` → `REJECTED` **+ two new keys** | `(3, 1)` | 1 changed + 2 appended — the minimum possible |

The handler operates on the YAML block generically, so the smaller field set changes nothing. Three
watchlist-specific observations worth writing into the plan:

1. **Bare `fair_value:` loads as Python `None`**, not `''` and not the string `"null"`.
   `fair_value: Price | None = None` therefore accepts blueprint §5.2b's
   `fair_value: <null until researched>` shape directly, and the "every field the engine reads must
   be present and typed" hard rule (§5.2) is satisfied — the key is *present*, its value is
   *typed* as null. [VERIFIED]
2. **New keys append at the end of the mapping**, i.e. after the `invalidators` block sequence.
   This is *consistent* with blueprint §5.2/§5.2b, which both show the status-conditional block
   commented out at the bottom. Write it down as a convention — **status-conditional fields go
   last** — so a human editor does not insert them mid-block and produce a needlessly large diff.
3. `y.width = 4096` and the trailing-newline restoration are **just as load-bearing here**: the
   watchlist fixture's longest invalidator measured 95 characters, past ruamel's default 80. The
   `test_long_invalidator_does_not_reflow` guard from §E.5 must be duplicated for the watchlist
   fixture, with the same self-guarding `assert longest > 80`.

`read_position`/`write_position` are misnamed once they serve both directories. Rename to
`read_thesis_file` / `write_thesis_file` (or add aliases) — cosmetic, but it prevents a later agent
concluding the watchlist needs its own writer and cloning the handler. That clone is exactly how the
one-line-diff property gets lost.

---

### L.4 The `watchlist/` Pydantic model

Field list reproduced faithfully from CONTEXT.md D-27 and blueprint §5.2b, plus `model_version`
(decision L-b — remove it if the user declines).

```python
"""engine/schema/watchlist.py — STATE-09. Sibling of Position, not a reuse of it (D-27)."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

WatchPriority = Literal["HIGH", "MEDIUM", "LOW"]
Price = Annotated[float, Field(gt=0)]


class WatchlistBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # --- identity (identical to Position; survives promotion unchanged, D-25) ---
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID
    name: str
    sector: str

    # --- lifecycle ---
    date_added: dt.date                     # becomes first_covered on promotion
    last_reviewed: dt.date
    model_version: str                      # GOV-05 by analogy -- decision L-b

    # --- judgment ---
    conviction: Annotated[int, Field(ge=1, le=5)]
    horizon_days: Annotated[int, Field(ge=1)]
    watch_priority: WatchPriority
    reasons_not_buying: Annotated[str, Field(min_length=1)]
    invalidators: Annotated[list[str], Field(min_length=1)]   # STATE-03 applies here too (D-27)

    # --- valuation: legitimately null at add time, unlike a position (D-27) ---
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None

    @model_validator(mode="after")
    def _coherent_base(self) -> "WatchlistBase":
        if self.last_reviewed < self.date_added:
            raise ValueError("last_reviewed precedes date_added")
        if self.buy_zone and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.fv_updated and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value")
        if self.fv_method and self.fair_value is None:
            raise ValueError("fv_method set without fair_value")
        return self


class WatchlistActive(WatchlistBase):
    status: Literal["WATCHLIST"]


class WatchlistRejected(WatchlistBase):
    """Rejected names stay in watchlist/ -- the research is not lost (D-26)."""

    status: Literal["REJECTED"]
    rejected_date: dt.date
    rejection_reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent_rejected(self) -> "WatchlistRejected":
        if self.rejected_date < self.date_added:
            raise ValueError("rejected_date precedes date_added")
        return self


WatchlistEntry = Annotated[
    Union[WatchlistActive, WatchlistRejected], Field(discriminator="status")
]
WatchlistAdapter = TypeAdapter(WatchlistEntry)
WatchlistListAdapter = TypeAdapter(list[WatchlistEntry])
```

**On the nullable fields and the §5.2 `[HARD RULE]`.** The rule is *"any field the engine reads must
be present and typed"*. `fair_value: Price | None = None` satisfies it: `extra="forbid"` still
rejects unknown keys, the type is declared, and a *present-but-null* value is semantically distinct
from an *absent* one. The Pydantic default makes the key optional in the *input*, which is
deliberate — a fresh watchlist entry may omit `fair_value` entirely rather than writing a bare key.
If the planner wants the key to be mandatorily present even when null, the one-line change is
`fair_value: Price | None = Field(...)` (required, nullable). **Recommendation: keep the default.**
Blueprint §5.2b's own example writes the keys explicitly, so authored files will carry them; forcing
it would mostly punish a hand-written first draft. Either way, note that `fv_method`/`fv_updated`
without `fair_value` is already rejected by `_coherent_base`, which is the coherence risk that
actually matters.

**Measured: 19/19 cases behave correctly.** [VERIFIED: executed 2026-08-07]

| Case | Result |
|---|---|
| clean `WATCHLIST`, all three valuation fields null | pass |
| clean `WATCHLIST`, `fair_value`/`fv_method`/`fv_updated`/`buy_zone` filled | pass |
| clean `REJECTED` | pass |
| `REJECTED` missing `rejected_date` | reject `REJECTED.rejected_date[missing]` |
| `REJECTED` missing `rejection_reason` | reject `REJECTED.rejection_reason[missing]` |
| `REJECTED` with `rejection_reason: ""` | reject `[string_too_short]` |
| `WATCHLIST` carrying `rejected_date` | reject `WATCHLIST.rejected_date[extra_forbidden]` |
| `WATCHLIST` carrying `rejected_date: null` | reject `[extra_forbidden]` |
| `status: SOLD` (a `positions/` value) | reject `[union_tag_invalid]` |
| `status` absent | reject `[union_tag_not_found]` |
| missing `sector` | reject `[missing]` |
| `invalidators: []` | reject `[too_short]` |
| `watch_priority: URGENT` | reject `[literal_error]` |
| `conviction: 9` | reject `[less_than_equal]` |
| `watch_prioroty:` (typo) | reject `[extra_forbidden]` |
| `current_weight_pct` leaking in from the position schema | reject `[extra_forbidden]` |
| `fv_method` without `fair_value` | reject `[value_error]` |
| `buy_zone: [4900, 4600]` | reject `[value_error]` |
| `rejected_date` before `date_added` | reject `[value_error]` |

---

### L.5 Fixtures and the zero-entry trap (STATE-09 test design)

#### L.5.1 The off-by-one, verified

STATE-09 requires *zero entries*. Two ways to get this wrong, in opposite directions:

```python
>>> sorted(Path("watchlist").glob("*.md"))       # dir exists, holds only .gitkeep
[]
>>> sorted(Path("nonexistent").glob("*.md"))     # dir does not exist AT ALL
[]                                               # <- silently identical. This is the trap.
```

[VERIFIED: executed]. A glob-based validator passes **vacuously** when `watchlist/` is missing
entirely — which is precisely the STATE-09 failure it exists to catch. And the mirror-image error is
a `if not files: sys.exit(1)` "the watchlist can't be empty" guard, which fails a legitimately empty
directory on day one.

**Correct shape — hard-fail on a missing directory, no minimum on file count:**

```python
"""engine/checks/validate_watchlist.py — STATE-09."""
def main() -> int:
    d = Path("watchlist")
    if not d.is_dir():
        print("::error title=STATE-09::watchlist/ does not exist", file=sys.stderr)
        return 1                                   # the directory is the requirement
    files = sorted(d.glob("*.md"))                 # zero is legal and expected in Phase 1
    fails = []
    for f in files:
        post = read_thesis_file(f)
        try:
            entry = WatchlistAdapter.validate_python(dict(post.metadata))
        except ValidationError as e:
            fails.append(f"{f}: {e}")
            continue
        if entry.ticker != f.stem:
            fails.append(f"{f}: ticker {entry.ticker!r} does not match the filename")
    ...
    print(f"STATE-09 OK: watchlist/ present, {len(files)} entries validated.")
    return 1 if fails else 0
```

The `ticker == filename stem` assertion is cheap and worth having in **both** validators: the whole
promotion/tree check in §L.2 keys on the basename, so a file whose name and `ticker` disagree would
quietly defeat it.

#### L.5.2 Fixture matrix — one file per rejection mode, matching the §E.5 / VALIDATION.md pattern

`engine/tests/fixtures/`:

| Fixture | Purpose |
|---|---|
| `watchlist_valid.md` | clean `WATCHLIST`; nullables left bare; **must contain an invalidator >80 chars** (the `yaml.width` guard — self-asserted in the test, per §E.5) |
| `watchlist_valid_rejected.md` | clean `REJECTED` with `rejected_date` + `rejection_reason` |
| `watchlist_invalid_missing_field.md` | `sector` removed |
| `watchlist_invalid_rejected_no_date.md` | `status: REJECTED`, no `rejected_date` |
| `watchlist_invalid_rejected_no_reason.md` | `status: REJECTED`, no `rejection_reason` |
| `watchlist_invalid_active_has_rejected_date.md` | `status: WATCHLIST` carrying `rejected_date` — the forbidden-when-not-applicable edge |
| `watchlist_invalid_bad_priority.md` | `watch_priority: URGENT` |
| `watchlist_invalid_empty_invalidators.md` | `invalidators: []` (STATE-03 applies here too, D-27) |
| `watchlist_invalid_position_field.md` | `current_weight_pct` leaking in from the position schema |
| `watchlist_invalid_status_sold.md` | `status: SOLD` — cross-directory tag isolation |
| `position_valid_sold.md` | clean `SOLD` with all five STATE-11 fields, `current_weight_pct: 0.0` |
| `position_invalid_sold_no_reason.md` | `status: SOLD`, no `exit_reason` |
| `position_invalid_holding_has_exit_date.md` | `status: HOLDING` carrying `exit_date` — **the sharper edge** |
| `position_invalid_holding_exit_date_null.md` | `status: HOLDING` carrying `exit_date: null` — the case the `model_validator` design would have let through (§L.1.1) |
| `position_invalid_sold_nonzero_weight.md` | `status: SOLD` with `current_weight_pct: 4.1` |
| `position_invalid_bad_outcome.md` | `thesis_outcome: PARTIAL` |
| `position_invalid_legacy_status.md` | `status: WATCHING` — regression guard against the §E.3 enum (§L.1.4) |

#### L.5.3 The STATE-10 scratch-repo fixture

Same "real git, never mocked" pattern §E.5 and the `thesis_hash` tests already use — and here it is
not a style preference: the whole finding in §L.2.1 is about what git does and does not record, so a
mock would validate the mock.

```python
"""engine/tests/test_security_identity.py — STATE-10."""
WL = (Path(__file__).parent / "fixtures" / "watchlist_valid.md").read_text()


@pytest.fixture
def wl_repo(tmp_path: Path) -> Path:
    """A repo with watchlist/ASII.md committed. Extends the shared `scratch_repo` fixture."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    (tmp_path / ".gitattributes").write_text("* text=auto eol=lf\n*.md text eol=lf\n")
    (tmp_path / "watchlist").mkdir()
    (tmp_path / "positions").mkdir()
    (tmp_path / "positions" / ".gitkeep").touch()
    (tmp_path / "watchlist" / "ASII.md").write_text(WL, newline="\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "watchlist entry")
    return tmp_path


def _promote(repo: Path, *, new_security_id: str | None = None) -> None:
    _git(repo, "mv", "watchlist/ASII.md", "positions/ASII.md")
    p = repo / "positions" / "ASII.md"
    text = (p.read_text()
            .replace("status: WATCHLIST", "status: HOLDING")
            .replace("date_added:", "first_covered:"))
    if new_security_id:
        text = re.sub(r"^security_id: .*$", f"security_id: {new_security_id}", text, flags=re.M)
    p.write_text(text, newline="\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "[promote] ASII watchlist -> holding")


def test_promotion_preserving_security_id_passes(wl_repo, monkeypatch):
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo)
    assert check_tree() == []
    assert check_first_appearance() == []


def test_promotion_regenerating_security_id_fails(wl_repo, monkeypatch):
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo, new_security_id="99999999-0000-4000-8000-000000000000")
    fails = check_first_appearance()
    assert len(fails) == 1 and "security_id changed" in fails[0]


def test_copy_without_delete_fails(wl_repo, monkeypatch):
    """The real 'copy' failure mode -- and the only one git can see."""
    monkeypatch.chdir(wl_repo)
    shutil.copy(wl_repo / "watchlist/ASII.md", wl_repo / "positions/ASII.md")
    _git(wl_repo, "add", "-A"); _git(wl_repo, "commit", "-qm", "copy")
    fails = check_tree()
    assert any("appears in 2 files" in f for f in fails)
    assert any("exists in both directories" in f for f in fails)


def test_promotion_split_across_two_commits_with_fresh_id_fails(wl_repo, monkeypatch):
    """A diff-range check keyed on github.event.before would miss this across two pushes."""
    monkeypatch.chdir(wl_repo)
    _git(wl_repo, "rm", "-q", "watchlist/ASII.md")
    _git(wl_repo, "commit", "-qm", "drop from watchlist")
    (wl_repo / "positions" / "ASII.md").write_text(
        WL.replace("status: WATCHLIST", "status: HOLDING")
          .replace("date_added:", "first_covered:")
          .replace(ORIGINAL_ID, "99999999-0000-4000-8000-000000000000"), newline="\n")
    _git(wl_repo, "add", "-A"); _git(wl_repo, "commit", "-qm", "re-add with a fresh id")
    assert check_first_appearance() != []


def test_heavy_rewrite_still_checked(wl_repo, monkeypatch):
    """Regression guard for L.2.1: rename detection dies here (R018); the check must not."""
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo)
    p = wl_repo / "positions" / "ASII.md"
    p.write_text(p.read_text() + "\n".join(f"- research line {i}" for i in range(60)))
    _git(wl_repo, "add", "-A"); _git(wl_repo, "commit", "-qm", "expand body")
    raw = _git(wl_repo, "diff", "--raw", "-M", "HEAD~2", "HEAD")
    assert "R0" not in raw or "R018" in raw, "fixture no longer exercises the detection failure"
    assert check_first_appearance() == []
```

The assertion in `test_heavy_rewrite_still_checked` is deliberately the same *self-guarding* shape as
`test_long_invalidator_does_not_reflow` (§E.5): if someone shrinks the fixture and rename detection
starts firing again, the test says so rather than quietly passing for the wrong reason.

---

### L.6 What is NOT new — reuse verbatim

The planner should treat the following as **settled and unchanged by this delta**. Nothing in
§L contradicts any of it; a watchlist file is a markdown file with YAML frontmatter in a tracked
directory, and every mechanism below is path-agnostic.

| § | Topic | Status under the delta |
|---|---|---|
| **A** | GOV-01 repo visibility (`on: public`, cron assertion, no preventive control, no remote yet) | **Unchanged.** Nothing about directories touches visibility. |
| **B** | GOV-02 hygiene — `git ls-tree -r -l` whole-tree scan, D-22 denylist, `.gitattributes` LF-first ordering | **Unchanged, and needs no new logic.** The scan is suffix-based and path-agnostic, so `watchlist/*.md` is covered the moment it exists. Verified: `PurePosixPath("watchlist/.gitkeep").suffix == ''`, so a `.gitkeep` passes the denylist untouched. Only the STATE-01 layout test changes (§L.7). |
| **C** | GOV-03 gitleaks — CLI over the action, `.gitleaks.toml` allowlist over a baseline | **Unchanged**, with one one-word edit: the `security_id` allowlist rule's `paths` regex is `^positions/.*\.md$` and must become `^(positions\|watchlist)/.*\.md$`, or watchlist UUIDs will trip the same false positive §C.4 anticipates. |
| **D** | GOV-04 branch protection, Free-plan two-layer fallback, `pre-push` hook, `github.event.forced` | **Unchanged.** |
| **E.1, E.2** | The measured PyYAML-vs-ruamel result and the `RuamelYAMLHandler` (incl. `width=4096`, the trailing-newline fix, comment destruction, the global-registry warning) | **Unchanged and re-confirmed on a watchlist fixture** — §L.3. Reuse the module as written; rename the two public functions only. |
| **E.3** | The `Position` field list, types, `extra="forbid"`, `frozen=True`, the coherence validator | **Field list unchanged.** Only the `Status` literal and the class structure change — §L.1.3/§L.1.4. |
| **E.4** | The three documented deviations (`horizon_days` over `horizon`, nullable `adtv20_idr`, `position_cap_pct` semantics) | **Unchanged.** All three carry into `PositionBase` verbatim. |
| **E.5** | The STATE-05 test design, incl. the self-guarding `>80 char` assertion and the PyYAML meta-test | **Unchanged; duplicate it for the watchlist fixture.** |
| **F** | STATE-07 append-only event log — order-preserving-subsequence check, `Allow-event-log-rewrite:` trailer, the three push edge cases | **Unchanged, and correctly scoped as-is.** Its `git diff … -- positions/` path filter is already right: D-27 says watchlist files have **no event log**. Do *not* widen it. Worth one negative test that a `watchlist/*.md` file containing an `## Event log` section is rejected by the watchlist validator, since the AI will be tempted to add one. |
| **G** | `ledger/predictions.jsonl`, the JSONL-over-YAML/CSV argument, the Postgres hand-off, `PredictionRow` | **Unchanged.** D-27 is explicit that a watchlist entry gets **no** ledger row; a row is created only on transition to `HOLDING`. `PredictionRow.security_id` already ties a row to the security rather than the path, so a promotion needs no ledger migration — the field was chosen for exactly this. |
| **H** | `thesis_hash` = git blob SHA, CRLF divergence, the two-commit ordering, the backdating honesty fields | **Unchanged, and D-25's `git mv` rationale depends on it.** Note for the planner: a promotion changes the file's *content*, so it produces a new blob and a new `thesis_hash` — which is correct per §H.2 ("a new decision produces a new blob"), and is why the promotion commit and the ledger-row commit are still two commits (§H.5). |
| **I** | The three verified `ref_price` closes, the raw-vs-adjusted argument, the yfinance gotchas, the user sanity-check | **Unchanged.** BBCA/BBRI/CBDK are all `status: HOLDING`; no watchlist entry exists to price. |
| **J.2, J.3** | `pyproject.toml`, the six-job CI shape, the Actions-minutes estimate | **Unchanged.** The new checks fold into the existing `schema` and `event-log` jobs; no new job, no material minutes change. |
| **K** | The nine ordering constraints, the blocking user inputs, the non-obvious risks | **Unchanged, plus one ordering item** — the `watchlist/` schema and its fixtures must land before, or alongside, the `positions/` schema, because both are now discriminated unions and the base-class validator pattern is shared. |
| **Don't Hand-Roll / Pitfalls 1–8 / State of the Art / Security Domain** | — | **Unchanged.** Add Pitfall 9 and Pitfall 10 (§L.8). |

**Net: the delta touches five files' worth of plan** — `engine/schema/position.py` (restructure),
`engine/schema/watchlist.py` (new), `engine/checks/validate_watchlist.py` (new),
`engine/checks/security_identity.py` (new, subsumes `security_id_stable.py`), and the scaffold
(§L.7). Everything else in Phase 1 is unaffected.

---

### L.7 Repo-layout scaffold delta (Wave 0 / STATE-01)

Changes to the §J.1 tree. **Only these lines change.**

```
 idx-research/
 ├── universe/
-│   ├── watchlist.yml          # REMOVED -- superseded by watchlist/*.md (blueprint §4, 2026-08-07)
 │   ├── candidates.yml
 │   └── excluded.yml
 ├── positions/                 # ever-held: status HOLDING | SOLD
 │   ├── BBCA.md  BBRI.md  CBDK.md
+├── watchlist/                 # NEW -- never-bought: status WATCHLIST | REJECTED
+│   └── .gitkeep               # zero entries in Phase 1 (D-28); git cannot track an empty dir
 ├── engine/
 │   ├── schema/
 │   │   ├── position.py        # RESTRUCTURED -- HOLDING|SOLD discriminated union
+│   │   ├── watchlist.py       # NEW -- WATCHLIST|REJECTED discriminated union
 │   │   └── prediction.py
 │   └── checks/
 │       ├── validate_positions.py
+│       ├── validate_watchlist.py    # NEW -- STATE-09
-│       ├── security_id_stable.py    # SUPERSEDED by security_identity.py
+│       ├── security_identity.py     # NEW -- STATE-08 + STATE-10 (§L.2.3)
 │       └── event_log.py             # unchanged: positions/ only, correctly
```

Point-by-point against the question asked:

- **`universe/watchlist.yml` is removed from the scaffold plan.** Blueprint §4 (read 2026-08-07)
  now lists only `candidates.yml` and `excluded.yml` under `universe/`. §J.1 above still shows
  `watchlist.yml # PHASE 1 — the three holdings` — that line is **superseded; do not create the
  file.** The three holdings are enumerated by `positions/*.md` itself; a second list would be a
  dual-write, which CLAUDE.md forbids outright.
- **`watchlist/.gitkeep` is required.** Git cannot track an empty directory, and STATE-09 requires
  the directory to *exist*. Verified that `.gitkeep` has an empty `PurePosixPath.suffix`, so
  `repo_hygiene.py`'s denylist ignores it with no change. `positions/` needs no `.gitkeep` (it gets
  three real files in this phase).
- **GOV-02 needs no `watchlist/` fixture and no new test-matrix row.** `repo_hygiene.py` scans
  `git ls-tree -r -l HEAD` over the whole tree and keys on the suffix alone — it has no
  per-directory logic to extend. Adding a `watchlist/notes.csv` case would test the same code path
  as the existing `.csv` case. **Skip it.**
- **STATE-01's `test_repo_layout` must change:** add `watchlist/` to the expected-directory list and
  **remove** `universe/watchlist.yml` from the expected-file list. If the planner keeps a
  "no unexpected files" side of that test, `watchlist/.gitkeep` must be whitelisted.
- **`.gitleaks.toml`:** widen the `security_id` allowlist path regex to cover both directories
  (§L.6 row C).
- **Ordering:** `watchlist/` and its `.gitkeep` belong in the **same commit as the rest of the §4
  scaffold** (§K.1 item 2's `.gitattributes`-first rule is unaffected — a `.gitkeep` is empty).

---

### L.8 Two pitfalls to add

#### Pitfall 9: Building the promotion check on git's rename detection
**What goes wrong:** the check uses `git diff --find-renames` or `git log --follow`, passes every
test on a small synthetic fixture, and then silently stops firing on the first real promotion where
the author also writes a proper `## Levels logic` section.
**Why it happens:** rename detection is a diff-time similarity heuristic with a 50% default
threshold, not a stored fact. A promotion is the single moment a thesis file grows the most.
**Measured:** a realistic promotion scores **R055** — five points of margin. A promotion with a body
rewrite scores **R018** and does not register as a rename even at `-M20%` with
`--find-copies-harder`.
**How to avoid:** match on `security_id` content, with `--no-renames` where a diff is used at all.
Keep `test_heavy_rewrite_still_checked` (§L.5.3), which asserts the fixture *still* defeats rename
detection, so the guard cannot be quietly disarmed.
**Warning signs:** a check that passes on every commit and has never once been observed failing.

#### Pitfall 10: A watchlist validator that passes because the directory is missing
**What goes wrong:** `Path("watchlist").glob("*.md")` returns `[]` for both an empty directory and a
directory that does not exist. CI is green, STATE-09 is marked done, and `watchlist/` was never
created.
**Why it happens:** `Path.glob` does not raise on a missing parent; and the natural guard against it
— `if not files: fail` — breaks D-28's explicit "zero entries required".
**How to avoid:** `if not d.is_dir(): fail` as a *separate* assertion from the per-file loop, with
**no** minimum on file count. Two tests, opposite directions:
`test_passes_on_empty_watchlist_dir` and `test_fails_when_watchlist_dir_missing`.
**Warning signs:** the STATE-09 check has never been observed failing.

---

### L.9 Assumptions added by this delta

| # | Claim | Section | Risk if wrong |
|---|-------|---------|---------------|
| A10 | `model_version` belongs on `watchlist/*.md` (GOV-05 by analogy) | L.1.5 (L-b) | LOW — one field, additive. **It is beyond D-27's enumerated list; confirm with the user rather than shipping silently.** |
| A11 | A `SOLD` position keeps `rating`/`conviction` at their last values and sets `current_weight_pct: 0.0` | L.1.5 (L-a) | MEDIUM — if the user wants `rating: SELL` on exit instead, the `_coherent_sold` validator and the Phase 6 grader's join both change. One question resolves it. |
| A12 | `analyst_coverage`, `thesis_status`, `flags`, `position_cap_pct`, `adtv20_idr` are deliberately absent from the watchlist schema | L.1.5 | LOW — follows D-27 literally; adding one later is a schema-plus-fixture edit, not a migration. |
| A13 | The rename-detection thresholds measured on git 2.39.5 (Apple Git-154) hold on `ubuntu-latest`'s git in CI | L.2.1 | **NONE for the recommendation** — the finding is used only as an argument *against* depending on rename detection. If CI's git were more generous it would not make the heuristic safe. |
| A14 | A promotion split across two separate *pushes* is caught by `check_first_appearance` | L.2.2 | LOW — **verified** in a scratch repo. Stated as an assumption only because it depends on `fetch-depth: 0` actually being set in the job that runs it. |

---

### L.10 Answers, condensed for the planner

| Question | Answer |
|---|---|
| Which conditional-validation pattern? | **`Literal`-discriminated union.** Code in §L.1.3 (`positions/`) and §L.4 (`watchlist/`). Not `model_validator` — it lets `exit_date: null` through on a `HOLDING`. |
| Does the ruamel handler work on watchlist files? | **Yes, unmodified.** `(0,0)` no-op, `(1,1)` one-field change, measured. §L.3. |
| How do you verify `security_id` continuity across a promotion? | Whole-tree uniqueness + first-appearance history comparison. Module in §L.2.3, verified against seven scenarios. |
| Is copy-then-delete detectable? | **`git mv` and `cp`+`rm` are byte-identical commits — no.** But copy-*without*-delete is, and a regenerated `security_id` is. Those are the failures that matter. §L.2.1. |
| Would default rename detection even fire? | **Marginally — `R055` on a realistic promotion, `R018` (dead) on a promotion with a body rewrite.** Do not build on it. §L.2.1. |
| Do the nullable watchlist fields break the §5.2 hard rule? | No. Present-and-typed-as-null satisfies it; bare `fair_value:` loads as `None`. §L.4. |
| Does the validator choke on zero watchlist files? | Not if written per §L.5.1. The real trap is the opposite: it passes vacuously when the directory is *missing*. Pitfall 10. |
| What changes in the Wave 0 scaffold? | Add `watchlist/` + `.gitkeep`; **delete `universe/watchlist.yml` from the plan**; two new schema modules, two new check modules; STATE-01 layout test updated. GOV-02 needs nothing. §L.7. |
| Is Phase 5's `status == HOLDING` filter possible? | Yes, and better than a string compare: `isinstance(p, PositionHolding)`, type-checked by mypy. Phase 1's job is only to make `status` a real typed discriminator, which the union does. |

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Content hashing of a thesis file | A custom `sha256(normalised_text)` scheme | `git rev-parse HEAD:<path>` — the git blob SHA | Blueprint §5.1 already specifies it. Git is a content-addressed store; a parallel scheme means two truths, and yours would need its own normalisation rules, its own storage, and its own bugs. |
| YAML round-tripping | Manual string surgery on the frontmatter block, or `yaml.safe_dump` with `sort_keys=False` | `ruamel.yaml` `YAML(typ='rt')` behind `frontmatter_io.py` | `sort_keys=False` fixes *one* of PyYAML's four diff-destroying behaviours. Measured: still expands flow sequences, strips quotes, reflows long scalars. |
| Frontmatter parsing | A regex over `^---$` fences | `python-frontmatter` (locked by CLAUDE.md) | Handles `---` inside body content, encoding, and the empty-frontmatter case. |
| Secret detection | A regex list of key prefixes | `gitleaks` v8.30.1 | ~200 maintained provider rules plus entropy heuristics, updated as providers change key formats. Your list will be stale within a month. |
| Large-file / extension gate | Walking the filesystem with `os.walk` | `git ls-tree -r -l HEAD` | Only tracked content matters. `os.walk` would flag `.venv/`, build artifacts, and anything gitignored — and would miss a file that is tracked but deleted from the working tree. |
| "Is this an append?" | Line-count comparison, or diff parsing | Order-preserving-subsequence test over parsed rows | Line counts miss an in-place edit. Diff parsing re-implements what `git show` + a 3-line predicate already do. |
| Prediction row validation | Hand-written `if` checks per field | The same Pydantic pattern as the position schema | One validation vocabulary across frontmatter, ledger, and (Phase 8) MCP tool I/O — exactly the reason CLAUDE.md picked Pydantic. |
| Historical price lookup | Scraping IDX now | `yfinance` for three dates, as a throwaway script | IDX is Cloudflare-gated and its access story is *Phase 2's entire purpose*. Pulling that forward for three numbers would front-load the project's highest-risk engineering problem for no benefit. |
| Repo-visibility polling | A custom bot or external monitor | `on: public` + a daily cron in Actions | GitHub emits the event natively, with seconds of latency and zero infrastructure. |

**Key insight:** almost every "custom solution" temptation in this phase is a request to reimplement something git already does. Git is the state store, the content-addressed hash provider, the diff engine, and the history oracle. Phase 1's job is to *lean on* that, not to build beside it.

---

## Common Pitfalls

### Pitfall 1: Concluding "GitHub can't do X" from an absent doc page
**What goes wrong:** I searched for a per-repo "lock visibility" setting and found none, and asserted no preventive control exists.
**Why it happens:** Negative claims about a platform's feature set cannot be proven by absence of search results.
**How to avoid:** I verified positively that (a) the `public` *event* exists as a workflow trigger, (b) `administration` is *not* in the enumerated `permissions:` scope list, and (c) rulesets/branch protection are plan-gated. Those three positive facts jointly imply the negative. **Confidence: MEDIUM-HIGH, not HIGH** — if the planner finds a preventive control I missed, that changes §A materially and for the better.

### Pitfall 2: `yaml.width` defaults to 80 and silently reflows long strings
**What goes wrong:** The one-line-diff property holds for `conviction: 3` and breaks for a 96-character invalidator. Measured: 1 line vs 5.
**Why it happens:** ruamel's default is a typographic convention, not a data-integrity setting; nothing warns you.
**How to avoid:** `y.width = 4096`, plus `test_long_invalidator_does_not_reflow` which asserts the fixture actually contains a >80-char string so the test cannot be quietly disarmed.
**Warning signs:** a diff that touches an `invalidators` entry you did not edit.

### Pitfall 3: `frontmatter.dumps()` strips the trailing newline
**What goes wrong:** Every write produces `\ No newline at end of file` and inflates a 1-line change to 2 lines. Measured.
**Why it happens:** `dumps()` is designed to return a string, not a file's contents; the caller is expected to own the newline.
**How to avoid:** the explicit `if not text.endswith("\n")` in `write_position`, plus the `end-of-file-fixer` pre-commit hook as a second net.
**Warning signs:** `git diff` showing the last body line as changed when you edited only frontmatter.

### Pitfall 4: `git hash-object` diverging from the committed blob
**What goes wrong:** `thesis_hash` computed on one machine does not match the blob on another.
**Why it happens:** `hash-object` does not apply `.gitattributes` filters by default; line-ending normalisation differs by platform. Measured: LF `91026eec…` vs CRLF `341239f1…` for identical logical content.
**How to avoid:** commit `.gitattributes` first; compute the hash with `git rev-parse HEAD:<path>` from the committed object.
**Warning signs:** a `thesis_hash` that `git cat-file -p` cannot resolve.

### Pitfall 5: Treating "falsifiable invalidator" as a machine-checkable property
**What goes wrong:** The Pydantic schema enforces `min_length=1` on `invalidators`, CI goes green, and the team believes STATE-03 is satisfied — while an invalidator reads "if the story changes".
**Why it happens:** schema validation checks shape, not semantics.
**How to avoid:** STATE-03 is a **human review gate**, not a CI gate. The Phase 1 verification step must include reading each invalidator and asking: *what specific number, in what specific filing, on what date, would settle this?* D-04 already applied this reasoning once (it correctly rejected "chart shows a downtrend" as an invalidator). A weak *lint* is possible — reject invalidators shorter than ~20 characters or lacking any digit — but do not mistake it for the real check.

### Pitfall 6: Documenting the grandfathered breaches as an omission rather than a decision
**What goes wrong:** `IPS.md` says "BBRI 42.2% exceeds the 30% cap — grandfathered" with no reasoning, and reads six months later as an unresolved problem.
**Why it happens:** POL-02 asks for "a documented path back inside the limit", and D-10's path is deliberately *"freeze only, open-ended"* — which superficially looks like no path at all.
**How to avoid:** CONTEXT.md's Specific Ideas section is explicit: the user chose this. Write the *reasoning* — why a forced trim was rejected, what the freeze actually forbids (no new purchases in BBCA, BBRI, or anything deepening the Financials breach), the date it was set (2026-08-06), and the condition that closes it (weight back under cap, by growth of the rest of the book or by an exit driven by a real trigger).

### Pitfall 7: Regenerating `security_id`
**What goes wrong:** A rewrite of a position file generates a fresh UUID v4, orphaning every prediction row that referenced the old one.
**Why it happens:** UUID v4 is random; "regenerate it" is a one-line temptation during any refactor.
**How to avoid:** state in `policy/` that `security_id` is generated exactly once at `first_covered` and is immutable. Consider a CI check that `security_id` never changes for an existing file — same `git show <before>` pattern as §F, ~10 lines. Recommended.

### Pitfall 8: Assuming CI blocks the push
**What goes wrong:** The plan is written as "CI rejects the commit", the user pushes a `.pdf` directly to `main`, CI goes red, and the `.pdf` is in history.
**Why it happens:** "required status checks" and "CI runs on push" get conflated. Actions run *after* the ref moves.
**How to avoid:** `pre-commit install` is a **required setup step**, not optional developer hygiene, and belongs in the phase's acceptance criteria — not just the README. On GitHub Free it is the only preventive layer that exists.

### Pitfall 9 & Pitfall 10
*(added 2026-08-07 by the watchlist delta — full text in §L.8)*
- **Pitfall 9: building the STATE-10 promotion check on git's rename detection.** Measured `R055` on a realistic promotion (5 points of margin over the 50% default) and `R018` — undetected — once the body is rewritten. Use content-based `security_id` matching.
- **Pitfall 10: a watchlist validator that passes because the directory is missing.** `Path.glob` returns `[]` for both an empty and a nonexistent directory. Assert `is_dir()` separately, with no minimum on file count.

---

## Code Examples

All examples in this document were executed against the real libraries during this session, except where marked `[ASSUMED]`. The verified ones:

- §E.2 `RuamelYAMLHandler` — measured 1-line diff, 0-line no-op round trip
- §E.3 `Position` model — validated real ruamel-loaded metadata; rejected `conviction: 9`
- §B.2 `git ls-tree -r -l` parsing — output format confirmed against a repo with a 1.5 MB binary
- §H.3 blob-SHA equivalence and CRLF divergence — three independent computations agreed
- §I.4 yfinance lookup — returned the three closes in the table

Everything else (workflow YAML, `gh api` payloads, the pre-push hook) follows documented behaviour but was not executed, because doing so would require creating the remote — which is Phase 1's own first task, not research.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Classic branch protection UI | Repository rulesets | GA 2023; still **Team/Enterprise for private repos** in 2026 | Do not plan around rulesets on a personal account |
| GitHub Advanced Security (single SKU) | Split into **GitHub Secret Protection** + Code Security, per active committer | 2025 | Secret scanning on a private repo is now a discrete ~$19/seat line item — confirms gitleaks |
| `gitleaks detect --source .` | `gitleaks git .` / `gitleaks dir .` | v8.19+ | Older tutorials use the deprecated form |
| `gitleaks-action` MIT | Proprietary EULA from v2.0.0; free for personal accounts, keyed for orgs | v2.0.0 | Prefer the MIT CLI |
| `actions/checkout@v4` | `@v7.0.1` (2026-07-20) | 2026 | Pin current |
| `actions/setup-python` + pip | `astral-sh/setup-uv@v9` | 2025–26 | Matches CLAUDE.md's `uv` lock-in; faster, cached |
| `ruamel.yaml` 0.17 API (`ruamel.yaml.safe_load`) | `YAML(typ=...)` object API only | 0.18 removed the module-level functions | 0.19.1 is current; module-level `load`/`safe_load` are gone |
| pandas-era `yfinance.download` | `yf.Ticker(...).history(auto_adjust=False)` | `auto_adjust` default flipped to `True` in yfinance 0.2.51+ | **Must pass `auto_adjust=False` explicitly** or you get adjusted prices in the `Close` column and store the wrong `ref_price` |

**Deprecated / outdated for this phase:**
- `pyyaml` for anything touching `positions/*.md` — measured 49-line diff
- `--baseline-path` as the default gitleaks pattern — suppresses by finding, not by rule
- GitHub's `set-output` / `::set-env` workflow commands — long removed; use `$GITHUB_OUTPUT`

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | gitleaks release asset is named `gitleaks_8.30.1_linux_x64.tar.gz` | §C.3 | LOW — the download step 404s and the job fails loudly. Resolve with one `gh release view` at execution. |
| A2 | `GITHUB_TOKEN` with default permissions can read `.private` via `gh api repos/{owner}/{repo}` | §A.2 | LOW — if wrong, GOV-01's scheduled check fails visibly on the first run and needs a token with `metadata: read`. |
| A3 | `gh api -X PUT .../branches/main/protection` returns 403 with an upgrade message on GitHub Free | §D.3 | LOW — the plan probe still works (any non-2xx means "unavailable"); only the error string is assumed. |
| A4 | No preventive per-repo visibility lock exists on a personal account | §A.1 | MEDIUM — if one exists, GOV-01 becomes genuinely preventive rather than detective, which would be strictly better. Worth one targeted check during execution. |
| A5 | TruffleHog's live-verification behaviour makes it a worse fit than gitleaks here | Alternatives | LOW — tool-selection preference; gitleaks is independently justified by license, pinning, and CI/local parity. |
| A6 | The 60-day scheduled-workflow auto-disable applies to private repos, not just public | §A.2 | LOW — mitigated from Phase 6 by daily commits; worst case the cron silently stops and the `public` event still fires. |
| A7 | BBRI has no rights issue between 2026-06-10 and 2026-08-06 | §I.5 | **MEDIUM-HIGH** — yfinance is structurally blind to HMETD, and one search result was ambiguous (probably the 2021 event). A rights issue in the window would make the raw close a misleading `ref_price`. **User confirmation required.** |
| A8 | `analyst_coverage` values BROAD/BROAD/THIN for BBCA/BBRI/CBDK | §Phase Requirements | LOW — a judgment call, cheap to correct, but it is the user's judgment to make. |
| A9 | The user's `first_covered` dates are decision dates, not purchase dates | §I.5 | MEDIUM — if they are purchase dates and the decision preceded them, `ref_price` and `made_at` both shift. One question resolves it. |
| A10–A14 | *(added 2026-08-07 by the watchlist delta)* — see **§L.9** for the full table: `model_version` on watchlist files, `SOLD` retaining `rating`/`conviction`, the deliberately-omitted watchlist fields, git rename thresholds, and the split-push case | §L.9 | **A11 is MEDIUM and needs one user question.** The rest are LOW. |

---

## Open Questions (RESOLVED 2026-08-06)

> All six were closed in `01-CONTEXT.md` during `/gsd-discuss-phase`. The questions and their
> reasoning are kept verbatim — the reasoning is still the justification for the answer.

1. **Is the GitHub account Free or Pro?**
   - Known: both authenticated tokens lack `user` scope, so `gh api user --jq .plan` returns `null`. Free private repos have no branch protection and no rulesets.
   - Unclear: the actual tier.
   - Recommendation: plan for Free (two-layer hooks + CI detection); add an explicit confirmation task; if Pro, apply §D.3 and upgrade criterion 1's wording from "detected" to "enforced".
   - **RESOLVED:** see CONTEXT.md D-21 — plan for GitHub Free, probe the branch-protection API at runtime; 403 → criterion reads "detected", 200 → "enforced". Both outcomes pass. Implemented as plan 01-07 task 3.

2. **Which account owns the repository?**
   - Known: `vegant-enzy` is the active gh account; `Vegant12` is the git commit identity; no remote exists.
   - Recommendation: ask before running `gh repo create`. This is task zero and getting it wrong is annoying to unwind.
   - **RESOLVED:** see CONTEXT.md D-20 — owner is `Vegant12`, repo `Vegant12/idx-research`, private, targeted explicitly rather than via the active `gh` account. Implemented as plan 01-01.

3. **`horizon` string vs `horizon_days` int (§E.4 #1).**
   - Known: §5.2 shows `horizon: 12-24m`; §5.1 requires `horizon_days INT`.
   - Recommendation: `horizon_days` authoritative (365 per D-06), `horizon_label` optional. Record as a documented deviation from §5.2 so Phase 5 and Phase 8 inherit it rather than re-deriving.
   - **RESOLVED:** see CONTEXT.md D-23a — `horizon_days` (int, default 365) is authoritative over §5.2's `horizon` string; `horizon_label` optional; recorded as a documented deviation in `policy/report-conventions.md` (plan 01-03 task 2) so Phases 5 and 8 inherit it.

4. **Extended forbidden-extension denylist — accept or reject?**
   - Known: the requirement names `.csv`/`.pdf`/`.png`/`.parquet`. `.xlsx`, `.zip`, and other image formats carry identical risk.
   - Recommendation: propose the extension, let the user accept or trim. Cheap now, awkward later.
   - **RESOLVED:** see CONTEXT.md D-22 — extension accepted in full. Denylist is `.csv .pdf .png .parquet` plus `.xlsx .xls .zip .jpg .jpeg .gif .webp .db .sqlite`. Implemented as plan 01-02 with a dedicated negative test.

5. **Does GOV-05's `model_version` belong on reports in Phase 1?**
   - Known: `reports/` is Phase 6's deliverable; GOV-05 says "every report *and* position file".
   - Recommendation: position files carry the field in Phase 1; the *report header convention* is written into `policy/` in Phase 1 and implemented in Phase 6. Otherwise GOV-05 is unclosable in this phase, which would be a false failure.
   - **RESOLVED:** see CONTEXT.md D-23b — the split is accepted. Position files carry `model_version` in Phase 1 (plan 01-04 schema, plan 01-08 files); the report-header convention is written to `policy/report-conventions.md` in Phase 1 (plan 01-03) and implemented in Phase 6.

6. **Should `security_id` immutability be CI-enforced?**
   - Known: D-18 makes it a stable key; nothing currently prevents regeneration.
   - Recommendation: yes — ~10 lines, same `git show <before>` pattern as §F. Low cost, and the failure it prevents (orphaned ledger rows) is silent.
   - **RESOLVED:** see CONTEXT.md D-23c — yes, CI-enforced. `engine/checks/security_id_stable.py` (plan 01-05) fails the build if an existing file's `security_id` changes; wired into `ci.yml`'s `event-log` job (plan 01-07).

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `git` | Everything | ✓ | 2.39.5 (Apple Git-154) | — |
| `uv` | Python env, CI | ✓ | 0.12.1 (2026-07-31) | — |
| Python 3.13 | Engine, schema validation | ✓ via uv | 3.13.9 fetched automatically | System Python is **3.14.0** — CLAUDE.md warns against it; pin with `.python-version` |
| `gh` CLI | Repo creation, GOV-01 verification, branch protection | ✓ | 2.92.0, authenticated (2 accounts) | — |
| GitHub remote | Everything | ✗ **does not exist** | — | **None — this is Phase 1 task zero** |
| GitHub Actions (private, free) | GOV-01/02/03, STATE-04/07 | ✓ (assumed) | 2,000 min/mo | — |
| Branch protection / rulesets | GOV-04 | **✗ on Free** | — | Local `pre-push` hook + `github.event.forced` CI detector; or GitHub Pro $4/mo |
| Native secret scanning | GOV-03 | **✗ on private+Free/Pro** | — | gitleaks v8.30.1 (MIT) |
| `pre-commit` | Local preventive gate | ✗ not installed | — | `uv tool install pre-commit` |
| `gitleaks` (local) | Pre-commit hook | ✗ not installed | — | `brew install gitleaks`; CI downloads the pinned binary |
| Network → PyPI, GitHub, Yahoo | Deps, CI, ref_price | ✓ | — | — |
| `yfinance` | `ref_price` lookup (throwaway) | ✓ installable | 1.5.2 | Manual lookup from a broker statement or IDX website |

**Missing dependencies with no fallback:**
- **The GitHub remote.** Must be created, private, under the confirmed account, before anything else.

**Missing dependencies with fallback:**
- Branch protection → local hook + CI detection (§D.4), or a $4/mo plan upgrade
- Native secret scanning → gitleaks
- `pre-commit`, `gitleaks` locally → one install command each, part of the phase's setup task

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | `pytest` 9.1.1 |
| Config file | **none yet — Wave 0.** Will live in `pyproject.toml` `[tool.pytest.ini_options]`, `testpaths = ["engine/tests"]` |
| Quick run command | `uv run pytest -q` |
| Full suite command | `uv run pytest -q && uv run python -m engine.checks.repo_hygiene && uv run python -m engine.checks.validate_positions && uv run python -m engine.checks.validate_ledger` |
| CI equivalent | The six jobs in `.github/workflows/ci.yml` (§J.3) |

Everything is greenfield: there is no test infrastructure, no `pyproject.toml`, no CI. All of it is Wave 0.

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| GOV-01 | Workflow fails when `.private != true` | unit (logic) + manual (live) | `uv run pytest engine/tests/test_visibility_assert.py -x` | ❌ Wave 0 |
| GOV-01 | `on: public` trigger present on the default branch | static | `grep -q '^\s*public:' .github/workflows/repo-visibility.yml` | ❌ Wave 0 |
| GOV-02 | Tracked `.csv` is rejected | **negative** unit | `uv run pytest engine/tests/test_repo_hygiene.py::test_rejects_csv -x` | ❌ Wave 0 |
| GOV-02 | Tracked `.pdf` is rejected | **negative** unit | `…::test_rejects_pdf -x` | ❌ Wave 0 |
| GOV-02 | Tracked `.png` is rejected | **negative** unit | `…::test_rejects_png -x` | ❌ Wave 0 |
| GOV-02 | Tracked `.parquet` is rejected | **negative** unit | `…::test_rejects_parquet -x` | ❌ Wave 0 |
| GOV-02 | Blob >1 MiB is rejected | **negative** unit | `…::test_rejects_oversize_blob -x` | ❌ Wave 0 |
| GOV-02 | 1,048,576-byte blob passes; 1,048,577 fails | **boundary** unit | `…::test_size_boundary -x` | ❌ Wave 0 |
| GOV-02 | A clean tree passes | positive unit | `…::test_accepts_clean_tree -x` | ❌ Wave 0 |
| GOV-03 | A planted fake AWS key fails the scan | **negative** integration | `engine/tests/test_gitleaks.sh` (skipped if gitleaks absent) | ❌ Wave 0 |
| GOV-03 | The real repo history scans clean | integration | `gitleaks git . --no-banner --redact --exit-code 1` | ❌ Wave 0 |
| GOV-04 | `github.event.forced` job condition present | static | `grep -q 'github.event.forced' .github/workflows/ci.yml` | ❌ Wave 0 |
| GOV-04 | `pre-push` hook rejects a non-fast-forward to main | integration | `uv run pytest engine/tests/test_no_force_push.py -x` (scratch repo + scratch bare remote) | ❌ Wave 0 |
| GOV-04 | Branch protection state matches, **or** plan is Free and this is documented | manual + static | `gh api repos/$OWNER/$REPO/branches/main/protection --jq …` / `grep -q 'GOV-04' RUNBOOK.md` | ❌ Wave 0 |
| GOV-05 | `model_version` missing → schema rejects | **negative** unit | `uv run pytest engine/tests/test_position_schema.py::test_requires_model_version -x` | ❌ Wave 0 |
| POL-01 | IPS states all seven required items | static | `uv run pytest engine/tests/test_policy_docs.py::test_ips_sections -x` (heading + keyword presence) | ❌ Wave 0 |
| POL-02 | Each breach row has a date and a resolution clause | static | `…::test_ips_breach_table -x` | ❌ Wave 0 |
| POL-03 | Conviction 1–5 each map to a probability, monotone increasing | unit | `…::test_conviction_scale_complete -x` (parses `policy/conviction-scale.yml`) | ❌ Wave 0 |
| POL-04 | `policy/lessons.md` exists | static | `test -f policy/lessons.md` | ❌ Wave 0 |
| POL-05 | `policy/rubrics/{delta,earnings}.md` exist and are non-empty | static | `…::test_rubrics_present -x` | ❌ Wave 0 |
| STATE-01 | Every §4 directory exists | static | `…::test_repo_layout -x` | ❌ Wave 0 |
| STATE-02 | All three position files validate | positive integration | `uv run python -m engine.checks.validate_positions` | ❌ Wave 0 |
| STATE-03 | `invalidators: []` is rejected | **negative** unit | `test_position_schema.py::test_rejects_empty_invalidators -x` | ❌ Wave 0 |
| STATE-03 | Invalidators are falsifiable | **manual gate** | Human review at phase verification — see Pitfall 5. **Not automatable.** | n/a |
| STATE-04 | `conviction: 9` rejected | **negative** unit | `…::test_rejects_conviction_out_of_range -x` | ❌ Wave 0 |
| STATE-04 | Unknown frontmatter key rejected (`extra="forbid"`) | **negative** unit | `…::test_rejects_unknown_key -x` | ❌ Wave 0 |
| STATE-04 | `rating: MAYBE` rejected | **negative** unit | `…::test_rejects_bad_rating -x` | ❌ Wave 0 |
| STATE-04 | `stop` above `buy_zone` low rejected | **negative** unit | `…::test_rejects_incoherent_levels -x` | ❌ Wave 0 |
| **STATE-05** | One-field change → `git diff --numstat` == `(1, 1)` | **integration (real git)** | `test_frontmatter_diff.py::test_single_field_change_is_a_one_line_diff -x` | ❌ Wave 0 |
| **STATE-05** | No-op round trip is byte-identical | integration | `…::test_noop_roundtrip_is_byte_identical -x` | ❌ Wave 0 |
| **STATE-05** | A >80-char invalidator does not reflow (the `width` guard) | **integration** | `…::test_long_invalidator_does_not_reflow -x` | ❌ Wave 0 |
| **STATE-05** | Swapping in PyYAML **fails** the suite | **meta-test** | `…::test_pyyaml_handler_would_fail -x` (xfail-style: asserts the default handler yields >1 changed line) | ❌ Wave 0 |
| STATE-06 | `analyst_coverage: MEDIUM` rejected | **negative** unit | `test_position_schema.py::test_rejects_bad_coverage -x` | ❌ Wave 0 |
| STATE-07 | Deleting an event row fails the check | **negative** integration | `test_event_log.py::test_rejects_row_deletion -x` | ❌ Wave 0 |
| STATE-07 | Editing an existing event row fails | **negative** integration | `…::test_rejects_row_mutation -x` | ❌ Wave 0 |
| STATE-07 | Reordering rows fails | **negative** integration | `…::test_rejects_reorder -x` | ❌ Wave 0 |
| STATE-07 | Appending at bottom passes | positive integration | `…::test_accepts_append -x` | ❌ Wave 0 |
| STATE-07 | Prepending at top passes (blueprint's newest-first) | positive integration | `…::test_accepts_prepend -x` | ❌ Wave 0 |
| STATE-07 | `Allow-event-log-rewrite:` trailer permits a rewrite | positive integration | `…::test_trailer_escape_hatch -x` | ❌ Wave 0 |
| STATE-08 | `security_id` is a valid UUID and unique across positions | unit | `test_position_schema.py::test_security_id_unique -x` | ❌ Wave 0 |
| STATE-08 | `security_id` never changes for an existing file | **negative** integration | `test_security_id_stable.py::test_rejects_regenerated_id -x` | ❌ Wave 0 |
| **LEDGER-01** | Exactly one row per HELD position; `backdated == true` for all three | integration | `test_ledger.py::test_one_row_per_holding -x` | ❌ Wave 0 |
| **LEDGER-02** | Every §5.1 field present and typed on every row | unit | `uv run python -m engine.checks.validate_ledger` | ❌ Wave 0 |
| **LEDGER-02** | A row missing `thesis_hash` is rejected | **negative** unit | `test_prediction_schema.py::test_requires_thesis_hash -x` | ❌ Wave 0 |
| **LEDGER-02** | `matures_at != made_at + horizon_days` is rejected | **negative** unit | `…::test_rejects_inconsistent_maturity -x` | ❌ Wave 0 |
| **LEDGER-02** | `backdated` disagreeing with the dates is rejected | **negative** unit | `…::test_rejects_dishonest_backdating -x` | ❌ Wave 0 |
| **LEDGER-02** | Every `thesis_hash` resolves to a real blob whose path is the right position file | **integration (real git)** | `test_ledger.py::test_thesis_hash_resolves -x` — runs `git cat-file -e <hash>` and diffs `git cat-file -p <hash>` against `positions/<T>.md` at `thesis_hash_commit` | ❌ Wave 0 |
| **LEDGER-02** | `thesis_hash` is reproducible: recomputing from the commit yields the stored value | **integration** | `…::test_thesis_hash_reproducible -x` — `git rev-parse <commit>:positions/<T>.md` == stored | ❌ Wave 0 |
| **STATE-09** | `watchlist/` exists as a directory (a *missing* dir must not pass vacuously — Pitfall 10) | **negative** integration | `uv run pytest engine/tests/test_validate_watchlist.py::test_fails_when_watchlist_dir_missing -x` | ❌ Wave 0 |
| **STATE-09** | An **empty** `watchlist/` passes — zero entries required (D-28) | positive integration | `…::test_passes_on_empty_watchlist_dir -x` | ❌ Wave 0 |
| **STATE-09** | A clean `WATCHLIST` fixture validates | positive unit | `uv run pytest engine/tests/test_watchlist_schema.py::test_accepts_valid -x` | ❌ Wave 0 |
| **STATE-09** | A clean `REJECTED` fixture validates | positive unit | `…::test_accepts_valid_rejected -x` | ❌ Wave 0 |
| **STATE-09** | Watchlist file missing a required field (`sector`) is rejected | **negative** unit | `…::test_rejects_missing_field -x` | ❌ Wave 0 |
| **STATE-09** | `status: REJECTED` without `rejected_date` is rejected | **negative** unit | `…::test_rejects_rejected_without_date -x` | ❌ Wave 0 |
| **STATE-09** | `status: REJECTED` without `rejection_reason` is rejected | **negative** unit | `…::test_rejects_rejected_without_reason -x` | ❌ Wave 0 |
| **STATE-09** | `status: WATCHLIST` illegally carrying `rejected_date` is rejected | **negative** unit | `…::test_rejects_active_with_rejected_date -x` | ❌ Wave 0 |
| **STATE-09** | `watch_priority: URGENT` is rejected | **negative** unit | `…::test_rejects_bad_priority -x` | ❌ Wave 0 |
| **STATE-09** | `invalidators: []` is rejected on a watchlist file too (STATE-03 bar, D-27) | **negative** unit | `…::test_rejects_empty_invalidators -x` | ❌ Wave 0 |
| **STATE-09** | A `positions/`-only field (`current_weight_pct`) leaking in is rejected | **negative** unit | `…::test_rejects_position_field -x` | ❌ Wave 0 |
| **STATE-09** | `status: SOLD` is rejected in `watchlist/` (cross-directory tag isolation) | **negative** unit | `…::test_rejects_sold_status -x` | ❌ Wave 0 |
| **STATE-09** | An `## Event log` section in a watchlist file is rejected (D-27: positions-only) | **negative** unit | `…::test_rejects_event_log_section -x` | ❌ Wave 0 |
| **STATE-09** | `ticker` disagreeing with the filename stem is rejected | **negative** unit | `…::test_rejects_ticker_filename_mismatch -x` | ❌ Wave 0 |
| **STATE-09 / STATE-05** | One-field change in a `watchlist/*.md` → `git diff --numstat` == `(1, 1)` | **integration (real git)** | `test_frontmatter_diff.py::test_watchlist_single_field_change -x` | ❌ Wave 0 |
| **STATE-09 / STATE-05** | A >80-char watchlist invalidator does not reflow (`yaml.width` guard) | **integration** | `…::test_watchlist_long_invalidator_does_not_reflow -x` | ❌ Wave 0 |
| **STATE-10** | Real `git mv` promotion with `security_id` preserved passes | positive **integration (real git)** | `uv run pytest engine/tests/test_security_identity.py::test_promotion_preserving_security_id_passes -x` | ❌ Wave 0 |
| **STATE-10** | `git mv` promotion that regenerates `security_id` fails | **negative integration (real git)** | `…::test_promotion_regenerating_security_id_fails -x` | ❌ Wave 0 |
| **STATE-10** | Copy **without** delete (file in both directories) fails | **negative integration** | `…::test_copy_without_delete_fails -x` | ❌ Wave 0 |
| **STATE-10** | Promotion split across two commits with a fresh id fails | **negative integration** | `…::test_promotion_split_across_two_commits_with_fresh_id_fails -x` | ❌ Wave 0 |
| **STATE-10** | Two tickers sharing one `security_id` fails | **negative integration** | `…::test_duplicate_security_id_across_tickers_fails -x` | ❌ Wave 0 |
| **STATE-10** | A promotion + heavy body rewrite (rename detection dead at `R018`) is still checked | **integration (regression guard)** | `…::test_heavy_rewrite_still_checked -x` — self-asserts the fixture still defeats `-M` | ❌ Wave 0 |
| **STATE-10** | The `git mv` promotion recipe is documented (it is **not** enforceable — §L.2.1/§L.2.5) | static | `grep -q 'git mv watchlist/' RUNBOOK.md` | ❌ Wave 0 |
| **STATE-11** | A clean `status: SOLD` position fixture validates | positive unit | `uv run pytest engine/tests/test_position_schema.py::test_accepts_valid_sold -x` | ❌ Wave 0 |
| **STATE-11** | `status: SOLD` missing `exit_reason` is rejected | **negative** unit | `…::test_rejects_sold_without_exit_reason -x` | ❌ Wave 0 |
| **STATE-11** | `status: SOLD` missing any of the other four exit fields is rejected | **negative** unit (parametrized) | `…::test_rejects_sold_missing_exit_field -x` | ❌ Wave 0 |
| **STATE-11** | `status: HOLDING` illegally carrying `exit_date` is rejected | **negative** unit | `…::test_rejects_holding_with_exit_date -x` | ❌ Wave 0 |
| **STATE-11** | `status: HOLDING` carrying `exit_date: null` is rejected (the sharper edge — §L.1.1) | **negative** unit | `…::test_rejects_holding_with_null_exit_date -x` | ❌ Wave 0 |
| **STATE-11** | `status: SOLD` with `current_weight_pct != 0` is rejected | **negative** unit | `…::test_rejects_sold_with_nonzero_weight -x` | ❌ Wave 0 |
| **STATE-11** | `thesis_outcome: PARTIAL` is rejected | **negative** unit | `…::test_rejects_bad_thesis_outcome -x` | ❌ Wave 0 |
| **STATE-11** | Legacy `status: WATCHING` / `HELD` are rejected (regression guard on the §E.3 enum) | **negative** unit | `…::test_rejects_legacy_status_values -x` | ❌ Wave 0 |
| **STATE-11** | A base-class coherence rule (inverted `buy_zone`) is rejected on **both** variants — catches an accidental `model_validator` name override (§L.1.2) | **negative** unit (parametrized) | `…::test_base_validator_runs_on_both_variants -x` | ❌ Wave 0 |
| RISK-01 / TRIG-05 *(Phase 5 — forward-compat check only)* | The loader returns typed variants so `isinstance(p, PositionHolding)` is a valid `status == HOLDING` filter | unit | `…::test_holding_filter_is_type_based -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `uv run pytest -q` (fast; no network, no git remote) — plus the `pre-commit` hooks, which fire automatically.
- **Per wave merge:** full suite — `uv run pytest -q` + all four `engine.checks.*` modules + `gitleaks git .`
- **Phase gate before `/gsd-verify-work`:**
  1. Full suite green.
  2. **Live negative smoke test against the real remote** — the automated tests all run against scratch repos, which proves the *logic* but not the *wiring*. On a throwaway branch: commit a 2 MB file, push, confirm CI red; commit a `.csv`, push, confirm CI red; commit `AKIAIOSFODNN7EXAMPLE`, push, confirm CI red; delete the branch. This is the only thing that proves the workflow YAML is correct, and it costs about ten minutes.
  3. **Human review gate** on STATE-03 falsifiability and on POL-02's grandfathering prose. Not automatable (Pitfall 5, Pitfall 6).
  4. `gh api repos/$OWNER/$REPO --jq .private` prints `true`.

### Wave 0 Gaps

Everything. The repository has no Python project at all.

- [ ] `pyproject.toml` — project metadata, `requires-python = ">=3.13,<3.14"`, deps, `[tool.pytest.ini_options]`, `[tool.ruff]`, `[tool.mypy]`
- [ ] `.python-version` → `3.13` (system Python is 3.14, which CLAUDE.md forbids)
- [ ] `uv.lock` — committed
- [ ] Framework install: `uv add --dev pytest ruff mypy`
- [ ] `engine/__init__.py` and package skeleton
- [ ] `engine/tests/conftest.py` — shared fixtures: `scratch_repo` (init + config + `.gitattributes` + commit), `scratch_remote` (bare repo for the pre-push test), `position_fixture`
- [ ] `engine/tests/fixtures/position_valid.md` — **must contain an invalidator longer than 80 characters** or the `width` regression guard is inert
- [ ] `engine/tests/fixtures/position_invalid_*.md` — one per rejection mode: bad conviction, bad rating, unknown key, empty invalidators, bad coverage, missing `model_version`, incoherent levels
- [ ] `engine/tests/fixtures/ledger_invalid_*.jsonl` — missing `thesis_hash`, inconsistent `matures_at`, dishonest `backdated`
- [ ] `engine/tests/test_frontmatter_diff.py` (STATE-05, incl. the PyYAML meta-test)
- [ ] `engine/tests/test_position_schema.py` (STATE-02/03/04/06/08, GOV-05)
- [ ] `engine/tests/test_prediction_schema.py` (LEDGER-02)
- [ ] `engine/tests/test_repo_hygiene.py` (GOV-02, incl. the 1 MiB boundary)
- [ ] `engine/tests/test_event_log.py` (STATE-07, all six cases)
- [ ] `engine/tests/test_ledger.py` (LEDGER-01/02, incl. real-git `thesis_hash` resolution)
- [ ] `engine/tests/test_no_force_push.py` (GOV-04 hook)
- [ ] `engine/tests/test_policy_docs.py` (POL-01…05)
- [ ] `engine/tests/test_security_id_stable.py` (STATE-08 immutability)
- [ ] `.pre-commit-config.yaml` + `pre-commit install --hook-type pre-commit --hook-type pre-push`
- [ ] `.github/workflows/ci.yml`, `.github/workflows/repo-visibility.yml`

**Added 2026-08-07 by the §L watchlist delta:**

- [ ] `engine/schema/position.py` — **restructured** as a `HOLDING|SOLD` discriminated union (§L.1.3); `Status = Literal["HELD","WATCHING","EXITED"]` deleted
- [ ] `engine/schema/watchlist.py` — new `WATCHLIST|REJECTED` discriminated union (§L.4)
- [ ] `engine/checks/validate_watchlist.py` — STATE-09; hard-fails on a missing `watchlist/`, passes on an empty one (§L.5.1)
- [ ] `engine/checks/security_identity.py` — STATE-08 + STATE-10 (§L.2.3); **supersedes** the previously planned `engine/checks/security_id_stable.py`
- [ ] `watchlist/` directory + `watchlist/.gitkeep`, committed with the rest of the §4 scaffold
- [ ] **Remove** `universe/watchlist.yml` from the scaffold plan (superseded by `watchlist/*.md`; blueprint §4 no longer lists it)
- [ ] `.gitleaks.toml` — widen the `security_id` allowlist path regex to `^(positions|watchlist)/.*\.md$`
- [ ] `engine/tests/conftest.py` — add a `wl_repo` fixture (scratch repo seeded with `watchlist/ASII.md`, real git) and a `watchlist_fixture`
- [ ] `engine/tests/fixtures/watchlist_valid.md` — **must contain an invalidator longer than 80 characters**, same self-guarding rule as `position_valid.md`
- [ ] `engine/tests/fixtures/watchlist_valid_rejected.md`
- [ ] `engine/tests/fixtures/watchlist_invalid_*.md` — one per rejection mode: `missing_field`, `rejected_no_date`, `rejected_no_reason`, `active_has_rejected_date`, `bad_priority`, `empty_invalidators`, `position_field`, `status_sold`, `event_log_section`, `ticker_filename_mismatch` (§L.5.2)
- [ ] `engine/tests/fixtures/position_valid_sold.md`
- [ ] `engine/tests/fixtures/position_invalid_*.md` — **add**: `sold_no_reason`, `holding_has_exit_date`, `holding_exit_date_null`, `sold_nonzero_weight`, `bad_outcome`, `legacy_status` (§L.5.2)
- [ ] `engine/tests/test_watchlist_schema.py` (STATE-09)
- [ ] `engine/tests/test_validate_watchlist.py` (STATE-09 — the empty-dir / missing-dir pair)
- [ ] `engine/tests/test_security_identity.py` (STATE-08 + STATE-10, all six scenarios, real git — §L.5.3)
- [ ] `engine/tests/test_position_schema.py` — **extend** with the STATE-11 cases and the base-validator-override guard
- [ ] `engine/tests/test_frontmatter_diff.py` — **extend** with the two watchlist STATE-05 cases (§L.3)
- [ ] `engine/tests/test_policy_docs.py` / `test_repo_layout` — `watchlist/` added to the expected tree; `universe/watchlist.yml` removed from it; `watchlist/.gitkeep` whitelisted
- [ ] `RUNBOOK.md` — the literal `git mv` promotion recipe, plus the written statement that CI enforces `security_id` continuity and non-duplication but **cannot** enforce `git mv` itself (§L.2.5)

---

## Security Domain

`security_enforcement` is not set to `false` in `.planning/config.json`, so this section applies. Note that this phase has no runtime, no network surface, and no user input — the threat model is entirely about *repository confidentiality and integrity*.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V1 Encoding & Sanitization | no | No untrusted input is rendered anywhere in this phase |
| V2 Validation & Business Logic | **yes** | Pydantic 2.13.4 `extra="forbid"` on `Position` and `PredictionRow`; the frontmatter *is* the interface contract (blueprint §5.2 `[HARD RULE]`) |
| V3 Web Frontend Security | no | No web surface |
| V6 Authentication | **partially** | GitHub account auth only. Recommend confirming 2FA is enabled on the owning account — it is the sole control protecting the repo's confidentiality, and thus the sole control protecting against POJK 6/2026 exposure. |
| V7 Session Management | no | No sessions |
| V8 Authorization | **yes** | Repo visibility (GOV-01) and branch protection (GOV-04) *are* the authorization model. Both are plan-limited on GitHub Free — documented in §A and §D. |
| V9 Self-contained Tokens | no | No tokens issued |
| V10 OAuth & OIDC | **advisory** | If §A.3's auto-revert PAT is ever adopted: fine-grained, single-repo, `Administration: write` only, with an expiry. Recommended *not* adopted in Phase 1. |
| V11 Cryptography | **yes, read-only** | SHA-1 git blob hashing for `thesis_hash` — a content pointer, not a security primitive. Explicitly documented as such (§H.3) so nobody "hardens" it and breaks every stored value. **Do not hand-roll any hashing.** |
| V12 Secure Communication | no | HTTPS to GitHub, handled by the platform |
| V13 Configuration | **yes** | `.gitignore` (`.env`, `*.pem`, `*.key`, `secrets/`, `.claude/settings.local.json`), gitleaks in CI *and* pre-commit, no secrets in the repo. OPS-08 (secrets outside version control) is Phase 2's, but the `.gitignore` groundwork is laid here. |
| V14 Data Protection | **yes — the phase's whole point** | The repository content is a corpus of rated recommendations. Publication is the catastrophic event. GOV-01 detection + GOV-02 file-type ban + private-remote-first ordering. |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Repository accidentally made public (POJK 6/2026 exposure) | Information Disclosure | `on: public` workflow (seconds latency) + daily cron assertion + `RUNBOOK.md` revert procedure. **Detection, not prevention** — no preventive control exists on a personal account. |
| Secret committed to history | Information Disclosure | gitleaks v8.30.1 in CI (full history, `fetch-depth: 0`) + pre-commit (staged) + `.gitignore` |
| History rewritten, invalidating `thesis_hash` pointers | Tampering / Repudiation | `pre-push` non-fast-forward hook + `github.event.forced` CI detector that prints the recoverable pre-rewrite SHA. Branch protection if Pro. |
| Event log silently rewritten to flatter the record | Repudiation | STATE-07 order-preserving-subsequence check, with a commit-trailer escape hatch that makes any correction attributable |
| Prediction ledger backdated dishonestly | Repudiation | `recorded_at` / `backdated` / `thesis_hash_commit` fields + a schema validator that rejects a `backdated` flag disagreeing with the dates |
| Portfolio data leaked via a committed spreadsheet/report | Information Disclosure | GOV-02 extension denylist (+ the proposed `.xlsx`/`.zip` extension) + the 1 MiB size cap |
| Malicious or compromised GitHub Action | Tampering / Elevation | All actions pinned to a release tag (`@v7.0.1`, `@v9.0.0`); gitleaks invoked as a pinned release **binary** rather than a third-party action; `permissions: contents: read` at workflow level (least privilege by default) |
| Credential stored in CI for auto-revert | Elevation of Privilege | Recommended **not** to store one in Phase 1 (§A.3). If ever adopted: fine-grained, single-repo, `Administration: write` only, with an expiry. |
| Account takeover | Spoofing | 2FA on the owning GitHub account. **Confirm this during Phase 1** — it is a 60-second check and it is the root of the entire confidentiality story. |

---

## Sources

### Primary (HIGH confidence — executed or read this session)

- **Local execution, 2026-08-06** — `python-frontmatter` 1.3.0 + `ruamel.yaml` 0.19.1 + `pydantic` 2.13.4 on CPython 3.13.9 (`uv` 0.12.1): PyYAML vs ruamel diff measurement (49 vs 1 lines), `width=80` reflow reproduction (5 lines), no-op byte-identity, trailing-newline `TypeError` and diff inflation, comment-loss reproduction, `Post(content, handler, **metadata)` read from the installed source, Pydantic validation of ruamel-loaded metadata
- **Local execution** — `git ls-tree -r -l`, `git diff --numstat` on a 1.5 MB binary, `git hash-object` / `git rev-parse HEAD:<path>` / manual `sha1("blob N\0"+bytes)` three-way agreement, CRLF divergence, empty-tree SHA `4b825dc642cb6eb9a060e54bf8d69288fbee4904`
- **Local execution** — `yfinance` 1.5.2 against `BBCA.JK`, `BBRI.JK`, `CBDK.JK`: closes on the three `first_covered` dates, surrounding bars, and `.actions` for the windows since
- **Local execution** — `git remote -v` (empty), `gh auth status` (two accounts), `gh api user --jq .plan` (null, `user` scope missing), `python3 --version` (3.14.0), `uv --version`, `gh --version`, `git --version`
- `https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows` — full webhook trigger list; `public` event confirmed; no `repository_visibility_change`
- `https://docs.github.com/en/webhooks/webhook-events-and-payloads` — `push` payload: `forced`, `created`, `deleted`, `before`, `after`, `base_ref`
- `https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions` — the 16 `permissions:` scopes; `administration` absent
- `https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets` — *"for customers on GitHub Team and GitHub Enterprise plans"*
- `https://docs.github.com/en/get-started/learning-about-github/githubs-plans` — Pro includes protected branches on private repos; Free 2,000 min/mo vs Pro 3,000
- PyPI JSON API — `pydantic` 2.13.4, `python-frontmatter` 1.3.0, `ruamel.yaml` 0.19.1, `pytest` 9.1.1, `ruff` 0.16.1, `pre-commit` 4.6.1, `yfinance` 1.5.2 (versions + upload dates)
- GitHub Releases API — `gitleaks` v8.30.1 (2026-03-21, MIT, 28,496 stars, pushed 2026-07-29), `actions/checkout` v7.0.1, `astral-sh/setup-uv` v9.0.0, `pre-commit/pre-commit-hooks` v6.0.0, `gitleaks/gitleaks-action` v3.0.0
- `https://raw.githubusercontent.com/gitleaks/gitleaks/v8.30.1/.pre-commit-hooks.yaml` — HTTP 200, three hook ids, exact entry command
- `https://raw.githubusercontent.com/gitleaks/gitleaks/v8.30.1/README.md` — v8 command and flag surface, `.gitleaks.toml` resolution order
- `IDX_RESEARCH_BLUEPRINT.md` §4, §5.1, §5.2, §7.3, §10.4 — read in full
- `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, `.planning/phases/01-*/01-CONTEXT.md`, `CLAUDE.md`, `.planning/config.json` — read in full

### Secondary (MEDIUM confidence)

- `https://github.com/gitleaks/gitleaks-action` — v3 license terms; proprietary since v2.0.0; free for personal accounts
- GitHub 2026 secret-scanning changelogs + `docs.github.com/en/code-security/concepts/secret-security/push-protection` — push protection free on public repos only; private requires GitHub Secret Protection (~$19/active committer)
- `https://docs.github.com/en/repositories/.../about-protected-branches` — force-push and deletion semantics (the plan-availability box was absent from the fetched page; the entitlement claim rests on the plans page instead)

### Tertiary (LOW confidence — flagged, not relied upon)

- `github.com/orgs/community` discussions #57858, #86087, #72725, #190190 — 60-day scheduled-workflow auto-disable on private repos; community reports on Free-plan branch-protection limits (used only to corroborate the official docs)
- Stockbit / IDNFinancials search results on a "BBRI rights issue at Rp 3,400, ~23:100" — price and ratio match the **September 2021** HMETD already documented in CLAUDE.md, not a 2026 event. Not relied on; recorded as A7 because it is exactly the class of fact that must be confirmed by the user.

---

## Metadata

**Confidence breakdown:**

- **Standard stack: HIGH** — every version read from PyPI/GitHub APIs this session; the four critical libraries installed and executed together on the target interpreter
- **Frontmatter round-trip (STATE-05): HIGH** — measured with real `git diff --numstat`, including both silent failure modes (`width`, trailing newline) and the comment-loss behaviour, with the root cause read from the installed source
- **thesis_hash mechanics (LEDGER-02): HIGH** — three independent hash computations agreed; CRLF divergence reproduced
- **`ref_price` values (D-07): HIGH on the numbers, MEDIUM on their sufficiency** — closes and dividends read from live yfinance; rights-issue blindness is a structural gap that only the user can close
- **GitHub plan entitlements (GOV-04, GOV-03): MEDIUM-HIGH** — official docs are unambiguous that private-repo branch protection and secret scanning are paid, but **the account's actual tier is unknown** (token lacks `user` scope)
- **GOV-01 enforceability: MEDIUM-HIGH** — the `public` trigger and the absent `administration` permission are positively verified; "no preventive control exists" is inferred from those plus an absence of documentation (A4)
- **Workflow YAML correctness: MEDIUM** — follows documented behaviour but was not executed against a live remote, because creating the remote is the phase's own first task. The phase-gate live smoke test in §Validation Architecture exists precisely to close this gap.
- **Pitfalls: HIGH** — 1, 4, 7, 8 are structural; 2 and 3 were reproduced by measurement; 5 and 6 come directly from CONTEXT.md's own framing

**Research date:** 2026-08-06
**Valid until:** 2026-09-06 for library versions (30 days; stable ecosystem). **7 days for GitHub plan entitlements** — GitHub has repeatedly moved features between tiers, and this phase's plan hinges on which tier the account is on. Re-verify §D at execution.
