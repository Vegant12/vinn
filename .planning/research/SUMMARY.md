# Project Research Summary

**Project:** IDX Research System — semi-automated single-user equity research system for the Indonesia Stock Exchange
**Domain:** Personal financial research tooling — Python ETL + Postgres + git-backed state + MCP servers + scheduled Claude multi-agent pipelines
**Researched:** 2026-08-05
**Confidence:** HIGH on IDX data access, library versions, and Claude/MCP platform mechanics (all empirically verified 2026-08-05); MEDIUM on vendor pricing, git-as-database deployment shape (no prior art found), and Routines runtime limits (undocumented/research-preview)

---

## Executive Summary

The blueprint this project was scoped from (`IDX_RESEARCH_BLUEPRINT.md`, reflected in `PROJECT.md`) was written without verification, and research disproved or materially corrected roughly a third of its load-bearing technical claims — while also finding the underlying idea is *more* buildable than PROJECT.md assumed, not less. The headline reversal: PROJECT.md declares free-tier data "carries no foreign-flow or ownership data" and defers the flow analyst on that basis. Research found IDX's own `TradingSummary/GetStockSummary` endpoint returns per-ticker `ForeignBuy`, `ForeignSell`, `Value` (IDR turnover), and `Frequency` for all ~963 tickers with 5+ years of history, free, and KSEI publishes monthly ownership as free public ZIPs. The actual constraint isn't data availability — it's that IDX's site sits behind Cloudflare bot management (plain `requests`/`httpx`/`curl` all get 403, including the site root), so the real M1 risk is *access engineering*, not data absence.

The recommended approach corrects the stack toward simplicity and away from the blueprint's assumptions: plain Postgres (Neon Free) instead of TimescaleDB (no permanent free tier, and 1.1M rows doesn't need hypertables), `curl_cffi` with TLS impersonation instead of any plain HTTP client for IDX, `lxml` direct XBRL extraction instead of Arelle (which would try to resolve taxonomy over the same Cloudflare-blocked host), and GitHub's GraphQL `createCommitOnBranch` (compare-and-swap on `expectedHeadOid`) instead of a local git clone with a lock for the journal MCP — because Cloud Run has no durable per-instance disk and GCS FUSE has no file locking, which is exactly the last-write-wins failure the blueprint forbids. Vercel, despite being available in this environment, is a poor fit across the board (300s function ceiling blocks the paced multi-hour IDX backfill; ephemeral filesystem defeats the git-backed journal).

The key risks are not the ones that fail loudly. Rights-issue (HMETD) corruption of the adjusted price series is arithmetically self-consistent — every downstream indicator computes without error while being wrong, and it simultaneously fires false triggers and blinds the real ones. `adtv20_idr` computed as `close × volume` never errors while gating the system's hardest risk limit on a fabricated number. A naive weekday trading calendar silently shrinks every rolling window by up to 25% during Ramadan/Lebaran quarters. And deferring prediction grading to M5 means nine months of confident, well-formatted output with no mechanism that can ever say "that was wrong" — while trust in the system rises monotonically because trust only decays on *visible* failure, and there are none. Three spikes must resolve before committing to the build: whether the Cloudflare-gated IDX endpoints stay reachable at production pace from the chosen compute host, whether the `Remarks` special-notation field can be decoded reliably, and whether a scheduled Claude Routine can actually reach a project MCP server without a blocking approval prompt.

---

## Part 1 — What Changed vs the Blueprint

The blueprint's own stack/architecture table (§11) was written without verification. Research executed against production IDX endpoints, PyPI, GitHub, and vendor pricing pages on 2026-08-05 and found the following corrections. These are listed by descending impact on the roadmap.

