---
# REFL-06 / D-07 (Phase 18): minimum number of distinct cited instances before a reflection
# pattern may be promoted to an active lesson. Operator constant; read by
# engine/reflection/loaders.py::load_lesson_floor. Integer >= 1.
min_lesson_occurrences: 3
---
# Investment Policy Statement (IPS)

**Dated:** 2026-08-06 — the date the operator's weights were first captured (D-09). **Amended
2026-10-02** (Phase 17): the position-size caps and the grandfathered-breach exceptions were removed;
see `## Position Sizing — removed`.

## Scope

Equities only, listed on IDX. No options, bonds or derivatives — this is a project-wide rule
(`PROJECT.md`, `CLAUDE.md`). Single operator, personal research, never distributed.

Weights throughout this document are **percent of the equity portfolio, not of total net worth**
(D-05); cash is a separate 19.5% sleeve outside the equity book as of 2026-08-06.

Every limit in this document applies to `positions/` files with `status: HOLDING`. A `SOLD`
position stays in `positions/` as the historical record and contributes nothing to any limit in
this document; a `watchlist/` entry has no weight and is never counted.

## Portfolio Value

**Total equity portfolio value:** Rp 523,049,803
**As of:** 2026-08-17

An operator-maintained dated snapshot (D-10). It is
not derived and not computed: no share-count field exists in `positions/*.md` by design
(`engine/schema/position.py`), and every weight in this document is a *percent of the equity
portfolio*, so the absolute IDR size of a position is uncomputable without this number.

`position_value_idr = current_weight_pct / 100 x 523,049,803` for every evaluation date until the
operator updates the figure above. The engine reads this section directly
(`engine/risk/portfolio.py`); the two bold lines above are a parsed contract, not decoration —
reformatting them breaks `RISK-02` and `T_VALUE_DRY` loudly rather than silently, which is the
intended behaviour.

Two consumers, and they use different multiples on purpose:
- **`T_VALUE_DRY`** (blueprint 7.2): fires when `adtv20_idr < position_value_idr x 20`.
- **`RISK-02`** (`## Liquidity` above, this document): breaches when
  `position_value_idr > 20 x adtv20_idr / 100`.
These are not the same threshold and neither is a typo for the other. Blueprint 7.2 governs the
trigger; this document governs the risk limit. Any future harmonisation is an operator decision
recorded here, not a code cleanup.

## Position Sizing — removed

**No position-size limit applies.** There is no single-position cap, no conviction-linked cap, no sector
cap and no top-5 concentration cap. Removed **2026-10-02** (Phase 17, RISK-07..RISK-09).

**Why they were removed.** On a three-name book the three caps fired on the same underlying fact wearing
different hats — BBCA + BBRI at 70.9% Financials *is* the single-position concentration — so they breached on
every run and were excused on every run by the grandfathered-breach exceptions: a safety check that fires
every day and is waved through every day is the "wallpaper" this document's original limits were written to
avoid. The operator wants no limit on how large a position may be. What remains are the limits that measure
exitability and data integrity rather than concentration preference: `## Liquidity` (RISK-02),
`## Ticker Flags` (RISK-03) and the correlated-cluster warning (RISK-05: three or more positions with 120-day
return correlation above 0.75 warns).

**What went with them.** The `## Grandfathered Breaches` section, its freeze-only resolution policy and
`policy/grandfathered_breaches.yml` retired with the caps they existed to excuse. The freeze no longer applies:
no purchase of BBCA, BBRI or any Financials name is blocked by sizing policy.

**Where the old text lives.** The removed sizing table, the grandfathered-breach table and the freeze policy are
preserved verbatim in `docs/archive/phase-17-retired-caps/` and in git history. They are a record, not policy in
force.

## Liquidity

Position value ≤ 20 × `adtv20_idr` ÷ 100 (blueprint §7.3, RISK-02). `adtv20_idr` must be the
**median of IDX-reported turnover** carrying explicit provenance.

**The gate fails closed:** when `adtv20_idr` is derived rather than reported — or is `null`, which
is its state for every position until the Phase 3/4 data plane exists — new entries are blocked.

## Ticker Flags

Any special notation, suspension, unusual market activity, or full-call-auction flag blocks entry
and forces review (RISK-03). No exceptions, no override at the IPS level.

## Exclusions

None beyond the project-wide equities-only rule (D-14). `universe/excluded.yml` is scaffolded
empty. Exclusions are added later with a dated reason.

## Turnover Ceiling

≤ 30% per year (D-11).

**Pre-committed response on breach:** pause all new position entries for the remainder of the
period. Existing positions may still be trimmed or exited. This is pre-committed, not
discretionary — the point of writing it down before the breach is that the response is not
renegotiated in the moment.

## Minimum Holding Period

