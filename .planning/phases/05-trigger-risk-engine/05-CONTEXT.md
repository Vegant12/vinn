# Phase 5: Trigger & Risk Engine - Context

**Gathered:** 2026-08-17
**Status:** Ready for planning

<domain>
## Phase Boundary

For any trading date, deterministic code decides which `positions/` entries with `status: HOLDING`
deserve attention (all 16 blueprint §7.2 trigger rules plus a distinct auto-rejection trigger) and
whether the book sits inside `policy/IPS.md`'s limits (§7.3 risk checks) — reading position files
directly from git with no journal service present, and tuned via a replayed year of history until
it stays quiet on more than 80% of trading days before the LLM tier is wired in Phase 9.

New capabilities (the daily brief itself, journal writes, LLM-tier dispatch) belong to Phases 6, 8,
and 9 respectively and are out of scope here.

</domain>

<decisions>
## Implementation Decisions

### Absolute Liquidity Floors (TRIG-04)
- **D-01:** Floors for `T_MOVE`/`T_VOLUME` are derived **per-ticker** from that ticker's own
  historical move/volume distribution — not one universal floor applied to every tracked ticker.
  CBDK (thin) gets a floor sized to CBDK; BBCA does not constrain it.
- **D-02:** The floor is derived from a **percentile of the ticker's own historical daily
  move-in-IDR and daily volume** (e.g. median/P25-style), not a fixed multiple of `adtv20_idr`.
  `adtv20_idr` measures turnover, not move size — the mapping from turnover to a move-size floor
  would be indirect. Exact statistic is Claude's discretion during calibration, informed by what
  the real historical data shows.

### Calibration Methodology (TRIG-06 gate)
- **D-03:** The replay projects **today's live position levels** (`buy_zone`/`stop`/`targets`/
  `conviction`) back as a constant across the full historical replay window. BBCA/BBRI/CBDK were
  only formally covered ~a week ago (see `01-CONTEXT.md`), so restricting the window to
  `first_covered`-forward would be too short to say anything meaningful about an 80% rate. This is
  a **synthetic backtest** and any report or code comment describing it must label it as such —
  never presented as "what would have actually fired historically."
- **D-04:** If the first replay pass misses 80%, thresholds are tuned **by hand, one time**,
  following the `IND-05` precedent already in this repo (`engine/tests/test_ca_replay.py`):
  inspect what actually fired, adjust ratio/floor constants with a documented rationale, re-run,
  repeat until >80%, then hardcode the final constants. **No runtime or automated threshold
  search** — this repo's established pattern is evidence-derived hardcoded constants, not a
  tuning algorithm.
- **D-05:** The calibration replay becomes a **permanent CI-gated test** (same shape as
  `test_ca_replay.py` — a phase gate, not a checklist item) asserting the >80% quiet-day rate
  continues to hold on every future engine change, not a one-off script discarded after Phase 5.

