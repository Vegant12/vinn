# Phase 6: Daily Brief & Ledger Automation - Context

**Gathered:** 2026-08-22
**Status:** Ready for planning

<domain>
## Phase Boundary

A single committed markdown file per trading day that a human reads in thirty seconds and acts on rarely — produced with no MCP server, no LLM, and no tokens on a quiet day. This phase wires: (1) the daily brief renderer reading Phase 5's already-persisted `triggers`/`risk_verdicts` output, (2) automatic prediction grading (LEDGER-04, wiring the already-built `grade()` function), and (3) a runtime human-override mechanism (OVR-01..03). No new evaluation logic — trigger/risk computation is Phase 5's completed work; this phase renders and operationalizes it.

</domain>

<decisions>
## Implementation Decisions

### Data Gap Tiers (BRIEF-08, BRIEF-09)
- **D-01:** STRUCTURAL (permanent, silent — omitted from the brief entirely): the `T_COMMODITY` stub for non-mining tickers (per Phase 5 D-12), any field sourced only from a paid vendor tier (foreign-flow/broker-summary depth beyond IDX's own `GetStockSummary`), KSEI monthly ownership data being "stale" between monthly publish dates.
- **D-02:** DEGRADED (stale-but-recoverable, visible caution marker inline, non-blocking): `STALE_DATA` from a failed IDX fetch (Cloudflare 403/challenge, retry expected to succeed tomorrow).
- **D-03:** BLOCKING and the BRIEF-09 refusal rule: narrow and mechanical — trace the fired trigger's rule definition to the specific indicator/price/flow fields it directly reads; if any of those specific fields are unevaluable (missing/stale) for this (ticker, date), refuse the rating change. A gap in an unrelated field (e.g. KSEI ownership) does NOT block a rating change driven by a price trigger. Everything else in the brief renders normally even when one ticker is blocked.
- **D-04:** Rendering: structural gaps are never shown (permanent + expected = noise if repeated daily). Degraded gaps render as an inline caution marker next to the affected item. Blocking gaps render as an explicit "RATING CHANGE REFUSED" block naming the specific missing field and the trigger it blocked.
- **Note:** No existing mechanism in the codebase implements this taxonomy — Phase 5 only has binary evaluable/unevaluable (`unevaluable_count`). This is genuinely new specification surface for Phase 6, informed by but not equal to `unevaluable_count`/`STALE_DATA`.

### No-LLM Assessment Text (BRIEF-04)
- **D-05:** For a TRIGGERED, NO ACTION row, render the trigger name plus the specific evidence values that fired it (e.g. "T_MOMENTUM: RSI 14 = 78.2 (threshold 70)"), pulled directly from the trigger's stored `evidence` dict (`TriggerRow.evidence`, JSONB). No interpretation, no invented commentary — replaces the blueprint Appendix A.2 example's LLM-style prose ("Thesis intact. Momentum extension...") which does not apply to this LLM-free phase.
- **D-06:** No separate reason code for "needing no action" — section placement (DECISIONS NEEDED vs TRIGGERED, NO ACTION) is itself the signal, derived from the trigger's existing `always_escalates`/`muted` classification already computed by Phase 5's engine. No new field needed.

### Override Mechanism (OVR-01, OVR-02, OVR-03)
- **D-07:** Storage: append-only JSONL log at `ledger/overrides.jsonl`, mirroring the `event_log.py` append-only, git-diffable pattern already established for STATE-07. One row per override event. This is authoritative — no separate Postgres table for v1.
- **D-08:** Scope confirmed as all three categories named in OVR-01 (do not narrow silently against the requirement wording "an assessment, a materiality judgment, or a risk block"):
  1. A `risk_verdict` BLOCK → proceed anyway (the anchor case, built first).
  2. A fired trigger's materiality/escalation classification (human reclassifies engine's always_escalates/muted call for this specific instance).
  3. BRIEF-09's rating-change refusal itself (human overrides a blocking-data-gap refusal to force the rating through) — highest-stakes type.
  All three share the same storage/schema — marginal cost to include all three is low once the mechanism exists.
