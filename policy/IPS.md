# Investment Policy Statement (IPS)

**Dated:** 2026-08-06 — the date the operator's weights and breach status were captured (D-09).
This document is not re-dated at execution time; the numbers below reflect the book as it stood
on 2026-08-06, and every dated entry in `## Grandfathered Breaches` refers to that date.

## Scope

Equities only, listed on IDX. No options, bonds or derivatives — this is a project-wide rule
(`PROJECT.md`, `CLAUDE.md`). Single operator, personal research, never distributed.

Weights throughout this document are **percent of the equity portfolio, not of total net worth**
(D-05); cash is a separate 19.5% sleeve outside the equity book as of 2026-08-06.

Every limit in this document applies to `positions/` files with `status: HOLDING`. A `SOLD`
position stays in `positions/` as the historical record and contributes nothing to any
concentration, sector or top-5 computation; a `watchlist/` entry has no weight and is never
counted.

## Portfolio Value

**Total equity portfolio value:** Rp 523,049,803
**As of:** 2026-08-17

An operator-maintained dated snapshot, mirroring `## Grandfathered Breaches` below (D-10). It is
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

## Position Sizing

| Limit | Value | Action on breach |
|---|---|---|
| Single position | ≤ 30% | Block increase |
| Single position, conviction ≤ 3 | ≤ 15% | Block increase |
| Sector | ≤ 50% | Block increase |
| Top-5 concentration | ≤ 90% | Warn |

These are **deliberately looser than blueprint §7.3's defaults** (8% / 4% / 30% / 55%), set by the
operator for a sub-five-position book. Blueprint §7.3's numbers do **not** apply to this project —
they were derived for a diversified book this portfolio is not yet at, and applying them verbatim
would fire the risk checker on every single run until the book diversifies, training the operator
to ignore it.

## Liquidity

Position value ≤ 20 × `adtv20_idr` ÷ 100 (blueprint §7.3, RISK-02). `adtv20_idr` must be the
**median of IDX-reported turnover** carrying explicit provenance.

**The gate fails closed:** when `adtv20_idr` is derived rather than reported — or is `null`, which
is its state for every position until the Phase 3/4 data plane exists — new entries are blocked.
This is consistent with the freeze already in effect under `## Grandfathered Breaches` — no new
purchases are permitted in the breached names regardless, so the liquidity gate's null state does
not change today's behaviour, only future behaviour once the data plane exists.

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

## Grandfathered Breaches

Dated **2026-08-06** (POL-02).

| Subject | Weight | Applicable cap | Basis | Status |
|---|---:|---:|---|---|
| BBCA | 28.7% | 15% | conviction 3 → conviction ≤ 3 cap | **BREACHED — grandfathered 2026-08-06** |
| BBRI | 42.2% | 30% | conviction 4 → single-position cap | **BREACHED — grandfathered 2026-08-06** |
| CBDK | 9.6% | 15% | conviction 3 → conviction ≤ 3 cap | Compliant |
| Financials sector (BBCA + BBRI) | 70.9% | 50% | sector cap | **BREACHED — grandfathered 2026-08-06** |
| Top-5 concentration | 80.5% | 90% | top-5 cap | Compliant |

The Financials classification of BBCA and BBRI above is a manual call made for Phase 1; the
authoritative sector taxonomy arrives in Phase 3 from IDX `GetCompanyProfiles`'s
`Industri`/`SubIndustri` fields, and this table will be re-derived against it once that data plane
exists.

### Resolution policy — freeze only

**What was chosen:** freeze only. No forced trim, no scheduled trim, no target exit date for any
of the three breaches above.

**What the freeze actually forbids:** no new purchases in BBCA, no new purchases in BBRI, and no
new purchase of any name that would deepen the Financials sector breach — until each is back under
its respective cap. This also blocks **promoting a Financials name out of `watchlist/` into
`positions/` while the sector breach stands** — a promotion is a purchase, and the freeze would
otherwise be silently routed around by the two-directory lifecycle. A model or the operator
attempting to promote a Financials-sector watchlist name to `HOLDING` while BBCA+BBRI remain above
the 50% sector cap is making exactly the purchase this freeze forbids, and must not proceed.

**Why a forced trim was rejected:** the operator's judgment is that a schedule-driven sale of a
position whose thesis is intact would be turnover generated by a rule rather than by evidence,
which is the behaviour this whole system is designed to suppress. Selling to satisfy a limit that
was itself set after the position existed would be optimising the paperwork, not the book. The
caps in `## Position Sizing` were written this week; the positions predate them. Punishing an
intact thesis for a limit it could not have known about would substitute rule-following for
judgment — the opposite of what this system exists to do.

**The condition that closes each exception:** weight back under cap — reached either by growth of
the rest of the book (new positions added elsewhere, diluting BBCA/BBRI/Financials as a share of
the whole) or by an exit driven by a real trigger (`T_STOP`, `T_FLAG`, or a broken thesis). Not by
the calendar. There is no target date at which the freeze is expected to lift; it lifts when the
underlying number actually changes.

**This is open-ended, and that is deliberate.** An explicit, dated, reasoned exception beats
silent tolerance. Re-read this section at every calibration review (see
`policy/conviction-scale.md`) so it never quietly ages into an unnoticed violation.

**How Phase 5 must treat it** (RISK-04): a grandfathered breach warns without blocking for the
existing position, while an equivalent *new* breach — a fresh purchase that would create a
position over 30%, or over 15% at conviction ≤ 3, or push the Financials sector over 50% — blocks.
Grandfathering applies only to the three named exceptions above as they stood on 2026-08-06; it is
not a general license to exceed the caps.

## Review

This document is re-read at each calibration review (see `policy/conviction-scale.md`) and
whenever a position's conviction changes, because a conviction change moves the applicable
single-position cap between 30% and 15% — a position held at conviction 4 that drops to conviction
3 becomes subject to the tighter cap immediately, and this document is the place that cap is
defined.
