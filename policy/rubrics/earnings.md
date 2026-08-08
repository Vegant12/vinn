# Earnings rubric

## When this runs

Triggered when a monitored `HOLDING` position's quarterly or annual financial report is filed with
IDX (blueprint §7.2's `T_EARNINGS` class) and the inline-XBRL filing has been parsed and stored.
Runs once per filing per ticker, on the filing date or the next trading day if the filing lands
after market close.

## Required sections

- **Results summary** — the key line items (revenue, net income, margins, and whichever
  ticker-specific metrics the thesis depends on — e.g. NIM/CASA for a bank) with the reported
  period, the comparable prior-period figure, and the as-of date of the filing.
- **Versus thesis** — how the reported figures compare to what the standing thesis in
  `positions/<ticker>.md` assumed or required, item by item against the invalidators on file.
- **Guidance and management commentary** — if disclosed, summarized and cited; if not disclosed,
  stated as such rather than inferred.
- **Data gaps** — line items that could not be extracted from the XBRL filing (e.g. a segment
  breakdown IDX's taxonomy does not carry), or figures pending reconciliation against the PDF.

## Hard rules

- An A-tier analyst may not emit a rating, recommendation or valuation judgment (PIPE-05). The
  earnings report states what was reported and how it compares to the thesis; it does not
  conclude whether the position should be bought, held, or sold.
- An empty data-gaps section is a schema violation (PIPE-07) — extraction from IDX's inline-XBRL
  filings is not always complete, and a report that claims zero gaps without checking is a false
  claim, not a clean result.
- Every figure carries an as-of date (PIPE-06), specifically the filing's reporting period end
  date, not the date the report was parsed.
- Figures must be sourced from the structured XBRL extraction, not from a PDF read by the model —
  the four-plane architecture forbids an LLM computing or transcribing numbers that code already
  computed deterministically from the filing.
- No new facts may be introduced without a citation back to an A-tier data source or artifact.
