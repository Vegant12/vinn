# Phase 1: Governance, Policy & Thesis Foundation - Context

**Gathered:** 2026-08-06
**Updated:** 2026-08-07 — added D-24…D-28 (two-directory watchlist design) after a design-change request; STATE-09/10/11 added to REQUIREMENTS.md; prior plans (01-01/04/05/08/09) superseded, pending replan
**Status:** Ready for planning

<domain>
## Phase Boundary

The repository becomes a private, schema-validated home for written investment reasoning. This phase delivers: CI guardrails (privacy, binary/file-type, secrets, force-push protection), the position frontmatter schema, a **parallel watchlist frontmatter schema** (D-24…D-28, added 2026-08-07), `policy/IPS.md` and `policy/conviction-scale.md`, `policy/lessons.md` (empty), rubric stubs, one thesis file per current holding, and one honestly-backdated prediction-ledger row per current holding. No code beyond CI config and schema validation — this is "mostly writing, not coding" (per ROADMAP.md notes).

New capabilities (data ingestion, indicators, triggers, MCP servers) belong in later phases and are out of scope here. **Automated watchlist research pipelines are also out of scope here and deferred indefinitely per the project's idea-quality-before-idea-generation principle** — Phase 1 builds the `watchlist/` schema and CI validation only; no automation reads or writes it.

</domain>

<decisions>
## Implementation Decisions

### Current Holdings (source data for positions/*.md and the prediction ledger)

Total book: equities 80.5%, cash 19.5%. Three positions, all first coverage:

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

### IPS Policy Numbers (`policy/IPS.md`)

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

### Conviction Scale & Calibration (`policy/conviction-scale.md`)

- **D-15: Conviction → probability mapping (POL-03):**
  - Conviction 1 → 55%
  - Conviction 2 → 62%
  - Conviction 3 → 70%
  - Conviction 4 → 78%
  - Conviction 5 → 87%

  These are the probabilities a thesis plays out within its stated horizon — the basis for Brier-score computation once predictions mature.

- **D-16: UNCALIBRATED banner (LEDGER-06):** `reports/scorecard.md` carries the UNCALIBRATED banner until **20 graded (matured) predictions** have accumulated. Below that threshold, hit-rate/Brier numbers are shown for information only and must not be used to adjust the conviction-to-probability mapping.

- **D-17: Calibration review cadence:** The first formal calibration review (checking whether the conviction scale is systematically over- or under-confident) happens after **50 graded predictions**, preferably spanning at least one year. This is a documentation note for `policy/conviction-scale.md` — no engine work required in this phase, but the number should be written down now since POL-03 requires the probabilities to be stated in writing today.

### Security ID & Repo Mechanics

- **D-18: Internal security ID (STATE-08):** Generate a UUID v4 at `first_covered` time, stored as `security_id` in each position's frontmatter. No external lookup dependency (rejected ISIN-lookup alternative — adds a data dependency on IDX profile coverage that isn't confirmed).

- **D-19: Secret-scanning tool (GOV-03) and other CI tooling choices:** Claude's discretion — pick a standard free tool (e.g. gitleaks) during planning/execution. No user preference expressed. CLAUDE.md already locks in GitHub Actions, `ruamel.yaml`, `python-frontmatter`, and Pydantic schema validation for the rest of the CI surface (GOV-01, GOV-02, GOV-04, STATE-04, STATE-05).

### Resolved During Planning (2026-08-06, after RESEARCH.md surfaced them as blocking)

- **D-20: Repository owner — `Vegant12`.** No git remote existed at planning time (`git remote -v` empty). The repo is created as `Vegant12/idx-research`, **private**, matching the git commit identity on all existing history. The `gh` CLI has two authenticated accounts (`vegant-enzy` active, `Vegant12` inactive); the creation task must target `Vegant12` explicitly rather than relying on the active account.

