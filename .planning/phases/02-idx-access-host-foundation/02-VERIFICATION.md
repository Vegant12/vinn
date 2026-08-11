---
phase: 02-idx-access-host-foundation
verified: 2026-08-11T07:16:26Z
status: passed
score: 5/5 must-haves verified
overrides_applied: 0
---

# Phase 2: IDX Access & Host Foundation Verification Report

**Phase Goal:** IDX data is reachable at backfill pace from the host the system will actually run on, the hosting decision is made on evidence rather than assumption, and every access failure mode has a named degraded state instead of a crash.
**Verified:** 2026-08-11T07:16:26Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (Roadmap Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Spike 1 resolved: a sustained, paced session from the candidate production host completes backfill-scale volume against IDX without the challenge becoming persistent, and the hosting choice is recorded with evidence. | ✓ VERIFIED | `02-SPIKE-1-RECORD.md`: VERDICT PASS, 1250/1250 `ok`, 0 challenge/hard_block/http_error/exhausted, `cf-ray` edge CGK (Jakarta) throughout, run from `operator-macbook-home`. Per D-03 (documented, operator-approved deviation recorded in `02-CONTEXT.md`), a single clean paced session — not "repeated across several days" — is the accepted pass bar for this phase. Hosting decision recorded: no VM provisioned, operator's own machine is the candidate production host; D-02's Hetzner fallback unspent. Raw evidence log `spike1-log.jsonl` (1251 rows) committed. |
| 2 | Spike 2 resolved: `Remarks` decode agrees with the notasi khusus page for a dozen known-flagged tickers, OR the `ListingBoard=="Watchlist"` + announcement-filtering fallback is in place instead — either way the flag story for Phase 3 is settled. | ✓ VERIFIED | `02-SPIKE-2-RECORD.md`: VERDICT FAIL (0-3/12 tickers agreed; decode hypothesis not confirmed against a page later found to be a client-rendered SPA). Per the roadmap's own wording ("either way... settled, not open"), a FAIL is an acceptable outcome as long as the fallback is confirmed and working. `flags_from_listing_board()` exists in `engine/ingest/remarks.py` (built unconditionally, not contingent on the verdict), is unit-tested (`engine/tests/test_remarks.py`), spot-checked live in this verification session, and is bound by `test_access_contract.py`. Operator explicitly confirmed it as Phase 3's flag source in `02-06-SUMMARY.md`. The flag story is settled, not open. |
| 3 | A challenge page returned mid-run surfaces as a `STALE_DATA` condition naming the affected feed, never a JSON parse error at character 0, never a crashed job; retries are paced with jitter and bounded. | ✓ VERIFIED | `engine/ingest/classify.py::classify_response` checks content-type + `"Just a moment"` marker before any `json.loads`; unreachable-`json.loads` branch itself is guarded by `JSONDecodeError` too. Spot-checked live in this session: a synthetic challenge response classifies to `StaleData(reason='cloudflare_challenge', retriable=True)`, never raises. `engine/ingest/idx_fetch.py::default_retrying` composes `wait_random(2,5) + wait_exponential(...)` (jitter floor + bounded backoff) with `stop_after_attempt(5) | stop_after_delay(120.0)` (double bound) and a `retry_error_callback` returning `StaleData(reason=REASON_RETRIES_EXHAUSTED)` — `Retrying(reraise=False)` never lets a `RetryError` escape. Bound to `test_access_03_challenge_page_never_parsed`, `test_access_02_retry_wait_is_jittered_with_a_pace_floor`, `test_access_02_retry_stop_has_attempt_and_delay_bounds`, `test_access_04_exhausted_retries_degrade_without_raising` in `engine/tests/test_access_contract.py` (all pass). |
| 4 | The disclosure feed has a working manual-entry path and a wired-but-unimplemented headless-browser interface, so a hard block degrades the pipeline instead of halting it and the escape hatch needs no refactor. | ✓ VERIFIED | `scripts/manual_disclosure_entry.py` — real prompt → validate (`ManualDisclosureEntry`, frozen/`extra=forbid`) → dedup-check → append (`ledger/manual_disclosures.jsonl`) → git commit pipeline; `--help` spot-checked live in this session, printed the module docstring cleanly. `PlaywrightFetcher` in `engine/ingest/idx_fetch.py` is a real class satisfying the `Fetcher` protocol at runtime (`isinstance(PlaywrightFetcher(), Fetcher)` passes), raises `NotImplementedError` naming ACCESS-05/D-05 and the fallback ladder, and imports nothing from the `playwright` package (regex-anchored check in `test_access_05_idx_fetch_module_imports_no_playwright` prevents a substring false-positive against the class's own docstring). Both bound in `test_access_contract.py`. |
| 5 | No credential appears anywhere in the repository, and the running host reads every secret from outside version control. | ✓ VERIFIED | `gitleaks git . --no-banner --redact --exit-code 1` run live in this session: "no leaks found" across 112 commits. `engine/config.py::Settings(BaseSettings)` — `env_prefix="IDX_"`, `extra="forbid"`, frozen, loads via `_env_file` argument; `assert_env_file_permissions()` refuses a world/group-readable `.env` before construction. `.env.example` ships zero assigned values (`grep -cE '^IDX_[A-Z_]+=.+' .env.example` → 0, confirmed). `.gitignore` ignores `.env`/`.env.*` but negates `.env.example` (`git check-ignore -q .env` exit 0, `git check-ignore -q .env.example` exit 1 — both confirmed live). `RUNBOOK.md` OPS-08 section documents the `chmod 600` operator procedure. |

**Score:** 5/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/ingest/result.py` | Ok/TextOk/StaleData + FetchResult/TextFetchResult unions | ✓ VERIFIED | Exists, substantive, imported by classify.py, idx_fetch.py, remarks.py callers |
| `engine/ingest/classify.py` | classify_response / classify_text_response, pure, no network | ✓ VERIFIED | Exists, substantive, wired into idx_fetch.py's fetch_json/fetch_text |
| `engine/tests/test_classify.py` | Fixture-driven classification tests | ✓ VERIFIED | 16 tests, zero network, all pass |
| `pyproject.toml` / `uv.lock` | curl_cffi, tenacity, pydantic-settings deps + optional browser group | ✓ VERIFIED | Present and locked; `mypy --strict` clean against both |
| `engine/schema/disclosure.py` | ManualDisclosureEntry Pydantic v2 model, frozen, extra=forbid | ✓ VERIFIED | Exists, substantive, imported by scripts/manual_disclosure_entry.py |
| `scripts/manual_disclosure_entry.py` | CLI prompt→validate→append→commit | ✓ VERIFIED | Exists, substantive, `--help` spot-checked live, wired to disclosure.py and ledger/manual_disclosures.jsonl |
| `ledger/manual_disclosures.jsonl` | Tracked append-only store | ✓ VERIFIED | Exists, tracked, referenced by test_access_contract.py |
| `engine/ingest/idx_fetch.py` | Fetcher protocol, CurlCffiFetcher, PlaywrightFetcher stub, fetch_with_retry, pace | ✓ VERIFIED | 224 lines, substantive, imported by scripts/spike_idx_access.py and scripts/spike_remarks_decode.py |
| `engine/tests/test_idx_fetch.py` | Mock-session unit tests, zero network | ✓ VERIFIED | 21 tests, all pass |
| `engine/config.py` | Settings(BaseSettings), env_prefix IDX_, extra=forbid, frozen, load_settings/get_settings | ✓ VERIFIED | 71 lines, substantive, imported by scripts/spike_idx_access.py |
| `.env.example` | Committed placeholder template | ✓ VERIFIED | Exists, tracked, zero real values (confirmed live) |
| `RUNBOOK.md` | OPS-08 procedure + Spike 1 + Spike 2 sections | ✓ VERIFIED | All three sections present, confirmed by grep |
| `scripts/spike_idx_access.py` | Resumable, paced, logged Spike 1 runner on the production Fetcher | ✓ VERIFIED | Built on `engine/ingest/idx_fetch.py` (not a throwaway), produced real 1250-request evidence log |
| `.planning/.../02-SPIKE-1-RECORD.md` | Verdict, evidence, hosting decision | ✓ VERIFIED | Contains `VERDICT: PASS`, evidence table, hosting decision, re-run recipe |
| `.planning/.../spike1-log.jsonl` | Per-request evidence log | ✓ VERIFIED | 1251 rows, committed |
| `engine/tests/fixtures/idx_stock_summary_sample.json` | Real, trimmed GetStockSummary payload | ✓ VERIFIED | Present, carries Value/Frequency/ForeignBuy/ForeignSell/Remarks per `test_live_fixtures.py` |
| `engine/ingest/remarks.py` | decode_remarks, RemarksDecode, flags_from_listing_board | ✓ VERIFIED | 63 lines, substantive, both functions spot-checked live and unit-tested |
| `scripts/spike_remarks_decode.py` | Spike 2 cross-validation harness on the plan 02-03 Fetcher | ✓ VERIFIED | Uses `fetch_text` via CurlCffiFetcher, imports `decode_remarks`/`flags_from_listing_board` |
| `.planning/.../spike2-comparison.md` | Side-by-side decode vs official page for ≥12 tickers | ✓ VERIFIED | 12-ticker comparison table present |
| `.planning/.../02-SPIKE-2-RECORD.md` | Spike 2 verdict, evidence, settled flag source | ✓ VERIFIED | Contains `VERDICT: FAIL`, evidence, confirmed fallback, "This is the settled answer. Phase 3 does not reopen it." |
| `engine/tests/test_access_contract.py` | One or more tests per ACCESS-01..06/OPS-08 | ✓ VERIFIED | 13 tests, one per requirement dimension, all pass against real modules (not per-module duplicates only) |
| `.planning/.../02-VALIDATION.md` | Reconciled task IDs, real statuses | ✓ VERIFIED | `status: complete`, `nyquist_compliant: true`, `wave_0_complete: true`, no `⬜ pending` rows, both spike rows show real PASS/FAIL |

### Key Link Verification

`gsd-tools verify key-links` reported several false negatives on plans 01–06 (double-escaped regex patterns in frontmatter, e.g. `from engine\\.ingest\\.result import` literal-matched against source that legitimately reads `from engine.ingest.result import` — a tool artifact, not a code gap). Every reported failure was manually re-checked with direct `grep` against the actual files; all resolved to genuinely wired imports/usages:

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `engine/ingest/classify.py` | `engine/ingest/result.py` | imports Ok/TextOk/StaleData/FetchResult | ✓ WIRED | `grep` confirms `from engine.ingest.result import (` at line 11 |
| `engine/tests/test_classify.py` | `engine/ingest/classify.py` | direct import | ✓ WIRED | confirmed at line 14 |
| `scripts/manual_disclosure_entry.py` | `engine/schema/disclosure.py` | imports + validates | ✓ WIRED | confirmed line 24 |
| `scripts/manual_disclosure_entry.py` | `ledger/manual_disclosures.jsonl` | append + commit | ✓ WIRED | confirmed line 27 |
| `engine/ingest/idx_fetch.py` | `engine/ingest/classify.py` | every response classified | ✓ WIRED | confirmed line 26 |
| `engine/ingest/idx_fetch.py` | `engine/ingest/result.py` | returns FetchResult/TextFetchResult | ✓ WIRED | confirmed line 27 |
| `engine/ingest/idx_fetch.py` | `tenacity` | `retry_error_callback` | ✓ WIRED | confirmed line 206 |
| `.gitignore` | `.env.example` | negation | ✓ WIRED | confirmed line 13; live `git check-ignore` also confirms |
| `engine/config.py` | `.env` | `SettingsConfigDict(env_file=...)` | ✓ WIRED | confirmed lines 32-33 |
| `scripts/spike_idx_access.py` | `engine/ingest/idx_fetch.py` | CurlCffiFetcher + fetch_with_retry + pace | ✓ WIRED | confirmed line 31 |
| `scripts/spike_idx_access.py` | `engine/config.py` | stamps `egress_label` into every log line | ✓ WIRED | confirmed lines 242/258/288 |
| `engine/tests/test_live_fixtures.py` | `idx_stock_summary_sample.json` | fidelity test | ✓ WIRED | confirmed line 26 |
| `scripts/spike_remarks_decode.py` | `engine/ingest/idx_fetch.py` | `fetch_text` through CurlCffiFetcher | ✓ WIRED | confirmed line 268 |
| `scripts/spike_remarks_decode.py` | `engine/ingest/remarks.py` | `decode_remarks` over live Remarks strings | ✓ WIRED | confirmed line 42 |
| `engine/tests/test_access_contract.py` | `engine/ingest/idx_fetch.py` | asserts Playwright stub + protocol | ✓ WIRED | confirmed multiple references |
| `RUNBOOK.md` | `02-SPIKE-2-RECORD.md` | operator pointer | ✓ WIRED | confirmed line 295 |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Challenge page classified before json.loads | `classify_response()` against a synthetic "Just a moment..." HTML body | `StaleData(reason='cloudflare_challenge', retriable=True)` | ✓ PASS |
| Manual-entry CLI is a real, callable script | `uv run python scripts/manual_disclosure_entry.py --help` | Printed module docstring cleanly, exit 0 | ✓ PASS |
| Full test suite | `uv run pytest -q` | 325 passed, 2 skipped (expected — challenge-page fixture never captured because Spike 1 passed clean) | ✓ PASS |
| Type checking | `uv run mypy engine/` | "Success: no issues found in 46 source files" | ✓ PASS |
| Secret scanning | `gitleaks git . --no-banner --redact --exit-code 1` | "no leaks found", 112 commits scanned | ✓ PASS |
| Phase-level contract tests | `uv run pytest engine/tests/test_access_contract.py -v` | 13/13 passed | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| ACCESS-01 | 02-03 (also 02-06, 02-07) | TLS-fingerprint impersonation, warmed session, matching referer | ✓ SATISFIED | `CurlCffiFetcher._warm_up`/`_get`, `test_access_01_warm_up_precedes_data_request_with_expected_headers` |
| ACCESS-02 | 02-03 | Paced with jitter, bounded exponential backoff | ✓ SATISFIED | `pace()`, `default_retrying()`, `test_access_02_*` |
| ACCESS-03 | 02-01 (also 02-06) | Challenge pages checked by content-type before parsing | ✓ SATISFIED | `classify_response`/`classify_text_response`, `test_access_03_challenge_page_never_parsed` |
| ACCESS-04 | 02-01 (also 02-03) | Exhausted retries degrade to StaleData, never crash | ✓ SATISFIED | `_exhausted()`, `test_access_04_exhausted_retries_degrade_without_raising` |
| ACCESS-05 | 02-03 | Headless-browser fallback wired but unimplemented | ✓ SATISFIED | `PlaywrightFetcher`, `test_access_05_*` (3 tests) |
| ACCESS-06 | 02-02 | Manual-entry path for the disclosure feed | ✓ SATISFIED | `scripts/manual_disclosure_entry.py`, `test_access_06_*` |
| OPS-08 | 02-04 | Secrets held outside the repository | ✓ SATISFIED | `engine/config.py`, `.env.example`, `.gitignore` negation, `test_ops_08_*` (3 tests) |

**Note on REQUIREMENTS.md staleness:** `.planning/REQUIREMENTS.md`'s checkbox list and traceability table mark `ACCESS-03`, `ACCESS-06`, and `OPS-08` as "Pending" — this is stale documentation, not a code gap. `git log` shows the file was last touched by plan 02-03's commit (`5d581df`, which only completed ACCESS-01/02/04/05); plans 02-01 (ACCESS-03/04), 02-02 (ACCESS-06), and 02-04 (OPS-08) never updated `REQUIREMENTS.md`'s checkboxes even though their own SUMMARY.md files correctly record `requirements-completed`. All three requirements are independently confirmed satisfied by code, tests, and the phase-level contract suite (`test_access_contract.py`) above. No orphaned requirements found — the seven IDs mapped to Phase 2 in `REQUIREMENTS.md` match the seven declared across all plans' frontmatter exactly.

### Anti-Patterns Found

No blocker-level anti-patterns found. A code review already ran (`.planning/phases/02-idx-access-host-foundation/02-REVIEW.md`, 0 critical / 4 warning / 2 info) and is referenced here rather than re-derived:

| File | Severity | Impact |
|------|----------|--------|
| `engine/ingest/idx_fetch.py` (WR-01) | Warning | `CurlCffiFetcher._get` leaves stale `last_response_headers`/`last_response_text` on exception — a failed request's evidence log entry can inherit a previous successful request's Cloudflare edge. Does not affect any of the five roadmap truths (Spike 1's verdict was 1250/1250 `ok`, so this path was never exercised in the evidence that grounds the PASS verdict), but worth fixing before a future degraded run is used as evidence. |
| `scripts/spike_remarks_decode.py` / `spike_idx_access.py` (WR-02) | Warning | `NOTASI_FIXTURE_MAX_CHARS = 300_000` is dead code; the shared helper already truncates at 200,000. Cosmetic — the committed fixture (200,000 bytes) is still well under the GOV-02 1 MiB cap. |
| `engine/ingest/idx_fetch.py` (WR-03) | Warning | `fetch_with_retry` has no exception safety net of its own; ACCESS-04's "never raise" guarantee currently holds only because `CurlCffiFetcher` itself never raises. Correctly flagged as a forward-looking robustness gap for a future second `Fetcher` implementation, not a present gap — the only two `Fetcher` implementations that exist today (`CurlCffiFetcher`, `PlaywrightFetcher`) both honor the contract. |
| `scripts/manual_disclosure_entry.py` (WR-04) | Warning | Uncaught `CalledProcessError` on a git commit failure produces a raw traceback instead of a clean operator-facing message. Does not affect ACCESS-06's core truth (the happy path is fully verified, `--help` spot-checked live), but is a real UX rough edge for the escape-hatch script exactly when it would matter most (a failing pre-commit hook). |
| — (IN-01, IN-02) | Info | No error handling for a malformed JSONL line in `is_duplicate()`; the notasi khusus page is confirmed to be a client-rendered SPA, which explains (and is consistent with) the Spike 2 FAIL verdict rather than contradicting it. |

None of these five items block any of the five roadmap success criteria — all are already surfaced to the operator in `02-REVIEW.md` for a follow-up cleanup pass.

### Human Verification Required

None. Both spikes required and received live human judgment during execution (recorded in `02-SPIKE-1-RECORD.md` and `02-SPIKE-2-RECORD.md`); no further human verification items remain for this phase's goal.

### Gaps Summary

No gaps found. All five roadmap success criteria are verified against real evidence:

1. Spike 1 PASS, evidence-backed, hosting decision recorded (D-03's single-session deviation is a pre-approved, documented deviation, not a shortfall).
2. Spike 2 FAIL, but the roadmap's own success criterion treats FAIL-with-a-working-fallback as an acceptable, settled outcome — and the fallback (`flags_from_listing_board`) is real, tested, and confirmed by the operator as Phase 3's flag source.
3. The Cloudflare-challenge-as-crash failure mode is structurally prevented (classification precedes every `json.loads`) and retries are jittered/bounded — spot-checked live and unit-tested.
4. The manual-entry disclosure path works end to end; the Playwright escape hatch is real, protocol-conformant, and refuses cleanly without importing the (uninstalled) `playwright` package.
5. No credential exists anywhere in the repository (gitleaks confirms across 112 commits); the running host reads every setting from a gitignored `.env`, gated by a fail-fast, forbid-extra, 600-permission-checked `Settings` loader.

All 21 artifacts across the phase's 7 plans exist, are substantive, and are wired (confirmed both by `gsd-tools verify artifacts` and manual `grep` cross-checks after the key-links tool produced false negatives from a regex-escaping quirk in its own pattern matching). The full test suite (325 passed, 2 legitimately-skipped) and the phase-level contract suite (13/13) are green. `REQUIREMENTS.md`'s tracking table is stale for three requirement IDs but this is a documentation bookkeeping gap, independently reconciled by the phase's own contract tests — not a gap in what was built.

---

_Verified: 2026-08-11T07:16:26Z_
_Verifier: Claude (gsd-verifier)_