**None.** The only exit gates are the stop-loss level and always-escalating risk triggers
(`T_STOP`, `T_FLAG`). No cooling-off period beyond what the Phase 5 trigger engine already
enforces. This is a deliberate choice, not an omission (D-12) — the system's exit logic is driven
by evidence (a broken thesis, a triggered stop) rather than by a calendar, and a minimum holding
period would contradict that by keeping capital in a position purely because insufficient time has
passed.

## Monthly Token Budget

**$20/month** of Claude API/subscription spend, checked before expensive pipelines (D-13, PIPE-15).
This is a separate line from the $50/month infrastructure budget in `CLAUDE.md` — that budget
covers hosting, database and compute; this one covers LLM usage.

## LLM Run Ceilings

Dated **2026-08-25** (PIPE-15, D-09/D-10). These are the numbers
`engine/analysis/budget.py` parses; editing them here changes the gate, and the diff records
who changed it and when.

**As of:** 2026-08-26
**Monthly token ceiling:** 12,600,000 tokens
**Per-run token ceiling:** 1,260,000 tokens
**Per-agent token ceiling:** 210,000 tokens
**Per-agent USD circuit-breaker:** $1.50

**How these were derived.** D-10 declared 100k tokens/run as a starting point and invited a
documented revision. 09-RESEARCH.md then measured, empirically against this repo's own
`.mcp.json`, **44,000–69,000 tokens of pure MCP schema-loading overhead per fresh headless
session, before a single tool call executes**. Three subprocesses on one triggered ticker
(2 analysts + R3) therefore start at ~150k–210k tokens of overhead alone, so a 100k
*whole-pipeline* ceiling would abort every run on connection cost. The revision, per
09-RESEARCH.md Pitfall 1's explicit recommendation, is to keep 100k as a **per-agent** ceiling
(≈70k worst-case overhead + ≈30k of real analysis, against blueprint §12.4's 30–60k estimate for
all of P1) and to add the two aggregate ceilings above.

- **Per-run 600,000** = 6 agent invocations × 100k. A normal triggered day touches one or two
  tickers; two tickers × (2 analysts + 1 R3) is 6 invocations. A run needing more than that is
  not a normal day and should stop and say so rather than spend its way through.
- **Monthly 6,000,000** = 10 full-ceiling triggered days. TRIG-06's calibration gate holds the
  quiet-day rate above 80%, so a 20-trading-day month is expected to trigger on ~4 days; 10
  gives 2.5× headroom before the gate bites.
- **Per-agent USD $1.50** is a *runaway circuit-breaker*, not a spend budget. Per D-02, billing
  is subscription-based and the CLI's `total_cost_usd` is an estimate the CLI reports regardless
  of plan — no dollars are charged against it. The research spike measured $0.215 for one
  trivial tool call in a two-server session; $1.50 is ~7× that, comfortably above a real analyst
  turn and low enough that a looping agent aborts. It is passed to each subprocess as
  `--max-budget-usd`.

**Revised 2026-08-26 after Spike 3 measurement.** Plan 09-07 ran the real two-probe reachability
spike (`scripts/spike3_probe.py`) on the operator's own production host: the `a-tier` probe (the
worst-case server set — idx-data + idx-journal, one trivial `journal_health` tool call) measured
**M = 174,889 tokens** (`input_tokens + output_tokens + cache_creation_input_tokens +
cache_read_input_tokens`, the same sum `engine/analysis/cli_result.py::parse_cli_result` uses),
at `total_cost_usd = $0.1983`. This exceeds the 70,000-token assumption the original derivation
above was built on by more than double, so the ceilings are revised per plan 09-07's mechanical
rule rather than left standing on a falsified assumption:

- **Per-agent** = `ceil((M + 30,000) / 10,000) * 10,000` = `ceil((174,889 + 30,000) / 10,000) *
  10,000` = `ceil(20.4889) * 10,000` = `21 * 10,000` = **210,000 tokens**. The `+30,000` is the
  same real-analysis allowance the original derivation used, now added to the *measured* overhead
  instead of the assumed 70,000.
- **Per-run** = `6 * 210,000` = **1,260,000 tokens**, unchanged 6x-per-agent relation.
- **Monthly** = `10 * 1,260,000` = **12,600,000 tokens**, unchanged 10x-per-run relation.
- **Per-agent USD circuit-breaker** stays at **$1.50** — neither probe's `total_cost_usd`
  ($0.1983 for `a-tier`, $0.19703 for `r3`) exceeded $1.50, so the revision condition for that
  line does not fire.

Raw evidence: `.planning/phases/09-analysis-pipeline/spike3/summary.json`,
`a-tier.stdout.json`, `r3.stdout.json`. Full verdict and evidence table:
`.planning/phases/09-analysis-pipeline/09-SPIKE3.md`.

The `## Monthly Token Budget` section above stays the standing $20/month subscription-headroom
declaration; the token ceilings here are what `RunLogRow.token_usage` is actually measured
against, because that field records tokens, not dollars.

## Review

This document is re-read at each calibration review (see `policy/conviction-scale.md`). Since
2026-10-02 a conviction change no longer moves any position-size limit, because none applies.
