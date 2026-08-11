---
phase: 02-idx-access-host-foundation
reviewed: 2026-08-11T07:10:54Z
depth: standard
files_reviewed: 27
files_reviewed_list:
  - .env.example
  - .gitignore
  - RUNBOOK.md
  - engine/config.py
  - engine/ingest/__init__.py
  - engine/ingest/classify.py
  - engine/ingest/idx_fetch.py
  - engine/ingest/remarks.py
  - engine/ingest/result.py
  - engine/schema/disclosure.py
  - engine/tests/fixtures/idx_stock_summary_sample.json
  - engine/tests/fixtures/notasi_khusus_page.html
  - engine/tests/test_access_contract.py
  - engine/tests/test_classify.py
  - engine/tests/test_idx_fetch.py
  - engine/tests/test_live_fixtures.py
  - engine/tests/test_manual_disclosure_entry.py
  - engine/tests/test_remarks.py
  - engine/tests/test_settings.py
  - engine/tests/test_spike_idx_access.py
  - engine/tests/test_spike_remarks_decode.py
  - ledger/README.md
  - ledger/manual_disclosures.jsonl
  - pyproject.toml
  - scripts/manual_disclosure_entry.py
  - scripts/spike_idx_access.py
  - scripts/spike_remarks_decode.py
findings:
  critical: 0
  warning: 4
  info: 2
  total: 6
status: issues_found
---

# Phase 02: Code Review Report

**Reviewed:** 2026-08-11T07:10:54Z
**Depth:** standard
**Files Reviewed:** 27 (`uv.lock` is a lockfile and was excluded from per-file analysis; skimmed only for dependency sanity)
**Status:** issues_found

## Summary

This phase implements the IDX access layer: a Cloudflare-aware `curl_cffi` fetcher
(`engine/ingest/idx_fetch.py`), response classification before `json.loads`
(`engine/ingest/classify.py`), typed fetch outcomes (`engine/ingest/result.py`), the
`Remarks` decode/fallback logic (`engine/ingest/remarks.py`), typed `.env` settings
(`engine/config.py`), a manual-disclosure escape-hatch CLI (`scripts/manual_disclosure_entry.py`),
and the two operator-run spike scripts that produced the Spike 1 PASS / Spike 2 FAIL verdicts
recorded in RUNBOOK.md. Overall the code is disciplined, well-documented, and matches the stated
requirements (ACCESS-01..06, OPS-08) closely, including deliberate design choices (bounded retry,
degrade-not-crash, no dual-write on the ledger). No hardcoded secrets, injection vectors, or
crash-on-bad-input bugs were found — `SecretStr` masking, `extra="forbid"`, and the challenge-page
classification guard are all correctly implemented and covered by tests.

