# Phase 3: Market Data Ingestion - Research

**Researched:** 2026-08-14
**Domain:** Multi-source financial ETL (IDX, Bank Indonesia, KSEI) into Postgres, IDX XBRL extraction, corporate-action PDF/text parsing
**Confidence:** MEDIUM-HIGH (IDX/KSEI paths HIGH — live-verified this session; BI paths HIGH — live-verified this session; CA-ratio parsing LOW — no verified-reliable precedent exists anywhere, by design per D-07/D-08)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** The 5-year backfill covers 7 tickers: the 3 current holdings (BBCA, BBRI, CBDK) plus 4 operator-named watchlist names — PANI, PTRO, AMMN, RAJA. Not the broader liquid universe, not the full ~963-ticker universe.
- **D-02:** A new, small config file (e.g. `universe/tracked.yml`) lists tickers for the ETL to track, decoupled from `watchlist/*.md` thesis files. PANI/PTRO/AMMN/RAJA do not need stub thesis files before their data can be backfilled.
- **D-03:** Postgres runs locally on the operator's own Mac, not Neon Free and not a VM.
- **D-04:** Docker Compose, not a native Postgres.app/Homebrew install.
- **D-05:** Postgres 18, not 17 — keeps the `create_hypertable()` upgrade path available without a later major-version migration, even though this phase does not use TimescaleDB.
- **D-06:** Corporate actions are sourced from yfinance's Stock Splits/Dividends columns (confirmed correct for splits/dividends), cross-checked against the IDX announcement feed (`GetAnnouncement`, DATA-14) filtered on corporate-action-related `JenisPengumuman`/`PerihalPengumuman` to catch what yfinance silently misses — specifically HMETD/rights issues.
- **D-07:** When the announcement cross-check flags a rights-issue-shaped announcement with no matching yfinance action, the ETL attempts automated parsing of the ratio from the announcement/PDF (e.g. extracting "5:1"-shaped text) rather than going straight to manual entry — deliberate operator choice against the recommended manual-first approach.
- **D-08:** When automated ratio parsing fails or produces a low-confidence/ambiguous result, it falls back to a manual-entry CLI prompt — same shape as `scripts/manual_disclosure_entry.py` — rather than silently skipping or guessing.
  **Flag for planner:** automated ratio parsing from unstructured PDF/announcement text has no verified-reliable precedent in this project. Treat the parser's confidence threshold and what counts as "ambiguous" as an implementation detail requiring test coverage against real historical rights-issue announcements.
- **D-09:** The XBRL extractor pulls a minimal core set of ~15-20 line items for M1: revenue, net income, gross profit, total assets/liabilities/equity, cash, plus BBCA (NIM, CASA ratio, credit cost) and BBRI (NIM, gross NPL ratio, dividend) invalidator fields. Not the full ~60-item set.
  **Flag for planner:** CBDK's "marketing sales/pre-sales growth" and "net gearing" are likely NOT standard XBRL line items. Don't invent a mapping — surface as an open item.
- **D-10:** Extraction covers annual audit reports plus all three quarterlies (`periode=audit,tw1,tw2,tw3`), not annual-only.
- **D-11:** Macro ingestion (DATA-15) covers BI 7-day repo rate and USD/IDR only, sourced from Bank Indonesia. Not inflation/CPI (BPS).
  **Flag for planner:** BI's data access pattern (API vs. scrape, Cloudflare-equivalent gating) was not verified in Phase 2 — this is this research's job.

### Claude's Discretion

- Exact schema for `universe/tracked.yml` (D-02) — field names, whether it carries metadata beyond the ticker symbol.
- Exact confidence threshold and detection logic for "ambiguous" automated CA ratio parsing (D-07/D-08).
- Exact XBRL `@name` mapping list for the ~15-20 core line items (D-09).
- BI data access mechanics (D-11) — left to phase research.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope. No todos existed to fold or review.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-01 | Daily OHLCV stored for watchlist, 5 years | `GetStockSummary` (verified Phase 2); ohlcv table design below |
| DATA-02 | Reported IDR turnover + trade frequency from IDX, not derived | `GetStockSummary.Value`/`.Frequency` fields (verified Phase 2) |
| DATA-03 | Per-ticker foreign buy/sell ingested daily | `GetStockSummary.ForeignBuy`/`.ForeignSell` fields (verified Phase 2) |
| DATA-04 | Monthly KSEI ownership ingested | KSEI ZIP format — live-verified this session, pipe-delimited TXT, see "KSEI Ownership" below |
| DATA-05 | Corporate actions ingested, ratios as structured integer pairs | `corporate_actions` schema + CA-ratio-parsing design below (D-07/D-08) |
| DATA-08 | IHSG ingested as first-class series, trading-day oracle | New endpoint discovery this session — `GetIndexChart`/`DigitalStatistic/GetApiData` — see "IHSG / Composite Index" below. **Not previously researched anywhere in this project.** |
| DATA-09 | Ticker flags (UMA/suspension/special notation/FCA) stored daily with full history | Settled by Spike 2 (`flags_from_listing_board`); `ticker_flags` schema below |
| DATA-10 | Special notation stored as a set of codes | `ticker_flags.special_notation TEXT[]` design below |
| DATA-11 | Auto-rejection regime + limit-hit bars flagged | See "Auto-rejection / ARA-ARB" gap below — genuinely open, flagged |
| DATA-12 | Financial statements extracted from official filings, normalized | XBRL dual-format finding below — live-verified against real BBCA + CBDK filings |
| DATA-13 | Financial figures magnitude-normalized at ingest | `@scale`/`@sign`/`@decimals` mechanics — live-verified below |
| DATA-14 | Announcements ingested, content-hash dedup | `GetAnnouncement` retention-window finding below — live-verified, materially affects D-06/D-07 |
| DATA-15 | Macro series ingested | BI 7-day repo rate + USD/IDR access — live-verified below (D-11's open question) |
| DATA-16 | Every stored fact carries source + as-of date | Design pattern below (per-table `source`/`as_of` or `ingested_at` columns) |
| DATA-17 | Ingestion resumable and idempotent | `run_log` keying + `ON CONFLICT` upsert pattern below |
| DATA-18 | Nightly reconciliation vs. independent price source | yfinance cross-check design below (D-06 already establishes yfinance as the independent source) |
</phase_requirements>

## Summary

Three research questions were flagged as genuinely open (BI access, CA-ratio parsing, XBRL field mapping). All three were investigated with live, empirical verification this session (not just documentation review) — this phase's research budget was spent primarily on running real requests against `bi.go.id`, `web.ksei.co.id`, and `www.idx.co.id`, downloading and inspecting two real XBRL filings (BBCA FY2025 annual, CBDK 2025-Q3), and probing IDX's undocumented index-data endpoints. This produced several findings that **change the shape of the plan**, not just fill in gaps:

1. **BI is reachable with plain HTTP — no Cloudflare, no TLS impersonation needed** — but it silently RST-drops connections from library-default User-Agent strings (`python-requests/...`, bare `Mozilla/5.0`, `curl/...`). A full browser UA string works. This means `httpx` (already in the stack per CLAUDE.md) is sufficient; `curl_cffi` is not needed for BI.
2. **USD/IDR is a single-request, 5-year pull** — BI's legacy ASMX web service (`getSubKursLokal3`) returns the entire 2021-01-04→today daily series (1,361 rows) in one call. BI-Rate is NOT a single request — it's an ASP.NET WebForms page with `__doPostBack` pagination (10 rows/page), requiring VIEWSTATE-preserving POST requests to page back 5 years (~60 rows / 6 pages). This is a real but modest scraping task, no Cloudflare-class difficulty.
3. **IDX has no IHSG data in `GetStockSummary`** (confirmed empirically — searched all 963 rows, zero index rows). DATA-08's trading-day-oracle requirement needs a *different, previously unresearched* endpoint: `/primary/helper/GetIndexChart?indexCode=COMPOSITE&period=1Y` (trailing-window only, close-only) for recent data, or `/primary/DigitalStatistic/GetApiData?urlName=LINK_DAILY_IDX_INDICES&query=<base64 {year,month,quarter:0,type:"monthly"}>` for arbitrary historical months (live-verified against September 2021). This is new information not present anywhere in CLAUDE.md or the blueprint — flagged as the single most important finding of this research pass, because Success Criterion #2 of the whole phase depends on it and it was previously unresearched.
4. **`GetAnnouncement`'s practical retention window starts around 2023-07, not 5 years back** (empirically bisected: 2023-06 = 0 results, 2023-07 = 3,411 results). This directly undermines D-06/D-07's design: BBRI's September 2021 rights issue — the flagship example motivating the whole automated-cross-check design — occurred **before** the feed's retention window and cannot be caught by an automated `GetAnnouncement` cross-check for historical backfill. The planner must treat pre-2023-07 corporate actions as **manual-entry-only by construction**, not merely by parser fallback.
5. **IDX XBRL filings come in two physically different formats**, not one. BBCA's FY2025 annual filing is inline XBRL embedded in ~24 numbered HTML files (`ix:nonFraction`/`ix:nonNumeric`, matches CLAUDE.md §3.4's description exactly). CBDK's 2025-Q3 quarterly filing is a **classic XBRL instance document** (`instance.xbrl`, plain XML, `<idx-cor:TagName contextRef="..." unitRef="...">value</...>`) plus a company-specific `Taxonomy.xsd` — no inline HTML at all, and the zip is even named `instance.zip`, not `inlineXBRL.zip`. The extractor must detect format by zip contents and branch, not assume one shape.
6. **Bank taxonomy has no "gross profit," NIM, or CASA-ratio tags at all** — banks report via an interest-income/interest-expense structure, not a revenue/COGS structure, and Indonesian regulatory ratios (NIM, CASA, credit cost, CAR) are not filed as individual XBRL facts. **Gross NPL ratio IS available**, but under `idx-cor:NonPerformingFinancingGross`/`NonPerformingFinancingNet` (Islamic-finance terminology used generically for both conventional and sharia banks) — confirmed populated with a real ratio value (1.706%) in BBCA's filing. NIM and CASA ratio must be computed downstream from raw component tags (`InterestIncome`, `InterestExpenses`, `CurrentAccounts`, `TimeDeposits`), which is Phase 4 territory, not Phase 3's — Phase 3 should extract and store the *raw components*, not attempt the ratio computation itself (matches the phase boundary: "no indicators ... those are Phase 4").
7. **CBDK's "marketing sales/pre-sales" and "net gearing" are confirmed absent from the taxonomy** (zero matches across 539 real tag names in its actual filing) — this is not a hypothesis anymore, it is a verified negative. CBDK's filing *does* have standard `SalesAndRevenue`, `GrossProfit`, `Assets`/`Liabilities`/`Equity`, and real-estate-specific items (`RealEstateAssets`, `Land`, `LandUnderDevelopmentInventory`) that banks lack — the taxonomy is genuinely sector-differentiated within the same `idx-cor-2020-01-01` namespace.

