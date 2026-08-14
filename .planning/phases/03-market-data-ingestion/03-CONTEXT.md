# Phase 3: Market Data Ingestion - Context

**Gathered:** 2026-08-14
**Status:** Ready for planning

<domain>
## Phase Boundary

Five years of IDX-authoritative market history — prices, IDX-reported turnover and frequency, foreign flow, KSEI ownership, corporate actions, ticker flags/special notation/board membership, financial statements, announcements, and macro series — loaded resumably and idempotently into Postgres for a defined ticker set, with source and as-of date on every stored fact. No adjustment-factor computation, no indicators, no trigger/risk logic — those are Phase 4 and Phase 5. This phase is pure ETL plus the database it writes into.

New capabilities (screener-scale universe ingestion, automated watchlist thesis generation) belong in later milestones and are out of scope here.

</domain>

<decisions>
## Implementation Decisions

### Ticker Universe & Backfill Scope

- **D-01:** The 5-year backfill covers 7 tickers: the 3 current holdings (BBCA, BBRI, CBDK) plus 4 operator-named watchlist names — **PANI, PTRO, AMMN, RAJA**. Not the broader liquid universe, not the full ~963-ticker universe — both were explicitly rejected as building ahead of the M0–M3 boundary (screener-scale ingestion is M6, deferred).

- **D-02:** A new, small config file (e.g. `universe/tracked.yml`) lists tickers for the ETL to track, **decoupled from `watchlist/*.md` thesis files**. PANI/PTRO/AMMN/RAJA do not need stub thesis files before their data can be backfilled — data collection and thesis-writing are separate concerns. This does not reopen or violate the two-directory watchlist design from Phase 1 (D-24 in `01-CONTEXT.md`); `watchlist/*.md` still governs when a company gets a written, falsifiable thesis. `universe/tracked.yml` only governs which tickers the ETL fetches data for.

- **Note for planning:** At 7 tickers × ~1,250 trading days, the historical backfill is a small fraction of the "963 tickers × 1,250 days = weeks" scenario CLAUDE.md §3.1 warns about — well within a single-session paced run at the rate ceiling Spike 1 already validated (1,250 requests, zero challenges).

### Database Hosting

- **D-03:** Postgres runs **locally on the operator's own Mac**, not Neon Free and not a VM. Rationale: the scraper already has to run from this machine (Spike 1's validated host — 02-SPIKE-1-RECORD.md), so a cloud database would just add a network hop and a second account/credential surface for no benefit at this data volume. The Hetzner CX22 VM fallback from Phase 2 (D-02 in `02-CONTEXT.md`) stays unspent.

- **D-04:** **Docker Compose**, not a native Postgres.app/Homebrew install — matches the dev pattern CLAUDE.md §"Development Tools" already names ("docker / docker compose: Local Postgres + both MCP servers"), is easy to tear down and recreate, and the compose file is versioned in the repo.

- **D-05:** **Postgres 18**, not 17 — keeps the `create_hypertable()` upgrade path available (Neon added TimescaleDB support on PG18 per CLAUDE.md §11) without a later major-version migration, even though this phase does not use TimescaleDB.

### Corporate Actions Data Source

- **D-06:** Corporate actions are sourced from **yfinance's Stock Splits/Dividends columns**, which are confirmed correct for splits and dividends (verified against BBCA's 2021 5:1 split), **cross-checked against the IDX announcement feed** (`GetAnnouncement`, already in scope via DATA-14) filtered on corporate-action-related `JenisPengumuman`/`PerihalPengumuman` to catch what yfinance silently misses — specifically HMETD/rights issues (confirmed broken in yfinance per the BBRI 2021 case in `PROJECT.md`).

- **D-07:** When the announcement cross-check flags a rights-issue-shaped announcement with no matching yfinance action, the ETL **attempts automated parsing of the ratio from the announcement/PDF** (e.g. extracting "5:1"-shaped text) rather than going straight to manual entry. This is a deliberate choice against the recommended manual-first approach — the operator opted for automation first.