| # | Blueprint / PROJECT.md claim | Verdict | Correction | Confidence |
|---|---|---|---|---|
| 1 | IDX site is scrapeable with a normal HTTP client; ETL is routine | **WRONG — highest-risk finding** | `www.idx.co.id` is behind Cloudflare bot management. `requests`/`httpx`/`curl` all get 403, including the site root. Only `curl_cffi` with `impersonate="chrome"` + a warmed session (real page hit first) + a matching `Referer` gets through — and even then, ~15 requests in a few minutes trips a JS challenge. Egress IP matters: the working test was from a residential/office IP with a Jakarta Cloudflare edge; datacenter IPs (Cloud Run, GitHub Actions) score far worse. | HIGH — executed live 2026-08-05 |
| 2 | "yfinance … lacks flags/flow"; PROJECT.md: free tier "carries no foreign-flow or ownership data"; A3 flow analyst framed as unbuildable | **WRONG as stated for IDX itself, right about yfinance** | yfinance genuinely lacks value/frequency/flow/flags/HMETD-adjustment — confirmed empirically (BBRI.JK 2021: zero corporate actions recorded across its Sept-2021 rights issue; `Close/AdjClose` flat at 1.4057 straight through the ex-date). But IDX's own `GetStockSummary` endpoint carries `ForeignBuy`, `ForeignSell`, `Value`, `Frequency`, and a `Remarks` flag string for the full ~963-ticker universe, 5+ years back, free. KSEI publishes monthly ownership ZIPs, free, no auth. A3 and the ownership table are buildable on free data. | HIGH |
| 3 | "Database: TimescaleDB on Postgres" | **Over-engineered and budget-hostile** | Tiger Cloud (Timescale's rebrand) has no permanent free tier in 2026 — 30-day trial then $30/mo minimum, 60% of the entire infra budget. The workload (1.1M rows / ~135MB raw) doesn't need hypertables at all; Postgres does sequential scans over it in tens of milliseconds. Use plain Postgres (Neon Free → Neon Launch), a BRIN index on `ts`, and gate any `create_hypertable()` call behind a flag so the decision stays reversible. | HIGH |
| 4 | `adtv20_idr` computable from free OHLCV data | **Half-wrong** | Not computable from yfinance (no `value`/`frequency` columns at all — `close × volume` is a fabricated proxy that never errors while gating the hardest risk limit in the system). It *is* computable from IDX's own `GetStockSummary` `Value` field, or from the daily trading recap (`Ringkasan Saham`). Compute as a **median**, not a mean (one block trade can 10× a mean-based ADTV on small caps), mark provenance explicitly (`source='DERIVED'` vs real), and fail the liquidity gate closed on derived values near the limit. | HIGH |
| 5 | `pandas-ta` named as a reference library | **Dead** | `github.com/twopirllc/pandas-ta` returns HTTP 404 — repo deleted. Last release is a perpetual beta from Sept 2025. Use `ta-lib` 0.7.1 (now ships prebuilt wheels cp39–cp314, no C toolchain needed) with `pandas-ta-classic` as pure-Python fallback. | HIGH |
| 6 | `arelle` named as the XBRL parser | **Wrong package name and wrong tool for this job** | `pip install arelle` installs a dead 2018 stub. The real package is `arelle-release`, but it shouldn't be the primary path anyway: Arelle resolves the taxonomy over HTTP from `idx.co.id`, which is Cloudflare-blocked to non-browser clients. Use `lxml` direct extraction over `ix:nonFraction`/`ix:nonNumeric` elements (~150 lines, zero network calls, deterministic) — confirmed against a real downloaded filing (BBCA FY2025 inline XBRL 1.0, Fujitsu-generated, IDX 2020-01-01 taxonomy). Keep `arelle-release` as an offline dev-only cross-check. | HIGH |
| 7 | `idx-journal` wraps a local working clone, serialized behind a lock, on scale-to-zero Cloud Run | **Does not survive** | Cloud Run has no durable per-instance disk (`/tmp` is ephemeral, not shared across instances). GCS FUSE volume mounts have **no file locking** — "last write wins, all previous writes are lost," verbatim the failure mode the blueprint forbids. A mutex only serializes; it doesn't stop a serialized writer from clobbering a prior writer's *semantic* change from a stale read. No production prior art exists for "MCP server as multi-writer git-backed database" — this is a design being invented, not adopted. **Fix:** GitHub GraphQL `createCommitOnBranch` with `expectedHeadOid` — true compare-and-swap on the ref, zero server-side disk state, GPG-signed commits. | HIGH |
| 8 | §6.2 `upsert_position` rejects a rating/conviction change without an accompanying `record_prediction` call "in the same session" | **Unenforceable as specified** | The MCP spec revision `2026-07-28` removed protocol-level sessions entirely — the server has no way to observe "the same session." **Fix:** collapse to one transactional tool, `commit_decision(ticker, frontmatter_patch, prediction, expected_blob_sha)`, that writes the prediction row and the commit atomically or neither; `upsert_position` outright rejects any patch touching `rating`/`conviction`. Enforced by the type system, not session bookkeeping. | HIGH |
| 9 | Vercel tooling is available in the session environment, implicitly a candidate host | **Poor fit — reject** | Hobby cron is once-per-day with ±59min precision (the 17:15 WIB job needs precision); 300s hard function timeout cannot hold the paced multi-hour IDX backfill; ephemeral filesystem defeats the git-backed journal's write-lock requirement entirely; per-minute cron needs Pro at $20/mo (40% of budget for a scheduler alone). Use Cloud Run Jobs + Cloud Scheduler, or — the actual recommendation — a single $5/mo VM with Docker Compose (real filesystem for the journal's `flock`, friendlier egress IP for Cloudflare, one thing to monitor). | HIGH |
| 10 | "Sectors / Invezgo" listed as free-tier vendor options | **No free tier exists** | Sectors v1 sunset 2026-05-11 (`410`); v2 is paid-Insider-only. Invezgo publishes no API pricing and markets a consumer app. Neither fits "free tiers only for v1." Keep as the pre-identified paid fallback if the free-tier constraint is ever lifted — Sectors v2's endpoint surface maps almost 1:1 onto the blueprint's schema and ships an OAuth MCP server. | HIGH |
| 11 | §7.4: trigger engine loads position frontmatter via `idx-journal` MCP | **Unnecessary coupling** | Git is the authoritative store; the engine can `git clone --depth 1` and read it directly through the same `engine.positions` shared library `idx-journal` wraps. Routing through MCP adds a JSON-RPC hop, a second network failure mode on the one job that must never miss a day, and a false M2 ordering constraint — removing it makes the trigger engine and the `idx-journal` MCP **parallel** build tracks. | HIGH |
| 12 | "Compute: Cloud Run Jobs + Service … already in use" | **Premise false** | Nothing is provisioned — no GCP project exists. Cloud Run is still defensible (free tier easily covers this workload) but it's a greenfield decision, and its datacenter egress IP is the worst possible source address for Cloudflare-gated scraping (see #1). | HIGH |