- **D-09:** Relationship to `policy/muted_triggers.yml`: complementary, not overlapping. Muting is a standing policy edit (git-committed YAML, applies going forward to a ticker+trigger_id pair). An override is a one-time, dated, reasoned event on one specific brief's output — logged, does not change the ruleset. Do not unify these mechanisms.
- **Reminder from OVR-02:** every override requires free-text reason, never a menu selection — enforce this at the schema/validation level (reject empty or enum-only reason fields).

### Ledger Automation & Scorecard (LEDGER-04, LEDGER-05, LEDGER-06)
- **D-10:** Maturity detection: at the top of the daily engine invocation, scan `ledger/predictions.jsonl` for rows where `matures_at <= today AND graded_at IS NULL`. No new trigger type or schedule mechanism — a straightforward date-comparison scan, since `predictions.jsonl` already carries `matures_at`.
- **D-11:** `grade()` inputs: `outcome_px` = ticker OHLCV close on `matures_at`; `bench_start`/`bench_end` = IHSG index_daily close on `made_at` and `matures_at` respectively. Both are straightforward lookups against tables Phase 3/4 already populate — no change to the grader's pure-function contract (`engine/compute/grader.py`).
- **D-12:** `reports/scorecard.md` content (all raw counts, no interpretation, per LEDGER-05):
  1. Overall hit rate (excluding HOLD/null per Phase 4 D-05) + graded-prediction count vs the UNCALIBRATED threshold.
  2. Breakdown by rating type (BUY/STRONG_BUY vs SELL/STRONG_SELL hit rates, separately).
  3. Breakdown by conviction level (1–5), cross-referencing `policy/conviction-scale.md`'s probability mapping against actual hit rate per bucket.
- **D-13 (revised 2026-08-22, during plan-phase research):** `policy/conviction-scale.md` already declares the UNCALIBRATED threshold ("20 graded (matured) predictions", Phase 1/POL-03). No new value is added to `policy/IPS.md` — `reports/scorecard.md` generation code reads the existing `conviction-scale.md`/`.yml` value as the single canonical source, avoiding the two-source drift risk `test_conviction_prose_matches_yaml` already guards against for the probability mapping. The original D-13 (new dated value in IPS.md) is superseded.

### Market Context Scope (BRIEF-03)
- **D-14 (added 2026-08-22, during plan-phase research):** `ohlcv`/`flow` are ingested only for `universe/tracked.yml`'s tracked tickers, not IDX's full ~963-ticker exchange. BRIEF-03's "market-wide foreign net" is computed and labelled as **tracked-universe** foreign net (e.g. "Tracked-universe foreign net", not "Market-wide") — the data that actually exists. A true exchange-wide figure would require new ETL scope and is explicitly out of this phase's boundary.

### Claude's Discretion
- Exact markdown structure/section ordering of the brief beyond what BRIEF-03..09 and Appendix A.1/A.2 already specify.
- File naming convention for `reports/daily/{date}.md` (Appendix A already implies date-keyed filenames — exact format left to planner).
- Internal implementation of the "trace trigger to its rule's required fields" lookup for BRIEF-09 (e.g. a per-trigger_id field-dependency table).
- Exact JSONL schema field names for `ledger/overrides.jsonl` (categories and free-text-reason requirement are locked; field naming is planner's call, informed by `event_log.py`'s existing shape).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 6 requirements & roadmap
- `.planning/ROADMAP.md` — Phase 6 section (success criteria, dependencies)
- `.planning/REQUIREMENTS.md` — BRIEF-01..09, LEDGER-04..07, OVR-01..03