- **D-08:** When automated ratio parsing **fails or produces a low-confidence/ambiguous result**, it falls back to a manual-entry CLI prompt — same shape as `scripts/manual_disclosure_entry.py` (ACCESS-06 pattern, D-07 in `02-CONTEXT.md`) — rather than silently skipping or guessing. This preserves the project's established degrade-not-crash / never-silently-wrong posture (CLAUDE.md's `STALE_DATA` philosophy, applied here to corporate-action correctness since DATA-06/07 in Phase 4 depend on these ratios being right, not merely present).

  **Flag for planner:** automated ratio parsing from unstructured PDF/announcement text has no verified-reliable precedent in this project (unlike the IDX JSON endpoints, which were live-verified). Treat the parser's confidence threshold and what counts as "ambiguous" as an implementation detail requiring test coverage against a few real historical rights-issue announcements, not an assumption.

### Financial Statements & Macro Scope

- **D-09:** The XBRL extractor pulls a **minimal core set of ~15–20 line items** for M1: revenue, net income, gross profit, total assets/liabilities/equity, cash, plus fields needed by the invalidators already written in `positions/*.md` (BBCA: NIM, CASA ratio, credit cost; BBRI: NIM, gross NPL ratio, dividend). Not the full ~60-item set CLAUDE.md §3.4 outlines — extensible later without a redesign (same `lxml`/`ix:nonFraction` extraction mechanism, just a larger `@name` mapping table).

  **Flag for planner:** CBDK's invalidators reference "marketing sales / pre-sales growth" and "net gearing" — property-sector operational KPIs that are not standard XBRL line items in a bank-oriented core set. These likely need to come from company disclosures/press releases rather than the financial-statement XBRL, or get explicitly noted as a data gap for CBDK. Don't invent a mapping — surface this as an open item during planning.

- **D-10:** Extraction covers **annual audit reports plus all three quarterlies** (`periode=audit,tw1,tw2,tw3`), not annual-only — several existing invalidators use "two consecutive quarters" language (BBCA's NIM/credit-cost invalidators, BBRI's dividend-cut invalidator) that cannot be evaluated without quarter-over-quarter data.

- **D-11:** Macro ingestion (DATA-15) covers **BI 7-day repo rate and USD/IDR only**, sourced from Bank Indonesia. Not inflation/CPI (a second source, BPS, with no current invalidator referencing it) and not deferred entirely — these two series are both free from BI and directly relevant to the "foreign sentiment" and currency-sensitivity language already in the BBCA/BBRI/CBDK theses.

  **Flag for planner:** BI's data access pattern (API vs. scrape, any Cloudflare-equivalent gating) was not verified in Phase 2's research the way idx.co.id was — this is a research question for `gsd-phase-researcher`, not a settled recipe like the IDX endpoints.

### Claude's Discretion

- Exact schema for `universe/tracked.yml` (D-02) — field names, whether it carries any metadata beyond the ticker symbol (e.g. date-added, reason).
- Exact confidence threshold and detection logic for "ambiguous" automated CA ratio parsing (D-07/D-08) — a testable rule, informed by whatever real rights-issue announcements are available as test fixtures.
- Exact XBRL `@name` mapping list for the ~15–20 core line items (D-09) — informed by cross-referencing the actual BBCA/BBRI/CBDK invalidator text against the `idx-cor`/`idx-dei` taxonomy.
- BI data access mechanics (D-11) — left to phase research.

### Folded Todos

None — no pending todos matched this phase (`todo match-phase 3` returned zero matches).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### IDX endpoint catalogue and access recipe
- `CLAUDE.md` §3.1 — verified endpoint catalogue (`GetStockSummary`, `GetSecuritiesStock`, `GetAnnouncement`, `GetFinancialReport`, `GetCompanyProfiles`), the rate ceiling, and the working `curl_cffi` recipe this phase's ETL must reuse
- `CLAUDE.md` §3.4 — IDX XBRL format confirmation and the `lxml` direct-extraction recommendation (primary path, not Arelle) that D-09's core-set extractor should follow
- `CLAUDE.md` §3.5 — KSEI ownership ZIP index and file pattern (`web.ksei.co.id`), no Cloudflare gating
- `CLAUDE.md` §3.3 — yfinance's confirmed-correct behaviors (splits, dividends, ticker resolution) and confirmed-broken behaviors (HMETD invisibility, no turnover column) that D-06 depends on