- **D-21: GOV-04 enforcement — plan for GitHub Free, probe at runtime.** Branch protection and rulesets are unavailable on GitHub Free for private repos, and GitHub Actions cannot block a push (a workflow runs after the ref has already moved). Therefore: two layers — a local `pre-push` hook prevents force-push/history-rewrite, and CI detects it after the fact via `github.event.forced`. The plan includes a task that attempts the protection API regardless: HTTP 403 confirms Free and the acceptance criterion reads "detected"; HTTP 200 means protection applied and the criterion upgrades to "enforced". Success criterion 1's phrase "fails CI before it lands" is restated honestly for the Free path as "the local hook prevents it and CI fails loudly if the hook was bypassed." Account tier could not be read (both OAuth tokens lack `user` scope, `gh api user --jq .plan` returns null). No paid upgrade assumed.

- **D-22: Forbidden-extension denylist — extended beyond GOV-02's four.** Blocked: `.csv`, `.pdf`, `.png`, `.parquet` (named in the requirement) **plus** `.xlsx`, `.xls`, `.zip`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.db`, `.sqlite`. Rationale: identical leak risk (broker statements, position screenshots), and adding an extension after something has already been committed means rewriting history.

- **D-23: Three schema/scope calls accepted as researched.**
  - `horizon_days` (int, 365 per D-06) is authoritative over blueprint §5.2's `horizon: 12-24m` string, resolving a genuine blueprint self-conflict against §5.1's `horizon_days INT`. Record as a documented deviation from §5.2 so Phases 5 and 8 inherit it rather than re-deriving. `horizon_label` optional.
  - GOV-05 (`model_version` on every report and position file): position files carry the field in Phase 1; the *report header convention* is written into `policy/` in Phase 1 and implemented in Phase 6 when `reports/` first exists. Without this split GOV-05 is unclosable in Phase 1 and would read as a false failure.
  - `security_id` immutability is CI-enforced — once set, regeneration fails the build. Cheap (~10 lines, same `git show <before>` pattern as the event-log check) and the failure it prevents (ledger rows orphaned from their position) is silent.

### Watchlist Architecture (2026-08-07, resolved after `Phase_1_Request.md` design-change request)

- **D-24: Two-directory design, not a single unified `securities/` directory.** `positions/` holds every company that is or has ever been a holding (`status: HOLDING | SOLD`). `watchlist/` holds every company under research consideration that has never been bought (`status: WATCHLIST | REJECTED`). A single unified directory with a 4-value status enum was proposed and researched first (full comparison presented to the user); the user explicitly chose the two-directory design after reviewing the tradeoff, and reconfirmed it after those tradeoffs were named. Rejected in favor of: simpler per-directory schemas, at the cost of a promotion step between them.

- **D-25: Promotion is `git mv`, never copy-then-delete.** `git mv watchlist/<TICKER>.md positions/<TICKER>.md` in a single commit when a watchlist company is bought. This preserves git history/blame across the directory boundary and keeps `thesis_hash` (the git blob SHA, per blueprint §5.1) meaningful across the transition — a re-typed copy would hash differently even if meaning-identical. `security_id` MUST be carried forward unchanged; CI/tooling checks the promoted file's `security_id` matches its pre-promotion value rather than a freshly generated one (STATE-10). On promotion, add the HOLDING-only fields (`rating`, `current_weight_pct`, `cost_basis`, `stop`, `targets`) to the existing file — do not rewrite fields that already existed.

- **D-26: Archive stays in place — no third directory.** A sold holding does not move anywhere; it stays in `positions/` with `status: SOLD` and gains `exit_date`, `exit_reason`, `final_return_pct`, `thesis_outcome`, `lessons_learned` (STATE-11). `positions/` is therefore "ever-held," not "currently-held" — every risk check, trigger evaluation, and daily-brief read of `positions/` in later phases MUST filter to `status == HOLDING` (this is now written into blueprint §7.3 and REQUIREMENTS.md RISK-01/TRIG-05). Symmetrically, a rejected watchlist company stays in `watchlist/` with `status: REJECTED` plus `rejected_date`/`rejection_reason`, rather than being deleted — the research is not lost if the thesis changes later.