### Output Persistence
- **D-06:** Fired triggers and risk verdicts are persisted to **new typed Postgres tables**
  (mirroring `indicators`' typed-column design — see `04-CONTEXT.md` D-06's rationale, which was
  written specifically to give "Phase 5's trigger engine plain SQL comparisons instead of JSONB
  key extraction"), not returned as function output alone.
- **D-07:** **Every evaluated date writes a record, even a quiet day** with nothing to report.
  This distinguishes "ran, found nothing" from "never ran," which OPS-03 (idempotent reruns) and
  OPS-04 (dead-man's-switch, Phase 7) both need, and gives the TRIG-06 replay an honest
  denominator (days evaluated) rather than counting only days with rows.

### Trigger Mute Storage (TRIG-07)
- **D-08:** Mutes live in a new **human-edited policy YAML file** (e.g.
  `policy/muted_triggers.yml`), following the same pattern as the existing
  `policy/auto_rejection_regimes.yml` — operator-authored, git-diffable, engine reads it
  read-only. A mute is a policy decision, not derived data, so it belongs with the other policy
  files (CLAUDE.md: "diff history is the product feature").
- **D-09:** A mute entry names **both the ticker and the specific trigger rule ID** (e.g. CBDK +
  `T_RSI`), not the whole ticker at once — finer control than an all-or-nothing per-ticker mute.
  **Always-escalating triggers (`T_VALUE_DRY`, `T_STOP`, `T_FLAG`) must be rejected as mute
  targets** — the blueprint §7.2 hard rule that these "bypass any suppression logic" forbids
  muting them, and the mute-file validator should enforce this rather than trust the operator not
  to try.

### Portfolio Value (blocks TRIG-04 T_VALUE_DRY and RISK-02 — surfaced by 05-RESEARCH.md Open Question #1)
- **D-10:** `position_value_idr` is uncomputable without a total equity portfolio value in IDR —
  nothing in the repo stores this. Add a new dated field to `policy/IPS.md`, mirroring the existing
  `## Grandfathered Breaches` dated-snapshot convention (e.g. `## Portfolio Value`, value + as-of
  date, operator-updated by hand — not derived, not a share-count computation).
- **D-11:** Today's value: **Rp 523,049,803 as of 2026-08-17**. `position_value_idr =
  current_weight_pct / 100 × 523_049_803` for any evaluation date until the operator updates the
  field. Plans should write this literal figure into the IPS.md task rather than leaving it as an
  operator TODO.

### T_COMMODITY Data Availability (05-RESEARCH.md Open Question #2)
- **D-12:** `T_COMMODITY` ships as an explicit "data unavailable, not evaluated" stub in Phase 5
  (mirroring `auto_rejection.py`'s unconfirmed-regime pattern) — it must never silently evaluate to
  "did not fire," which would inflate the TRIG-06 quiet-day rate with a rule that never had a
  chance to fire. Real commodity-series ingestion (coal/nickel) is out of scope for Phase 5 and
  becomes a backlog item, not a `DATA-15`-shaped task pulled into this phase.

### Grandfathered Breach Data (05-RESEARCH.md Open Question #3)
- **D-13:** RISK-04 reads a new structured `policy/grandfathered_breaches.yml` companion file, not
  `policy/IPS.md`'s Markdown table directly — mirrors `auto_rejection_regimes.yml`'s "policy as
  versioned data, not prose to scrape" pattern. `IPS.md`'s prose table remains for human readers;
  the YAML is the engine's read path, generated/maintained alongside the prose.

### Claude's Discretion
- Exact table/column names and schema for the new `triggers`/`risk_verdicts` tables (D-06),
  following the `indicators` table's typed-column precedent in `infra/schema.sql`.
- Exact percentile/statistic used to derive per-ticker liquidity floors (D-02).
- The risk-verdict object shape (PASS/WARN/BLOCK + evidence) — an implementation detail, not
  raised as a gray area in discussion.
- Correlated-cluster check (RISK-05) implementation: the spec is already fully numeric in
  `policy/IPS.md` (≥3 positions, 120-day return correlation > 0.75). With only 3 holdings today
  this check may rarely or never fire, but it should still be implemented per spec — for when the
  book grows, not deferred.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Trigger and risk rules (the spec)
- `IDX_RESEARCH_BLUEPRINT.md` §7.2 — the 16 trigger rules table, conditions, classes, and the
  always-escalates hard rule
- `IDX_RESEARCH_BLUEPRINT.md` §7.3 — risk limit checks (position/sector/top-5 concentration,
  liquidity, flags, correlated cluster), and the `positions/` `status: HOLDING` scope rule
- `IDX_RESEARCH_BLUEPRINT.md` §7.4 — trigger engine flow (ingest → indicators → load positions →
  evaluate → risk → publish or no-op)
- `policy/IPS.md` — **the authoritative limit values**, deliberately looser than blueprint §7.3's
  defaults for a sub-5-position book (30%/15% single position, 50% sector, 90% top-5, not
  8%/4%/30%/55%); also defines RISK-04's exact grandfathered-breach-warns/new-breach-blocks
  behavior, the liquidity gate's fail-closed-on-null rule, and that ticker flags block with no
  exceptions
- `.planning/ROADMAP.md` (Phase 5 section) — goal, requirements (TRIG-01..07, RISK-01..06), and
  the five success criteria including the calibration gate

### Existing schema and code to reuse
- `engine/schema/position.py` — `PositionHolding`/`PositionSold` frontmatter schema;
  `current_weight_pct` and `position_cap_pct` are **stored in frontmatter, not computed live**
  from a share count (no share-count field exists) — RISK-01 reads these fields as-is
- `engine/schema/indicator.py` — `IndicatorRow`/`INDICATOR_COLUMNS`, the typed-column pattern to
  mirror for the new `triggers`/`risk_verdicts` tables; field names triggers key off (`rsi14`,
  `sma50`/`sma200`, `adtv20_idr`, `realized_vol60`, etc.)
- `infra/schema.sql` — existing table DDL patterns (`indicators`, `ticker_flags`,
  `corporate_actions`); the comment at the `indicators` table explicitly names Phase 5 as the
  reason for typed columns over JSONB
- `engine/etl/ticker_flags.py` — `limit_hit` (`NONE`/`ARA`/`ARB`) is the evidence source for
  TRIG-02's auto-rejection trigger, already computed in Phase 3
- `engine/etl/auto_rejection.py` — regime-band lookup and pure limit-hit classifier
- `engine/journal/frontmatter_io.py` (`read_thesis_file`) + `engine/checks/validate_positions.py`
  (`DEFAULT_GLOB = "positions/*.md"`) — the existing pattern for reading `positions/*.md` from a
  shallow git clone, directly reusable for TRIG-05
- `policy/auto_rejection_regimes.yml` — the YAML-policy-file precedent to follow for the new
  `policy/muted_triggers.yml` (ruamel round-trip, `extra="forbid"` Pydantic schema)
- `engine/tests/test_ca_replay.py` — the IND-05 phase-gate pattern (fixtures + live-DB assertions,
  CI-gated) that TRIG-06's calibration replay test should structurally follow

### Related prior decisions
- `.planning/phases/04-adjusted-series-indicators-grading-primitives/04-CONTEXT.md` — D-06
  (typed-columns rationale explicitly written for Phase 5's benefit), D-07 (`adtv20_idr`
  provenance)
- `.planning/phases/01-governance-policy-thesis-foundation/01-CONTEXT.md` — position schema
  origin, `first_covered` semantics (research/coverage-start date, ~2026-08, not a purchase date)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `read_thesis_file` + the `positions/*.md` glob pattern (TRIG-05's git-read requirement is
  already solved elsewhere in the codebase)
- `IndicatorRow`/`INDICATOR_COLUMNS` typed-column pattern — copy the shape for the new tables
- `ticker_flags.limit_hit` and `auto_rejection.py`'s classifier — TRIG-02's auto-rejection
  evidence is already computed, Phase 5 just needs to read and trigger off it
- `policy/auto_rejection_regimes.yml` — direct template for `policy/muted_triggers.yml`
- `engine/tests/test_ca_replay.py` — structural template for the TRIG-06 calibration/replay CI
  gate

### Established Patterns
- Typed Postgres columns (not JSONB) at this data scale — established in Phase 4 specifically to
  serve Phase 5's `WHERE rsi14 > 70`-style queries
- `ruamel.yaml` round-trip for every policy file, so a one-line mute add stays a one-line diff
- Pydantic models with `extra="forbid"` across every schema in this repo
- CI-gated replay/golden tests as the mechanism for both correctness (IND-04/05) and, now,
  calibration (TRIG-06) — a repeated pattern, not a one-off

### Integration Points
- **Reads:** `ohlcv`, `indicators`, `corporate_actions`, `ticker_flags` (Postgres); `positions/*.md`
  (git, filtered to `status: HOLDING`); `policy/IPS.md`, `policy/auto_rejection_regimes.yml`, new
  `policy/muted_triggers.yml` (files)
- **Writes:** new `triggers` and `risk_verdicts` Postgres tables (always one record per evaluated
  date, even when empty)
- **Consumed by:** Phase 6 (daily brief reads the trigger set and risk verdict for the run date),
  Phase 8 (`get_daily_triggers` MCP tool will `SELECT` from these tables later, no rework needed)

</code_context>

<specifics>
## Specific Ideas

CBDK (thin/illiquid) vs. BBCA (liquid) is the recurring concrete example behind the
liquidity-floor decisions — the operator's core concern is that a ratio-only threshold makes CBDK
hair-trigger on ordinary noise while the same ratio is meaningful for BBCA. Every per-ticker-floor
decision (D-01, D-02) traces back to this.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. No scope creep occurred in this session.

</deferred>

---

*Phase: 05-trigger-risk-engine*
*Context gathered: 2026-08-17*
