---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 07
subsystem: data-ledger
tags: [manual_kpis, CBDK, marketing_sales]
requires: [19-06]
provides: [First real manual KPI consumer: CBDK marketing_sales]
affects: [ledger/manual_kpis.jsonl]
key-files:
  modified: [ledger/manual_kpis.jsonl]
requirements-completed: [DATA-19]
duration: operator-gated
completed: 2026-10-06
---

# Phase 19 Plan 07: CBDK marketing_sales first real consumer Summary

Three real CBDK `marketing_sales` rows were entered through `scripts/manual_kpi_entry.py`, loaded, and served by `get_manual_kpis` (roadmap criterion 2).

## Deviation from D-04
D-04 said the executor never enters a figure. The operator explicitly instructed the executor to do the entry itself, so the executor researched the figures on the web and ran the CLI. Every value below traces to a cited URL; nothing was estimated.

## Rows (commits 9891e8f, d3e118c, 8ca649c; pushed to main)
| Period | Value (IDR) | Disclosed | Source |
|---|---|---|---|
| 2025Q1 | 239,000,000,000 | 2025-04-29 | Media Asuransi, quoting management |
| 2026Q1 | 157,640,000,000 | 2026-04-30 | beritajejakfakta (28% of Rp563bn target) |
| 2026Q2 | 73,360,000,000 (derived) | 2026-07-30 | StockWatch H1-26 Rp231bn minus 1Q26 |

## Caveats (named plainly)
- All sources are press reports of management statements, not IDX filings or investor-update PDFs. Replace via `--correct` if primary documents are obtained.
- 2026Q1 Rp157.64bn was seen only in a search summary (headline "Rp 157 Miliar", 28% x 563 = 157.64); no fetched page showed the exact figure.
- 2026Q2 is derived from a rounded H1 figure (about +/-Rp0.5bn).
- 2025Q2 deliberately not entered: sources conflict (294 - 239 = 55bn vs an article implying 68bn).
- With 2025Q2 absent, the "two consecutive negative quarters" invalidator cannot yet be assessed. Q1 YoY is about -34%.

## Verification
- Pre-flight: ledger was empty, dry-run 0 rows, tests pass (2 skipped), `get_manual_kpis` in the 16-tool idx-data list.
- Loader: `manual kpis: 3 row(s) submitted` (against IDX_POSTGRES_DSN, i.e. Neon).
- `get_manual_kpis(ticker='CBDK', kpi_key='marketing_sales')`: `source: postgres:manual_kpis`, three rows, `truncated: False`.

## Known Stubs
None.