The issues found are all logic/correctness or robustness gaps of Warning or Info severity, not
security or crash-level Critical issues. Two are worth operator attention because they quietly
degrade evidence quality (the exact thing this phase's own design philosophy — "never lose the
evidence a decision was based on" — cares about most):

1. A stale-attribute bug in `CurlCffiFetcher._get` can mislabel the Cloudflare edge (`cf-ray`) for
   a *failed* request with the edge from a previous *successful* one in the Spike 1 evidence log.
2. `spike_remarks_decode.py`'s notasi-khusus page fixture is silently capped at 200,000 characters
   instead of its own declared 300,000-character budget, because it reuses
   `spike_idx_access.py`'s `redact_challenge_body()`, which already truncates internally — making
   `NOTASI_FIXTURE_MAX_CHARS` dead code.

## Warnings

### WR-01: `CurlCffiFetcher._get` leaves stale `last_response_headers`/`last_response_text` on exception, mislabeling evidence for failed requests

**File:** `engine/ingest/idx_fetch.py:106-131`

**Issue:** `last_response_headers` / `last_response_text` are only updated on the success path
inside the `try` block:

```python
resp = self._session.get(...)
self.last_response_headers = resp.headers
self.last_response_text = resp.text
return resp
except Exception as exc:
    return StaleData(feed=path, reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}", retriable=True)
```

When `self._session.get(...)` raises (timeout, DNS failure, etc.), these two attributes are left
holding whatever they were set to on the *previous* successful call (or `None` if there was none
yet). `scripts/spike_idx_access.py::_cf_ray_edge()` reads `fetcher.last_response_headers`
unconditionally for every logged row, including rows whose outcome is `http_error` from this
exception path — so a genuinely failed request can be logged with a `cf_ray_edge` value that
actually came from an earlier, unrelated successful request. RUNBOOK.md states the whole point of
`cf_ray_edge` is to "record[] the hosting decision with the evidence it was made from" — a
misattributed edge value undermines exactly that guarantee, silently, with no test currently
catching it (the existing tests only exercise the classify-based `StaleData` paths, not the
raw-exception path's effect on these two attributes across multiple calls).

**Fix:** Reset (or explicitly clear) both attributes before issuing the request, or set them from
within the `except` branch too (e.g. `None`), so a failed request can never inherit a previous
request's response metadata:

```python
def _get(self, path: str, *, referer_page: str) -> HasHeadersAndText | StaleData:
    try:
        self._warm_up(referer_page)
        resp = self._session.get(...)
        self.last_response_headers = resp.headers
        self.last_response_text = resp.text
        return resp
    except Exception as exc:
        self.last_response_headers = None
        self.last_response_text = None
        return StaleData(
            feed=path,
            reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}",
            retriable=True,
        )
```

### WR-02: `spike_remarks_decode.py`'s `NOTASI_FIXTURE_MAX_CHARS` (300,000) is dead code — the fixture is silently capped at 200,000 chars

**File:** `scripts/spike_remarks_decode.py:53, 179-183` (interacts with `scripts/spike_idx_access.py:65, 106-110`)

**Issue:** `spike_remarks_decode.py` declares its own, larger budget for the notasi-khusus page
fixture:

```python
NOTASI_FIXTURE_MAX_CHARS = 300_000
...
def _write_notasi_fixture(fixtures_dir: Path, page_text: str) -> None:
    helpers = _load_spike1_helpers()
    redacted = helpers.redact_challenge_body(page_text)[:NOTASI_FIXTURE_MAX_CHARS]
```

But `helpers.redact_challenge_body` (loaded from `spike_idx_access.py`) already truncates its
output to `CHALLENGE_BODY_MAX_CHARS = 200_000` before returning:

```python
def redact_challenge_body(html: str) -> str:
    ...
    return redacted[:CHALLENGE_BODY_MAX_CHARS]
```

Because the input to the outer `[:NOTASI_FIXTURE_MAX_CHARS]` slice is already ≤200,000 chars, the
300,000 cap can never bind — it is unreachable dead code that misrepresents the intended fixture
size budget. This is not hypothetical: `engine/tests/fixtures/notasi_khusus_page.html` is exactly
200,000 chars (200,001 bytes including the trailing newline from `write_text(..., newline="\n")`),
confirming the 200K ceiling — not the declared 300K one — is what actually governs this fixture
today.

**Fix:** Parameterize the shared redaction helper with an explicit max-length argument so each
caller's budget is honored independently:

```python
# spike_idx_access.py
def redact_challenge_body(html: str, *, max_chars: int = CHALLENGE_BODY_MAX_CHARS) -> str:
    redacted = html
    for pattern in _TOKEN_PATTERNS:
        redacted = pattern.sub(r"\1REDACTED", redacted)
    return redacted[:max_chars]

# spike_remarks_decode.py
redacted = helpers.redact_challenge_body(page_text, max_chars=NOTASI_FIXTURE_MAX_CHARS)
```

### WR-03: `fetch_with_retry` has no exception-based safety net — ACCESS-04's "never raise past this boundary" guarantee depends entirely on each `Fetcher` implementation

**File:** `engine/ingest/idx_fetch.py:182-224`

**Issue:** `default_retrying`'s `retry` predicate is `retry_if_result(_should_retry)` only — it
never wraps `fetcher.fetch_json` with `retry_if_exception`, and `Retrying(..., reraise=False)`
only suppresses `RetryError` on *result*-based stop conditions, not an exception propagating out of
the wrapped callable. Today this is safe because `CurlCffiFetcher._get` catches `Exception`
internally and always returns a `StaleData` value (never raises), so `fetch_json` never raises in
practice. But the safety property "a degraded feed is a value, not an exception" (the module
docstring's own stated invariant, and ACCESS-04's contract) is enforced only by convention at each
`Fetcher` implementation, not by `fetch_with_retry` itself. A future `Fetcher` (e.g. the eventual
Playwright implementation once ACCESS-05 is unstubbed, or any test double) that lets an exception
escape `fetch_json` would propagate that exception straight out of `fetch_with_retry`, silently
breaking the documented boundary with no test to catch the regression.

**Fix:** Either document this as an explicit contract obligation on the `Fetcher` protocol
docstring (cheapest), or make `fetch_with_retry` itself defensive by wrapping the call:

```python
def fetch_with_retry(...) -> FetchResult:
    resolved_feed = feed if feed is not None else path
    runner = retrying if retrying is not None else default_retrying(resolved_feed)
    try:
        result: FetchResult = runner(fetcher.fetch_json, path, referer_page=referer_page)
    except Exception as exc:  # belt-and-suspenders: Fetcher implementations must not raise,
        # but this boundary should not depend on that being true forever.
        return StaleData(feed=resolved_feed, reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}",
                          retriable=False)
    return result
```

### WR-04: `manual_disclosure_entry.py::commit_entry` raises an uncaught `CalledProcessError` on git failure, producing a raw traceback for an interactive operator script

**File:** `scripts/manual_disclosure_entry.py:84-99, 107-120`

**Issue:** `commit_entry` runs `git add` and `git commit` with `check=True` and no surrounding
`try`/`except` in `main()`. If the commit fails for a realistic operational reason — a pre-commit
hook rejecting it (RUNBOOK.md documents `hygiene`/`secrets`/`schema` hooks are installed and
required), no git user identity configured on a fresh host, or nothing staged because the entry
duplicates an existing line that `is_duplicate()` somehow missed — `subprocess.CalledProcessError`
propagates out of `main()` uncaught, printing a Python traceback instead of the clean,
single-purpose error handling the rest of the script uses (e.g. the `ValidationError` and
duplicate-detection branches, which both print a message and return a non-zero code cleanly). Note
too that `append_entry` has already written the new line to `ledger/manual_disclosures.jsonl` by
this point, so a failed commit leaves an uncommitted, unstaged-or-partially-staged change on disk
that the operator must clean up manually with no guidance from the script.

**Fix:** Wrap the commit step and report failure the same way other error paths in this script do:

```python
try:
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
except subprocess.CalledProcessError as exc:
    print(f"git commit failed ({exc.returncode}): {exc.stderr.strip()}")
    print(f"entry was appended to {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed -- "
          "resolve the git error and commit manually.")
    return 1
```

## Info

### IN-01: `is_duplicate()` has no error handling for a malformed JSONL line

**File:** `scripts/manual_disclosure_entry.py:62-76`

**Issue:** `json.loads(line)` is called on every non-blank line of `ledger/manual_disclosures.jsonl`
with no `try`/`except`. Since the file is written exclusively by `append_entry` today, a malformed
line is unlikely in normal operation, but there is no defense if the file is ever hand-edited (the
docs in `ledger/README.md` explicitly say it should never be) or corrupted by a partial write. A
`json.JSONDecodeError` here would crash the whole entry flow with no indication of which line or
why.

**Fix:** Wrap the per-line parse and skip-and-warn on failure rather than crashing the whole
duplicate check:

```python
for line in store.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    try:
        row = json.loads(line)
    except json.JSONDecodeError:
        print(f"warning: skipping unparseable line in {store}", file=sys.stderr)
        continue
    ...
```

### IN-02: Spike 2's notasi-khusus page fetch cannot observe ticker data because the page is a client-rendered SPA shell — worth a comment for future maintainers

**File:** `scripts/spike_remarks_decode.py:68-72` (and the captured fixture
`engine/tests/fixtures/notasi_khusus_page.html`)

**Issue:** `tickers_on_page()` regex-scans the raw HTML body returned by `fetcher.fetch_text(...)`
for four-letter ticker codes. Inspection of the captured fixture shows the page is a Nuxt/Vue
client-rendered single-page app: the body contains a `data-n-head-ssr` marker, one ~104KB inline
CSS/JS bundle, and the only four occurrences of the literal string `table` are CSS class selectors
(`.table thead`, `table{width:100%...}` etc.) — there is no server-rendered `<table>` markup and no
ticker text anywhere in the static HTML. This means `tickers_on_page()` will return an empty set
against a real page fetch regardless of whether `decode_remarks`'s 17-letter hypothesis is right or
wrong — the comparison harness structurally cannot produce a "YES" (or a real "NO") verdict from
this data source, only "the ticker's text string doesn't literally appear in an unrendered JS
bundle." This is consistent with, and likely a full explanation of, the Spike 2 FAIL verdict
recorded in RUNBOOK.md, but nothing in the code or its docstring says so — a future maintainer
re-running Spike 2 after tweaking `SPECIAL_NOTATION_CODES` could easily re-litigate the decode
hypothesis without realizing the fetch approach itself cannot observe the ground truth from this
particular endpoint.

**Fix:** Not a behavior change (Spike 2's FAIL verdict and Phase 3 fallback decision already stand
per RUNBOOK.md), but worth a code comment near `tickers_on_page()` or in the module docstring
recording the concrete finding, e.g.:

```python
# NOTE (post-Spike-2): the notasi-khusus page is a Nuxt/Vue client-rendered SPA. A plain-GET
# fetch (this Fetcher) returns only the pre-hydration HTML shell plus an inline JS bundle --
# no ticker/notation table ever appears in the static body. tickers_on_page() will therefore
# return an empty set on a real fetch regardless of decode correctness; on_notasi_page can
# only ever read "NO" here, not a genuine cross-validation "NO". Confirmed against
# engine/tests/fixtures/notasi_khusus_page.html (200,000-char capture, zero <table> elements).
```

---

_Reviewed: 2026-08-11T07:10:54Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
