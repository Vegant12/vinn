---
phase: 3
slug: market-data-ingestion
status: planned
nyquist_compliant: true
wave_0_complete: false
created: 2026-08-14
updated: 2026-08-14
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (existing, per `pyproject.toml`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` (existing; plan 03-01 adds the `integration` marker) |
| **Quick run command** | `uv run pytest engine/tests/ -k "not live" -q` |
| **Full suite command** | `uv run pytest engine/tests/ -q` |
| **Live-Postgres command** | `uv run pytest engine/tests/ -q --run-integration` (needs `docker compose up -d postgres` and `IDX_POSTGRES_TEST_DSN`) |
| **Estimated runtime** | ~30 seconds (excludes live/integration-Postgres tests) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/ -k "not live and not integration" -q`
- **After every plan wave:** Run `uv run pytest engine/tests/ -q --run-integration` (requires local Docker Compose Postgres up)
- **Before `/gsd-verify-work`:** Full suite green, including `test_idempotency.py` and `test_phase3_coverage.py` against actual Postgres
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| T1-T3 | 03-01 | 1 | DATA-16, DATA-17 | T-03-01/02/03/04 | Schema forbids provenance-less rows; DB bound to localhost; secrets from `.env` | unit (DDL text) + integration | `pytest engine/tests/test_schema_sql.py -x` | ❌ built by 03-01 | ⬜ pending |
| T1 | 03-02 | 1 | DATA-05 | T-03-07 | `universe/tracked.yml` parsed with a safe loader; ticker pattern-validated | unit | `pytest engine/tests/test_tracked_universe.py -x` | ❌ built by 03-02 | ⬜ pending |
| T2 | 03-02 | 1 | DATA-05 | T-03-06 | CA ratio → structured integer pair, never free text | unit (Pydantic schema validation) | `pytest engine/tests/test_corporate_action_schema.py -x` | ❌ built by 03-02 | ⬜ pending |
| T1 | 03-03 | 1 | DATA-04/08/12/15 | T-03-09/13 | Non-Cloudflare fetch degrades to `StaleData`; bounded body size; paced retries | unit (fake client) | `pytest engine/tests/test_httpx_fetch.py -x` | ❌ built by 03-03 | ⬜ pending |
| T2 | 03-03 | 1 | DATA-04/08/12/15 | T-03-09/10/11/12 | Zip-slip + `file_size` guards; no `.zip`/`.pdf`/`.xlsx` written into the repo | unit (fake fetchers) | `pytest engine/tests/test_capture_phase3_fixtures.py -x` | ❌ built by 03-03 | ⬜ pending |
| T3 | 03-03 | 1 | — | — | Fixture capture from the Spike-1-validated host | **checkpoint (manual)** | — see Manual-Only below | — | ⬜ pending |
| T1 | 03-04 | 2 | DATA-17 | T-03-14 | Row values always bound parameters; identifiers regex-whitelisted | unit + integration | `pytest engine/tests/test_etl_db.py -x` | ❌ built by 03-04 | ⬜ pending |
| T2 | 03-04 | 2 | DATA-17 | T-03-15 | Only `OK` short-circuits a rerun; crash leaves `FAILED` | unit + integration | `pytest engine/tests/test_etl_run_log.py -x` | ❌ built by 03-04 | ⬜ pending |
| T3 | 03-04 | 2 | DATA-16 | T-03-16 | Malformed IDX envelope returns `[]`, never raises | unit (real Spike 1 fixture) | `pytest engine/tests/test_idx_sources.py -x` | ❌ built by 03-04 | ⬜ pending |
| T1-T2 | 03-05 | 3 | DATA-01, DATA-02, DATA-03 | T-03-18/19/20 | `GetStockSummary` row → `ohlcv`/`flow` upsert; turnover never derived | unit (fixture-based, reuses `idx_stock_summary_sample.json`) | `pytest engine/tests/test_ohlcv_flow_etl.py -x` | ❌ built by 03-05 | ⬜ pending |
| T3 | 03-05 | 3 | DATA-17, DATA-16 | T-03-18/21 | Rerun changes no row counts; every row has source + as_of | integration (live Postgres, run job twice) | `pytest engine/tests/test_idempotency.py -x --run-integration` | ❌ built by 03-05 | ⬜ pending |
| T1-T3 | 03-06 | 3 | DATA-08 | T-03-22/23/24 | IHSG presence answers "was this a trading day"; no weekday arithmetic | unit (real fixtures) + integration (calendar) | `pytest engine/tests/test_ihsg_etl.py -x` | ❌ built by 03-06 | ⬜ pending |
| T1 | 03-07 | 4 | DATA-11 | T-03-27 | Unconfirmed regime stores NULL, never a guessed band | unit (pure classifier) | `pytest engine/tests/test_auto_rejection.py -x` | ❌ built by 03-07 | ⬜ pending |
| T2 | 03-07 | 4 | DATA-09, DATA-10 | T-03-26/29/30 | Flags stored daily; special notation as a set; literal (non-regex) title matching | unit (reuses `flags_from_listing_board`, already tested in Phase 2) | `pytest engine/tests/test_ticker_flags_etl.py -x` | ❌ built by 03-07 | ⬜ pending |
| T3 | 03-07 | 4 | DATA-11 | T-03-27 | Operator confirms ARA/ARB bands | **checkpoint (manual)** | — see Manual-Only below | — | ⬜ pending |
| T1-T2 | 03-08 | 3 | DATA-14 | T-03-31/33/34/35 | Content-hash dedup; retention floor recorded as a gap, not as absence | unit | `pytest engine/tests/test_announcements_etl.py -x` | ❌ built by 03-08 | ⬜ pending |
| T1-T2 | 03-09 | 3 | DATA-04 | T-03-36/37/38/39 | KSEI ZIP → `ownership` rows; zip-bomb and zip-slip refused | unit (captured KSEI fixture) | `pytest engine/tests/test_ownership_etl.py -x` | ❌ built by 03-09 | ⬜ pending |
| T1-T2 | 03-10 | 3 | DATA-15 | T-03-41/42/43/44 | BI kurs XML parsed with XXE disabled; bounded ASP.NET pagination | unit (fixture XML/HTML, captured live responses) | `pytest engine/tests/test_macro_etl.py -x` | ❌ built by 03-10 | ⬜ pending |
| T1 | 03-11 | 3 | DATA-12, DATA-13 | T-03-47/48/50 | Both XBRL formats extract; magnitude-normalized; XXE disabled | unit (golden-file, both inline-HTML and classic-instance fixtures) | `pytest engine/tests/test_xbrl_extract.py -x` | ❌ built by 03-11 | ⬜ pending |
| T2-T3 | 03-11 | 3 | DATA-12, DATA-13 | T-03-49/51/52 | Sector-split mapping verified against real filings; unmapped tags visible | unit | `pytest engine/tests/test_financials_etl.py -x` | ❌ built by 03-11 | ⬜ pending |
| T1 | 03-12 | 4 | DATA-05 (D-07/D-08) | T-03-53/54/55 | Ratio parser confidence gating; bounded-quantifier regex (ReDoS) | unit (fixture text snippets, matching and ambiguous cases) | `pytest engine/tests/test_ca_ratio.py -x` | ❌ built by 03-12 | ⬜ pending |
| T2 | 03-12 | 4 | DATA-05 | T-03-56 | Manual entry validated before commit; duplicate guard | unit (importlib-loaded script) | `pytest engine/tests/test_manual_ca_entry.py -x` | ❌ built by 03-12 | ⬜ pending |
| T1-T2 | 03-13 | 5 | DATA-05 | T-03-58/59/60/61/62 | Unresolvable ratios queue for a human; pre-retention window is `PARTIAL` | unit (scripted yfinance frame + announcements) | `pytest engine/tests/test_corporate_actions_etl.py -x` | ❌ built by 03-13 | ⬜ pending |
| T3 | 03-13 | 5 | DATA-05 | T-03-58/59 | Operator enters pre-retention corporate actions (BBRI 2021 HMETD) | **checkpoint (manual)** | — see Manual-Only below | — | ⬜ pending |
| T1-T2 | 03-14 | 4 | DATA-18 | T-03-64/65/66/67 | Reconciliation reports divergence as a number; raw close vs raw close | unit | `pytest engine/tests/test_reconcile.py -x` | ❌ built by 03-14 | ⬜ pending |
| T1 | 03-15 | 6 | DATA-01, DATA-16, DATA-17 | T-03-70/71 | One dead feed does not block the plane; coverage counted against the oracle | unit (fake stages) | `pytest engine/tests/test_backfill_phase3.py -x` | ❌ built by 03-15 | ⬜ pending |
| T1 | 03-15 | 6 | all phase criteria | T-03-71 | Phase success criteria asserted against the loaded database | integration (live Postgres) | `pytest engine/tests/test_phase3_coverage.py -x --run-integration` | ❌ built by 03-15 | ⬜ pending |
| T3 | 03-15 | 6 | DATA-01, DATA-17 | T-03-69/71 | Operator runs the five-year backfill and reports coverage | **checkpoint (manual)** | — see Manual-Only below | — | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 0 is absorbed into wave 1: plans **03-01** (schema + Postgres test plumbing) and **03-03**
(fetch adapter + fixture capture) build everything the wave-3 ETL tests depend on. Nothing in
waves 3+ can be verified until both land.

| Wave 0 item | Owning plan | Notes |
|---|---|---|
| `infra/schema.sql` | 03-01 T2 | Must exist before any ETL test can run against real Postgres |
| Postgres test plumbing (`--run-integration`, `pg_conn` fixture, `integration` marker) | 03-01 T1, T3 | First live-DB test infrastructure in this repo — no prior precedent |
| `engine/tests/fixtures/idx_index_chart_composite.json`, `idx_digitalstatistic_ihsg_202109.json` | 03-03 T2, T3 | Live IHSG responses (`GetIndexChart?indexCode=COMPOSITE&period=1Y`, `DigitalStatistic/GetApiData`) |
| `engine/tests/fixtures/bi_usdidr_sample.xml`, `bi_rate_page.html` | 03-03 T2, T3 | BI-Rate capture must preserve every `__VIEWSTATE` / `__doPostBack` occurrence |
| `engine/tests/fixtures/ksei_balancepos_sample.txt` | 03-03 T2, T3 | Filtered to the 7 tracked tickers — size control and redaction in one |
| `engine/tests/fixtures/bbca_inline_xbrl_statement.html`, `cbdk_instance.xbrl` | 03-03 T2, T3 | BOTH real filing shapes; do not fabricate — same discipline as `idx_stock_summary_sample.json` |
| `engine/tests/fixtures/ca_ratio_announcement_sample.txt` | 03-03 T2, T3 | Best-effort: a real post-2023-07 rights-issue disclosure. If not found, 03-12 T1 creates the synthetic ambiguity fixtures instead and records the parser as UNVALIDATED |
| `engine/tests/fixtures/ca_ratio_ambiguous.txt`, `ca_ratio_no_match.txt` | 03-12 T1 | Created regardless — the ambiguity path needs them either way |

**GOV-02 constraint binding every fixture:** no `.zip`, `.pdf`, `.xlsx`, `.csv`, `.png`, and nothing
over 1 MiB. Archives and PDFs are downloaded to the gitignored `raw_data_dir`; only extracted,
truncated text/HTML/XML is committed.

---

## Manual-Only Verifications

| Behavior | Requirement | Plan / Task | Why Manual | Test Instructions |
|----------|-------------|-------------|------------|-------------------|
| Fixture capture from the Spike-1-validated egress host | DATA-04/08/12/15 | 03-03 T3 | `www.idx.co.id` is Cloudflare-gated and Spike 1 established the operator's own Mac as the validated host; a sandbox may be scored differently | Run `uv run python scripts/capture_phase3_fixtures.py --resume`, confirm the seven mandatory fixtures exist and are under 1 MiB, and report the `ca_ratio` step outcome explicitly |
| ARA/ARB regime band confirmation | DATA-11 | 03-07 T3 | Band percentages and effective dates come from IDX circulars, not a machine-readable feed; a wrong value silently mislabels every limit-hit bar | Review each regime in `policy/auto_rejection_regimes.yml`, correct values, set `confirmed: true` only where verified, re-run `pytest engine/tests/test_auto_rejection.py -q` |
| CA-ratio parser real-world match rate | DATA-05 / D-07 | 03-12 T1 | No verified-reliable automated precedent exists (LOW confidence by design); fixture coverage is necessarily incomplete | Review parser output against a real historical rights-issue announcement and confirm the manual CLI triggers on ambiguous input |
| Pre-retention corporate-action entry (BBRI 2021 HMETD) | DATA-05 | 03-13 T3 | The announcement feed retains nothing before ~2023-07; these actions exist nowhere in the system unless typed | Run `scripts/manual_ca_entry.py --evidence-file <path>` for each queued item, and enter BBRI's September 2021 rights issue from the operator's own records |
| Five-year backfill wall-clock and resumability | DATA-01, DATA-17 | 03-15 T3 | Multi-hour paced run on the operator's own Mac; cannot be simulated in CI | Run `scripts/backfill_phase3.py`, interrupt one stage mid-run, restart, and confirm loaded dates are skipped rather than re-fetched; then report `--coverage-only` output |

---

## Validation Sign-Off

- [x] All non-checkpoint tasks have an `<automated>` verify command
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references (absorbed into wave 1: plans 03-01 and 03-03)
- [x] No watch-mode flags
- [x] Feedback latency < 30s for the offline suite
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planning complete 2026-08-14; task statuses filled in during execution.