Everything else in the blueprint's stack table (Python, FastMCP, git-as-thesis-store, Claude sub-agents over LangGraph) survives verification unchanged, and the four-plane architecture separation is confirmed both sound and structurally enforceable with today's Claude Code primitives (tool allowlists, hooks with deny/block power, schema-constrained agent output).

---

## Part 2 — What PROJECT.md Must Be Corrected to Say

Two lines in PROJECT.md's **Context** and **Key Decisions** sections do not survive research and should be corrected before roadmapping proceeds:

1. **"Free tiers only … carries no foreign-flow or ownership data. Consequences: … A3 (flow analyst) is unbuildable until a data source exists."** This is factually wrong for IDX itself (only true of yfinance). IDX's `TradingSummary/GetStockSummary` endpoint returns `ForeignBuy`/`ForeignSell` per ticker per day for the entire ~963-ticker universe, 5+ years of history, free. KSEI publishes monthly local/foreign and >1%-holder ownership as free public ZIPs (`web.ksei.co.id/Download/BalanceposEfek{YYYYMMDD}.zip`, no auth). **Correction:** "Free-tier data (IDX official endpoints + yfinance backfill/cross-check + KSEI) carries per-ticker foreign flow and monthly ownership; A3 remains deferred to M4 by design choice (idea-quality-before-idea-generation, per §12.1), not by data unavailability. Market-wide foreign-net is cheap enough to render as brief context at M2." The "Out of Scope — Paid market data vendor" line's rationale changes from "the only way to get this data" to "the only way to get it *reliably and without Cloudflare risk*" — still correctly out of scope for v1, but for a different reason.

2. **The implicit premise that free-tier IDX access is a routine scraping task.** PROJECT.md doesn't state this directly, but it's the operating assumption behind treating M1 as ordinary ETL work. It should explicitly flag: IDX's site requires TLS-fingerprint impersonation to reach at all, has an empirically observed rate ceiling (~15 requests before a JS challenge), and egress IP quality materially affects reliability — this is the single highest-risk item in M1 and needs its own spike (see Part 5) before the rest of M1 is built on top of it.

3. **Minor, not load-bearing but worth correcting alongside the above:** PROJECT.md's "Language: Python 3.12" should move to 3.13 — every library in the recommended stack (TA-Lib, FastMCP) has full wheel coverage there and there's no reason to sit on 3.12. PROJECT.md's "Tech stack: … TimescaleDB" should read "plain PostgreSQL (Neon), with TimescaleDB left as a one-statement reversible upgrade if the dataset ever exceeds ~50M rows" — see Part 3.

---

## Part 3 — Stack Recommendation

| Layer | Recommendation | Version | Why (vs blueprint) |
|---|---|---|---|
| Language | Python | 3.13 (3.12 acceptable) | Full wheel coverage across every dependency below; avoid 3.14 (untested by `pandas-ta-classic`) |
| Database | Plain PostgreSQL (Neon Free → Neon Launch) | PG 17/18 | Not TimescaleDB — no permanent free tier, and 1.1M rows doesn't need hypertables. Guard `create_hypertable()` behind a conditional so the choice stays reversible with one SQL statement |
| MCP framework | FastMCP | 3.4.5 | De-facto standard; official `mcp` SDK is lower-level and offers nothing extra here |
| IDX/KSEI HTTP client | `curl_cffi` | 0.16.0 | The only reason IDX data is reachable — TLS/JA3 impersonation (`impersonate="chrome"`). `requests`/`httpx` get 403 on every path. Hard dependency, not a preference |
| Non-Cloudflare HTTP | `httpx` | 0.28.1 | For KSEI, BI, and any future vendor API |
| Postgres driver | `psycopg[binary,pool]` | 3.3.4 | psycopg3 as specified; pool in the MCP service |
| Dataframes | `pandas` | pin `~=2.3.3` | pandas 3.0.5 is current but breaking (CoW + string dtype defaults); `pandas-ta-classic` untested against it — pin, revisit at M4 |
| Technical indicators | `ta-lib` (primary) / `pandas-ta-classic` (fallback) | 0.7.1 / 0.6.52 | `pandas-ta` (twopirllc) is deleted upstream. TA-Lib now ships prebuilt wheels cp39–cp314, no C toolchain needed |
| Validation | Pydantic | 2.13.4 | Frontmatter schema, MCP tool I/O, config — one vocabulary system-wide |
| XBRL extraction | `lxml` (primary) / `arelle-release` (dev-only cross-check) | 6.1.1 / 2.44.0 | Direct extraction over `ix:nonFraction`, zero network calls. `pip install arelle` is a dead 2018 stub — the real package is `arelle-release`, kept only as an offline validator |
| Frontmatter I/O | `python-frontmatter` + `ruamel.yaml` handler | 1.3.0 / latest | PyYAML reorders keys/reflows lists on dump, turning a one-field edit into a 20-line diff — defeats "a thesis change should be a readable commit." Use ruamel's round-trip mode |
| Backfill accelerator / cross-check | `yfinance` | 1.5.2 | Never the authority — no HMETD adjustment, no value/frequency/flow/flags. Use once for bulk OHLC+splits+dividends backfill, then overwrite with IDX data; run nightly as a reconciliation check thereafter |
| Retry/backoff | `tenacity` | latest | Non-negotiable given Cloudflare's 403/503 behavior |
| Config | `pydantic-settings` | 2.14.2 | Standard Pydantic v2 companion |
| Cloudflare escape hatch | `playwright` | 1.62.0 | Wire the interface in M1; implement only if `curl_cffi` actually fails in production |
| Dev tooling | `uv`, `ruff`, `pytest` + `syrupy`/`pytest-golden`, `mypy` (strict on `engine/`), GitHub Actions, Docker Compose | — | Standard; golden-file tests are load-bearing for indicators and CA replay (see Part 5/6) |

