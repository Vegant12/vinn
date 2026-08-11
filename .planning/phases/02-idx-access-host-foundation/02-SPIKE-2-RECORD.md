# Spike 2 — IDX `Remarks` special-notation decode

**Run date:** 2026-08-11
**Host / egress label:** operator-macbook-home (operator's own MacBook, Darwin, home network —
the same host that ran Spike 1)
**Harness:** `scripts/spike_remarks_decode.py --limit 12` (exit code 0)
**Cross-validation target:** https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus

VERDICT: FAIL

## Evidence

| Metric | Value |
|---|---|
| tickers compared | 12 |
| tickers in agreement | 0-3 (operator's estimate from a manual browser comparison; not itemized ticker-by-ticker in the source report) |
| tickers in disagreement | 9-12 (the large majority; disagreement fell into two classes — see below) |
| notasi khusus page fetched | yes — `notasi_fetch_outcome=ok`, fetched 2026-08-11T06:41:37Z |
| page byte length | 264011 (raw fetch; the committed fixture on disk is truncated to 200000 bytes by the redaction/truncation pipeline, `NOTASI_FIXTURE_MAX_CHARS = 300_000`, well under the GOV-02 1 MiB cap) |
| unmapped characters that could not be accounted for | present in all 12 rows of `spike2-comparison.md` — each row's `unmapped` column lists 6-14 fixed-width positions (margin/board/date-coded digits and a small number of unexplained letters, e.g. `14:H` for COWL, `14:J` for MTRA) that `decode_remarks`'s 17-letter hypothesis does not explain |

Comparison table: `spike2-comparison.md`.
Captured page: `engine/tests/fixtures/notasi_khusus_page.html` yes.

## The 17-letter hypothesis

02-RESEARCH.md Assumption A1 recorded `SPECIAL_NOTATION_CODES = BMEADLSCQYFGVNKIX` as a
HYPOTHESIS sourced from a third-party mirror rather than from idx.co.id.

Not confirmed. The operator ran the harness live, then opened the official notasi khusus page in
a normal browser and manually compared each of the 12 tickers against what the page actually
shows. The disagreement did not resolve to a clean per-letter mismatch table — no ticker-by-ticker
or letter-by-letter breakdown beyond the pattern classes below was reported — but the pattern was
consistent and unambiguous:

- **Missing-from-page:** some tickers in the comparison table do not appear on the official page
  at all, despite the harness's automated `on_notasi_page` column reporting `YES` for all 12
  tickers uniformly. That column is a byte-presence heuristic (`set(re.findall(r"\b[A-Z]{4}\b",
  page_text)) & known_codes`) — it only proves the ticker's 4-letter code appears somewhere in the
  raw response bytes, not that the page's rendered notation display lists any code for that
  ticker. It could not be trusted as an agreement signal.
- **Extra decoded codes:** some tickers had codes in `decoded_codes` beyond what the official page
  shows for them — the 17-letter hypothesis over-decodes for at least some tickers.
- **Accurate matches existed but were the minority:** roughly 0-3 of the 12 tickers had fully
  matching decoded codes.

The structural probe recorded in `spike2-comparison.md`'s metadata (`notasi_table_count: 0`,
`notasi_tr_count: 0` — zero `<table>` and zero `<tr>` elements in a page whose entire purpose is
to display a notation table) strongly indicates the official page is a JS-rendered SPA whose real
notation display never lands in the raw HTML `curl_cffi` fetched. The ticker code text visible to
`on_notasi_page`'s regex is most likely present only in embedded hydration JSON (e.g. a full
company list shipped for client-side search/filter), which explains why `on_notasi_page` reported
`YES` uniformly regardless of whether the decode was actually correct. This is a data point about
why the comparison was hard to automate, not a claim that a corrected regex would fix the decode.

## Flag source Phase 3 will use (DATA-09, DATA-10, and T_FLAG in Phase 5)

`flags_from_listing_board()` on `GetSecuritiesStock.ListingBoard == 'Watchlist'` for
full-call-auction membership (verified reliable, CLAUDE.md section 3.1), PLUS `GetAnnouncement`
filtering on `JenisPengumuman`/`PerihalPengumuman` for UMA and suspension. The announcement
filtering is Phase 3 work (DATA-14 adjacent); `decode_remarks()` stays in the tree as a
diagnostic and its output is NOT trusted for T_FLAG.

`flags_from_listing_board` is not hypothetical — it was built unconditionally in
`engine/ingest/remarks.py` alongside `decode_remarks` (plan 02-06, commit `e7a1a8e`), precisely so
that this FAIL verdict requires zero new implementation to act on. The operator explicitly
confirmed this fallback as Phase 3's flag source when reporting the verdict.

This is the settled answer. Phase 3 does not reopen it.

## What this does and does not settle

- Settles: which field DATA-09/DATA-10 read, and therefore what `T_FLAG` in Phase 5 can rely on.
- Does not settle: whether IDX later adds or renumbers a notation code. The `unmapped` field on
  `RemarksDecode` is the tripwire — Phase 3 should surface a non-empty `unmapped` as a data
  -integrity signal rather than discarding it.
- Does not settle: whether a corrected, non-heuristic comparison against the official page's
  actual rendered output (e.g. via a headless browser rendering the SPA, rather than raw
  `curl_cffi` HTML) would change this verdict. That is future exploratory work, not a Phase 2 or
  Phase 3 blocker — `decode_remarks` remains in the tree as a secondary/diagnostic signal should
  anyone want to revisit the hypothesis later.
