# Phase 4: Adjusted Series, Indicators & Grading Primitives - Context

**Gathered:** 2026-08-17
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 4 is the pure-compute layer of the system: every derived number the engine will later act
on gets computed here, versioned, and proven correct — never copied from a source, never
computed by an LLM. Concretely: corporate-action adjustment factors for `ohlcv.adj_factor`
(DATA-06/07), the full trend/momentum/volatility/volume/structure indicator set including
`adtv20_idr` (IND-01/02), a golden-tested version-enforcement mechanism (IND-03/04), a
corporate-action replay gate (IND-05), calendar-oracle-driven rolling windows (IND-06),
lot/tick-size utilities (IND-07), and a pure-function prediction grader with no database
dependency (LEDGER-03). No LLM, no MCP server, no new ETL — this phase reads what Phase 3
already loaded into Postgres and `ledger/manual_corporate_actions.jsonl`.

We clarified HOW to implement what's scoped here — the requirement list itself (DATA-06/07,
IND-01..07, LEDGER-03) is fixed by ROADMAP.md/REQUIREMENTS.md and was not reopened.

</domain>

<decisions>
## Implementation Decisions

### Corporate-action replay gate (IND-05) — the central open risk of this phase

Phase 3 delivered exactly **2** real, schema-validated pre-retention rights issues
(`ledger/manual_corporate_actions.jsonl`): BBRI RIGHTS 2021-09-08 (ratio 5523:1271, exact
reduction of the operator's true 1,000,000,000:230,128,553) and PANI RIGHTS 2022-08-09 (ratio
1:32). The live backfill's automated post-retention cross-check (functional as of 03-15) found
no third rights issue for any of the 7 tracked tickers. ROADMAP.md's Phase 4 criterion 1
literally requires "at least three real historical IDX rights issues." The operator does not
currently know of a third and does not want to add an 8th ticker just to manufacture one.

- **D-01:** No third rights issue is being sourced right now. Proceed with the 2 that exist.
- **D-02:** Follow the exact precedent set by Phase 1's GOV-04 gap (see
  `.planning/phases/01-governance-policy-thesis-foundation/01-VERIFICATION.md`, "Override
  accepted"). **Do not edit ROADMAP.md's "at least three" wording during this phase.** Build the
  replay test parameterized over a list of real rights-issue fixtures (currently 2 entries), run
  the same three assertions (adjusted turnover == raw turnover, ex-date return within tolerance,
  realized volatility within 2×) against both, and when Phase 4 reaches verification, formally
  accept the 2-of-3 gap as a documented override in `04-VERIFICATION.md` — same shape as GOV-04's
  override: honest discovery, named upgrade path (a third rights issue found later just drops
  into the parameterized fixture list, no redesign), operator sign-off recorded.
- **D-03:** Splits, reverse splits, and bonus shares (DATA-07's other three action types) do
  **not** need the full 3-assertion replay-gate treatment. They are arithmetically simple
  (a clean multiplicative ratio, no TERP calculation) — golden-file/unit tests against BBCA's
  real 2021-10-13 1:5 split and PTRO's real 2025 1:10 split (both already in the database with
  `source='YFINANCE'`) are sufficient. Only the rights-issue case (the genuinely hard TERP-based
  adjustment) gets the heavier replay-gate treatment.

### LEDGER-03 — prediction grader "hit" definition

No existing doc defines what makes a matured prediction a "hit." Resolved here so the grader is
a fully specified pure function before planning begins.

- **D-04:** For BUY/STRONG_BUY and SELL/STRONG_SELL ratings, `hit` is **alpha-relative**, not
  raw-return-relative: `hit = (alpha > 0)` for BUY/STRONG_BUY, `hit = (alpha < 0)` for
  SELL/STRONG_SELL, where `alpha = raw_return - bench_return` (IHSG over the same window). A BUY
  during a broad market rally that merely tracked the index is not a hit; the call has to have
  been right relative to the benchmark, not just directionally profitable. STRONG_BUY and BUY use
  the identical sign rule — no extra magnitude bar for the "STRONG" variants (conviction's
  magnitude signal already lives in the separate Brier-score mechanism in
  `policy/conviction-scale.md`, not in this boolean).