### Database
- `CLAUDE.md` §4 — plain Postgres rationale, volume argument, and the `create_hypertable()`-behind-a-flag pattern that D-05's Postgres 18 choice keeps available
- `IDX_RESEARCH_BLUEPRINT.md` §5.1 — the authoritative `schema.sql` table definitions this phase's migration must implement (ohlcv, indicators, announcements, flow, ticker_flags, macro, predictions, run_log, corporate_actions)

### Phase 2 carryover (settled, do not reopen)
- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md` — egress-IP/Cloudflare durability verdict (PASS, operator's own Mac) that D-03 relies on
- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md` — `Remarks` decode verdict (FAIL) and the settled flag source (`ListingBoard == "Watchlist"` + `GetAnnouncement` filtering) for DATA-09/DATA-10
- `.planning/phases/02-idx-access-host-foundation/02-CONTEXT.md` — D-01…D-07, including the manual-entry CLI pattern (D-07) that D-08 in this file reuses for corporate-action ratio fallback

### Phase 1 carryover
- `.planning/phases/01-governance-policy-thesis-foundation/01-CONTEXT.md` — D-24…D-31 (two-directory watchlist design) that D-02 in this file deliberately does not reopen; the actual invalidator text for BBCA/BBRI/CBDK (D-01…D-03 in that file) that D-09/D-10 in this file must map XBRL fields against

### Requirements
- `.planning/REQUIREMENTS.md` — Market Data section (DATA-01…05, DATA-08…18, this phase's full requirement set)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/ingest/idx_fetch.py` — `Fetcher` protocol and `CurlCffiFetcher` (session warm-up, paced/jittered/bounded retry via tenacity) — the ETL's IDX requests should go through this, not a new fetch path
- `engine/ingest/classify.py` — challenge-page-by-content-type detection, already handles the `JSONDecodeError`-at-char-0 symptom CLAUDE.md §3.6 warns about
- `engine/ingest/result.py` — typed `Ok`/`TextOk`/`StaleData` result types for degrade-not-crash handling
- `engine/ingest/remarks.py` — `flags_from_listing_board()` (the settled DATA-09/DATA-10 flag source per Spike 2) and `decode_remarks()` (kept as a diagnostic-only signal, not trusted for flags)
- `engine/config.py` — typed `Settings` reading `.env`, fail-fast pattern; any new DB connection string or credentials belong here
- `scripts/manual_disclosure_entry.py` — the CLI-prompt-validate-append-commit pattern D-08 explicitly reuses for the corporate-action-ratio fallback

### Established Patterns
- Pydantic v2 discriminated unions with `extra="forbid"`, strict mypy — used throughout `engine/schema/`; any new schemas (corporate action, tracked-ticker config, financial-statement line item) should match
- pytest golden-file / fixture pattern already established (`engine/tests/fixtures/`) — captured fixtures from Spike 1/2 (`idx_stock_summary_sample.json`, `notasi_khusus_page.html`) show the pattern for storing real API responses as test fixtures
- `tenacity`-based paced retry is the established IDX access discipline; no new HTTP client should be introduced

### Integration Points
- `psycopg` and `SQLAlchemy` (Core) are named in CLAUDE.md's stack table but **not yet in `pyproject.toml`** — this phase is where the Postgres driver dependency and `schema.sql` migration first get added
- No `engine/etl/` or database-writing module exists yet — this phase creates it from scratch
- `run_log` table (per CLAUDE.md's resumability guidance, keyed on `(source, date)`) does not exist yet and is foundational to DATA-17 — plan this before individual per-source ETL jobs

</code_context>

<specifics>
## Specific Ideas

- The 7-ticker list is exact and operator-confirmed: BBCA, BBRI, CBDK (existing holdings) + PANI, PTRO, AMMN, RAJA (new watchlist names, typed verbatim by the operator).
- The operator explicitly chose automated-first corporate-action ratio parsing (D-07) over the recommended manual-first approach — this is a deliberate risk acceptance, not an oversight, and the fallback (D-08) is what keeps it safe.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. No todos existed to fold or review.

</deferred>

---

*Phase: 03-market-data-ingestion*
*Context gathered: 2026-08-14*