- **D-27: `watchlist/` schema is a smaller sibling of the position schema**, not the same Pydantic model reused. Always present: `security_id`, `ticker`, `name`, `sector`, `status`, `date_added`, `last_reviewed`, `conviction`, `horizon_days`, `fair_value`/`fv_method`/`buy_zone` (nullable — legitimately unresearched at add-time, unlike a position where these gate the buy decision), `watch_priority` (HIGH/MEDIUM/LOW), `reasons_not_buying`, `invalidators` (same falsifiability bar as a position file, STATE-03 applies here too). Present only when `status: REJECTED`: `rejected_date`, `rejection_reason`. Body sections mirror a position file (Thesis / Why / What would make me wrong / Data gaps) plus a `Catalysts` section, but **no Event log** (STATE-07 is a `positions/`-only concept tied to acted-on decisions) and **no prediction-ledger row** — grading an opinion nobody acted on would dilute the calibration signal LEDGER-01/02 exist to produce. A ledger row is created only when a security transitions to `HOLDING`.

- **D-29 (resolved 2026-08-07, after research §L flagged it as unsettled): a `SOLD` position keeps `rating` and `conviction`.** These are not cleared on sale — the prediction ledger grades the call that was made, and dropping the fields would break that grading join when Phase 6 builds the scorecard. `status: SOLD` plus the new exit fields (D-26) describe what happened; `rating`/`conviction` describe what was believed at the time, and both stay on the record.

- **D-30 (resolved 2026-08-07): `watchlist/*.md` files carry `model_version`, same as position files.** GOV-05's requirement ("every report and position file carries the model version that produced it") is read as extending in spirit to watchlist files, which are also model-produced research artifacts — not stopping at its literal noun list. One additional required field in the watchlist schema.