**Compute hosting — two viable shapes, pick based on the egress-IP spike (Part 5):**
- **Option A (managed/GCP-shaped):** Cloud Run Service (MCP, scale-to-zero) + Cloud Run Jobs (ETL/engine) + Cloud Scheduler + Neon. $0–5/mo. Risk: worst-case egress IP for Cloudflare.
- **Option B (recommended default):** One $5/mo VM (Hetzner CX22 or equivalent) running Docker Compose — Postgres + both MCP servers + system cron. Real filesystem gives `idx-journal`'s write-serialization a trivial `flock` if ever needed, friendlier/stable egress IP, one thing to monitor. **This is the configuration the stack researcher would actually build.**

**Orchestration for M3:** design the orchestrator prompt, `.claude/agents/*.md` definitions, and `policy/routing.yml` to be **runtime-agnostic** across three interchangeable surfaces — Claude Code Routines (primary candidate, subscription-billed, 1-hour minimum interval, research preview), GitHub Actions + `claude-code-action` (strong fallback, unreliable `schedule:` trigger but acceptable for an EOD system), or the Claude Agent SDK on the same VM as everything else (best control, API-billed, removes the MCP-auth/allowlist problem entirely by using localhost). Validate Routines first via the spike in Part 5 before building M3 on top of it.

---

## Part 4 — Build Order

Reconciling ARCHITECTURE.md's real dependency graph with PITFALLS.md's "pull this forward" recommendations produces a build order that differs from PROJECT.md's milestone checklist in three structural ways: (1) mechanical prediction grading moves from M5 into M1–M2 because it's deterministic and cheap, not judgment work; (2) the repo-visibility CI check moves to the very front of M0; (3) the trigger engine and the `idx-journal` MCP become parallel M2 tracks instead of sequential, because the engine reads git directly rather than through the journal MCP.

**M0 — Manual foundation**
- Repo skeleton (`policy/`, `universe/`, `positions/`, `analysis/`, `reports/`, `engine/`, `mcp/`, `infra/`)
- **Repo-visibility CI check first** — `gh repo view --json visibility` asserts `PRIVATE`; a public repo containing rated recommendations is the single largest, cheapest-to-avoid regulatory exposure in the project (POJK 6/2026)
- `.gitignore` + CI rejecting binaries >1MB / `.pdf`/`.png`/`.csv`/`.parquet` under version control (PDFs/XBRL go to object storage, referenced by path)
- Secret scanning (gitleaks/trufflehog) in CI + pre-commit; branch protection on `main` disallowing force-push
- `policy/IPS.md` with a hard turnover ceiling *and pre-committed response* (not just an observed KPI), a minimum holding period, and a declared token budget
- `policy/conviction-scale.md` mapping conviction 1–5 to explicit probabilities — without this, Brier scores are uncomputable forever, including retrospectively
- Thesis file per current holding with falsifiable invalidators (highest-value feature in the whole project, zero code)
- **Prediction ledger started as JSONL, honestly backdated** — unbackfillable if skipped; the single non-negotiable M0 deliverable
- `UNCALIBRATED` banner template (auto-updates prediction count) and empty `policy/lessons.md` so the M5 injection point exists from day one
- Interactive Claude surface (Claude Code, not a claude.ai Project — see auth note in Part 3) pointed at the repo for ad-hoc Q&A

**M1 — Data plane** *(idx-data can and should ship before idx-journal — no dependency, and it's the cheapest way to de-risk the MCP deployment story on a server that can't corrupt state)*
- **Egress-IP spike run in week 1**, before building anything on top of it (Part 5, Spike 1)
- Plain Postgres schema (`schema.sql`), composite PK `(ticker, ts)`, BRIN index, `create_hypertable()` behind a conditional; `run_log` given a natural key (`pipeline, run_date, ticker_key`) and claim-don't-check semantics; `etl_watermark` table added
- ETL: yfinance bulk backfill (accelerator) → IDX `GetStockSummary` backfill overwriting `value`/`frequency`/foreign flow/`Remarks` (resumable, idempotent, paced 1 req/2–5s with jitter, hard-capped retry degrading to `STALE_DATA`)
- **IDX daily trading recap (`Ringkasan Saham`) scraping added to M1 scope** — supplies real `value`/`frequency`, converting `adtv20_idr` from a fabricated proxy into a measurement; same work class as the announcement scraper already in scope
- Trading calendar: IHSG (`^JKSE`) ingested as a first-class ticker and used as the calendar oracle (a trading day = a row exists for IHSG) — never a hardcoded or weekday-based calendar; cross-check against `exchange_calendars` XIDX in CI, alert on divergence
- Corporate actions table built from IDX's own HMETD announcements (`ratio` parsed into structured `(n_old, n_new)` integers, never left as free text), `adj_factor` self-computed and stored, never copied from a vendor
- **CA replay test — a gate on M1 completion, not a nice-to-have.** ≥3 real historical IDX rights issues; assert adjusted ex-date return <15%, adjusted turnover == raw turnover, `realized_vol60` within 2× across the ex-date window; run on every push to `engine/`, not weekly
- Indicators + golden-file tests, `adtv20_idr` computed as a median (not mean) with provenance marking and `n_zero_vol_20d` exposed
- `ticker_flags` ETL with full history (not current-state-only), `special_notation` parsed into individual codes (not a raw text blob), `full_call_auction`/board membership captured daily
- ARA/ARB price-band regime table (~6 rows) and `limit_hit` flag — the 5-year backfill spans 5 incompatible volatility-truncation regimes
- **Mechanical prediction grader written as a pure function** (pulled forward from M5) — `raw_return`/`bench_return`/`alpha`/`hit` are ~50 lines against a price table already being built
- **IDX `Remarks` field decode spike** (Part 5, Spike 2) — blocks `T_FLAG`
- Lot/tick utilities (`round_to_tick`, `shares_to_lots`) with golden tests
- Unit normalization on all financial figures at ingest (IDR magnitude errors — juta/miliar/triliun — are a distinct and easy failure mode on Indonesian filings)
- `idx-data` MCP server (read-only, stateless HTTP, named-field tools only — never a generic SQL tool)