- **D-05:** HOLD ratings are **never graded** — `hit` stays `None`/`null` for any matured HOLD
  prediction. A HOLD is not a falsifiable directional bet the way BUY/SELL is; inventing a
  right/wrong signal for it would dilute the hit-rate statistic with a manufactured judgment.
  `raw_return`/`bench_return`/`alpha` are still computed and stored for a HOLD (reference value
  only) — only `hit` is excluded. `reports/scorecard.md` (Phase 6) must exclude `hit IS NULL`
  rows from any hit-rate aggregate rather than treating null as false.

### Indicators storage shape

- **D-06:** The `indicators` table uses **typed columns**, one per indicator field
  (`sma20`, `sma50`, `rsi14`, `adtv20_idr`, etc.) — not the blueprint's single JSONB `payload`
  column. This matches CLAUDE.md's tech-stack guidance for a watchlist-scale table (here, 7
  tickers × ~1,250 trading days ≈ 8,750 rows — trivially small either way), and gives Phase 5's
  trigger engine plain SQL comparisons (`WHERE rsi14 > 70`) instead of JSONB key extraction on
  every trigger evaluation. `engine_ver TEXT NOT NULL` stays a top-level column regardless of
  storage shape (IND-03).
- **D-07:** `adtv20_idr` provenance is recorded as a **fixed, source-tagged constant** — since
  Phase 3 settled IDX's reported `value` field as the only turnover source (never
  `close × volume`), there is exactly one computation path (median of the last 20 trading days'
  IDX-reported turnover), and that fact is documented in the schema comment plus a fixed
  `source` value (e.g. `'MEDIAN_OF_IDX_REPORTED_VALUE'`) rather than a per-row provenance column.
  No per-row branching is needed because no fallback computation path exists yet; if one is added
  later (e.g. to cover a data gap), a per-row provenance column can be added then.

### IND-03/04 — engine_ver enforcement mechanism