### Blueprint sections
- `IDX_RESEARCH_BLUEPRINT.md` §7.4 — trigger engine flow diagram; literal quiet-day contract ("if nothing fired, write `reports/daily/DATE.md` = NO CHANGE, exit, zero LLM cost")
- `IDX_RESEARCH_BLUEPRINT.md` Appendix A.1/A.2 — example quiet-day and action-day brief formats (superseded in part by D-05: no LLM assessment text)
- `IDX_RESEARCH_BLUEPRINT.md` Appendix B — "definition of done" checklist including "you have overridden the system at least once and written down why" (OVR-01/02)
- `IDX_RESEARCH_BLUEPRINT.md` §5.2/§5.2b — position/watchlist file `## Data gaps` section (existing unstructured per-file convention; BRIEF-08's tiers are new structured surface, not a replacement for this)
- `IDX_RESEARCH_BLUEPRINT.md` §5.1 — `predictions` table DDL is historical/superseded; use `engine/schema/prediction.py` as current truth

### Existing code Phase 6 integrates with
- `engine/compute/grader.py` — `grade()`, pure function, already built (LEDGER-03 complete)
- `engine/schema/trigger.py` — `TriggerRow`, `TriggerRunRow` (per-date row even when quiet, per Phase 5 D-07)
- `engine/schema/risk_verdict.py` — `RiskVerdictRow` (PASS/WARN/BLOCK, pre-formatted display strings, writes on every date per RISK-06)
- `engine/schema/prediction.py` — `PredictionRow` with `graded_at`/`outcome_px`/`raw_return`/`bench_return`/`alpha`/`hit` fields present but null
- `engine/checks/event_log.py` — append-only log pattern to mirror for `ledger/overrides.jsonl`
- `policy/muted_triggers.yml` — existing standing-mute mechanism, complementary to but distinct from OVR
- `policy/IPS.md` — dated policy-value convention (portfolio value, grandfathered breaches) to extend for the UNCALIBRATED threshold
- `policy/conviction-scale.md` — conviction 1–5 probability mapping, referenced by scorecard conviction breakdown
- `ledger/predictions.jsonl` — prediction ledger, source for maturity scan

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/compute/grader.py::grade()` — done, pure function, ready to wire into LEDGER-04.
- `engine/schema/trigger.py`, `engine/schema/risk_verdict.py` — typed Postgres rows already designed with brief-rendering in mind (`RiskVerdictRow` stores `limit_value`/`observed_value` as pre-formatted display TEXT specifically so the brief never re-derives units).
- `engine/checks/event_log.py` — append-only log implementation pattern to reuse for `ledger/overrides.jsonl`.
- `scripts/build_ledger.py` — existing ledger builder (LEDGER-01/02), context for how `ledger/predictions.jsonl` is structured and maintained.

### Established Patterns
- Degrade-not-crash / `STALE_DATA` posture from Phase 2/3, formalized into three tiers in this phase.
- Typed-column discipline (not JSONB) across `indicators`, `triggers`, `risk_verdicts` — carry into any new tables/fields this phase adds.
- Dated, operator-declared values live in `policy/IPS.md` (portfolio value, grandfathered breaches) — same convention for the UNCALIBRATED threshold.
- Documentation-only override precedent from GOV-04 (Phase 1) and the IND-05 corp-action gap (Phase 4) — structurally similar to but distinct from OVR's *runtime* override (this is a live, dated, reasoned event log, not a one-time phase-verification sign-off).

### Integration Points
- `reports/daily/` — empty scaffolded directory (`.gitkeep` only) — target for the brief renderer's output.
- `reports/scorecard.md` — does not exist yet — target for LEDGER-05.
- `ledger/overrides.jsonl` — does not exist yet — target for OVR-03's log.
- Daily engine invocation point (wherever Phase 5's trigger/risk engine is invoked per trading day) is where LEDGER-04's maturity scan and the brief-write step both attach.

</code_context>

<specifics>
## Specific Ideas

No specific visual/format mockups beyond IDX_RESEARCH_BLUEPRINT.md Appendix A.1/A.2, which remain the reference examples for quiet-day and action-day structure — with the explicit correction that the LLM-style assessment prose in Appendix A.2 is replaced by mechanical evidence-value rendering (D-05), since this phase has no LLM tier.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. One scope-narrowing attempt (limiting OVR-01 to risk_verdict overrides only) was caught and reversed in-session (see D-08) rather than silently accepted, since it conflicted with REQUIREMENTS.md's OVR-01 wording.

</deferred>

---

*Phase: 06-daily-brief-ledger-automation*
*Context gathered: 2026-08-22*
