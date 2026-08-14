---
phase: 3
slug: market-data-ingestion
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-08-14
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (existing, per `pyproject.toml`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` (existing) |
| **Quick run command** | `uv run pytest engine/tests/ -k "not live" -q` |
| **Full suite command** | `uv run pytest engine/tests/ -q` |
| **Estimated runtime** | ~30 seconds (excludes live/integration-Postgres tests) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/ -k "not live and not integration" -q`
- **After every plan wave:** Run `uv run pytest engine/tests/ -q` (requires local Docker Compose Postgres up for the DATA-17 integration test)
- **Before `/gsd-verify-work`:** Full suite must be green, including at least one real (or captured-fixture) run of the DATA-17 idempotency test against actual Postgres
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | TBD | TBD | DATA-01/02/03 | V5 | `GetStockSummary` row → `ohlcv`/`flow` upsert, correct fields | unit (fixture-based, reuse `idx_stock_summary_sample.json`) | `pytest engine/tests/test_ohlcv_flow_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-04 | V5 | KSEI ZIP → `ownership` rows | unit (captured KSEI fixture) | `pytest engine/tests/test_ownership_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-05 | V5 | CA ratio → structured integer pair, never free text | unit (Pydantic schema validation) | `pytest engine/tests/test_corporate_action_schema.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-07/08 (D-07/D-08) | Denial-of-Service (ReDoS) | Ratio parser confidence gating; bounded-quantifier regex | unit (fixture text snippets, both matching and ambiguous cases) | `pytest engine/tests/test_ca_ratio.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-08 | — | IHSG presence answers "was this a trading day" | unit + integration (fixture month response) | `pytest engine/tests/test_ihsg_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-09/10 | — | Ticker flags stored daily, special notation as set | unit (reuses `flags_from_listing_board`, already tested Phase 2) | `pytest engine/tests/test_ticker_flags_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-12/13 | Tampering (XXE) | XBRL extraction, both formats, magnitude-normalized | unit (golden-file, both inline-HTML and classic-instance fixtures) | `pytest engine/tests/test_xbrl_extract.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-14 | — | Content-hash dedup | unit | `pytest engine/tests/test_announcements_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-15 | — | BI kurs + BI-Rate parse | unit (fixture XML/HTML, captured live responses) | `pytest engine/tests/test_macro_etl.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-16 | — | Every row carries source + as-of | unit (schema-level `NOT NULL` constraint assertions) | `pytest engine/tests/test_schema_sql.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-17 | Tampering (SQL injection) | Rerun changes no row counts | integration (real local Postgres via Docker Compose, run job twice, assert count unchanged) | `pytest engine/tests/test_idempotency.py -x --run-integration` | ❌ W0 | ⬜ pending |
| TBD | TBD | TBD | DATA-18 | — | Reconciliation reports divergence as a number | unit | `pytest engine/tests/test_reconcile.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*
*Task/Plan/Wave IDs are TBD — the planner fills these in once tasks are assigned to plans and waves.*

---

## Wave 0 Requirements

- [ ] `engine/tests/fixtures/idx_index_chart_composite.json` and `idx_digitalstatistic_ihsg_202109.json` — capture live IHSG responses as fixtures (endpoints verified this session: `GetIndexChart?indexCode=COMPOSITE&period=1Y`, `DigitalStatistic/GetApiData?urlName=LINK_DAILY_IDX_INDICES`)
- [ ] `engine/tests/fixtures/bi_usdidr_sample.xml` and `bi_rate_page.html` — capture live BI responses as fixtures
- [ ] `engine/tests/fixtures/ksei_balancepos_sample.txt` — capture live KSEI download as a fixture (truncate/redact per repo's `NOTASI_FIXTURE_MAX_CHARS`-style convention if large)
- [ ] `engine/tests/fixtures/bbca_inlinexbrl/` and `engine/tests/fixtures/cbdk_instance_xbrl/` — capture both real filing formats as golden-file fixtures (do not fabricate — same discipline as Phase 2's `idx_stock_summary_sample.json`)
- [ ] `engine/tests/fixtures/ca_ratio_*.txt` — real historical rights-issue disclosure text (de-risks D-07's LOW-confidence parser; capture at least one real filing if reachable)
- [ ] Postgres test infrastructure: `docker-compose.test.yml` (or reuse of the dev compose file with a disposable test database), plus a pytest marker/fixture for "requires live Postgres" tests (DATA-17) — first Postgres-touching code in this repo, no existing precedent
- [ ] `infra/schema.sql` must exist before any ETL test can run against real Postgres

*This is the first Postgres-backed phase — no existing test infrastructure covers these requirements. Wave 0 must stand up fixtures, schema, and Postgres test plumbing before per-source ETL tasks can be verified.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| CA-ratio parser real-world match rate against genuine historical rights-issue filings | DATA-05/D-07 | No verified-reliable automated precedent exists for this problem (LOW confidence, by design per D-07/D-08); fixture coverage is necessarily incomplete | After Wave 0 fixtures are captured, manually review parser output against at least one real historical rights-issue announcement/PDF and confirm the manual-entry CLI fallback triggers correctly on ambiguous input |
| 5-year backfill wall-clock behavior at the paced rate ceiling | DATA-17 | Long-running (potentially hours), operator's own Mac, cannot be simulated in CI | Run the resumable backfill job for at least one ticker end-to-end, confirm resumability by interrupting and restarting mid-run |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