- **D-08:** Use **syrupy** (not `pytest-golden`) for golden-file snapshot testing — actively
  maintained, simple `assert result == snapshot` API, git-diffable per-test snapshot files.
  CLAUDE.md names both as options; syrupy is the more actively maintained of the two. The
  mechanism itself (already specified in CLAUDE.md's tech-stack doc): snapshot the full indicator
  payload for a fixed ticker/date range; any value diff without an accompanying `engine_ver` bump
  fails the snapshot comparison, forcing the two to be changed together in the same commit.
  `syrupy` needs to be added as a dev dependency in `pyproject.toml` — not currently present.

### Claude's Discretion

- Exact TERP (theoretical ex-rights price) adjustment formula mechanics, the multiplicative
  cumulative-factor convention across compounding actions, and the specific ex-date-return
  tolerance value for the replay gate are architecture/compute details governed by the
  "LLMs never compute numbers that code could compute" constraint (CLAUDE.md) — these are
  research/planning decisions, not user decisions, and were intentionally not asked about here.
- IDX lot-size (100 shares/lot) and tick-size band conventions for IND-07's utilities are a
  research question (current IDX rules), not a user preference.
- Exact indicator column types/precision (`NUMERIC(18,4)` etc.) follow the same conventions
  already established in `infra/schema.sql` for `ohlcv`/`flow`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Corporate-action replay gate — the 2-vs-3 gap
- `.planning/phases/03-market-data-ingestion/03-13-SUMMARY.md` §"Relevance to Phase 4's IND-05
  corporate-action replay gate" — the exact count (2, not 3), why, and where a third might still
  come from
- `.planning/phases/03-market-data-ingestion/03-15-SUMMARY.md` §"Next Phase Readiness" —
  confirms the live backfill's automated cross-check found no third post-retention rights issue
- `ledger/manual_corporate_actions.jsonl` — the 2 real, validated rights-issue rows
  (BBRI 2021-09-08, PANI 2022-08-09) the replay gate must run against
- `.planning/phases/01-governance-policy-thesis-foundation/01-VERIFICATION.md` §"Override
  accepted" — the exact precedent pattern to follow for documenting the IND-05 gap at Phase 4
  verification time (do not edit ROADMAP.md wording; accept via override, same shape)

### Schema and existing data shapes
- `infra/schema.sql` — `ohlcv.adj_factor` (NULL until this phase, no default — comment explains
  why), no `indicators` table yet (this phase creates it), all Phase 3 fact-table conventions
  (`source`/`as_of`/composite natural-key PKs) to mirror
- `engine/schema/corporate_action.py` — `CorporateAction` schema, `MAX_RATIO_SIDE = 10_000`
  plausibility bound (relevant if adjustment math needs the ratio pair)
- `engine/schema/prediction.py` — `PredictionRow` schema; `graded_at`/`outcome_px`/
  `raw_return`/`bench_return`/`alpha`/`hit` fields the LEDGER-03 grader populates
- `policy/conviction-scale.md` and `policy/conviction-scale.yml` — the separate Brier-score
  mechanism (thesis-level, probability-based); explicitly NOT the same thing as LEDGER-03's
  `hit` field (rating-direction-based) — do not conflate the two when implementing the grader

### Blueprint and stack guidance
- `IDX_RESEARCH_BLUEPRINT.md` §7.1 — indicator set (trend/momentum/volatility/volume/structure
  fields), `adtv20_idr` provenance requirement
- `IDX_RESEARCH_BLUEPRINT.md` §7.3 — risk checks that consume `adtv20_idr` downstream (Phase 5,
  for context on why its provenance matters)
- `CLAUDE.md` §1 (Core Technologies / Supporting Libraries / Development Tools) — TA-Lib primary
  indicator library with `pandas-ta-classic` fallback, `syrupy`/`pytest-golden` golden-file
  guidance, typed-columns-over-JSONB recommendation for a watchlist-scale indicators table,
  `mypy --strict` on `engine/`
- `.planning/ROADMAP.md` Phase 4 section — full success criteria and requirement list
  (DATA-06, DATA-07, IND-01..07, LEDGER-03)
- `.planning/REQUIREMENTS.md` — exact requirement text for DATA-06/07, IND-01..07, LEDGER-03

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/etl/calendar.py` (`is_trading_day`, `trading_days_between`, `previous_trading_day`) —
  IND-06's "count trading days from the calendar oracle, never weekdays" requirement is already
  solved by this Phase 3 module; Phase 4 consumes it, does not reimplement it.
- `engine/etl/db.py` (`connect`, `apply_schema`, `upsert_many`) — the shared Postgres access
  layer every Phase 3 ETL module uses; the indicators-table writer should follow the same
  pattern.
- `engine/schema/corporate_action.py` / `engine/schema/prediction.py` — Pydantic schema
  conventions (`extra="forbid"`, `model_validator(mode="after")` for cross-field coherence) to
  mirror for any new Phase 4 schema types.

### Established Patterns
- Every fact table carries `source TEXT NOT NULL` and `as_of DATE NOT NULL` (DATA-16) — the new
  `indicators` table should follow this even though it's derived, not ingested.
- Structural gaps get documented as accepted overrides at verification time (GOV-04 precedent),
  not silently worked around or left to block a phase indefinitely — this is now the explicit
  plan for IND-05's 2-vs-3 gap (D-02 above).
- `pyproject.toml` currently has no TA-Lib, no `pandas-ta-classic`, no `syrupy`/`pytest-golden` —
  all need to be added as this phase's first task.

### Integration Points
- Reads from: `ohlcv`, `flow`, `index_daily`, `corporate_actions`, `ticker_flags` (all Phase 3
  tables) plus `ledger/manual_corporate_actions.jsonl` and `ledger/predictions.jsonl`.
- Writes to: `ohlcv.adj_factor` (update in place), a new `indicators` table, and populates the
  graded fields on `ledger/predictions.jsonl` rows (via LEDGER-03's grader — though wiring the
  grader into the daily engine automatically is LEDGER-04, deferred to Phase 6; this phase only
  needs the grader to exist as a callable pure function).

</code_context>

<specifics>
## Specific Ideas

No specific UI/format requirements — this is a compute-only phase (no daily brief, no chat
surface). The operator's clearest instruction was procedural: match the GOV-04 override pattern
exactly for documenting the IND-05 gap, rather than inventing a new documentation convention.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. No todos were pending to fold in or defer.

</deferred>

---

*Phase: 04-adjusted-series-indicators-grading-primitives*
*Context gathered: 2026-08-17*
