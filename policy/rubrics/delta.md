# Delta rubric

## When this runs

Triggered by the daily-delta pipeline (Phase 5/9) whenever a monitored `HOLDING` position trips one
or more of the 16 trigger-engine rules from blueprint §7.2 — a price break, a liquidity dry-up, a
foreign-flow reversal, an announcement, a ticker flag, or any other material-change signal. Runs
per-ticker, at most once per trading day per triggering event class, and routes to the analyst
tier assigned by the trigger-class → analyst mapping (≤2 analysts per ticker, per the roadmap's
routing rule).

## Required sections

- **Trigger summary** — which rule(s) fired, the raw numbers behind them, and the as-of date/time.
- **What changed** — the specific fact pattern that caused the trigger, in the analyst's own tier
  (technical, disclosure, macro, etc.), cited against the underlying data.
- **Relationship to the standing thesis** — does this fact support, contradict, or leave untouched
  the invalidators already on file in the position's frontmatter?
- **Data gaps** — anything the analyst could not verify, with a reason (stale feed, missing filing,
  Cloudflare degradation to `STALE_DATA`, etc.).

## Hard rules

- An A-tier analyst may not emit a rating, recommendation or valuation judgment (PIPE-05). The
  delta report states facts and their relationship to the existing thesis; it does not conclude
  BUY/HOLD/SELL. That judgment belongs to the R-tier research manager synthesizing across
  analysts, not to the A-tier report that feeds it.
- An empty data-gaps section is a schema violation (PIPE-07) — if there are genuinely no gaps, the
  section must say so explicitly ("No data gaps identified as of `<date>`"), not be omitted.
- Every figure carries an as-of date (PIPE-06) — a number with no date attached is unverifiable
  and unusable by the next tier.
- No new facts may be introduced without a citation back to an A-tier data source or artifact — an
  R-tier researcher reading this report may not treat unsupported assertions as fact.
- The report must explicitly reference which trigger(s) caused it to run; a delta report with no
  named trigger is not distinguishable from unsolicited commentary.