**M2 — Journal + triggers** *(trigger engine and idx-journal MCP are parallel tracks, not sequential — the largest schedule win in M2)*
- `engine.positions` shared library (parser/validator) — depends only on M0's schema
- Trigger engine (16 rules + `T_ARB` recommended addition for ARB-risk stop annotation) reading Postgres + a shallow git clone directly, **no dependency on idx-journal**
- Volatility/volume floors in triggers (`T_MOVE` threshold floored at 3%, `T_VOLUME` requiring an absolute IDR minimum alongside the ratio) — without these, thin-liquidity names produce hair-trigger false positives
- Risk checker (hard limits, grandfathered-exception path from PROJECT.md's concentration decision)
- P0 job: cron 17:15 WIB → engine → `reports/daily/` committed. **This is the true MVP** — zero LLM cost, no MCP server required, and if both MCP servers were deleted, the "never lose a thesis" and "surface change within a day" objectives would still be met
- `idx-journal` MCP: GitHub GraphQL `createCommitOnBranch` with `expectedHeadOid` CAS + field-level `expected_blob_sha` patches — never a local clone + lock
- **Threshold-calibration step gated on the quiet-day KPI**: replay one year of the trigger set against history, tune until quiet-day rate exceeds 80% *before* any LLM tier is wired (requires the ARA/ARB regime segmentation from M1 to be meaningful)
- Auto-grading wired: `matures_at <= today AND graded_at IS NULL` check in the daily engine writes outcomes automatically and surfaces matured predictions in the brief; `reports/scorecard.md` regenerated daily (raw counts, no interpretation, no agent)
- Two-tier delivery (Telegram/ntfy — not WhatsApp in v1): quiet-day push is self-contained (zero taps required); action-day push ≤200 words + deep link; **notify only on action days**
- Override affordances (assessment/materiality/risk-block/report-annotation), free-text only, no dropdown; expiring trigger mutes (max 90 days, never permanent)
- Three-tier data-gap surfacing (structural/degraded/blocking) with freshness contracts per feed
- External dead-man's switch (job pings out on success; alert on *absence*, not presence of failure); `PARTIAL` run status treated as loud as `FAILED`; alert budget ≤1/week

**M3 — Delta pipeline**
- **MCP-in-routine round-trip spike run first** (Part 5, Spike 3), before any agent definition is written
- Agent definitions (A2/A4/A5/R3) with strict tool allowlists (A-tier: no `read_analysis_artifacts`; R-tier: no `idx-data` at all) + `policy/routing.yml` as a testable data file, not prose in `CLAUDE.md`
- `PreToolUse`/`SubagentStop` hooks: dispatch cap, rating-vocabulary linter (schema alone cannot stop "the setup looks attractive" inside a free-text field), citation-*resolution* check (not presence-only — extract the number, resolve the reference, assert equality within tolerance)
- `commit_decision()` transactional tool replacing the unenforceable "same session" `record_prediction` coupling; `disallowedTools: Write, Edit` on the orchestrator (all persistence through the MCP doorway)
- **Mandatory `disconfirming_evidence` section in R3's output schema, pulled forward from M4** — without it R3 alone is a one-sided confirmation engine and `thesis_status` reads INTACT indefinitely
- **`DECISION_PENDING` bridge** for status changes that have no D-tier to route to yet (M4 not built) — the human-in-the-loop seam
- Per-run and per-month token budget circuit breakers that abort (not warn); escalation-rate gate that files `THRESHOLDS_MISCALIBRATED` instead of escalating if >30% of ticker-days fire over a trailing month

---

## Part 5 — Spikes That Must Happen Before Committing

Three spikes were independently named across the four reports as carrying real chance of failure. Each blocks a specific downstream milestone and needs a pass/fail criterion decided in advance, not discovered mid-build.

**Spike 1 — Egress-IP / Cloudflare durability test.** *Blocks: the hosting decision and the entire M1 backfill design.*
Run the verified `curl_cffi` recipe (`impersonate="chrome"`, warmed session, matching `Referer`, paced 1 request per 2–5s with jitter) from the actual candidate compute host — not from a residential dev machine — sustained over a session long enough to approximate the ~1,250-request 5-year backfill.
- **Pass:** the session completes without the Cloudflare JS challenge becoming persistent (i.e., normal cooldown-and-recover behavior, not permanent escalation), and repeated across multiple sessions over several days without the IP's reputation visibly degrading.
- **Fail:** the challenge page persists past cooldown, or JSON responses degrade to 403/503 faster than on the verified reference (Jakarta-edge residential IP, ~15 requests before challenge). On fail, fall back in order: (a) run the scraper from a $5 VM in a friendlier ASN rather than a hyperscaler, (b) Playwright headless Chromium as the escape hatch, (c) accept the loss of `value`/`frequency`/flow/flags and fall back to yfinance-only for price data.

**Spike 2 — IDX `Remarks` field decode.** *Blocks: `T_FLAG` in M1, and by extension D-9's flag-gating differentiator.*
`GetStockSummary`'s `Remarks` field is a fixed-width encoded string (e.g. `--MO1SD0F10000A121------------`) that almost certainly carries the special-notation letters plus board/margin/syariah markers, but is undocumented. Cross-validate the decode against the human-readable notasi khusus page for a dozen known-flagged tickers.
- **Pass:** the decoded fields agree with the notasi khusus page for all test tickers, with no ambiguous or unmapped positions in the string for the codes that matter (the 17 special notation letters, board flags).
- **Fail:** decode is unreliable or ambiguous for some codes. Fall back to `ListingBoard == "Watchlist"` (direct FCA membership, verified reliable) plus `GetAnnouncement` filtering on `JenisPengumuman`/`PerihalPengumuman` for UMA/suspension — a lower-fidelity but functional substitute that keeps `T_FLAG` partially implementable in M1.

**Spike 3 — MCP-inside-a-scheduled-routine round trip.** *Blocks: M3 entirely — the orchestration surface decision.*
One throwaway Claude Routine, scheduled or API-triggered, that calls one `idx-data` MCP tool and makes one `idx-journal` commit. This resolves the specifically UNVERIFIED question of whether a cloud Routine's session auto-approves a committed `.mcp.json` server (docs say routines have no approval prompts *and* that project-scoped `.mcp.json` servers require approval — the two statements are in tension and the resolution is undocumented).
- **Pass:** the routine successfully invokes the MCP tool with no blocking approval prompt, and the resulting commit lands GPG-signed on the expected branch.
- **Fail:** switch from the `.mcp.json` path to the claude.ai custom-connector path (OAuth-based; FastMCP `RemoteAuthProvider`/`JWTVerifier`), or — if that also fails or the OAuth build-out is disproportionate for a single-user system — port the orchestrator to the Claude Agent SDK running on the same VM as the MCP servers, using localhost transport, which removes the auth/allowlist/approval problem entirely. Treat this as a two-hour port, not a redesign, if the agent definitions, routing rules, and persistence layer were kept outside the orchestrator as recommended in Part 4.

---

## Part 6 — Table Stakes Feature Set (M0–M3) and Anti-Features

**Table stakes by milestone** (absence causes abandonment or silent failure — full detail in FEATURES.md §1.1, §8):

- **M0:** written thesis per position with falsifiable invalidators; prediction ledger capture (unbackfillable if skipped); ad-hoc Q&A surface; report shapes fixed by example; `analyst_coverage` field
- **M1:** IDX trading calendar fetched (not hardcoded); CA-correct adjusted OHLCV + replay test; disclosure feed behind an abstract interface **with a manual-entry fallback** (the highest-risk M1 dependency — a third party that may restrict the access method); `data_asof`/`source` provenance on every response; `adtv20_idr`; `ticker_flags` storing raw notation sets; freshness contracts per feed; ARB/ARA regime detection
- **M2:** brief written every trading day, quiet-day format primary; all 16 trigger rules + `T_ARB`; risk checks that fail (not opine), with dated grandfathered exceptions; one daily push, self-contained on quiet days; no-brief-by-19:00 alarm; idempotent reruns; standing upcoming-CA calendar section; override/annotation affordances with mandatory free-text reason; git-backed writes + CI schema validation; zero-LLM quiet path; expiring trigger mutes; three-tier gap rendering; action-day acknowledgement
- **M3:** evidence/decision separation schema-enforced; trigger-class routing (≤2 analysts, >2 escalates); mandatory non-empty `data_gaps`; no rating change without `record_prediction`/`commit_decision`; 5-trading-day cooling-off rule; mandatory `disconfirming_evidence` in R3; `DECISION_PENDING` bridge

**Anti-features that directly serve the turnover-reduction objective (O5)** — ordered by how directly each attacks it:
1. **No real-time/intraday alerts or streaming quotes** — attention-induced trading is the mechanism (Robinhood attention-buying forecasts −4.7% 20-day abnormal returns); EOD-only, one digest at 17:15 WIB
2. **No top-movers/trending surface** — the specific design element identified in the literature as steering attention to extreme-return stocks
3. **One consolidated daily push, never one push per trigger** — >10 alerts/day is where alert fatigue starts (CDS override rates 77–96% is what it looks like at scale)
4. **No P&L-forward dashboard** — thesis-status-forward (`INTACT/WEAKENED/BROKEN`) instead; P&L only appears in the (deferred) calibration review
5. **No composite buy/sell score** — a score is an action prompt that invites trading the score instead of the thesis
6. **No gamification** (streaks, badges) — hedonic gamification measurably increases trading volume (+5.17% in the cited study)
7. **No portfolio optimizer/auto-rebalancer** — generates turnover by construction; risk checks that *fail* replace it
8. **No backtesting the LLM tier** — TradingAgents-class backtests are not credible evidence by construction (training-data contamination on the very windows being "predicted"); backtest only the deterministic trigger set

---

## Part 7 — Top Risks, Ordered by Silence

PITFALLS.md's own framing applies directly here: these are ordered by how completely they hide behind output that looks correct, not by how often they'd occur. The first several produce a system whose dashboards stay green while the thing they're supposed to protect quietly breaks.

1. **Rights-issue (HMETD) corruption of the adjusted price series.** Arithmetically self-consistent — every downstream number (RSI, ATR, SMA, 52w-high, `adtv20_idr`, position `stop`/`targets`) computes without error while being wrong, and it simultaneously fires false triggers (`T_MA_CROSS`, `T_STOP` — an always-escalates trigger) and blinds the real one (`T_MOVE`'s threshold becomes unreachable). No free source fixes this automatically; only IDX's own HMETD announcements + a CA replay test gate it. **Prevention: M1, gate on completion.**
2. **`adtv20_idr` as a fabricated number gating a hard risk limit.** `close × volume` never errors, produces plausible magnitudes, and silently authorizes position sizes on a proxy — including on full-call-auction stocks where "close" may be one tiny trade. **Prevention: M1 provenance marking + median calc, M2 fail-closed gate.**
3. **A naive trading calendar.** Weekday-based windows are wrong by up to 25% during Ramadan/Lebaran quarters, and the error is invisible unless you specifically check March/May trading-day counts. The IDX calendar itself is mutable mid-year by government decree. **Prevention: the IHSG-row-is-a-trading-day rule, M1.**
4. **ARA/ARB regime contamination of volatility statistics.** The 5-year backfill spans 5 incompatible auto-rejection regimes (7% COVID emergency through 35/25/20 symmetric); a symmetric volatility measure computed across regime boundaries is silently biased, and any future trigger backtest across the full history measures regulatory policy as much as stock behavior. **Prevention: regime table + `limit_hit` flag, M1.**
5. **No falsification loop for months.** Deferring grading to M5 doesn't just mean "no learning" — hindsight bias measurably inflates recalled confidence (+31% in Tetlock's data), and trust in an automated system rises with exposure while decaying only on *visible* failure. With no grading, there are no visible failures, so trust rises monotonically regardless of actual quality. **Prevention: pull mechanical grading into M1–M2 (the deterministic 80% of M5); keep only reflection/calibration analysis deferred.**
6. **Automation bias compounding the above.** Every design choice that makes the output *better* (structured schemas, cited evidence, conviction scores, a "Risk Officer" agent with veto power) also makes it look more authoritative, which is dangerous specifically because trust calibration has no correction mechanism until M5. **Prevention: `data_confidence` prominent (not footnoted), `UNCALIBRATED` banner, mandatory one-sentence "the case against this is ___" before acting on any action item.**
7. **Citation checks that pass exactly the hallucination they're meant to catch.** A checker that verifies "the cited file exists and contains the cited line number" passes a citation to a real artifact with a subtly wrong number (a margin restated as 14.2% when the source says 12.4%, IDR bn read as IDR tn). This is the realistic failure mode, not fabricated citations to nonexistent files. **Prevention: citation-*resolution* checks (extract number, resolve reference, assert numeric equality), M3.**
8. **Silent scheduled-job failure, with `PARTIAL` treated as acceptable.** A self-reported heartbeat from a job that fails to start writes nothing, including no failure — an external dead-man's switch is the only pattern that survives total failure. A job that ingests 11 of 14 tickers and writes a normal-looking brief is worse than one that crashes, because it's indistinguishable from success. **Prevention: external ping-on-success monitoring + `PARTIAL` as loud as `FAILED`, M2.**
9. **Correlated agent error masquerading as corroboration.** Debate does not reliably improve outcomes (2026 survey literature: many multi-agent configurations perform *worse* than a single agent, and cost worsens substantially without proportional gain); agents sharing a base model, prompt lineage, and data feed converge through social dynamics (sycophancy, confidence mimicry) rather than independent evaluation. Agreement looks like confirmation and is actually one prior restated N times. **Prevention: CI-enforced hard rules (analysts can't rate, researchers can't introduce facts) + a logged divergence metric from the first debate run, M3; model heterogeneity deferred to M4 as the one evidence-backed mitigation.**
10. **Cloudflare access degrading silently mid-pipeline.** A 403 challenge page is HTML, not JSON — an ETL job that doesn't explicitly check `content-type` before `json.loads` gets a `JSONDecodeError` at character 0 that looks like a code bug rather than an access-tier problem, and can mask a partial data outage as a crash rather than a `STALE_DATA` degradation. **Prevention: explicit content-type/challenge-page detection with `tenacity` backoff, M1.**

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | IDX endpoint behavior, library versions/deletions, and Postgres/vendor pricing were executed/fetched live on 2026-08-05. MEDIUM on Sectors Insider pricing (blocked by a bot check) and on comparative Render/Railway/Fly pricing (secondary aggregators only) |
| Features | MEDIUM-HIGH | HIGH on behavioral-finance evidence (Barber & Odean, peer-reviewed) and IDX market-structure facts; MEDIUM on multi-agent OSS "what proved useful" (self-reported by authors) and delivery-channel economics (fast-moving vendor terms) |
| Architecture | HIGH on Claude/MCP platform mechanics (verified against current official docs); MEDIUM on the git-as-database deployment shape specifically — no production prior art was found for a multi-writer remote git-backed MCP server, so this is a design being invented and validated by first principles, not adopted from precedent |
| Pitfalls | MEDIUM-HIGH overall — HIGH on IDX microstructure (verified against IDX/BEI sources and Indonesian financial press) and behavioral finance (peer-reviewed); MEDIUM-HIGH on multi-agent LLM failure modes (2025–2026 arXiv preprints, not peer-reviewed); MEDIUM on regulatory findings (verified against press reporting on POJK 6/2026, explicitly **not** against the POJK text itself); MEDIUM on solo-operator/git operational pitfalls (reasoned inference, marked as such throughout) |

**Overall confidence:** HIGH on what to build and in what order; MEDIUM on three specific unresolved points that the spikes in Part 5 exist to close before the roadmap commits real build time to them.

### Gaps to Address

- **Whether a committed `.mcp.json` server is auto-approved inside a Claude Routine's cloud session.** Docs are in tension on this point. Resolve with Spike 3 before writing M3's orchestrator.
- **Routine maximum runtime.** Undocumented anywhere. Design P1/P3 to checkpoint and resume regardless of the answer.
- **Sectors Insider pricing.** Blocked by a bot check during research; ask the vendor directly. If it lands materially below the paid-vendor threshold already assumed, it changes the free-tier calculus and removes the entire Cloudflare risk class as a future option — worth resolving even though it doesn't block v1.
- **KSEI ZIP download reachability from the actual ETL host.** The index page and file URLs were retrieved, but the ZIP download itself failed with a TLS handshake error from the research environment — plausibly a sandbox/geo artifact rather than a KSEI restriction. Confirm from the target host before scheduling the `ownership` job.
- **A dedicated UMA/suspension/special-notation endpoint.** Not located; current best coverage is `Remarks` decode (Spike 2) + `ListingBoard`/`GetAnnouncement` filtering. Acceptable as a v1 answer but worth one more look if `Remarks` decode fails.
- **Whether IDX reuses retired 4-letter ticker codes.** Could not verify either way. PITFALLS.md recommends designing defensively (a stable internal `security_id` distinct from the display ticker) regardless — cheap now, expensive to retrofit.
- **Exact current `fraksi harga` (tick size) band values and whether ARB is still 15% asymmetric as of Aug 2026.** Sources disagree; the Q3 2026 FCA rule revision is in active rule-making. Verify against the current IDX Peraturan II-A before hardcoding any threshold, and put a quarterly reminder on this regardless.

---

## Sources

Full citation lists with URLs live in each underlying document; this section aggregates by category and confidence tier.

### Primary (HIGH confidence — executed/fetched live 2026-08-05)
- `www.idx.co.id/primary/*` endpoints (TradingSummary, StockData, ListedCompany/GetAnnouncement, GetFinancialReport, GetCompanyProfiles) — response bodies inspected directly
- `web.ksei.co.id` ownership ZIP index and file pattern
- PyPI JSON API + GitHub API — every version/liveness claim in STACK.md
- `code.claude.com/docs/en/*` (routines, mcp, sub-agents, hooks, workflows), `modelcontextprotocol.io` spec `2026-07-28`, `platform.claude.com` structured outputs docs
- Google Cloud docs (Cloud Run ephemeral disk, GCS FUSE locking), GitHub GraphQL `createCommitOnBranch` changelog
- neon.com/pricing, tigerdata.com/pricing, vercel.com/docs (cron, function limits), docs.sectors.app
- yfinance 1.5.2 tested directly against BBCA.JK, BBRI.JK, GOTO.JK, CBDK.JK

### Secondary (MEDIUM confidence)
- Indonesian financial press on IDX market structure (Kontan, CNBC Indonesia, Kompas, Bisnis, IDNFinancials) — trading calendar, ARA/ARB history, FCA rule revision, delistings, special notation codes
- 2025–2026 arXiv preprints on multi-agent LLM finance systems (not peer-reviewed): arXiv 2603.27539, 2606.03032, 2606.19826, 2509.23055, 2604.02668, 2601.13770, 2605.24564, 2412.20138, 2605.06635, 2607.18360
- Cloud hosting comparative pricing (Render/Railway/Fly) — secondary aggregator articles, not each vendor's own pricing page
- Indonesian press reporting on POJK 6/2026 and POJK 13/2025 — **not verified against the regulation text itself**

### Tertiary (LOW-MEDIUM confidence, explicitly marked as inference)
- Solo-operator git operational pitfalls (concurrency, bloat, secrets, history rewriting) — reasoned from the architecture plus general git practice
- Dead-man's-switch / alert-fatigue operational patterns — reasoned from ops practice, not literature-sourced
- Community IDX dataset's claim that BEI prohibits scraping — third-party assertion, not verified against IDX's own ToS

### Peer-reviewed (HIGH confidence)
- Barber & Odean, "Trading Is Hazardous to Your Wealth" (2000, *Journal of Finance*); "All That Glitters" (2008, *RFS*); Barber, Huang, Odean & Schwarz, "Attention-Induced Trading and Returns: Evidence from Robinhood Users" (2022, *Journal of Finance*)
- Tetlock & Gardner, *Superforecasting*; Good Judgment Project results on feedback timeliness
- CDS/CPOE override-rate systematic reviews (JMIR, PMC7400042, PMC9754301, PMC9012024)

---
*Research completed: 2026-08-05*
*Ready for roadmap: yes*
