# Stack Research

**Domain:** Semi-automated single-user equity research system for Indonesia Stock Exchange (IDX), Python + Claude multi-agent orchestration, milestone scope M0–M3
**Researched:** 2026-08-05
**Confidence:** HIGH on library versions and IDX data access (empirically tested from this machine on 2026-08-05); MEDIUM on vendor pricing and Claude Routines runtime limits (documented but undated or unpublished)

---

## 0. Read this first — where blueprint §11 does not survive verification

The blueprint's §11 table was written without verification. Six of its rows are wrong or materially incomplete. In descending order of impact on the roadmap:

| # | §11 / PROJECT.md claim | Verdict | Correction |
|---|---|---|---|
| 1 | "yfinance … lacks flags/flow"; PROJECT.md: free tier "carries no foreign-flow or ownership data"; A3 flow analyst "unbuildable" | **WRONG** | IDX's own public JSON endpoint `TradingSummary/GetStockSummary` returns per-ticker daily `ForeignBuy`, `ForeignSell`, `Value` (IDR turnover), `Frequency`, `ListedShares` and a `Remarks` special-notation string for the entire ~963-ticker universe in a single request, free. KSEI publishes monthly local/foreign ownership as a public ZIP. A3 is buildable; ownership and flow tables are fillable. Verified 2026-08-05. |
| 2 | Implicit assumption that IDX scraping is plain HTTP | **WRONG — highest-risk finding** | `www.idx.co.id` is behind **Cloudflare bot management**. Plain `requests`/`httpx`/`curl` gets HTTP 403 on every path including the site root. Only TLS-fingerprint-impersonating clients get through, and even then Cloudflare escalates to a JS challenge under sustained request rates. See §3.1 for the exact working recipe and the rate ceiling. This changes M1's cost estimate materially. |
| 3 | "Database: **TimescaleDB on Postgres**" | **OVER-ENGINEERED and budget-hostile** | Tiger Cloud (Timescale's rebrand) has **no permanent free tier** as of 2026 — 30-day trial then $30/mo minimum, i.e. 60% of the entire $50 infra budget. The workload is 1.1M rows / ~1.2 GB, which plain Postgres handles without partitioning of any kind. Use plain Postgres; keep `create_hypertable()` calls behind a flag. See §4. |
| 4 | "`pandas-ta`" named as a reference library | **DEAD** | `github.com/twopirllc/pandas-ta` returns **HTTP 404 — repository deleted**. Last PyPI release is `0.4.71b0` (2025-09-14), a perpetual beta. Do not depend on it. Use TA-Lib (now ships prebuilt wheels for cp39–cp314, no C toolchain needed) with `pandas-ta-classic` as the pure-Python fallback. |
| 5 | "`arelle`" named as the XBRL parser | **WRONG PACKAGE NAME + wrong tool for this job** | `pip install arelle` installs a dead 2018 package. The real one is **`arelle-release`** (2.44.0, 2026-08-03). But for IDX filings you should not use it as the primary path: IDX ships Fujitsu-generated **inline XBRL 1.0** as a ZIP of ~40 numbered `.html` files against the `idx-cor`/`idx-dei` 2020-01-01 taxonomy, and Arelle would try to resolve the DTS from `idx.co.id` — which is Cloudflare-blocked. Use `lxml` over `ix:nonFraction` elements. See §3.4. |
| 6 | "Compute: **Cloud Run Jobs + Service** … already in use" | **PREMISE FALSE** | PROJECT.md states nothing is provisioned; there is no GCP project. Cloud Run is still a defensible choice (free tier covers this entire workload), but it is a greenfield decision, not an existing asset — and its datacenter egress IP is the worst possible source address for scraping a Cloudflare-protected site. See §6. |
| 7 | "Sectors / Invezgo" listed as vendor options under a free-tier constraint | **NO FREE TIER EXISTS** | Sectors Financial API v2 is gated behind the paid *Insider* plan (v1 was sunset 2026-05-11, now HTTP 410). GoAPI.io is Rp 600k–900k/month (~$37–55). Neither fits "free tiers only for v1". See §3.2. |
| 8 | "Scheduling (LLM): **Claude Routines**" | **SURVIVES, with conditions** | Claude Code Routines are real (shipped April 2026), still **research preview**, minimum interval 1 hour, and *can* reach a custom remote MCP server — by two distinct mechanisms with different failure modes. The M3 design is not blocked. See §7. |

Everything else in §11 (Python, FastMCP, git-as-thesis-store, Claude sub-agents over LangGraph) survives verification unchanged.

---

## 1. Recommended stack — summary table

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| **Python** | 3.13 (3.12 acceptable) | Engine, ETL, MCP servers | Blueprint says 3.12; 3.13 has full wheel coverage across every library below (TA-Lib ships cp39–cp314 wheels; FastMCP needs ≥3.10). No reason to sit on 3.12. Avoid 3.14 — `pandas-ta-classic` and several optional deps have not been exercised there. |
| **PostgreSQL** | 17 or 18 | Time series, events, predictions | 1.125M OHLCV rows over 5 years × ~900 tickers is ~135 MB — three orders of magnitude below where partitioning earns its keep. A composite PK `(ticker, ts)` plus a BRIN index on `ts` is the entire optimisation story. **Not TimescaleDB** — see §4. |
| **FastMCP** | 3.4.5 (2026-07-27) | `idx-data` and `idx-journal` MCP servers | The de-facto standard Python MCP framework; the official `mcp` SDK (now at 2.0.0, 2026-07-28, class renamed `FastMCP`→`MCPServer` to disambiguate) is lower-level and offers nothing this project needs. FastMCP 3.x rebuilt the core around Providers/Transforms — treat 2.x tutorials as stale. |
| **curl_cffi** | 0.16.0 (2026-08-01) | HTTP client for **all** IDX / KSEI scraping | The only reason IDX data is reachable at all. TLS/JA3 browser impersonation. `httpx` and `requests` get 403 on every idx.co.id path. Verified empirically. This is a hard dependency, not a preference. |
| **psycopg** | 3.3.4 | Postgres driver | psycopg3 as the blueprint specifies. Use `psycopg_pool.ConnectionPool` in the MCP service; plain connections in the ETL job. |
| **pandas** | pin `~=2.3` (2.3.3) for now | Dataframes | pandas **3.0.5 is current** but is a breaking major (Copy-on-Write and string dtype defaults). `pandas-ta-classic` declares only `pandas>=2.0.0` with no upper bound and no evidence of pandas-3 testing. Pin to 2.3.x for M1–M3, revisit at M4. |
| **TA-Lib (Python wrapper)** | `ta-lib` 0.7.1 (2026-07-16) | RSI, MACD, ATR, Bollinger, Stoch, OBV, SMA/EMA | The historical objection ("needs the C library compiled") is **obsolete**: 0.7.1 publishes 54 prebuilt wheels covering cp39–cp314 on manylinux, musllinux, macOS x86_64/arm64 and Windows. `pip install ta-lib` now just works in a slim container. Actively maintained (12.2k stars, pushed 2026-07-29). |
| **Pydantic** | 2.13.4 | Position frontmatter schema, MCP tool I/O, config | Blueprint §5.2 mandates a Pydantic schema check in CI. FastMCP already uses Pydantic v2 internally for tool schemas, so there is one validation vocabulary across the whole system. |
| **Git + GitHub** | — | Thesis / policy / report store | Unchanged from §11. Diff history is the product feature. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `lxml` | 6.1.1 | IDX inline-XBRL extraction, HTML fallback parsing | Primary XBRL path. Parse `ix:nonFraction` / `ix:nonNumeric` by `@name`, `@contextRef`, `@scale`, `@sign`. ~150 lines, no DTS resolution, no network calls. |
| `arelle-release` | 2.44.0 | Full XBRL validation | **Only** if you need calculation-linkbase validation or the golden-file test flags an extraction discrepancy. Note the package name — `arelle` on PyPI is a dead 2018 stub. |
| `pandas-ta-classic` | 0.6.52 (2026-06-24) | Pure-Python indicator fallback | If TA-Lib wheels ever fail on your target platform, or for the handful of indicators TA-Lib lacks. Community continuation of the deleted pandas-ta; 403 stars, actively pushed. |
| `python-frontmatter` | 1.3.0 | Read/write `positions/*.md` YAML frontmatter | Used by both the trigger engine (read) and `idx-journal.upsert_position` (write). See §5 for the diff-noise caveat. |
| `ruamel.yaml` | latest | Round-trip YAML for frontmatter writes | **Recommended over PyYAML** as the `python-frontmatter` handler. PyYAML reorders keys and reformats lists on dump, which turns a one-field conviction change into a 20-line git diff. When diff history *is* the feature (§3.3 of the blueprint), this matters. |
| `yfinance` | 1.5.2 (2026-07-23) | 5-year OHLCV backfill; cross-check only | Fast bulk backfill of ~900 `.JK` tickers. **Degraded source** — see §3.3 for exactly what it gets wrong. Never the authority for `value`, `frequency`, flags, or flow. |
| `pydantic-settings` | 2.14.2 | Config / env var loading | Standard companion to Pydantic v2. |
| `httpx` | 0.28.1 | HTTP to *non-Cloudflare* sources (KSEI, BI, vendor APIs) | Use for everything except idx.co.id. |
| `tenacity` | latest | Retry/backoff around IDX fetches | Non-negotiable given the Cloudflare behaviour in §3.1. |
| `SQLAlchemy` (Core only) | 2.0.51 | Optional query construction | Only if you want typed query building. The schema is simple enough for raw SQL + psycopg; the ORM would be pure overhead. |
| `playwright` | 1.62.0 | Cloudflare-challenge fallback for IDX | Last-resort escape hatch. Adds ~400 MB to the image. Wire the interface for it in M1; do not implement until curl_cffi actually fails in production. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `uv` | Dependency + venv management | Fastest resolver; lockfile is reproducible across the dev machine, CI and the container. Use `uv.lock` committed to the repo. |
| `ruff` | Lint + format | Single tool replacing black/isort/flake8. |
| `pytest` + `pytest-golden` (or `syrupy`) | Golden-file indicator tests (§10.4) | Snapshot the full indicator payload for a fixed ticker/date range. Any diff must be accompanied by an `engine_ver` bump — enforce that as a test, not a convention. |
| `mypy` (strict on `engine/`) | Type checking | The compute plane is pure functions over numeric data; strict typing there is cheap and catches unit errors (lots vs shares, IDR vs '000 IDR). |
| GitHub Actions | CI (schema validation, golden files, CA replay test) | Free for public repos; 2,000 min/mo on free private. The weekly CA replay test is ~1 min. |
| `docker` / `docker compose` | Local Postgres + both MCP servers | Mirrors the deployment shape whichever host you pick. |

---

## 2. Installation

```bash
# Project bootstrap
uv init --python 3.13
uv add \
  "fastmcp>=3.4.5" \
  "psycopg[binary,pool]>=3.3.4" \
  "pandas~=2.3.3" \
  "numpy>=2.0" \
  "ta-lib>=0.7.1" \
  "pydantic>=2.13" \
  "pydantic-settings>=2.14" \
  "curl_cffi>=0.16.0" \
  "httpx>=0.28" \
  "lxml>=6.1" \
  "python-frontmatter>=1.3" \
  "ruamel.yaml" \
  "tenacity" \
  "yfinance>=1.5.2"

# Optional / conditional
uv add --optional xbrl   "arelle-release>=2.44"     # only if lxml extraction proves insufficient
uv add --optional ta-alt "pandas-ta-classic>=0.6.52" # only if TA-Lib wheels unavailable
uv add --optional browser "playwright>=1.62"          # Cloudflare escape hatch

# Dev
uv add --dev pytest pytest-cov syrupy ruff mypy
```

**Do NOT run:** `pip install pandas-ta` (deleted upstream) or `pip install arelle` (dead 2018 package).

---

## 3. Market data — the actual 2026 answer

### 3.1 IDX official JSON endpoints — PRIMARY source, Cloudflare-gated

**This is the single most important finding in this document.** The blueprint treats IDX scraping as a routine ETL task. It is not. But the payoff is much larger than the blueprint assumed: IDX's own site is backed by a set of undocumented-but-stable JSON endpoints under `/primary/` that cover almost everything M1 needs.

**Confidence: HIGH** — every statement below was executed against production on 2026-08-05.

#### The access problem

```
$ curl https://www.idx.co.id/en                              → 403  (server: cloudflare, cf-ray …-CGK)
$ curl .../primary/TradingSummary/GetStockSummary?…          → 403  "Attention Required! | Cloudflare"
$ python -c "import httpx; httpx.get(...)"                   → 403
```

Every non-browser TLS fingerprint is rejected. `requests`, `httpx`, `aiohttp`, `curl` — all 403.

#### The working recipe

```python
from curl_cffi import requests

BASE = "https://www.idx.co.id"
PAGE = "/en/market-data/trading-summary/stock-summary"   # must be a REAL page path

s = requests.Session(impersonate="chrome")   # TLS/JA3 impersonation is what unlocks it
s.get(BASE + PAGE, timeout=40)               # warm-up: acquires __cf_bm + _cfuvid cookies

r = s.get(
    BASE + "/primary/TradingSummary/GetStockSummary?length=-1&start=0&date=20260804",
    headers={
        "Referer": BASE + PAGE,              # must match the warmed page
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/plain, */*",
    },
    timeout=60,
)
```

Three things are load-bearing and each was verified by removing it and observing failure:
1. **`impersonate=` on curl_cffi.** `chrome`, `chrome131`, `chrome136` and `safari18_0` all worked identically. Without it: 403.
2. **Session warm-up against a real HTML page.** Yields `__cf_bm` (30 min TTL) and `_cfuvid`. Some endpoints (`GetCompanyProfiles`) answer without it; the high-value ones do not.
3. **A `Referer` matching the warmed page.** Changing `Referer` to `/en` while keeping the same session cookies produced a 403.

#### The rate ceiling — plan for it

After roughly 15 requests in a few minutes from a single IP, Cloudflare escalated from serving JSON to serving the **`"Just a moment…"` JS challenge page** (HTTP 403, ~6 KB HTML). The warm-up page itself started 403-ing. Behaviour recovered after a cooldown. Separately, `/primary/` paths that do not exist return **HTTP 503 from Varnish** — a useful signal for distinguishing "wrong endpoint" from "blocked".

Design consequences, all of which belong in M1:
- Pace requests at **1 per 2–5 seconds with jitter**. Never burst.
- Wrap every fetch in `tenacity` with exponential backoff on 403/503 and a **hard cap**, then emit `STALE_DATA` rather than failing the pipeline (blueprint §7.4 already has this branch — it is now the expected path, not the exceptional one).
- Detect the challenge explicitly: `"Just a moment" in response.text` is a *different* condition from a genuine block, and should trigger a longer backoff.
- **The 5-year backfill is ~1,250 sequential daily requests.** At safe pacing that is 1–2 hours of wall-clock per attempt and will very likely be interrupted. Make the backfill resumable and idempotent, keyed on `(source, date)` in `run_log`. Do not attempt it in a single Cloud Run Job invocation.
- **Egress IP matters.** My successful requests came from a residential/office IP with a Jakarta Cloudflare edge (`cf-ray: …-CGK`). Cloud Run / GitHub Actions / Fly egress is datacenter space, which Cloudflare scores far more aggressively. Treat "will this work from the chosen compute host" as an **explicit M1 validation task, run before the rest of M1 is built.** If it fails, the fallback ordering is: (a) Playwright headless Chromium, (b) run the IDX scraper from a small VPS in a friendlier ASN, (c) fall back to yfinance for prices and accept the loss of `value`/`frequency`/flow/flags.

#### Verified endpoint catalogue

| Endpoint | Returns | Feeds blueprint table | Verified |
|---|---|---|---|
| `/primary/TradingSummary/GetStockSummary?length=-1&start=0&date=YYYYMMDD` | **All ~963 tickers for one date** in one call: `Previous, OpenPrice, High, Low, Close, Change, Volume, Value, Frequency, Bid/Offer(+Volume), ListedShares, TradebleShares, WeightForIndex, ForeignBuy, ForeignSell, DelistingDate, NonRegularVolume/Value/Frequency, Remarks, IndexIndividual` | `ohlcv` (incl. **`value`** and **`frequency`**), `flow` (foreign_buy/sell/net), `ticker_flags` (via `Remarks`) | ✅ 200 JSON |
| same, `date=20210805` | `recordsTotal=742`; `date=20230103` → 828; `date=20260804` → 963 | Confirms **≥5 years of history** is retrievable day-by-day | ✅ |
| `/primary/StockData/GetSecuritiesStock?start=0&length=2000&language=en-us` | `Code, Name, ListingDate, Shares, ListingBoard`. Board distribution on 2026-08-05: **Development 494, Main 271, Watchlist 155, Acceleration 41, Ekonomi Baru 1** (total 962) | Universe table; **`ListingBoard == "Watchlist"` is the Papan Pemantauan Khusus / full-call-auction set** → `ticker_flags.full_call_auction` | ✅ 200 JSON |
| `/primary/ListedCompany/GetAnnouncement?indexFrom=1&pageSize=N&dateFrom=…&dateTo=…&lang=en&emitenType=s` | `ResultCount` (3,487 for 1 Jul–5 Aug 2026), per-item `NoPengumuman, TglPengumuman, JudulPengumuman, JenisPengumuman, Kode_Emiten, Form_Id, PerihalPengumuman` + `attachments[].FullSavePath` (absolute PDF URL) | `announcements` — content-hash dedup on `(FullSavePath, JudulPengumuman)` | ✅ 200 JSON |
| `/primary/ListedCompany/GetFinancialReport?year=YYYY&reportType=rdf&periode=audit\|tw1\|tw2\|tw3&kodeEmiten=XXXX&EmitenType=s&indexFrom=1&pageSize=N` | Per-filing `Attachments[]` including **`inlineXBRL.zip`** and the PDF annual report | `financials` | ✅ 200 JSON |
| `/primary/ListedCompany/GetCompanyProfiles?start=0&length=N&emitenType=s` | 962 records: address, `Industri`, `SubIndustri`, BAE, sector classification | Sector/peer mapping for `get_peers` | ✅ 200 JSON (worked *without* warm-up) |
| `https://www.idx.co.id/StaticData/…/inlineXBRL.zip` | Actual filing bundle. **Note the path**: the API returns `/Portals/0/StaticData/…` which **403s**; strip the `/Portals/0` prefix and it downloads (verified: BBCA FY2025, 176,712 bytes) | `financials` | ✅ 200 ZIP |

**Not yet located** (endpoint names guessed and rejected with 503/403): a dedicated UMA endpoint, a dedicated suspension endpoint, and a dedicated special-notation list endpoint. Three mitigations, in order of preference:
1. **`Remarks` in `GetStockSummary`.** The value is a fixed-width encoded string, e.g. `--MO1SD0F10000A121------------` for AADI on 2026-08-04. This is IDX's per-ticker daily notation payload and almost certainly carries the notasi khusus letters plus board/margin/syariah markers. **Decoding it is an explicit M1 research task** — cross-validate against the human-readable notasi khusus page for a dozen known-flagged tickers before trusting it.
2. **`ListingBoard == "Watchlist"`** from `GetSecuritiesStock` gives FCA membership directly (155 tickers today).
3. **UMA and suspension announcements** appear in `GetAnnouncement` — filter on `JenisPengumuman`/`PerihalPengumuman`. Less clean, but it is the same feed the website renders.

The blueprint's `T_FLAG` trigger is therefore implementable in M1, but budget real time for the `Remarks` decode.

### 3.2 Vendor APIs — none of them are free

**Confidence: HIGH** (all fetched 2026-08-05).

| Vendor | Free tier? | Detail | Verdict |
|---|---|---|---|
| **Sectors Financial API** (sectors.app, by Supertype) | **No** | Docs state plainly: *"Sectors Financial API is available to our Insider plan subscribers."* v1 was **discontinued 2026-05-11** — `GET https://api.sectors.app/v1/` now returns `410 {"error":"v1_discontinued"}`. v2 is the only line. Public Insider pricing could not be retrieved (sectors.app sits behind a Vercel security checkpoint that blocks automated fetch — 429). | **Best-fit paid vendor when the free-tier constraint is lifted.** Its v2 endpoint list is a near-exact match for the blueprint's needs: `foreign-flow-by-symbol`, `broker-summary-by-symbol`, `shareholders-composition`, `corporate-actions`, `suspensions`, `filings`, `quarterly-financials`, `free-float`, `companies` screener, plus a mining extension covering commodity prices and reserves (directly relevant to `T_COMMODITY` and coal/nickel names). It also ships an **official remote MCP server with OAuth for Claude** — which would let you skip building `idx-data` entirely for the market-data half. Keep the ETL interface vendor-agnostic specifically so this can drop in. |
| **GoAPI.io** | Registration free, data not | Rp 600,000/month promotional, Rp 900,000/month list (~$37–55/mo) | Fails the $50 total-infra budget on its own. Reject. |
| **Invezgo** | 3-day trial | The published IDR 39.9k–299.9k/mo tiers are for the consumer app, not the API; API pricing is not published. Markets itself on IDX/BEI/KSEI data, OHLCV, foreign flow, "bandarmology", 15 years of history, and offers an MCP server. | Pricing opacity plus consumer-app positioning makes it a poor foundation. Reject for v1; revisit only if Sectors is unavailable. |
| **OHLC.dev, Twelve Data, ICE** | No/limited | Twelve Data lists XIDX; free tier is 8 req/min, 800 req/day and IDX coverage on the free plan is not guaranteed | Not worth the integration cost given IDX's own endpoints are richer. |

**Prescription:** free tier for v1 means **IDX official endpoints (primary) + yfinance (backfill and cross-check) + KSEI (ownership)**. Write `engine/ingest/` against an abstract `PriceSource` / `FundamentalsSource` protocol so Sectors v2 is a single adapter class later. Do not sign up for anything.

### 3.3 yfinance — exactly what it gets right and wrong for `.JK`

**Confidence: HIGH** — empirically tested with `yfinance 1.5.2` on 2026-08-05.

What works:
- Ticker resolution with `.JK` suffix: `BBCA.JK`, `BBRI.JK`, `GOTO.JK`, `CBDK.JK` all returned clean 5-year daily series (1,346 rows 2021-01-04 → 2026-08-04 for the majors).
- Recent listings handled correctly: `CBDK.JK` starts 2025-01-13, `GOTO.JK` starts 2022-04-11 — no phantom pre-IPO data.
- **Stock splits are recorded.** `BBCA.JK` correctly carries the `2021-10-13` 1:5 split as a `Stock Splits = 5.0` action.
- **Dividends are recorded** (12 for BBCA, 10 for BBRI over 5 years), including interim/final splits.

What it gets wrong — each of these is disqualifying for a specific blueprint feature:

| Failure | Evidence | Breaks |
|---|---|---|
| **Rights issues (HMETD) are invisible.** | `BBRI.JK` across its September 2021 rights issue: zero `Stock Splits` rows, zero non-dividend actions, and `Close / Adj Close` is **constant at 1.4057 for every bar from 2021-09-20 to 2021-10-11**. The ratio is pure cumulative-dividend adjustment. No theoretical-ex-rights-price adjustment was applied to either the raw or the adjusted series. | Every indicator that spans an HMETD ex-date; the CA replay test in §10.4 exists precisely for this; `T_STOP` / `T_ZONE_IN` level triggers would fire on a fake price break. **This is the blueprint's stated risk, now confirmed rather than assumed.** |
| **No `value` (IDR turnover) field.** Columns are exactly `Open, High, Low, Close, Adj Close, Volume, Dividends, Stock Splits`. | Direct inspection. | **`adtv20_idr` cannot be computed from yfinance.** `volume × close` is a bad proxy on IDX where intraday ranges are wide and cross/negotiated trades exist. `adtv20_idr` gates position sizing (§7.3) and drives `T_VALUE_DRY`. This alone makes IDX `GetStockSummary` mandatory, not optional. |
| **No `frequency` (trade count).** | Direct inspection. | Thin-liquidity detection loses its best signal. A stock can show respectable volume from one block trade. |
| **No foreign flow, no flags, no board membership.** | Direct inspection. | `flow`, `ticker_flags` tables; A3; `T_FLAG`. |
| **Delisting / suspension is silent.** A suspended ticker simply stops producing bars. | Inferred from schema (no status field). | The engine must distinguish "suspended" from "ETL failed". Use IDX `DelistingDate` and the announcement feed. |
| Unofficial, ToS-grey, and rate-limited by Yahoo. | Well-documented upstream. | Availability risk; yfinance itself now depends on `curl_cffi` for the same reason IDX does. |

**Prescription:** yfinance is the **backfill accelerator and the cross-check**, never the authority.
- Use it once, in M1, to bulk-load 5 years × ~900 tickers of OHLC + Volume + splits + dividends. This is minutes of work versus hours of paced IDX requests.
- Then run the IDX `GetStockSummary` backfill in the background to overwrite `value`, `frequency`, foreign flow and `Remarks`, marking `ohlcv.source` per row.
- Going forward, IDX is the daily source; run yfinance nightly as a **reconciliation check** — if `|yf_close − idx_close| / idx_close > 0.5%` on any ticker, emit a data-integrity alert. That is a genuinely valuable free signal and costs nothing.
- Compute `adj_factor` yourself from the `corporate_actions` table. Never trust `Adj Close`.

### 3.4 IDX XBRL — format confirmed, parser recommendation reversed

**Confidence: HIGH** — a real filing was downloaded and opened.

Downloading `inlineXBRL.zip` for BBCA FY2025 (176,712 bytes) yields ~40 files named by taxonomy section code:

```
1000000.html (50 KB)   ← DEI / general information
4220000.html (363 KB)
4322000.html (196 KB)
4410000.html (595 KB)   4410000PY.html (597 KB)   ← "PY" = prior-year comparative
4510000.html, 4610000.html, 4611000.html, 4611000PY.html, 4611100.html, …
```

Header of `1000000.html`:

```xml
<?xml version="1.0"?>
<!-- All Rights Reserved, Copyright (c) FUJITSU 2012 -->
<html xmlns:ix="http://www.xbrl.org/2008/inlineXBRL"
      xmlns:idx-cor="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor"
      xmlns:idx-dei="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/dei"
      xmlns:rpi="http://www.fujitsu.com/raportado/ixbrl" …>
```

Three facts that change the tooling decision:
1. It is **Inline XBRL 1.0** (`.../2008/inlineXBRL`), not 1.1. Some modern parsers only handle 1.1.
2. The taxonomy is the **IDX 2020-01-01 taxonomy** (`idx-cor`, `idx-dei`) — a small, stable, Indonesian-specific vocabulary, not full IFRS.
3. It is generated by **Fujitsu Raportado**, so the markup is machine-uniform across every issuer. One extraction routine works for all of them.

**Prescription — reversing blueprint §11:**
- **Primary: `lxml` direct extraction.** Iterate `ix:nonFraction` and `ix:nonNumeric` elements, key on `@name` (e.g. `idx-cor:...`), apply `@scale` and `@sign`, group by `@contextRef`. Map the ~60 line items the system actually needs into `financials.payload` JSONB. Roughly 150 lines, zero network calls, deterministic, fast.
- Why not Arelle first: Arelle resolves the Discoverable Taxonomy Set over HTTP, and the schema URIs point at `idx.co.id` — **which is Cloudflare-blocked to non-browser clients** (§3.1). Arelle uses plain urllib. You would need to pre-seed a local taxonomy cache before it works at all. That is real work for validation you do not need in M1.
- **Keep `arelle-release` 2.44.0 as an optional dev dependency** for one job: validating your `lxml` extractor against a handful of filings, offline, with a pre-populated taxonomy package. If they agree, ship the fast path.
- Store the raw ZIP (GCS / object storage / repo LFS) so re-extraction never requires re-scraping.

### 3.5 KSEI ownership — available, free, monthly

**Confidence: MEDIUM-HIGH** — the index page and file URLs were retrieved; the ZIP download itself failed with a TLS handshake error from this environment (`SSL_ERROR_SYSCALL` on `web.ksei.co.id:443`), which may be a sandbox/geo restriction rather than a KSEI one. Verify from the target host before committing.

- Index: `https://web.ksei.co.id/archive_download/holding_composition?setLocale=en-US` (**note the `web.` subdomain** — `www.ksei.co.id/publications/…` 404s; the site was restructured).
- File pattern: `https://web.ksei.co.id/Download/BalanceposEfek{YYYYMMDD}.zip`, one per month-end. Confirmed present on the page: `20260130, 20260227, 20260331, 20260430, 20260529, 20260630, 20260731`.
- **No Cloudflare, no auth, no registration.** Plain HTTPS.
- Separately, a March 2026 joint IDX/KSEI press release announces monthly publication of **share ownership information for holders above 1%** of listed companies — a materially richer dataset than the old local/foreign split, and worth tracking as a future `ownership` enrichment.

This fills the blueprint's `ownership` table on the free tier. PROJECT.md's "no ownership data" line should be corrected.

### 3.6 Free-tier limits at a glance — and what breaks when you hit them

| Source | Limit | What breaks |
|---|---|---|
| IDX `/primary/` endpoints | No published quota. Empirically, ~15 rapid requests from one IP triggers a Cloudflare JS challenge; recovery after cooldown. `__cf_bm` cookie TTL 30 min. | ETL returns 403 HTML instead of JSON. If you do not check `content-type`, `json.loads` raises `JSONDecodeError` at char 0 — **catch this explicitly, it is the canonical symptom.** Pipeline must degrade to `STALE_DATA`, not crash. |
| IDX static file downloads | Same Cloudflare surface; `/Portals/0/StaticData/…` 403s, `/StaticData/…` works | Missing PDFs/XBRL. Store what you fetch; never re-fetch on read. |
| yfinance / Yahoo | Undocumented, IP-based; roughly a few hundred requests/hour before throttling | Empty dataframes returned silently (not an exception). Assert `len(df) > 0` on every fetch. |
| KSEI | None observed | — |
| Sectors v2 | **Paid only.** v1 endpoints return 410. | N/A on free tier. |
| Neon Free Postgres | 0.5 GB storage/project, 100 CU-hours/project/month, 5 GB egress, autosuspend after 5 min | **Compute is suspended until the next billing cycle** when you exceed. A hard stop, not throttling. See §4 for sizing against this. |
| Cloud Run | 180,000 vCPU-s, 360,000 GiB-s, 2M requests/month — only in `us-central1`, `us-east1`, `us-west1` | Billing starts, ~$0.000024/vCPU-s. This workload will not come close. |
| Claude Code Routines | Minimum interval **1 hour**; a **per-account daily run cap** (value shown in-product, not documented); draws on subscription usage | Runs rejected until the window resets, unless usage credits are enabled. |

---

## 4. Database — plain Postgres, not TimescaleDB

**Confidence: HIGH** on pricing and sizing; **MEDIUM** on Neon's exact timescaledb version matrix.

### The volume argument

| Table | Rows (5y, full universe) | Est. size |
|---|---|---|
| `ohlcv` | 900 × 250 × 5 ≈ **1.125M** | ~135 MB + indexes |
| `indicators` (JSONB, ~30 keys) | same, if computed universe-wide | ~800 MB–1.0 GB |
| `indicators` (typed columns instead) | same | ~315 MB |
| `indicators` (watchlist-only, ~40 tickers — what M1–M3 actually needs) | 40 × 1,250 ≈ **50k** | ~15 MB |
| `announcements`, `flow`, `ticker_flags`, `macro`, `predictions`, `run_log` | low millions combined | ~200 MB |

Total for the M0–M3 scope, watchlist-only indicators: **well under 500 MB.** Full-universe indicators (only needed at M6, which is out of scope): ~1.5 GB.

At 1.1M rows, TimescaleDB's hypertables and compression buy **nothing measurable**. Postgres does sequential scans over 1.1M rows in tens of milliseconds. Chunking earns its keep somewhere north of 50–100M rows. The blueprint's §11 rationale ("hypertables + compression suit daily OHLCV across ~900 tickers") does not hold at this scale.

### The pricing argument

| Option | 2026 price | Verdict |
|---|---|---|
| **Tiger Cloud** (Timescale's rebrand — company renamed **TigerData** June 2025) | **No permanent free tier.** 30-day trial, then Performance from **$30/mo** compute + ~$0.177/GB-mo storage; Scale from $36/mo | **60% of the $50 budget for zero benefit at this volume.** Reject. |
| **Neon Free** | $0 — 0.5 GB storage, 100 CU-h/mo, autosuspend 5 min, 5 GB egress | **Start here.** Fits M0–M3 comfortably if `indicators` is watchlist-only and typed rather than universe-wide JSONB. 100 CU-h at 0.25 CU is ~400 h/mo of active compute — far more than a twice-daily job plus a low-QPS MCP needs. |
| **Neon Launch** (PAYG, no monthly minimum) | $0.106/CU-h, $0.35/GB-mo, 500 GB egress | Realistic bill for this workload: ~$2–4/mo. **The upgrade path when the free tier's 0.5 GB binds** (i.e. at M6). Scale-to-zero after 5 min, configurable. |
| **Supabase Free** | 500 MB DB, 5 GB egress, **projects pause after 1 week of inactivity** | The pause behaviour is disqualifying for a system that must produce a brief every trading day and may be idle over holidays. Also: **Supabase dropped `timescaledb` from the Postgres 17 bundle** — deprecated on 17, removed going forward. Reject. |
| **Self-hosted Postgres/Timescale container on a small VM** | Hetzner CX22 (2 vCPU / 4 GB / 40 GB) ≈ **$5/mo** | Cheapest, and gives you a non-datacenter-ish egress path for IDX scraping and a place to run the MCP servers as long-lived processes. Cost: you own backups, patching and uptime. **The strongest option if you are comfortable with ops.** |
| Render / Railway / Fly Postgres | $6–7/mo entry (Render Starter $7); Railway has no free tier, ~$5 subscription + metering; Fly no free tier | Fine but no advantage over the two above. |

### Where TimescaleDB *is* still available if you want the hedge

**Neon supports the `timescaledb` extension** — added for Postgres 18 as of February 2026 — but **only the Apache-2 licensed subset: hypertables, chunks, `time_bucket()`, `first()`, `last()`, `histogram()`, `show_chunks()`, `drop_chunks()`. Compression is NOT supported.** Which is fine, because compression is the one feature you would not use anyway.

### Prescription

1. **Write `infra/schema.sql` for plain PostgreSQL.** Composite PKs as specified. Add `CREATE INDEX … USING BRIN (ts)` on `ohlcv` and `indicators` — BRIN is the correct index for naturally time-ordered append-only data and costs almost nothing.
2. **Guard every `SELECT create_hypertable(...)` behind a conditional**, so the same file applies on any Postgres:
   ```sql
   DO $$ BEGIN
     IF EXISTS (SELECT 1 FROM pg_extension WHERE extname='timescaledb') THEN
       PERFORM create_hypertable('ohlcv','ts', if_not_exists => TRUE, migrate_data => TRUE);
     END IF;
   END $$;
   ```
   Converting a 1M-row table to a hypertable later is a single statement. This is a genuinely reversible decision — do not pay $30/mo today to preserve an option that costs one SQL statement to exercise.
3. **Store `indicators` as typed columns, not JSONB**, or restrict JSONB to the watchlist. JSONB key names repeat per row and cost ~3× the storage; on a 0.5 GB free tier that is the difference between fitting and not. The blueprint's `payload JSONB` is convenient for `get_indicators` but expensive — a hybrid (typed columns for the ~15 fields the trigger engine reads, JSONB for the rest) is the right compromise.
4. **Host: Neon Free → Neon Launch.** Choose the region closest to your compute. Reconsider the $5 VM if §3.1's egress-IP test fails on your chosen compute host, since the VM then serves double duty.
5. **DuckDB is correctly rejected** by the blueprint, and for the right reason: a scheduled ETL writer plus a long-lived MCP reader is exactly the single-writer-vs-concurrent-reader pattern DuckDB cannot serve.

---

## 5. Position frontmatter — schema validation and diff hygiene

**Confidence: HIGH.**

The blueprint's `[HARD RULE]` at §5.2 requires a Pydantic schema check in CI. Two implementation details matter more than they look:

**Reading and writing.** `python-frontmatter` 1.3.0 handles the split cleanly:
```python
import frontmatter
post = frontmatter.load("positions/BBCA.md")
model = PositionFrontmatter.model_validate(post.metadata)   # Pydantic v2
```

**Diff noise is a real risk.** `python-frontmatter`'s default PyYAML handler will, on `dumps()`, reorder keys alphabetically, reflow lists, and requote strings. Since `idx-journal.upsert_position` writes on every conviction change, and the whole premise of §3.3 is that `git log positions/` should read as a narrative, a one-field change producing a 20-line diff defeats the feature. **Use a `ruamel.yaml`-backed handler** (round-trip mode preserves key order, comments and quoting style) or hand-write the frontmatter block from an ordered Pydantic model with `model_dump(mode="json")` into a fixed template. Decide this in M0, before there are files to migrate.

**Schema-versioning.** Add a `schema_version: 1` field now. The frontmatter is described as "the interface contract"; contracts need versions.

---

## 6. Compute hosting

**Confidence: HIGH** on Vercel and Cloud Run limits; **MEDIUM** on comparative platform pricing (aggregated from secondary sources).

### 6.1 Vercel — evaluate and reject

The session environment has Vercel tooling available, so this deserves a direct answer: **Vercel is a poor fit for both the ETL and the MCP layers. Do not use it here.**

| Constraint (2026 docs) | Consequence for this project |
|---|---|
| **Hobby cron jobs can only run once per day**, and scheduling precision is **per-hour, ±59 minutes**. Cron expressions that would run more often *fail at deployment*. | The P0 job must run at 17:15 WIB on trading days. On Hobby it would fire somewhere in a 59-minute window and could not be skipped on non-trading days without extra logic. Per-minute cron requires **Pro at $20/mo — 40% of the infra budget for a scheduler alone**, when Cloud Scheduler gives 3 jobs free and cron on a $5 VM gives unlimited. |
| **Max function duration: Hobby 300s (hard ceiling).** Pro 800s, 1800s in beta. | The 5-year backfill (§3.1: 1,250 paced IDX requests) cannot run in a function at any tier. You would have to build a checkpoint-and-resume driver purely to work around the timeout. |
| Ephemeral filesystem; only `/tmp` is writable, not shared across invocations. | `idx-journal` needs a persistent git clone and a **write lock serialising commits** (blueprint §6.2 forbids last-write-wins). Serverless gives you neither: every invocation would re-clone, and concurrent invocations cannot share a lock without an external coordination service. This is the deepest mismatch. |
| 4.5 MB request/response body cap; 1,024 shared file descriptors. | Streamable-HTTP MCP sessions are long-lived and stream; serverless is the wrong execution model for them even when it technically works. |
| Region defaults to `iad1` (US East). | ~250 ms RTT to a Jakarta-edge Cloudflare and to IDX origin, on every one of 1,250 backfill requests. |

Vercel is excellent at what it is for. Nothing in this system is that.

### 6.2 The two stacks worth choosing between

**Option A — Managed, GCP-shaped (matches the blueprint's diagrams)**

| Component | Service | Cost |
|---|---|---|
| `idx-data` + `idx-journal` MCP | Cloud Run **Service**, `min-instances=0`, streamable HTTP | Free tier: 180,000 vCPU-s + 360,000 GiB-s + 2M req/mo (only in `us-central1`/`us-east1`/`us-west1`) — this workload uses a small fraction |
| ETL + engine | Cloud Run **Jobs** | Same free tier pool |
| Scheduling (code) | Cloud Scheduler | 3 jobs free/mo — exactly enough for P0 daily, P5 weekly, P6 monthly |
| Secrets | Secret Manager | 6 active versions free |
| PDFs / XBRL zips | Cloud Storage | 5 GB free in US regions |
| Database | Neon (separate) | $0 → ~$3/mo |
| **Total** | | **$0–5/mo** |

Caveats: (a) cold start on a scale-to-zero MCP adds ~2–5 s to the first tool call of a session — acceptable for an EOD system, and Claude will simply wait; (b) `idx-journal` holding a persistent clone on a scale-to-zero container means re-cloning on cold start — keep the repo small or use a mounted volume / GCS-backed cache; (c) **the egress-IP problem from §3.1 is at its worst here.**

**Option B — Single small VM (recommended if §3.1's egress test fails, or if you value simplicity over managed services)**

One Hetzner CX22 (~$5/mo) or equivalent running Docker Compose: Postgres + `idx-data` + `idx-journal` + system cron. Advantages that are specific to this project, not generic:
- The git clone for `idx-journal` is a real directory with a real `flock`. The write-serialisation `[HARD RULE]` becomes trivial instead of an architectural problem.
- The IDX scraper runs from a stable, non-hyperscaler IP with a warm Cloudflare reputation. You can pace it over hours without a job timeout.
- Postgres, MCP and cron in one place — one thing to monitor, one `docker compose logs`.
- **$5/mo total, 10% of budget.**

Cost: you own patching, backups (`pg_dump` to object storage nightly) and uptime. For a single-user system where the failure mode is "no brief today", that is an acceptable trade.

**Ruled out:** Railway (no free tier, no scale-to-zero, $5 subscription + metering ≈ $6–13/mo for a tiny always-on app); Render (real free tier but services spin down after 15 min with ~1 min cold start, and free Postgres expires — the paid Starter is $7/mo/service, so two MCP services is $14 before the DB); Fly.io (no free tier; auto-stop/auto-start machines do approximate scale-to-zero, contrary to some comparison articles, but there is no cost advantage over the VM); Modal (excellent for GPU/burst Python, overkill and awkward for a long-lived HTTP service).

---

## 7. Claude orchestration for M3 — the load-bearing answer

**Confidence: HIGH** (official docs at `code.claude.com/docs/en/routines`, fetched 2026-08-05).

### 7.1 The product exists and is called Claude Code Routines

Shipped April 2026, **still labelled research preview** — *"Behavior, limits, and the API surface may change."*

| Property | Reality |
|---|---|
| Trigger types | **Schedule**, **API** (per-routine `/fire` endpoint + bearer token), **GitHub events** (pull_request, release). Combinable on one routine. |
| **Minimum interval** | **1 hour.** Presets: hourly / daily / weekdays / weekly. Custom cron via `/schedule update` in the CLI; anything more frequent than hourly is rejected. |
| Timing | Times entered in local zone, converted automatically. **Runs start a few minutes late due to deliberate stagger**, with a consistent per-routine offset. The blueprint already anticipated this ("do not schedule anything that must fire exactly on the minute") — correct. |
| Repositories | One or more GitHub repos, **cloned fresh from the default branch on every run**. Claude pushes to `claude/`-prefixed branches; pushing elsewhere is checked and rejected if the branch is protected, has someone else's open PR, or carries others' commits. |
| Timeout / max runtime | **Not documented.** Treat as unknown; design P1 to be resumable. |
| Permissions | Runs autonomously — **no permission-mode picker and no approval prompts during a run**. |
| Plans | Pro, Max, Team, Enterprise, with Claude Code on the web enabled. **Requires a claude.ai subscription login — Console API keys and Bedrock/Vertex/Foundry logins are not supported.** |
| Limits | Per-account **daily run cap** (value shown at claude.ai/code/routines, not published). Draws on normal subscription usage. Overage requires usage credits. GitHub-webhook triggers have per-routine and per-account hourly caps during preview. |
| Network | Each routine uses a **cloud environment** with a network policy. Default is **Trusted** = only an allowlist of package registries, cloud APIs and common dev domains. Requests to anything else fail with `403` and `x-deny-reason: host_not_allowed`. Switch to **Custom** and add domains, or **Full**. |

### 7.2 Can a scheduled run reach a remote MCP server? Yes — two paths, choose deliberately

This was the question flagged as potentially fatal to M3. It is not fatal. But the two paths have different properties and you should pick one on purpose.

**Path A — claude.ai connector (RECOMMENDED for routines).**
Add `idx-data` / `idx-journal` at `claude.ai/customize/connectors` as custom connectors. Then include them on the routine. From the docs: *"MCP connector traffic is routed through Anthropic's servers rather than that path, so the connectors you add to the routine work without adding their hosts to Allowed domains."*
- Pros: no network-allowlist change; no approval prompt; works identically in the routine, the Desktop app, and claude.ai chat (which covers the blueprint's §9.5 interactive surface with the same server).
- Cons: **custom connectors authenticate via OAuth**, not a static bearer header. Your FastMCP server must speak OAuth. FastMCP 3.x supports this directly (`RemoteAuthProvider` + `JWTVerifier`, or `OAuthProxy` fronting an upstream IdP; `MultiAuth` lets you accept both OAuth for interactive clients and JWT for machine-to-machine on the same server). The server must be publicly internet-reachable — no VPN, no firewall allowlist. Also note: **connectors are included in a routine by default and Claude can use every tool including writes without asking** — which is precisely why the blueprint's read-only/read-write server split is a good idea. Remove `idx-journal` from any routine that should not mutate state.

**Path B — committed `.mcp.json` (project scope).**
Verified from the Claude Code docs:
```json
{
  "mcpServers": {
    "idx-data": {
      "type": "http",
      "url": "${IDX_MCP_URL:-https://idx-data.example.com}/mcp",
      "headers": { "Authorization": "Bearer ${IDX_MCP_TOKEN}" }
    }
  }
}
```
`${VAR}` and `${VAR:-default}` expansion is explicitly supported in `command`, `args`, `env`, **`url`, and `headers`**. Set `IDX_MCP_TOKEN` as a cloud-environment variable. `type` accepts `streamable-http` as an alias for `http`; an entry with a `url` but no `type` is a hard configuration error.
- Pros: static bearer token — far simpler server-side (FastMCP `StaticTokenVerifier` or `JWTVerifier`). Config lives in the repo, versioned alongside everything else. Also the right choice for local dev and GitHub Actions.
- Cons, both real: (1) traffic goes over the session's own network path, so **you must set the environment's Network access to Custom and add your MCP host** or every call 403s; (2) *"Claude Code prompts for approval before using project-scoped servers from `.mcp.json`"* — and routines have no approval prompts. `enableAllProjectMcpServers: true` in settings exists for this, but the docs carry a caveat that as of v2.1.196 this key is honoured in an untrusted folder **only from settings files not checked into the repo** — and a fresh clone is plausibly an untrusted folder. **This is an unresolved risk and should be the very first thing validated in M3**, with a throwaway routine that calls one MCP tool and prints the result.
- Also note: cloud-environment variables are *"visible to anyone who uses the environment"* — fine for a single-user system, but do not put the Postgres password there.

**A design property worth calling out:** the routine's `claude/`-branch push restriction does **not** constrain `idx-journal`. The journal server commits and pushes from its own server-side clone with its own deploy key, straight to `main`. The routine never touches the repo working tree for state writes. The blueprint's architecture sidesteps this restriction by accident — but verify it, because it means the routine's repo grant is only needed for reading `.claude/agents/`, `policy/` and `CLAUDE.md`.

### 7.3 Credible alternatives, ranked

| Option | Fit | Assessment |
|---|---|---|
| **Claude Code Routines** | Primary | Managed, fresh clone per run (matches "the repo is the state"), MCP-capable, no local machine. **Risk: research preview.** Do not let M3 depend on behaviour you have not tested end-to-end. |
| **GitHub Actions + `anthropics/claude-code-action`** | Strong fallback | Repo very active (8.5k stars, pushed 2026-08-05). Headless Claude Code in CI, on `schedule:`. Pros: full control, secrets management, its own logs, `.mcp.json` works without the approval ambiguity. **Cons: GitHub's `schedule` trigger is genuinely unreliable — routinely 5–30 minutes late and silently skipped under platform load**, which the blueprint already flagged. Acceptable for an EOD system where the engine writes the brief regardless. |
| **Self-hosted cron + Claude Agent SDK** | Strong fallback, best control | `claude-agent-sdk` 0.2.130 (PyPI, 2026-08-04, ≥3.10) or `@anthropic-ai/claude-agent-sdk` 0.3.222 (npm). Runs on the same $5 VM as everything else, with cron precision, no daily run cap, and MCP over localhost — which removes the auth, network-allowlist and approval problems entirely. Cons: billed per-token via the API rather than drawing on the subscription, and you own the runtime. |
| Claude Desktop scheduled tasks | Dev only | Requires the machine awake, as the blueprint says. Fine for iterating on prompts. |

**Prescription for M3:** design the orchestrator prompt and agent definitions to be **runtime-agnostic** — a self-contained prompt plus `.claude/agents/*.md` plus an MCP connection is all three options need. Validate Routines first (one throwaway routine, one MCP tool call, one commit). If either the `.mcp.json` approval issue or the network allowlist blocks you, switch to the connector path; if Routines' preview status bites, the Agent SDK on the same VM is a two-hour port, not a redesign. **Do not build M3 on a single orchestration surface without having proven the MCP round-trip first.** That validation belongs at the very top of M3, before any agent is written.

---

## 8. Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| Plain Postgres (Neon) | TimescaleDB / Tiger Cloud | At >50M rows, or if you add intraday bars (explicitly out of scope). Migration is one `create_hypertable()` call. |
| Plain Postgres (Neon) | Self-hosted Postgres on a $5 VM | If the §3.1 egress test fails on managed compute, or if you want the git clone + `flock` for `idx-journal` on real disk. Genuinely the better engineering choice for a single-user system. |
| TA-Lib | `pandas-ta-classic` 0.6.52 | If TA-Lib wheels are unavailable on your platform, or you need indicators TA-Lib lacks. Pure Python, slower, actively maintained. |
| TA-Lib | `ta` (bukosabino) 0.11.0 | Pure-Python, clean API, but last release **November 2023**. Only if you specifically want its interface. |
| `lxml` XBRL extractor | `arelle-release` 2.44.0 | When you need calculation-linkbase validation or dimensional contexts the fast path mishandles. Requires a pre-seeded offline taxonomy cache because idx.co.id is Cloudflare-blocked. |
| IDX endpoints + yfinance | **Sectors Financial API v2** | The day the free-tier constraint is lifted. Its endpoint surface maps almost 1:1 onto the blueprint's schema (foreign flow, broker summary, shareholders composition, corporate actions, suspensions, quarterly financials, free float, screener, commodity prices) and it ships an OAuth MCP server for Claude. Keep the ETL interface abstract for exactly this. |
| Cloud Run | Single VM + Docker Compose | Simplicity, IDX egress reputation, real filesystem for the journal lock. |
| Claude Code Routines | GitHub Actions headless / Agent SDK on cron | If Routines' preview status, daily run cap, or MCP approval semantics block you. |
| FastMCP 3.x | Official `mcp` SDK 2.0.0 | If you need protocol-level control FastMCP abstracts away. You do not. |
| curl_cffi | Playwright | When Cloudflare escalates past what TLS impersonation can handle. Heavy, but it is the escape hatch. |

---

## 9. What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| **`pandas-ta` (twopirllc)** | **GitHub repository deleted — HTTP 404.** Last PyPI release `0.4.71b0`, Sept 2025, perpetual beta. Named in blueprint §11. | `ta-lib` 0.7.1 (prebuilt wheels, cp39–cp314) or `pandas-ta-classic` 0.6.52 |
| **`pip install arelle`** | Dead 2018 package (v2.2, uploaded 2018-08-15). Silently installs something useless. | `arelle-release` 2.44.0 — and prefer `lxml` for IDX filings anyway |
| **`requests` / `httpx` against idx.co.id** | **403 on every path, including the site root.** Cloudflare bot management. | `curl_cffi` with `impersonate="chrome"`, session warm-up and a matching `Referer` |
| **`/Portals/0/StaticData/…` URLs** | The IDX API returns file paths with this prefix; fetching them **403s**. | Strip `/Portals/0` → `https://www.idx.co.id/StaticData/…` works |
| **Tiger Cloud / Timescale Cloud** | No permanent free tier; $30/mo minimum = 60% of the infra budget, for a feature set that provides no measurable benefit at 1.1M rows | Neon Free → Neon Launch, or self-hosted Postgres |
| **Supabase** | `timescaledb` dropped from the Postgres 17 bundle; **free projects pause after 1 week of inactivity** — fatal for a daily-brief system | Neon (which *added* timescaledb support on PG18 in Feb 2026, Apache-2 subset) |
| **Vercel Functions / Cron** | Hobby cron is **once-per-day with ±59 min precision**; 300 s hard timeout; ephemeral filesystem defeats the git-backed journal and its write lock; per-minute cron needs Pro at $20/mo | Cloud Run Jobs + Cloud Scheduler, or plain cron on a VM |
| **yfinance as the OHLCV authority** | **Empirically confirmed:** no rights-issue/HMETD adjustment (BBRI 2021: zero corporate actions recorded, `Close/AdjClose` flat at 1.4057 straight through the ex-date); no `value`, no `frequency`, no flow, no flags. `adtv20_idr` — which gates position sizing — is uncomputable from it. | IDX `TradingSummary/GetStockSummary`; keep yfinance for backfill and daily cross-check |
| **`Adj Close` from any free source** | Adjustment logic for IDX corporate actions is unreliable across all free vendors | Compute `adj_factor` from your own `corporate_actions` table; the §10.4 CA replay test is the guard |
| **PyYAML round-trip for position frontmatter** | Reorders keys and reflows lists on dump, turning a one-field edit into a large diff — directly undermines "a thesis change should be readable as a commit" | `ruamel.yaml` round-trip mode, or a fixed template rendered from an ordered Pydantic model |
| **`ta` (bukosabino) as primary** | Last release November 2023 | TA-Lib |
| **SSE transport for MCP** | Explicitly **deprecated** in the Claude Code docs | Streamable HTTP (`type: "http"` / `"streamable-http"`) |
| **`pandas` 3.x for M1–M3** | Breaking major (CoW + string dtype defaults); `pandas-ta-classic` declares `pandas>=2.0.0` with no upper bound and no evidence of pandas-3 testing | Pin `pandas~=2.3.3`; revisit at M4 |
| **LangGraph** | Blueprint §11.1's reasoning is sound and unchanged: a second orchestration surface with state split across both | Claude Code sub-agents |

---

## 10. Stack Patterns by Variant

**If the IDX egress test from your chosen compute host fails (403 from Cloud Run / Actions):**
- Move the IDX scraper — and only the scraper — to a small VPS with a stable IP, writing to the same Postgres.
- Or fall back to Playwright headless Chromium, accepting ~400 MB of image and ~3 s/request.
- Or run the scraper as a Desktop scheduled task from a machine you control, and let the cloud engine read what it wrote.
- **Test this in the first week of M1, before building anything on top of it.**

**If Claude Code Routines cannot reach the MCP servers (approval or allowlist):**
- Switch from `.mcp.json` (Path B) to claude.ai connectors with OAuth (Path A). FastMCP 3.x `RemoteAuthProvider` + `JWTVerifier` is the shape.
- If that also fails, port to the Claude Agent SDK on the same host as the MCP servers, with stdio or localhost HTTP transport. This removes auth, allowlist and approval from the problem entirely and is the most robust configuration available.

**If you want the lowest total cost and lowest moving-part count:**
- One $5/mo VM. Docker Compose: Postgres 18, `idx-data`, `idx-journal`, cron. Claude Agent SDK for the LLM tier. Total infra $5/mo, one machine to reason about, real filesystem for the journal lock, friendly egress IP for IDX. This is the configuration I would actually build.

**If you later lift the free-tier constraint:**
- Sectors Financial API v2 replaces the IDX scraper for prices, flow, broker summary, corporate actions, suspensions, ownership and financials in one adapter, and eliminates the entire Cloudflare risk class. Its official OAuth MCP server could even replace `idx-data` outright. Keep `engine/ingest/` behind a protocol so this is a config change.

---

## 11. Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `fastmcp` 3.4.5 | Python ≥3.10 | FastMCP **3.0 (Feb 2026) rebuilt the core around Providers and Transforms**. Any 2.x tutorial is stale. Separate from the official `mcp` SDK, which is at 2.0.0 and renamed its class `FastMCP`→`MCPServer` to end the confusion. |
| `ta-lib` 0.7.1 | Python 3.9–3.14 | 54 prebuilt wheels: manylinux2014/2_17/2_28 (x86_64, aarch64), musllinux_1_2, macOS 13 x86_64 + macOS 14 arm64, Windows win32/amd64/arm64. **No system C library needed** — this is new relative to older guidance. |
| `pandas` | pin `~=2.3.3` | pandas 3.0.5 is current but breaking. `pandas-ta-classic` requires `numpy>=2.0.0, pandas>=2.0.0` — unbounded, untested against 3.x. |
| `pandas-ta-classic` 0.6.52 | Python ≥3.10, numpy ≥2.0 | Optional extras: `[oracle]` pulls TA-Lib and tulipy for cross-validation — genuinely useful for the golden-file tests. |
| `curl_cffi` 0.16.0 | Python ≥3.9 | Impersonation profiles verified working against IDX: `chrome`, `chrome131`, `chrome136`, `safari18_0`. |
| `psycopg` 3.3.4 | Python ≥3.10, Postgres 10+ | Install `psycopg[binary,pool]` to avoid needing libpq headers in the container. |
| `pydantic` 2.13.4 | Python ≥3.9 | FastMCP is built on Pydantic v2 — one version across MCP schemas, frontmatter validation and config. |
| `timescaledb` on Neon | Postgres 18 (added Feb 2026) | **Apache-2 subset only. No compression.** Hypertables, chunks, `time_bucket`, `first`, `last`, `histogram`, `show_chunks`, `drop_chunks`. |
| `arelle-release` 2.44.0 | Python ≥3.10 | Needs an offline taxonomy cache for IDX filings (DTS URIs point at Cloudflare-protected idx.co.id). |
| `claude-agent-sdk` 0.2.130 (py) / 0.3.222 (npm) | Python ≥3.10 / Node | Tracks `@anthropic-ai/claude-code` 2.1.222 closely; both released 2026-08-04. |
| `.mcp.json` schema | Claude Code ≥2.1.202 | `type` is mandatory alongside `url`; `streamable-http` is an accepted alias for `http`. Env expansion works in `url` and `headers`. |

---

## 12. Confidence summary

| Claim | Confidence | Basis |
|---|---|---|
| IDX `/primary/` endpoints exist, are Cloudflare-gated, and the curl_cffi recipe works | **HIGH** | Executed against production 2026-08-05; response bodies inspected |
| IDX `GetStockSummary` carries `Value`, `Frequency`, `ForeignBuy/Sell`, `Remarks` for all 963 tickers, ≥5y history | **HIGH** | Live JSON inspected for 2021-08-05, 2023-01-03, 2026-08-04 |
| yfinance does not adjust for IDX rights issues; has no `value` field | **HIGH** | BBRI.JK 2021 series inspected; `Close/AdjClose` flat at 1.4057 across the ex-date; column list confirmed |
| IDX filings are iXBRL 1.0, Fujitsu-generated, IDX 2020-01-01 taxonomy | **HIGH** | BBCA FY2025 `inlineXBRL.zip` downloaded (176,712 B) and opened |
| `pandas-ta` upstream repo deleted; `arelle` PyPI package is a dead stub | **HIGH** | GitHub API 404; PyPI metadata |
| TA-Lib 0.7.1 wheel coverage cp39–cp314 | **HIGH** | PyPI file listing enumerated |
| Tiger Cloud has no permanent free tier; $30/mo entry | **HIGH** | tigerdata.com/pricing, fetched 2026-08-05 |
| Neon Free = 0.5 GB / 100 CU-h; Launch $0.106/CU-h + $0.35/GB-mo | **HIGH** | neon.com/pricing, fetched 2026-08-05 |
| Neon supports timescaledb, Apache-2 subset, no compression | **MEDIUM-HIGH** | Neon docs confirm the restriction; the exact PG-version matrix was not enumerated |
| Supabase dropped timescaledb in the PG17 bundle | **MEDIUM** | Multiple secondary sources plus Supabase discussions; not read from a single authoritative changelog entry |
| Claude Code Routines: 1-hour minimum, fresh clone, MCP-capable, network allowlist, daily run cap | **HIGH** | code.claude.com/docs/en/routines, fetched 2026-08-05 |
| Whether project-scoped `.mcp.json` servers are auto-approved inside a routine's cloud session | **LOW — UNRESOLVED** | Docs say routines have no approval prompts *and* that `.mcp.json` servers require approval, with a caveat about untrusted folders. **Must be tested empirically at the start of M3.** |
| Routine per-run timeout | **UNKNOWN** | Not documented |
| Vercel cron/function limits | **HIGH** | vercel.com/docs, `last_updated: 2026-06-16` and `2026-07-01` |
| Cloud Run free tier figures | **MEDIUM** | Secondary sources agree (180k vCPU-s / 360k GiB-s / 2M req, US regions only); the official pricing page was truncated on fetch |
| KSEI monthly ownership ZIPs at `web.ksei.co.id/Download/BalanceposEfek{YYYYMMDD}.zip` | **MEDIUM-HIGH** | Index page and 7 file URLs retrieved; the ZIP download itself failed with a TLS error from this environment |
| Sectors API is paid-only; v1 sunset 2026-05-11 | **HIGH** | docs.sectors.app + live `410` from `api.sectors.app/v1/` |
| Sectors Insider price | **UNKNOWN** | Pricing page blocked by a Vercel security checkpoint |
| Comparative Render/Railway/Fly pricing | **MEDIUM** | Aggregated secondary comparison articles; not verified against each vendor's pricing page |

---

## 13. Sources

**Empirically tested from this machine, 2026-08-05** (highest confidence):
- `https://www.idx.co.id/primary/TradingSummary/GetStockSummary` — full record schema, 5-year history depth, foreign flow fields, `Remarks`
- `https://www.idx.co.id/primary/StockData/GetSecuritiesStock` — 962 tickers, board distribution (Watchlist = 155)
- `https://www.idx.co.id/primary/ListedCompany/GetAnnouncement` — announcement feed + PDF attachment URLs
- `https://www.idx.co.id/primary/ListedCompany/GetFinancialReport` — filing index with `inlineXBRL.zip` paths
- `https://www.idx.co.id/primary/ListedCompany/GetCompanyProfiles` — sector/subsector classification
- `https://www.idx.co.id/StaticData/…/inlineXBRL.zip` — BBCA FY2025 filing, opened and header inspected
- `https://web.ksei.co.id/archive_download/holding_composition?setLocale=en-US` — monthly ownership file index
- `https://api.sectors.app/v1/` — live `410 v1_discontinued`
- yfinance 1.5.2 against `BBCA.JK`, `BBRI.JK`, `GOTO.JK`, `CBDK.JK`
- PyPI JSON API for every version number in this document; GitHub API for repo liveness

**Context7:**
- `/prefecthq/fastmcp` — streamable HTTP transport, `StaticTokenVerifier`, `JWTVerifier`, `OAuthProxy`, `RemoteAuthProvider`, `MultiAuth`

**Official documentation:**
- `https://code.claude.com/docs/en/routines` — triggers, 1-hour minimum, repos, connectors, cloud environments, network access, usage caps
- `https://code.claude.com/docs/en/mcp` — `.mcp.json` schema, `type: http`/`streamable-http`, env expansion in `url`/`headers`, scopes, SSE deprecation
- `https://code.claude.com/docs/en/settings` — `enableAllProjectMcpServers`, `enabledMcpjsonServers`
- `https://support.claude.com/en/articles/11175166-about-custom-connectors-remote-mcp-servers` — OAuth, plan availability, public-reachability requirement
- `https://vercel.com/docs/cron-jobs/usage-and-pricing` (updated 2026-06-16) — Hobby once-per-day, ±59 min
- `https://vercel.com/docs/functions/limitations` (updated 2026-07-01) — 300 s Hobby ceiling, memory, body size
- `https://neon.com/pricing`, `https://neon.com/docs/extensions/timescaledb`
- `https://www.tigerdata.com/pricing`
- `https://docs.sectors.app/llms.txt`, `/get-started/v2/overview` — 111 documented endpoints, Insider-plan gating

**Secondary (MEDIUM confidence, used only where no primary source was reachable):**
- Cloud Run free-tier figures — multiple aggregators agreeing
- Render/Railway/Fly comparative pricing — dev.to / hostim.dev 2026 comparisons
- Supabase timescaledb removal — Supabase GitHub discussions and changelog summaries
- TigerData rebrand (June 2025) — company blog + press coverage
- GoAPI.io pricing — goapi.io promotional page

---

## 14. Open questions for the roadmap

1. **Decode the IDX `Remarks` string.** `--MO1SD0F10000A121------------` is the per-ticker daily notation payload. Cross-validate against the human-readable notasi khusus page for known-flagged tickers. **Blocks `T_FLAG` in M1.**
2. **Egress-IP viability test.** Does the curl_cffi recipe work from the chosen compute host, sustained, over a 1,250-request backfill? **Run this in week 1 of M1.** It determines the entire hosting choice.
3. **MCP-in-routine round trip.** One throwaway routine, one MCP tool call, one commit. **Run this at the top of M3**, before writing any agent definitions.
4. **Routine max runtime.** Undocumented. Measure it with a deliberately long test run; design P1/P3 to checkpoint.
5. **Sectors Insider pricing.** Blocked by a bot check. Ask them directly — if it lands under ~$25/mo it changes the free-tier calculus completely and removes the Cloudflare risk class outright.
6. **KSEI ZIP download from the target host.** TLS handshake failed from this environment; confirm it works from wherever the ETL runs before scheduling the `ownership` job.
7. **A dedicated UMA endpoint.** Not found. Confirm whether announcement-feed filtering is sufficient coverage for `T_FLAG`, or whether the notasi khusus page needs HTML scraping.

---
*Stack research for: IDX equity research system, milestones M0–M3*
*Researched: 2026-08-05*