**Primary recommendation:** Reuse Phase 2's `Fetcher`/`classify`/`result` primitives for all IDX calls unchanged. Add `httpx` (already in CLAUDE.md's stack, not yet in `pyproject.toml`) for BI and KSEI — no TLS impersonation needed for either. Add `psycopg[binary,pool]` for Postgres writes using raw parameterized SQL with `ON CONFLICT DO UPDATE` (not an ORM — matches CLAUDE.md's explicit recommendation). Add `lxml` for XBRL and add a **format-detecting** extractor (inline-HTML path + classic-instance path). Add `PyMuPDF` (`fitz`) for CA-ratio PDF text extraction. Treat CA-ratio parsing as inherently low-confidence engineering with a hard confidence gate, not a solved problem — the operator explicitly accepted this risk (D-07).

## Architectural Responsibility Map

This phase is a single-machine batch ETL pipeline, not a client/server web app — there is no browser/frontend/API tier split. The table below maps capabilities to this project's actual architecture (per-source ETL jobs → Postgres; operator-facing CLI fallback), matching CLAUDE.md's "four planes" framing (data/compute/judgment/state) where relevant.

| Capability | Primary Owner | Secondary Owner | Rationale |
|------------|---------------|------------------|-----------|
| IDX HTTP access (OHLCV, flow, flags, announcements, financials) | `engine/ingest/idx_fetch.py` (existing, unchanged) | — | Already built, verified, and reused per D-06/D-09/D-10's canonical refs — no new fetch path |
| BI/KSEI HTTP access | New `engine/ingest/httpx_fetch.py` (or similar) | — | Different access profile (UA-string block, not Cloudflare/TLS) — do not force these through `CurlCffiFetcher` |
| Response degrade/classify | `engine/ingest/classify.py`/`result.py` (existing) | New module for non-IDX sources | Same `StaleData`/`Ok` discipline should extend to BI/KSEI even though the failure mode differs |
| XBRL extraction | New `engine/ingest/xbrl.py` (format-detecting: inline-HTML + classic-instance) | `arelle-release` (optional, dev-only validation per CLAUDE.md §3.4) | `lxml`, no DTS resolution, no network calls — CLAUDE.md's recommended path, now confirmed to need two branches |
| CA-ratio PDF/text parsing | New `engine/ingest/ca_ratio.py` | `scripts/manual_disclosure_entry.py`-pattern CLI fallback | D-07/D-08's explicit two-stage design |
| Postgres schema + writes | New `engine/etl/` package + `infra/schema.sql` | — | No `engine/etl/` exists yet (per 03-CONTEXT.md code_context) — this phase creates it |
| Idempotency/resumability | `run_log` table, keyed `(source, date)` | Per-table `ON CONFLICT` upserts | DATA-17's two mechanisms: job-level (run_log) and row-level (upsert) |
| Universe definition | `universe/tracked.yml` (new, per D-02) | — | Decoupled from `watchlist/*.md` per D-02 |
| Nightly reconciliation | New `engine/etl/reconcile.py` | yfinance (already scoped as cross-check per D-06/D-18) | Compares IDX-sourced close vs. yfinance close, reports divergence as a number |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `psycopg[binary,pool]` | 3.3.4 (verified via PyPI, 2026-08-14) | Postgres driver | Named in CLAUDE.md's stack table but not yet in `pyproject.toml` — this phase adds it. `[binary,pool]` extras avoid needing libpq headers and give `ConnectionPool` for the ETL. `[VERIFIED: PyPI]` |
| `lxml` | 6.1.1 (verified via PyPI, 2026-08-14) | XBRL extraction, HTML fallback | CLAUDE.md §3.4's recommended path. Handles both `ix:nonFraction`/`ix:nonNumeric` (inline) and plain-namespaced elements (classic instance) — same library, two XPath strategies. `[VERIFIED: PyPI]` |
| `httpx` | 0.28.1 (verified via PyPI, 2026-08-14) | HTTP to BI and KSEI | Neither source is Cloudflare-gated (both live-verified this session with plain TLS + a browser `User-Agent` header — no TLS fingerprint impersonation required). CLAUDE.md already scopes `httpx` for "everything except idx.co.id." `[VERIFIED: live request against bi.go.id and web.ksei.co.id, 2026-08-14]` |
| `PyMuPDF` (`fitz`) | 1.28.2 (verified via PyPI, 2026-08-14) | CA-ratio PDF text extraction | Fastest, most accurate plain-text extraction per 2026 benchmarks; no table-layout need here since rights-issue ratio text is prose, not tabular. `[VERIFIED: PyPI + WebSearch cross-check]` |
| `curl_cffi` | 0.16.0 (existing dependency, unchanged) | IDX only | Confirmed still required for IDX exclusively — BI/KSEI do not need it. |
| `tenacity` | 9.1.4 (existing dependency, unchanged) | Retry/backoff | Reuse `default_retrying()` shape from `idx_fetch.py` for BI/KSEI too, with source-appropriate pacing (no evidence BI/KSEI need the 2-5s IDX pacing floor — but bounded retry is still good practice for a "never crash the pipeline" system). |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `SQLAlchemy` (Core only) | 2.0.51 | Optional typed query construction | CLAUDE.md explicitly calls this optional and says "the ORM would be pure overhead" for this schema. **Recommendation: skip it for Phase 3.** Raw parameterized SQL via psycopg + `ON CONFLICT DO UPDATE` is simpler, matches DATA-17's upsert semantics directly, and avoids a second query-building convention alongside the Pydantic schemas already established. Revisit only if query complexity grows past simple keyed upserts/selects. |
| `arelle-release` | 2.44.0 | Optional XBRL cross-validation | Dev-only, per CLAUDE.md §3.4 — validate the `lxml` extractor against a few filings offline; not a runtime dependency. |
| `openpyxl` | latest | Optional structured alt-path for some filings | **New finding, not in CLAUDE.md:** `GetFinancialReport` also returns a `.xlsx` attachment (`FinancialStatement-*.xlsx`) alongside the XBRL zip for at least some filers/periods (confirmed present for CBDK's TW3 2025 filing). This may be an easier structured source for some line items than parsing XBRL manually — flagged as a discretion item, not adopted as primary path, since it wasn't cross-checked against the XBRL values this session. |
| `ruamel.yaml` | 0.19.1 (existing) | `universe/tracked.yml` round-trip | Matches the existing frontmatter-diff-hygiene convention (D-02's file should not reflow on a one-ticker add). |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `httpx` for BI/KSEI | `curl_cffi` for everything (uniform client) | Unnecessary — neither source needs TLS impersonation; using `curl_cffi` everywhere would obscure the real difference in access profile (UA-string block vs. Cloudflare bot management) and make the codebase imply a threat model that doesn't apply. |
| Raw psycopg + `ON CONFLICT` | SQLAlchemy Core | Only worth it if query construction complexity grows (e.g., dynamic filter composition for a future query service in Phase 8) — not justified for straightforward per-source upserts in Phase 3. |
| `PyMuPDF` for CA-ratio PDFs | `pdfplumber` | `pdfplumber` is markedly better at *table* extraction but the ratio text this phase needs is prose ("Rasio X : Y", "setiap X saham lama... berhak atas Y..."), not tabular — PyMuPDF's speed and plain-text accuracy are the better fit here. Keep `pdfplumber` in mind only if a later filing turns out to express the ratio exclusively inside a schedule table. |
| Manual ASP.NET postback handling for BI-Rate | Playwright | Playwright would trivially render the paginated table but is explicitly reserved (per CLAUDE.md/ACCESS-05) as the IDX Cloudflare escape hatch, not a general-purpose scraping tool — the BI-Rate page is not Cloudflare-gated, and 6 pages of `__VIEWSTATE`-preserving POSTs via `httpx` is well within reach without pulling in a 400MB browser dependency for a non-Cloudflare target. |

**Installation:**
```bash
uv add "psycopg[binary,pool]>=3.3.4,<4" "lxml>=6.1.1,<7" "httpx>=0.28.1,<1" "pymupdf>=1.28.2,<2"
```

**Version verification:** All four versions above were confirmed live against the PyPI JSON API on 2026-08-14 (`curl https://pypi.org/pypi/<pkg>/json`), not from training-data recall.

## Architecture Patterns

### System Architecture Diagram

```
                         ┌─────────────────────────────────────────────┐
                         │           universe/tracked.yml (D-02)         │
                         │   7 tickers: BBCA BBRI CBDK PANI PTRO AMMN RAJA│
                         └───────────────────────┬───────────────────────┘
                                                  │ read by every job below
        ┌─────────────────────────────────────────────────────────────────────────┐
        │                          engine/etl/ (new, per-source jobs)             │
        │                                                                         │
        │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌─────────────┐ │
        │  │ ohlcv_flow   │  │ announcements│  │ financials   │  │ macro       │ │
        │  │ (IDX)        │  │ (IDX)        │  │ (IDX XBRL)   │  │ (BI)        │ │
        │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬──────┘ │
        │  ┌──────────────┐  ┌──────────────┐                                    │
        │  │ ownership    │  │ ihsg / index │                                    │
        │  │ (KSEI)       │  │ (IDX)        │                                    │
        │  └──────┬───────┘  └──────┬───────┘                                    │
        └─────────┼──────────────────┼──────────────────┬──────────┬─────────────┘
                   │                 │                   │          │
     each job:  fetch (Fetcher/httpx) → classify (Ok|StaleData) → parse/normalize
                   │                 │                   │          │
                   ▼                 ▼                   ▼          ▼
        ┌─────────────────────────────────────────────────────────────────────────┐
        │              run_log (source, date) — idempotency gate, checked          │
        │              BEFORE fetch; row written AFTER successful upsert           │
        └─────────────────────────────────────────────────────────────────────────┘
                   │
                   ▼
        ┌─────────────────────────────────────────────────────────────────────────┐
        │  Postgres 18 (Docker Compose, local Mac, D-03/D-04/D-05)                 │
        │  ohlcv | flow | ownership | announcements | corporate_actions |          │
        │  financials | ticker_flags | macro | run_log                            │
        │  every row: source TEXT, as_of/ingested_at TIMESTAMPTZ  (DATA-16)        │
        └─────────────────────────────────────────────────────────────────────────┘
                   │
                   ▼ (rights-issue-shaped announcement, no yfinance match — D-06)
        ┌─────────────────────────────────────────────────────────────────────────┐
        │  CA-ratio parser (engine/ingest/ca_ratio.py, D-07)                      │
        │  regex + keyword-window over PDF text (PyMuPDF) → confidence score       │
        │       high/medium confidence  →  write corporate_actions row directly   │
        │       low/ambiguous confidence → scripts/manual_ca_entry.py CLI (D-08)  │
        └─────────────────────────────────────────────────────────────────────────┘
                   │ (separate, independent pass)
                   ▼
        ┌─────────────────────────────────────────────────────────────────────────┐
        │  Nightly reconciliation (DATA-18): yfinance close vs. IDX close          │
        │  |divergence| reported as a number, not pass/fail                       │
        └─────────────────────────────────────────────────────────────────────────┘
```

### Recommended Project Structure

```
engine/
├── ingest/                    # existing (Phase 2) — unchanged
│   ├── idx_fetch.py           # reused as-is for all IDX calls
│   ├── classify.py            # reused as-is
│   ├── result.py              # reused as-is
│   ├── remarks.py             # reused as-is (flags_from_listing_board)
│   ├── httpx_fetch.py         # NEW — BI/KSEI fetch, same Ok|StaleData discipline
│   ├── xbrl.py                # NEW — format-detecting extractor (inline-HTML + classic-instance)
│   └── ca_ratio.py            # NEW — regex/keyword-window ratio parser + confidence score
├── etl/                       # NEW package — this phase creates it
│   ├── __init__.py
│   ├── run_log.py             # (source, date) idempotency gate
│   ├── ohlcv_flow.py          # GetStockSummary → ohlcv + flow tables
│   ├── ihsg.py                # GetIndexChart / DigitalStatistic → macro/ohlcv IHSG row
│   ├── ticker_flags.py        # GetSecuritiesStock + GetAnnouncement → ticker_flags
│   ├── announcements.py       # GetAnnouncement → announcements (content-hash dedup)
│   ├── corporate_actions.py   # yfinance + announcement cross-check + ca_ratio.py
│   ├── financials.py          # GetFinancialReport → xbrl.py → financials
│   ├── ownership.py           # KSEI ZIP → ownership
│   ├── macro.py               # BI kurs + BI-Rate → macro
│   └── reconcile.py           # nightly yfinance-vs-IDX divergence report
├── schema/
│   ├── corporate_action.py    # NEW Pydantic model — ratio as structured pair, not free text
│   └── tracked_universe.py    # NEW — universe/tracked.yml schema
infra/
└── schema.sql                 # NEW — the Postgres DDL (extends blueprint §5.1, corrected per DATA-05/09/10/17)
universe/
└── tracked.yml                # NEW, per D-02
scripts/
└── manual_ca_entry.py         # NEW — same shape as manual_disclosure_entry.py, per D-08
```

### Pattern 1: `run_log`-gated idempotent per-(source, date) jobs (DATA-17)

**What:** Before any per-day fetch, check `run_log` for an existing `OK` row keyed `(pipeline, date)` (using `pipeline` as the source name, matching blueprint's existing column, not a new column). If found, skip. After a successful upsert, write the `run_log` row.

**When to use:** Every daily-cadence job (OHLCV/flow, ticker_flags, IHSG). Monthly jobs (ownership) key on `(source, period)` instead of `(source, date)`.

**Example:**
```python
# engine/etl/run_log.py -- DATA-17. (source, date) idempotency gate.
# Source: blueprint schema.sql's run_log table (IDX_RESEARCH_BLUEPRINT.md Sec 5.1),
# re-keyed per 03-CONTEXT.md's instruction ("run_log should be keyed (source, date)").
import psycopg

def already_done(conn: psycopg.Connection, source: str, date: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM run_log WHERE pipeline = %s AND tickers @> ARRAY[%s]::text[] "
        "AND status = 'OK' AND started_at::date = %s",
        (source, date, date),
    ).fetchone()
    # Simpler alternative if a dedicated (source, date) uniqueness is preferred over
    # reusing the blueprint's tickers[]/pipeline shape: add a UNIQUE (pipeline, run_date)
    # column pair to run_log specifically for Phase 3's per-day granularity -- the
    # planner should choose one shape and use it consistently across all etl/*.py jobs.
    return row is not None
```
**Planner note:** the blueprint's `run_log` schema (pipeline, tickers[], status) was designed for the *daily brief pipeline* (Phase 6/7), not per-source ETL idempotency. Phase 3 needs its own idempotency key. Recommend either (a) a second table `etl_run_log(source TEXT, run_date DATE, status TEXT, PRIMARY KEY (source, run_date))` purpose-built for this phase, or (b) extending `run_log` with a `run_date DATE` column and a partial unique index. Do not silently reuse the blueprint's `run_log` shape as-is — it does not have a `(source, date)` unique constraint as written.

### Pattern 2: `ON CONFLICT DO UPDATE` upserts (DATA-17, row-level)

**What:** Every write is `INSERT ... ON CONFLICT (<natural key>) DO UPDATE SET ...` — a rerun for an already-loaded date changes no row count.

**Example:**
```python
# engine/etl/ohlcv_flow.py -- DATA-01/02/03/17
conn.execute("""
    INSERT INTO ohlcv (ticker, ts, open, high, low, close, volume, value, frequency, source)
    VALUES (%(ticker)s, %(ts)s, %(open)s, %(high)s, %(low)s, %(close)s,
            %(volume)s, %(value)s, %(frequency)s, %(source)s)
    ON CONFLICT (ticker, ts) DO UPDATE SET
        open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
        close = EXCLUDED.close, volume = EXCLUDED.volume, value = EXCLUDED.value,
        frequency = EXCLUDED.frequency, source = EXCLUDED.source
""", row)
```

### Pattern 3: Content-hash announcement dedup (DATA-14)

**What:** `id = sha256(url + title)` as the primary key (already the blueprint's design — CLAUDE.md/blueprint §5.1 line `id TEXT PRIMARY KEY, -- sha256(url + title)`). `INSERT ... ON CONFLICT (id) DO NOTHING` — a re-ingested announcement with the same URL+title is silently absorbed, not duplicated.

**Retention gap to design around (live-verified this session):** `GetAnnouncement` returns zero results for date ranges before approximately 2023-07 (bisected: 2023-06 = 0 rows, 2023-07 = 3,411 rows, tested against `emitenType=s` with no ticker filter). This means DATA-14's "5 years of announcements" cannot be fully satisfied for 2021-2023H1 via this endpoint — the planner should either (a) explicitly scope DATA-14's backfill to the feed's actual retention window and document the gap per DATA-16-style source/as-of honesty, or (b) treat pre-2023-07 corporate actions as manual-entry-only (D-08's fallback), not "parser found nothing so it must not exist."

### Pattern 4: Format-detecting XBRL extraction (DATA-12, DATA-13)

**What:** Two real, verified shapes exist. Detect by zip contents, not by filename (the zip itself is sometimes named `inlineXBRL.zip`, sometimes `instance.zip` — confirmed both live this session).

```python
# engine/ingest/xbrl.py -- DATA-12/13. Format-detecting extractor.
# Verified live 2026-08-14 against real BBCA FY2025 (inline) and CBDK 2025-Q3 (classic) filings.
import zipfile
from lxml import etree

IX_NS = "http://www.xbrl.org/2013/inlineXBRL"

def detect_format(zip_path: str) -> str:
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    if any(n.lower() == "instance.xbrl" for n in names):
        return "classic_instance"
    if any(n.lower().endswith(".html") for n in names):
        return "inline_html"
    raise ValueError(f"unrecognized XBRL zip contents: {names}")

def extract_inline_html(html_bytes: bytes) -> list[dict]:
    """BBCA-style: <ix:nonFraction name="idx-cor:Assets" contextRef="..." unitRef="IDR"
    format="ixt:numcommadot" decimals="-6" scale="6" sign="-">1,586,828,536</ix:nonFraction>"""
    tree = etree.fromstring(html_bytes, etree.HTMLParser())
    facts = []
    for el in tree.iter():
        tag = etree.QName(el).localname if el.tag is not None else ""
        if tag in ("nonFraction", "nonNumeric"):
            facts.append({
                "name": el.get("name"),
                "context_ref": el.get("contextRef"),
                "unit_ref": el.get("unitRef"),
                "scale": int(el.get("scale", 0)),
                "sign": el.get("sign"),  # "-" or None -- confirmed present live (contra items)
                "raw_text": (el.text or "").strip(),
            })
    return facts

def extract_classic_instance(xbrl_bytes: bytes) -> list[dict]:
    """CBDK-style: <idx-cor:SalesAndRevenue contextRef="..." unitRef="IDR"
    decimals="-6">123456789</idx-cor:SalesAndRevenue> -- plain namespaced elements,
    no ix: wrapper, no scale attribute (value is already at full magnitude)."""
    root = etree.fromstring(xbrl_bytes)
    ns_cor = "http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor"
    facts = []
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag.startswith(f"{{{ns_cor}}}"):
            local = el.tag.split("}", 1)[1]
            facts.append({
                "name": f"idx-cor:{local}",
                "context_ref": el.get("contextRef"),
                "unit_ref": el.get("unitRef"),
                "decimals": el.get("decimals"),
                "raw_text": (el.text or "").strip(),
            })
    return facts
```

**Magnitude normalization (DATA-13):** inline-HTML facts carry an explicit `scale` attribute (e.g. `scale="6"` means multiply the displayed value by 10^6 to get the true IDR value — confirmed live: `idx-cor:Assets` displayed `1,586,828,536` with `scale="6"` = Rp 1,586.8 trillion, plausible for BBCA's real total assets). Classic-instance facts do NOT carry a scale attribute in the sample inspected — the raw text is already at true magnitude (needs empirical confirmation per-filer before trusting universally; flag as `[ASSUMED]` pending a second classic-instance filing cross-check). Both formats can carry `sign="-"` for contra items — confirmed present in BBCA's filing (12-36 instances per statement file).

### Pattern 5: CA-ratio confidence-gated parsing (D-07/D-08)

**What:** Indonesian rights-issue disclosures phrase the ratio as "Rasio X : Y" or "setiap X (terbilang) Saham Lama berhak atas Y (terbilang) HMETD" (verified phrasing shape via WebSearch — e.g. "rights issue dengan rasio 1:2 ... setiap 1 saham lama berhak membeli 2 saham baru"). Design a layered confidence score, not a single regex:

```python
# engine/ingest/ca_ratio.py -- D-07/D-08. LOW confidence by design -- no verified-reliable
# precedent exists in this project. Test against real historical announcements before trusting.
import re
from dataclasses import dataclass

RATIO_KEYWORDS = ("rasio", "ratio", "hmetd", "rights issue", "saham lama")
COLON_RATIO = re.compile(r"(\d{1,6})\s*[:banding]{1,7}\s*(\d{1,6})", re.IGNORECASE)
# "setiap X ... berhak atas Y" / "setiap X ... memperoleh Y" -- the canonical IDX phrasing
NARRATIVE_RATIO = re.compile(
    r"setiap\s+(\d{1,6})\s*\([^)]*\)?\s*saham\s+lama.{0,80}?"
    r"(?:berhak|memperoleh)\D{0,20}?(\d{1,6})",
    re.IGNORECASE | re.DOTALL,
)

@dataclass(frozen=True)
class RatioCandidate:
    old_shares: int
    new_shares: int
    confidence: str  # "high" | "medium" | "low"
    evidence: str    # matched text snippet, for the manual-entry operator to sanity-check

def find_ratio_candidates(text: str) -> list[RatioCandidate]:
    candidates: list[RatioCandidate] = []
    for m in NARRATIVE_RATIO.finditer(text):
        candidates.append(RatioCandidate(int(m.group(1)), int(m.group(2)), "high", m.group(0)))
    if not candidates:
        keyword_present = any(k in text.lower() for k in RATIO_KEYWORDS)
        for m in COLON_RATIO.finditer(text):
            if keyword_present:
                candidates.append(RatioCandidate(int(m.group(1)), int(m.group(2)), "medium", m.group(0)))
    return candidates

def resolve(text: str) -> RatioCandidate | None:
    """Returns a candidate ONLY if exactly one 'high' match exists, or exactly one
    'medium' match exists with no competing candidates. Multiple candidates, zero
    candidates, or implausible values (0, or either side > 10000) -- caller routes
    to scripts/manual_ca_entry.py per D-08, does NOT guess."""
    candidates = find_ratio_candidates(text)
    high = [c for c in candidates if c.confidence == "high"]
    if len(high) == 1 and _plausible(high[0]):
        return high[0]
    if len(candidates) == 1 and _plausible(candidates[0]):
        return candidates[0]
    return None  # ambiguous -- D-08 fallback

def _plausible(c: RatioCandidate) -> bool:
    return 0 < c.old_shares <= 10_000 and 0 < c.new_shares <= 10_000
```
**`[ASSUMED]`** — the narrative-ratio regex pattern above is constructed from WebSearch-sourced example phrasing (Indonesian financial-media descriptions of rights issues), not from a real IDX-filed disclosure PDF read this session. **This must be validated against actual historical rights-issue PDFs (e.g. BBRI's 2021 filing, if still fetchable via `GetFinancialReport`/`GetAnnouncement`-adjacent archives, or the operator's own knowledge of past CBDK/BBCA/BBRI corporate actions) before being trusted in a plan.** This is exactly the flag CONTEXT.md raised for D-07/D-08 — nothing found this session upgrades it past LOW confidence.

### Anti-Patterns to Avoid

- **Trusting `curl_cffi` reflexively for every external source:** BI and KSEI are not Cloudflare-gated. Using TLS impersonation everywhere obscures the real per-source threat model and adds unnecessary complexity/dependency surface for sources that don't need it.
- **Assuming one XBRL shape:** hardcoding an `ix:nonFraction`-only extractor will silently produce zero facts for classic-instance filers (confirmed to exist — CBDK's TW3 2025) rather than erroring loudly. Detect format explicitly and fail loud on an unrecognized third shape.
- **Treating IDX's `Remarks` field as flag source:** settled FAIL in Spike 2 — do not reopen; use `flags_from_listing_board()` + `GetAnnouncement` filtering.
- **Assuming `GetAnnouncement`'s "5 years" claim from CLAUDE.md §3.1 covers the actual query range needed here.** CLAUDE.md's own verification (`ResultCount=3,487` for 1 Jul-5 Aug 2026) only proves the feed works for *recent* dates — it does not claim historical depth, and this session's direct test shows the depth is much shorter than 5 years for `dateFrom`-based historical queries.
- **Blind `X:Y` regex matching without a keyword window:** raw digit-colon-digit patterns will match phone numbers, dates (`31:12` never occurs but ratios like `1:1000` for reverse splits could collide with unrelated large-number pairs in tables), and price levels in unrelated announcement text. Always anchor to a keyword window (rasio/HMETD/rights issue/saham lama) per the pattern above.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| ASP.NET WebForms pagination (BI-Rate) | A custom stateful scraper reinventing VIEWSTATE handling from scratch each time | `httpx` session reusing extracted `__VIEWSTATE`/`__EVENTVALIDATION`/`__VIEWSTATEGENERATOR` hidden-field values between GET and POST, `__EVENTTARGET` set to the exact `ctl00$ctl54$...$DataPagerBI7DRR$ctl01$ctlNN` string scraped from each page's `__doPostBack` calls | This is a known, bounded pattern (classic ASP.NET postback) — write one small helper, not a general web-automation framework. ~60 rows / 6 pages total, not an open-ended crawl. |
| XBRL DTS/taxonomy resolution | Full Arelle-driven validation as the primary extraction path | `lxml` direct tag-name extraction (both patterns above) | CLAUDE.md §3.4 already settled this — Arelle needs an offline taxonomy cache because idx.co.id's DTS URIs are Cloudflare-blocked; the direct-extraction path needs zero network calls after the zip is downloaded. |
| PDF layout/table parsing | A hand-rolled PDF byte scanner | `PyMuPDF` (or `pdfplumber` if a filing turns out to need table extraction) | Mature libraries handle font/encoding/layout edge cases (ligatures, non-UTF8 embedded fonts common in Indonesian corporate PDFs) that a hand-rolled parser will silently mis-decode. |
| Content-hash dedup | A custom hash scheme | `sha256(url + title)` exactly as blueprint §5.1 already specifies | Already the settled design — do not invent a second scheme. |
| Ratio-pair storage | A `TEXT` column holding `"5:1"` | Two `SMALLINT` columns (`ratio_old_shares`, `ratio_new_shares`) or a `SMALLINT[2]` array | DATA-05 explicitly requires "structured integer pairs, never free text" — blueprint's own `corporate_actions.ratio TEXT` column (§5.1) is now stale against this requirement and must be corrected in this phase's schema, not carried forward as-is. |

**Key insight:** every "don't hand-roll" item above already has a settled, narrow, verified answer somewhere in this project's history (CLAUDE.md, Spike 1/2, or blueprint) — the actual net-new engineering surface this phase introduces is small: two new fetch adapters (BI postback, KSEI ZIP), one format-detecting XBRL extractor, and one deliberately-low-confidence CA-ratio parser with a hard manual fallback.

## Runtime State Inventory

Not applicable — this is a greenfield ETL phase (new `engine/etl/` package, new Postgres schema), not a rename/refactor/migration phase.

## Common Pitfalls

### Pitfall 1: Assuming `GetAnnouncement` covers the full 5-year backfill window
**What goes wrong:** D-06/D-07's cross-check design silently finds nothing for 2021-2023H1 corporate actions and either reports "no rights issue found" (wrong — it's a feed-depth limitation, not an absence of the event) or the planner assumes DATA-14's "5 years" success criterion is fully met when it isn't.
**Why it happens:** CLAUDE.md's own verification of this endpoint only tested a recent 5-week window; the endpoint's actual historical depth was never tested until this session.
**How to avoid:** Treat pre-2023-07 corporate actions and announcements as a known, documented gap (DATA-16-style honesty: record what IS available with its actual as-of coverage, don't claim 5 years where the feed only gives ~3). For the specific BBRI 2021 HMETD case named in D-06, plan for manual entry from the start, not as a parser-failure fallback.
**Warning signs:** A backfill job reports "0 announcements found" for 2021-2022 across every ticker, not just tickers with genuinely no activity.

### Pitfall 2: Trusting a single XBRL extraction code path
**What goes wrong:** An extractor written and tested only against BBCA's inline-HTML format returns zero facts (not an error — an empty result) for CBDK's classic-instance format, and the gap is silent unless explicitly tested against both.
**Why it happens:** CLAUDE.md §3.4's verification only covered one filing (BBCA FY2025). This session is the first time a second, structurally different filing was inspected.
**How to avoid:** `detect_format()` before extraction; write golden-file tests against fixture captures of *both* shapes (per this repo's established pytest-golden pattern in `engine/tests/fixtures/`).
**Warning signs:** `financials` rows exist for BBCA/BBRI but are empty/missing for CBDK despite the fetch succeeding.

### Pitfall 3: Assuming bank-sector XBRL has the same shape as generic-sector XBRL
**What goes wrong:** Planning to extract `idx-cor:GrossProfit` and a "NIM"/"CASA ratio" tag for BBCA/BBRI produces a permanent, silent gap — those tags do not exist for banks (confirmed empirically: zero matches in a 595-tag real BBCA filing).
**Why it happens:** D-09's ~15-20 core line item list was written before this phase's research confirmed sector-specific taxonomy differences; it implicitly assumed one uniform item list works for all three tickers.
**How to avoid:** Split the core-item mapping into a bank-sector set (Assets/Liabilities/Equity/ProfitLoss/InterestIncome/InterestExpenses/NonPerformingFinancingGross-Net) and a property-sector set (Assets/Liabilities/Equity/ProfitLoss/SalesAndRevenue/GrossProfit/RealEstateAssets), and treat NIM/CASA/credit-cost as **computed** fields from raw components, deferred to Phase 4's indicator layer, not extracted facts.
**Warning signs:** A field mapping table with one column of `@name`s applied uniformly to BBCA, BBRI, and CBDK.

### Pitfall 4: UA-string blocking mistaken for "it works" or "it's Cloudflare"
**What goes wrong:** A quick smoke test using `curl` with a default UA (or `httpx`'s default UA) against `bi.go.id` gets a connection reset, and the natural — wrong — conclusion is "BI is also Cloudflare-gated, we need `curl_cffi`."
**Why it happens:** The failure mode (TLS handshake succeeds, then RST after the request line is sent) superficially resembles a block, but it is a simple UA-string heuristic, not TLS fingerprinting — confirmed by testing multiple UA strings live: `python-requests/2.31.0` and bare `Mozilla/5.0` both blocked, a full Chrome UA string and even an **empty** UA string both succeeded.
**How to avoid:** Set a realistic, full browser `User-Agent` header on every `httpx` request to `bi.go.id` (and, defensively, to `web.ksei.co.id` even though it worked without one this session). Do not reach for `curl_cffi`/TLS impersonation for this source — it's solving the wrong problem.
**Warning signs:** Intermittent `ConnectionResetError`/`RECV_ERROR` specifically on BI requests that "should" be simple GETs.

### Pitfall 5: Assuming `GetIndexChart`'s `period` parameter accepts arbitrary historical windows
**What goes wrong:** Calling `GetIndexChart?indexCode=COMPOSITE&period=5Y` (or `MAX`/`YTD`) to get a 5-year IHSG backfill in one call returns an empty `ChartData: null` — only `1D`/`1W`/`1M`/`1Q`/`1Y` are valid period values (verified live), and `1Y` is always a *trailing* window from today, not an arbitrary date range.
**Why it happens:** The endpoint's naming ("chart") suggests a flexible historical range; it is actually a UI-widget-backing endpoint with a fixed small set of relative windows.
**How to avoid:** Use `/primary/DigitalStatistic/GetApiData?urlName=LINK_DAILY_IDX_INDICES&query=<base64 {"year":YYYY,"month":MM,"quarter":0,"type":"monthly"}>&isPrint=False&cumulative=false` for historical months (verified live against 2021-09, returns full daily closes for that month) — this is the actual historical-backfill path, called once per month (60 calls for 5 years), not the chart endpoint.
**Warning signs:** IHSG backfill silently only has data for the trailing 12 months.

## Code Examples

### BI USD/IDR — single-call 5-year pull (verified live 2026-08-14)
```python
# engine/etl/macro.py -- DATA-15. BI Kurs Transaksi (USD/IDR), full backfill in one request.
import httpx

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"
)  # Required -- bi.go.id RST-drops default library UAs (Pitfall 4). Bare or empty UA
   # also works empirically, but a realistic browser string is the safest choice.

def fetch_usdidr(start: str, end: str) -> httpx.Response:
    # start/end format: "M/D/YYYY" -- confirmed live e.g. "1/1/2021", "8/14/2026"
    return httpx.get(
        "https://www.bi.go.id/biwebservice/wskursbi.asmx/getSubKursLokal3",
        params={"mts": "USD", "startdate": start, "enddate": end},
        headers={"User-Agent": BROWSER_UA},
        timeout=30,
    )
    # Returns XML (DataSet/diffgr:diffgram/NewDataSet/Table[]), NOT JSON --
    # tgl_subkurslokal (date), beli_subkurslokal (buy), jual_subkurslokal (sell).
    # Verified: 2021-01-04 through 2026-08-14 returned in ONE call, 1,361 rows.
```

### IHSG historical month fetch (verified live 2026-08-14, September 2021)
```python
# engine/etl/ihsg.py -- DATA-08. Genuinely new endpoint, not documented anywhere
# in CLAUDE.md or the blueprint prior to this research pass.
import base64, json
import httpx

def fetch_ihsg_month(year: int, month: int) -> httpx.Response:
    query = base64.b64encode(
        json.dumps({"year": year, "month": month, "quarter": 0, "type": "monthly"}).encode()
    ).decode()
    return httpx.get(
        "https://www.idx.co.id/primary/DigitalStatistic/GetApiData",
        params={
            "urlName": "LINK_DAILY_IDX_INDICES", "query": query,
            "isPrint": "False", "cumulative": "false",
        },
        headers={"User-Agent": BROWSER_UA, "Referer": "https://www.idx.co.id/"},
        timeout=30,
    )
    # Response: {"data":[{"months":[{"date":"2021-09-01","close":{"value":6090.93,...}}, ...]}]}
    # close-only (no OHLC) -- sufficient for DATA-08's "presence = trading day" oracle purpose.
    # NOTE: this call succeeded with plain httpx + browser UA in this session's testing --
    # unlike GetStockSummary/GetAnnouncement/GetFinancialReport, it did NOT require the
    # curl_cffi TLS-impersonation dance. [ASSUMED risk: only tested a handful of calls this
    # session; if it turns out to need curl_cffi under sustained load, fall back to
    # engine/ingest/idx_fetch.py's CurlCffiFetcher unchanged -- same base URL, same domain.]
```

### KSEI ownership — verified live 2026-08-14
```python
# engine/etl/ownership.py -- DATA-04.
import httpx

def fetch_ksei_month(yyyymmdd: str) -> httpx.Response:
    # yyyymmdd must be an actual month-end trading date, e.g. "20260630"
    return httpx.get(
        f"https://web.ksei.co.id/Download/BalanceposEfek{yyyymmdd}.zip",
        headers={"User-Agent": BROWSER_UA},
        timeout=30,
    )
    # ZIP contains one pipe-delimited .txt, e.g. Balancepos20260630.txt:
    # Date|Code|Type|Sec. Num|Price|Local IS|Local CP|Local PF|Local IB|Local ID|
    # Local MF|Local SC|Local FD|Local OT|Total|Foreign IS|...|Foreign OT|Total
    # (IS=Insurance,CP=Corporate,PF=PensionFund,IB=?,ID=Individual,MF=MutualFund,
    #  SC=SecuritiesCompany,FD=Foundation,OT=Other) -- richer than blueprint's
    # local_pct/foreign_pct/retail_pct/institution_pct; planner should decide whether
    # to store the full category breakdown or aggregate down to the blueprint's 4 columns.
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|-------------------|---------------|--------|
| CLAUDE.md's assumption that `corporate_actions.ratio TEXT` (blueprint §5.1) is adequate | DATA-05 requires structured integer pairs | This requirement was set after the blueprint schema was drafted | `infra/schema.sql` must diverge from blueprint §5.1's literal SQL on this column |
| Blueprint's `run_log` shape (pipeline/tickers[]/status, no date-keyed uniqueness) | DATA-17 needs `(source, date)` idempotency | Same — requirement postdates blueprint draft | Either extend `run_log` or add a purpose-built `etl_run_log` table (Pattern 1 above) |
| Blueprint's `ticker_flags.special_notation TEXT` (single string) | DATA-10 requires "a set of codes, not a single value or raw string" | Same | `special_notation TEXT[]` (array of individual notation codes), populated from `GetAnnouncement`-derived flags per Spike 2's settled answer, not from the abandoned `decode_remarks()` hypothesis |

**Deprecated/outdated:** `decode_remarks()`'s 17-letter `Remarks` hypothesis — kept in the tree as a diagnostic per Spike 2, never trusted for `ticker_flags` writes in this phase.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The narrative CA-ratio regex pattern (`NARRATIVE_RATIO`) matches real IDX rights-issue disclosure phrasing | Pattern 5 / Code Examples | Parser silently classifies every real disclosure as "ambiguous," routing 100% of cases to manual entry — not unsafe (D-08's fallback still fires), but defeats D-07's automation intent. Must be validated against ≥1 real historical filing before the planner treats "high confidence" as a real code path, not just theoretical. |
| A2 | Classic-instance XBRL facts (CBDK-style) are already at true magnitude with no `scale` multiplier needed | Pattern 4 | If a classic-instance filing DOES carry an implicit scale convention not captured in the sample inspected, DATA-13's magnitude-normalization would silently be wrong by 10^3 or 10^6 for CBDK-style filers specifically. Verify against a second classic-instance filing (e.g. CBDK's TW1/TW2, or another small-cap issuer) before trusting universally. |
| A3 | `GetIndexChart`/`DigitalStatistic/GetApiData` do not require `curl_cffi` TLS impersonation under production/backfill-scale load | Code Examples (IHSG) | If they turn out to need impersonation once request volume is sustained (60 monthly calls for backfill), a handful of early requests would 403/challenge and the pipeline must degrade to `StaleData` per the existing discipline — not a correctness risk, only a "did I test enough" one. Test explicitly during Wave 0 with a short paced run before trusting this at scale. |
| A4 | `web.ksei.co.id` does not need a browser `User-Agent` header (worked with default curl UA in one test) | Code Examples (KSEI) | Low risk — even if this assumption is wrong, setting the same `BROWSER_UA` header used for BI costs nothing and is the safer default; recommend setting it defensively regardless. |
| A5 | BI-Rate's ASP.NET postback pagination is stable enough to script (event target IDs like `DataPagerBI7DRR$ctl01$ctl02` don't change across page loads/sessions) | Common Pitfalls / Don't Hand-Roll | If IDs are session-randomized rather than static, the postback approach breaks and needs re-scraping the control ID from each response rather than hardcoding it — the recipe above already scrapes it fresh per page for this reason, so the risk is contained, but was not stress-tested across multiple sessions this research pass. |

## Open Questions (RESOLVED)

1. **RESOLVED by plan 03-14.** What exactly counts as the "independent price source" for DATA-18's nightly reconciliation — yfinance's raw `Close`, or something else?
   - What we know: D-06 already establishes yfinance as the corporate-action cross-check source, and CLAUDE.md §3.3 documents yfinance's `Close`/`Adj Close` behavior precisely (including that `Adj Close` should never be trusted for IDX corporate actions).
   - What's unclear: whether DATA-18 should compare IDX's raw `Close` against yfinance's raw `Close` (both unadjusted, apples-to-apples) or against `Adj Close` (which would introduce yfinance's known-bad HMETD adjustment into the comparison and produce false divergence signals around rights-issue ex-dates).
   - Recommendation: compare raw `Close` to raw `Close` only. Flag this explicitly in the plan so the reconciliation job doesn't accidentally import yfinance's `Adj Close` bug into the divergence signal.
   - Resolution: plan 03-14 implements exactly this — raw `Close` compared to raw `Close`, never `Adj Close`.

2. **RESOLVED by plan 03-07.** What is the auto-rejection regime (ARA/ARB — Auto Rejection Atas/Bawah) data source for DATA-11?
   - What we know: IDX publishes tiered ARA/ARB percentage bands based on price range (this changed at least once in recent years per general market knowledge, though not verified this session) and DATA-11 requires recording "the auto-rejection regime in force on a given date" plus flagging bars that closed at a limit.
   - What's unclear: whether the band thresholds themselves need to be ingested from an IDX source (e.g. a regulation/circular, likely a PDF, likely not machine-readable) or whether they can be hardcoded as a versioned table (since ARA/ARB bands change by regulatory announcement, not daily) with the *limit-hit detection* computed in code from `OpenPrice`/`Previous`/`Close` in `GetStockSummary` against the applicable band.
   - Recommendation: treat the band *thresholds* as a small, manually-maintained, versioned lookup (similar to how `policy/IPS.md` is human-authored) rather than something to scrape, and compute limit-hit flags in code from data already being ingested (DATA-01/02). This was not verified live this session — flag as `[ASSUMED]` needing operator/planner confirmation, since CLAUDE.md and the blueprint are silent on ARA/ARB entirely.
   - Resolution: plan 03-07 implements a versioned `policy/auto_rejection_regimes.yml` lookup with `confirmed: false` defaults, gated by an operator checkpoint before any band is trusted; limit-hit flags computed in code from already-ingested OHLCV data.

3. **DEFERRED to Phase 4+, not a Phase 3 blocker.** Does the `.xlsx` attachment IDX returns alongside some XBRL filings (confirmed present for CBDK) offer a more reliable extraction path than XBRL for any of the ~15-20 core line items?
   - What we know: `GetFinancialReport` returned `FinancialStatement-2025-III-CBDK.xlsx` (499,331 bytes) alongside `instance.zip` for CBDK's TW3 2025 filing.
   - What's unclear: whether this `.xlsx` is present for all filers/periods (not checked for BBCA), and whether its structure is more or less reliable than the XBRL path for the specific line items D-09 needs.
   - Recommendation: not investigated further this session (out of research budget) — flag for the planner as a possible Phase 4+ optimization, not a Phase 3 blocker. The XBRL path is sufficient and already verified.
   - Resolution: explicitly out of scope for Phase 3 — the XBRL path (plan 03-11) is sufficient. Revisit only if a future phase needs higher-reliability financial extraction.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| Docker / Docker Compose | D-03/D-04 Postgres hosting | Not directly probed this session (research agent has no shell access to the operator's actual runtime beyond this sandbox) — `docker`/`docker compose` presence should be confirmed by the planner/Wave 0, not assumed | — | If Docker is unavailable on the operator's Mac, D-04's rationale (easy teardown/recreate, versioned compose file) would need revisiting — flag as a Wave 0 environment check, not re-litigated here since D-03/D-04 are locked decisions |
| Postgres 18 image (`postgres:18`) | D-05 | Assumed available via Docker Hub — not pulled/tested this session | — | — |
| `www.bi.go.id` (USD/IDR + BI-Rate) | DATA-15 | ✓ | — live-verified 2026-08-14 | — |
| `web.ksei.co.id` (ownership ZIPs) | DATA-04 | ✓ | — live-verified 2026-08-14 | — |
| `www.idx.co.id` (all IDX endpoints, plus newly-found IHSG endpoints) | DATA-01/02/03/08/09/10/12/13/14 | ✓ | — live-verified 2026-08-14 (multiple endpoint families) | Existing IDX fallback ladder (Playwright, friendlier-ASN VPS) per Phase 2, unchanged |
| yfinance | D-06, DATA-18 | Not tested live this session (already verified extensively in prior project research per CLAUDE.md §3.3) | 1.5.2 per CLAUDE.md | — |

**Missing dependencies with no fallback:** None identified — all external data dependencies for this phase were reachable this session.

**Missing dependencies with fallback:** None identified beyond the existing IDX fallback ladder (unchanged from Phase 2).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | `pytest` 9.1.1 (existing, per `pyproject.toml`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (existing) |
| Quick run command | `uv run pytest engine/tests/ -k "not live" -q` |
| Full suite command | `uv run pytest engine/tests/ -q` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-01/02/03 | `GetStockSummary` row → `ohlcv`/`flow` upsert, correct fields | unit (fixture-based, reuse `idx_stock_summary_sample.json`) | `pytest engine/tests/test_ohlcv_flow_etl.py -x` | ❌ Wave 0 |
| DATA-04 | KSEI ZIP → `ownership` rows | unit (captured KSEI fixture) | `pytest engine/tests/test_ownership_etl.py -x` | ❌ Wave 0 — need a captured `BalanceposEfek*.zip`/`.txt` fixture (this session downloaded a real one; capture it as a test fixture, redacted/truncated per repo convention if needed) |
| DATA-05 | CA ratio → structured integer pair, never free text | unit (Pydantic schema validation) | `pytest engine/tests/test_corporate_action_schema.py -x` | ❌ Wave 0 |
| DATA-07/08 (D-07/D-08) | Ratio parser confidence gating | unit (fixture text snippets, both matching and ambiguous cases) | `pytest engine/tests/test_ca_ratio.py -x` | ❌ Wave 0 — needs real or synthesized fixture text; per A1 above, real fixtures are strongly preferred |
| DATA-08 | IHSG presence answers "was this a trading day" | unit + integration (fixture month response) | `pytest engine/tests/test_ihsg_etl.py -x` | ❌ Wave 0 |
| DATA-09/10 | Ticker flags stored daily, special notation as set | unit (reuses `flags_from_listing_board`, already tested in Phase 2) | `pytest engine/tests/test_ticker_flags_etl.py -x` | ❌ Wave 0 |
| DATA-12/13 | XBRL extraction, both formats, magnitude-normalized | unit (golden-file, BOTH inline-HTML and classic-instance fixtures — capture the real BBCA/CBDK downloads from this session) | `pytest engine/tests/test_xbrl_extract.py -x` | ❌ Wave 0 |
| DATA-14 | Content-hash dedup | unit | `pytest engine/tests/test_announcements_etl.py -x` | ❌ Wave 0 |
| DATA-15 | BI kurs + BI-Rate parse | unit (fixture XML/HTML — capture this session's real responses) | `pytest engine/tests/test_macro_etl.py -x` | ❌ Wave 0 |
| DATA-16 | Every row carries source + as-of | unit (schema-level assertion, e.g. `NOT NULL` constraint tests) | `pytest engine/tests/test_schema_sql.py -x` | ❌ Wave 0 |
| DATA-17 | Rerun changes no row counts | integration (real local Postgres via Docker Compose, run job twice, assert count unchanged) | `pytest engine/tests/test_idempotency.py -x --run-integration` | ❌ Wave 0 — needs a live-Postgres test fixture/marker, new infrastructure for this repo |
| DATA-18 | Reconciliation reports divergence as a number | unit | `pytest engine/tests/test_reconcile.py -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `uv run pytest engine/tests/ -k "not live and not integration" -q`
- **Per wave merge:** `uv run pytest engine/tests/ -q` (requires local Docker Compose Postgres up for the DATA-17 integration test)
- **Phase gate:** Full suite green, including at least one real (or captured-fixture) run of the DATA-17 idempotency test against actual Postgres, before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `engine/tests/fixtures/idx_index_chart_composite.json` and `idx_digitalstatistic_ihsg_202109.json` — capture this session's live IHSG responses as fixtures
- [ ] `engine/tests/fixtures/bi_usdidr_sample.xml` and `bi_rate_page.html` — capture this session's live BI responses as fixtures
- [ ] `engine/tests/fixtures/ksei_balancepos_sample.txt` — capture this session's live KSEI download as a fixture (truncate/redact per repo's `NOTASI_FIXTURE_MAX_CHARS`-style convention if the full file is large)
- [ ] `engine/tests/fixtures/bbca_inlinexbrl/` and `engine/tests/fixtures/cbdk_instance_xbrl/` — capture BOTH real filings downloaded this session as golden-file fixtures (do not fabricate — same discipline as Phase 2's `idx_stock_summary_sample.json`)
- [ ] `engine/tests/fixtures/ca_ratio_*.txt` — needs real historical rights-issue disclosure text (not yet captured this session — see A1/Open Question area; capturing at least BBRI's 2021 filing text, if reachable, would substantially de-risk D-07)
- [ ] Postgres test infrastructure: a `docker-compose.test.yml` or reuse of the dev compose file with a disposable test database, plus a pytest marker/fixture for "requires live Postgres" tests (DATA-17) — no existing precedent in this repo (first Postgres-touching code)
- [ ] `infra/schema.sql` itself must exist before any of the above ETL tests can run against real Postgres

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-------------------|
| V2 Authentication | No | No authentication surface introduced this phase — local single-user Postgres, no exposed service (MCP/API layer is Phase 8) |
| V3 Session Management | No | Same reason |
| V4 Access Control | No | Same reason |
| V5 Input Validation | Yes | All external data (XBRL facts, PDF text, KSEI/BI responses, CA-ratio regex matches) must pass through Pydantic schema validation (`extra="forbid"`, matching this repo's established convention) before reaching Postgres — never string-format raw scraped values into SQL |
| V6 Cryptography | No | No new crypto surface this phase (secrets already handled via `engine/config.py`'s `.env` pattern from Phase 2, unchanged) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-----------------------|
| SQL injection via raw-SQL upserts (Pattern 2 above uses raw SQL, not an ORM) | Tampering | Always use psycopg's parameterized queries (`%s`/`%(name)s` placeholders passed as a separate params argument) — never f-string/format raw values into SQL text. This is already how `Pattern 2`'s example is written; enforce it as a lint/review rule, not just a convention. |
| Zip-bomb / oversized-archive risk when unzipping XBRL/KSEI ZIPs from an external source | Denial of Service | Cap decompressed size before writing to disk (both observed ZIPs this session were small — 112-177 KB compressed, well-bounded — but don't assume every future filing/month stays small; check `ZipInfo.file_size` before extracting) |
| ReDoS (catastrophic backtracking) in the CA-ratio regex patterns | Denial of Service | The patterns in Pattern 5 use bounded quantifiers (`{1,6}`, `{0,80}`, `{0,20}`) specifically to avoid unbounded backtracking on adversarial/malformed PDF text — keep this discipline in any regex added later for the same problem |
| Malformed/adversarial XML in XBRL parsing (XXE — XML External Entity injection) | Tampering/Information Disclosure | `lxml.etree.fromstring` with default parser settings can resolve external entities in some lxml versions/configurations — explicitly pass `etree.XMLParser(resolve_entities=False, no_network=True)` for the classic-instance path, since the source, while currently trusted (IDX's own servers), is fetched over a channel already known to be adversarially rate-limited/blocked by design (Cloudflare) — defense in depth is cheap here |

## Sources

### Primary (HIGH confidence — live-verified this session, 2026-08-14)
- `https://www.idx.co.id/primary/TradingSummary/GetStockSummary?length=-1&start=0&date=20260813` — confirmed zero IHSG-like rows among 963 tickers
- `https://www.idx.co.id/primary/helper/GetIndexChart?indexCode=COMPOSITE&period=1Y` — confirmed working, 238 daily close rows, confirmed `period` values limited to `1D/1W/1M/1Q/1Y` (5Y/MAX/YTD return empty)
- `https://www.idx.co.id/primary/DigitalStatistic/GetApiData?urlName=LINK_DAILY_IDX_INDICES&query=<base64>` — confirmed working for historical month (2021-09), full daily IHSG closes
- `https://www.idx.co.id/primary/ListedCompany/GetFinancialReport?year=2025&reportType=rdf&periode=audit&kodeEmiten=BBCA...` — confirmed working, real attachment list including `inlineXBRL.zip` (176,712 bytes, matches CLAUDE.md's figure exactly)
- `https://www.idx.co.id/primary/ListedCompany/GetFinancialReport?year=2025&reportType=rdf&periode=tw3&kodeEmiten=CBDK...` — confirmed working, real attachment list including `instance.zip` (112,650 bytes) and a `.xlsx` alternative
- BBCA FY2025 `inlineXBRL.zip` — downloaded and inspected: 24 numbered HTML files, 595 unique `idx-cor:`/`idx-dei:` tags, real values for `Assets` (1,586,828,536 × 10^6), `ProfitLoss` (57,563,093 × 10^6), `NonPerformingFinancingGross` (0.01706)
- CBDK 2025-Q3 `instance.zip` — downloaded and inspected: classic XBRL instance format (`instance.xbrl` + `Taxonomy.xsd`), 539 unique tags, confirmed `SalesAndRevenue`/`GrossProfit` present (unlike BBCA), confirmed `Marketing`/`Presale`/`Gearing` absent (zero matches)
- `https://www.idx.co.id/primary/ListedCompany/GetAnnouncement?...&dateFrom=YYYYMMDD&dateTo=YYYYMMDD&lang=en&emitenType=s` — bisected retention boundary: 2023-06 = 0 results, 2023-07 = 3,411 results; recent (2026-08) confirmed working at CLAUDE.md's documented scale
- `https://www.bi.go.id/biwebservice/wskursbi.asmx/getSubKursLokal3?mts=USD&startdate=1/1/2021&enddate=8/14/2026` — confirmed working, plain XML, 1,361 rows in one call, no Cloudflare, no auth
- `https://www.bi.go.id/id/statistik/indikator/bi-rate.aspx` — confirmed working, server-rendered HTML table, ASP.NET `__doPostBack` pagination (10 rows/page), confirmed no Cloudflare markers
- `https://web.ksei.co.id/Download/BalanceposEfek20260630.zip` — confirmed working, pipe-delimited TXT inside, no Cloudflare, no auth
- UA-blocking behavior on `bi.go.id` — confirmed via multiple curl `-A` variations (bare curl UA, `python-requests/2.31.0`, bare `Mozilla/5.0` all RST-blocked; full Chrome UA and empty UA both succeeded)
- PyPI JSON API — `psycopg` 3.3.4, `lxml` 6.1.1, `httpx` 0.28.1, `pymupdf` 1.28.2 (all confirmed current 2026-08-14)

### Secondary (MEDIUM confidence)
- `https://github.com/suryast/indonesia-gov-apis` (WebFetch) — BI classified as "Tier 1: Open APIs," corroborates this session's direct findings
- `https://github.com/NeaByteLab/IDX-API` source files (`src/Market/index.ts`, via GitHub raw + API) — source of the `GetIndexChart`/`DigitalStatistic/GetApiData` endpoint names, subsequently confirmed by direct live testing (promoted to primary/HIGH via this session's own verification)
- WebSearch: Indonesian rights-issue ratio phrasing ("setiap 1 saham lama berhak membeli 2 saham baru") — informs the `NARRATIVE_RATIO` regex pattern, but NOT cross-checked against a real filed disclosure PDF this session (see Assumption A1)
- WebSearch: PDF library comparison (PyMuPDF vs. pdfplumber vs. pdfminer.six, 2026 benchmarks) — informs the PyMuPDF recommendation

### Tertiary (LOW confidence — flagged, not relied upon as fact)
- The narrative CA-ratio regex pattern's real-world match rate (Assumption A1) — untested against real filed text
- Whether `GetIndexChart`/`DigitalStatistic/GetApiData` need `curl_cffi` under sustained backfill load (Assumption A3) — only a handful of calls made this session

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — every version number verified live against PyPI this session, not recalled from training data
- Architecture (BI/KSEI/IDX-index access): HIGH — every access path live-tested this session with real requests and real responses inspected
- Architecture (XBRL dual-format): HIGH — based on two real downloaded and inspected filings, not documentation or inference
- CA-ratio parsing: LOW, by design — no verified-reliable precedent exists anywhere for this specific problem in this project; the operator explicitly accepted this as a risk (D-07/D-08)
- Pitfalls: HIGH — every pitfall listed was directly observed this session (retention boundary, UA-blocking, period-parameter limitation, dual XBRL format), not hypothesized

**Research date:** 2026-08-14
**Valid until:** IDX/BI/KSEI endpoint shapes: 30 days (these are undocumented, unversioned internal APIs — CLAUDE.md itself notes IDX's endpoints could change without notice). XBRL taxonomy findings: longer-lived (tied to the `idx-cor-2020-01-01` taxonomy version, which changes only on a multi-year cadence) but should be re-checked if any future filing uses a different taxonomy year in its `schemaRef`.