- **D-31 (technical clarification from research §L, not a new decision — recorded for traceability): STATE-10's enforcement mechanism is content-based, not git-rename-based.** Research found that `git mv` and a plain `cp` + `git rm` in the same commit produce identical tree state — git stores no rename record, and diff-based rename/copy detection is unreliable on a realistic promotion (adding ~7 portfolio fields drops similarity below git's default 50% threshold, sometimes below 20%). **The procedure stays `git mv`** (D-25 unchanged — it's still the right practice for a human/agent to follow), but the *CI check* verifying continuity is a whole-tree `security_id`-uniqueness invariant plus a first-appearance history comparison, not a check that inspects "was this literally a rename." This also means the check subsumes and merges with the already-planned `security_id` immutability check (previously `security_id_stable.py`) into one module, per research's recommendation. No watchlist files are authored in this phase (unlike `positions/*.md`, where BBCA/BBRI/CBDK get real content per D-01…D-03). The `watchlist/` directory exists, its Pydantic schema exists and is CI-validated with fixtures (positive + negative tests, same rigor as the position schema per STATE-04's pattern), but is otherwise empty. Real watchlist names get added later, whenever the user actually has one to research — via direct file authoring for now (no MCP server exists yet; that's Phase 8's `list_watchlist` tool, noted in blueprint §6.2 as forward-looking, not built here).

### Claude's Discretion

- Exact horizon/fair_value/buy_zone/stop/targets per position (D-06) — surface these as required inputs when actually authoring `positions/*.md`, don't invent numbers.
- Historical `ref_price` lookup mechanics for backdated ledger rows (D-07) — use whatever backfill source is already planned for Phase 3 (yfinance), pulled forward just for these three dates if the full pipeline isn't built yet.
- Secret-scanning tool selection (D-19).
- Exact sector taxonomy source for classifying BBCA/BBRI as "Financials" for the sector-cap check (D-09) — use IDX's own `GetCompanyProfiles` `Industri`/`SubIndustri` fields if available by execution time; otherwise a reasonable manual classification is fine for this phase, since deriving it from live IDX data is Phase 3's job.

### Folded Todos

None — no pending todos matched this phase.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Repository structure & position schema
- `IDX_RESEARCH_BLUEPRINT.md` §4 (Repository layout) — exact directory tree (`policy/`, `universe/`, `positions/`, `watchlist/`, `analysis/`, `reports/`, `engine/`, `mcp/`, `infra/`) to scaffold in this phase. Updated 2026-08-07: `watchlist/` added, `universe/watchlist.yml` removed (superseded by `watchlist/*.md`).
- `IDX_RESEARCH_BLUEPRINT.md` §5.2 (Position file format) — the authoritative frontmatter schema (YAML fields, body sections: Thesis / Why / What would make me wrong / Levels logic / Event log / Data gaps) that every `positions/*.md` file and the Pydantic validator must match. Updated 2026-08-07 with the `status: HOLDING | SOLD` split and the `git mv` promotion / in-place-archive procedure — read the updated section, not a cached version.
- `IDX_RESEARCH_BLUEPRINT.md` §5.2b (Watchlist file format, NEW 2026-08-07) — the parallel `watchlist/*.md` schema (`status: WATCHLIST | REJECTED`), what fields it carries versus a position file, and why it has no event log or prediction-ledger row
- `IDX_RESEARCH_BLUEPRINT.md` §5.1 (`predictions` table definition) — the exact columns the prediction-ledger rows must carry (id, ticker, made_at, rating, conviction, horizon_days, ref_price, fair_value, stop, targets, thesis_hash, matures_at)

### Risk limits (informs IPS.md numbers and previews what Phase 5 will enforce)
- `IDX_RESEARCH_BLUEPRINT.md` §7.3 (Risk limit checks) — the blueprint's own default caps, superseded in this project by D-08's user-specified numbers, but this section defines what the Phase 5 risk engine will read from `IPS.md`. Updated 2026-08-07 with an explicit scope note: risk/trigger checks read `positions/` filtered to `status == HOLDING` only, excluding `SOLD` — not applicable to Phase 1's own scope, but Phase 1's schema work (D-26) is what makes this filter meaningful later.

### CI
- `IDX_RESEARCH_BLUEPRINT.md` §10.4 (CI checks) — GitHub Actions checks referenced by GOV-01–GOV-04, STATE-04

### Requirements & project framing
- `.planning/REQUIREMENTS.md` — Governance, Policy, State, and Prediction Ledger sections (GOV-01…05, POL-01…05, STATE-01…08, LEDGER-01…02 — this phase's full requirement set)
- `.planning/PROJECT.md` — "Portfolio state" and "Concentration reality" notes confirming the sub-5-position book and the deliberate target-state-with-grandfathering approach to IPS limits
- `CLAUDE.md` §Technology Stack §5 (Position frontmatter — schema validation and diff hygiene) and the "What NOT to Use" table (PyYAML rejected in favor of `ruamel.yaml`) — governs how frontmatter gets written without reflowing on edit (STATE-05)

</canonical_refs>

<code_context>
## Existing Code Insights

Repository is greenfield — no code exists yet beyond `CLAUDE.md` and `IDX_RESEARCH_BLUEPRINT.md`. No reusable assets, no established patterns, no integration points to map. This phase creates the first files.

</code_context>

<specifics>
## Specific Ideas

- The three current positions (BBCA, BBRI, CBDK) and their real thesis content are captured verbatim in the Decisions section above — these are not placeholders, they are the actual data to write into `positions/*.md` and the prediction ledger, modulo the open items in D-06/D-07.
- The user was explicit that the grandfathered breaches (BBCA, BBRI, Financials sector) get **no** forced exit path — this is a deliberate risk-tolerance choice, not an oversight, and should read that way in `IPS.md` (dated, documented, with the reasoning about why "freeze only" was chosen, not just a bare exception).

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. No todos existed to review.

</deferred>

---

*Phase: 01-governance-policy-thesis-foundation*
*Context gathered: 2026-08-06*
