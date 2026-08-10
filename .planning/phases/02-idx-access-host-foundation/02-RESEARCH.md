# Phase 2: IDX Access & Host Foundation - Research

**Researched:** 2026-08-10
**Domain:** Cloudflare-gated HTTP access engineering (TLS impersonation, paced retry/backoff), degraded-state ETL design, single-user VPS hosting economics
**Confidence:** HIGH on the access recipe and its currency (re-verified live today); MEDIUM on Spike 2's decode target (official page located but not yet fetched/decoded); HIGH on hosting cost, with a documented price drift from the prior research pass

## Summary

This phase does not need new library discovery — `.planning/research/STACK.md` §3.1 and `CLAUDE.md` §3.1 already contain a verified, load-bearing `curl_cffi` recipe, and this session re-confirmed two things live: (1) a plain `curl` against `www.idx.co.id` still returns `403` from this sandbox's egress IP as of 2026-08-10, so the Cloudflare gate is still active and nothing has silently become easier; (2) the official notasi khusus cross-validation page for Spike 2, `https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus`, is itself behind the same Cloudflare gate (`403` on a plain request) — Spike 2's cross-validation fetch needs the same warmed `curl_cffi` session as Spike 1's summary endpoint, not a plain request. That page's URL was previously unlocated in `STACK.md`/`SUMMARY.md` (which only named "the notasi khusus page" without a URL) and is the single most useful new fact this research adds.

The phase's real work is not data-source discovery but **access engineering discipline**: wrap the already-known `curl_cffi` recipe in an abstract fetch interface (`engine/ingest/`, currently empty) with pluggable backends — `curl_cffi` primary, `Playwright` stub raising `NotImplementedError` (ACCESS-05) — wire `tenacity` for paced, jittered, bounded retry (ACCESS-02), and make the canonical `JSONDecodeError`-at-character-0 failure mode (a challenge page served as HTML where JSON was expected) impossible to hit by checking `content-type` before every `json.loads` (ACCESS-03) and degrading to a named `STALE_DATA` condition (ACCESS-04) instead. A CLI manual-entry script (ACCESS-06, D-07) and a plain `.env` secrets posture (OPS-08, D-06) round out the phase; both have direct precedent already in the repo (`scripts/build_ledger.py`'s git-subprocess-and-commit pattern; `.gitignore` already excludes `.env`/`.env.*`/`secrets/`).

**Primary recommendation:** Build one small `engine/ingest/idx_fetch.py` module around a `Fetcher` protocol with a `curl_cffi`-backed implementation (session warm-up, `impersonate="chrome"`, matching `Referer`) wrapped in `tenacity` retry that classifies every response as JSON / challenge-page / hard-block before it ever reaches `json.loads`, and returns a typed result (`Ok(data)` or `StaleData(feed, reason)`) rather than raising past the caller. Run Spike 1 and Spike 2 against this module directly — it is written once and reused as the actual paced fetcher (per CONTEXT.md's "Claude's Discretion" note on the Spike 1 script), not thrown away.

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| ACCESS-01 | IDX requests use TLS-fingerprint impersonation with a warmed session and matching referer | `curl_cffi` recipe verified live in `CLAUDE.md`/`STACK.md` §3.1; re-confirmed today that the plain (non-impersonated) path still 403s, i.e. impersonation is still load-bearing, not optional |
| ACCESS-02 | Requests are paced with jitter and retried with bounded exponential backoff | `tenacity` (latest = 9.1.4, verified PyPI 2026-08-10) is the named library; example pattern below encodes the 1–5s jitter and hard-cap ceiling from `STACK.md`'s rate-ceiling findings |
| ACCESS-03 | Responses are checked for challenge type by content type before parsing | `STACK.md` §3.6 names the canonical failure (`JSONDecodeError` at char 0) and its fix (check `content-type`, detect `"Just a moment"` explicitly); code pattern below |
| ACCESS-04 | Exhausted retries degrade to STALE_DATA rather than crashing | Pattern below defines a typed result so the caller (Phase 3's ETL) cannot forget to handle it; CONTEXT.md code_context flags this as the interface Phase 3 will call into |
| ACCESS-05 | Headless-browser fallback interface wired but unimplemented | `playwright` (1.62.0, verified current) named as the escape hatch; D-05 explicitly defers implementation — this research defines the stub shape only |
| ACCESS-06 | Manual-entry path for the disclosure feed | D-07 locks CLI-prompt shape; pattern below follows `scripts/build_ledger.py`'s existing git-subprocess-and-commit convention already in the repo |
| OPS-08 | Secrets held outside the repository | D-06 locks plain `.env`; `.gitignore` already excludes it (Phase 1); `pydantic-settings` (2.15.0, verified current) is the already-adopted config-loading library per `STACK.md` |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `curl_cffi` | 0.16.0 (unchanged since 2026-08-01; re-verified current on PyPI 2026-08-10) | TLS/JA3-impersonating HTTP client for all `idx.co.id` requests | The only reason IDX endpoints are reachable — confirmed again today: a plain `curl` from this research sandbox's egress IP gets `403` on both `/en` and the notasi khusus page. Not a preference, a hard dependency. |
| `tenacity` | 9.1.4 (verified PyPI 2026-08-10; `STACK.md` named "latest" unpinned — pin it now) | Retry/backoff with jitter around every IDX fetch | Already named in `CLAUDE.md`'s Supporting Libraries table but absent from `pyproject.toml` — this phase is where it is added, per CONTEXT.md's code_context section |
| `pydantic-settings` | 2.15.0 (verified PyPI 2026-08-10; `STACK.md` recorded 2.14.2 five days ago — routine patch drift) | Load `.env` into a typed config object | Matches the project's existing Pydantic v2 validation vocabulary (`engine/schema/position.py`, `prediction.py` both use the same `extra="forbid"` / `model_validator` idiom this config object should follow) |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `playwright` | 1.62.0 (verified PyPI 2026-08-10) | Cloudflare-challenge escape hatch | **Wired, not installed, not implemented this phase** (ACCESS-05, D-05). Add as an optional dependency group (`uv add --optional browser playwright`) so `uv sync --frozen` in CI does not pull ~400MB of Chromium until the ladder is actually walked to that rung. |
| stdlib `input()` / `getpass` | — | CLI manual-entry prompts (ACCESS-06) | D-07 asks for a dedicated script, not a new CLI framework dependency. The project's existing scripts (`scripts/build_ledger.py`, `scripts/lookup_ref_price.py`) are plain `argv`-driven Python with no `click`/`typer`/`rich` — matching that convention avoids adding a dependency for a five-question prompt loop. |
| `python-frontmatter` + `ruamel.yaml` handler | 1.3.0 / already vendored (`engine/journal/frontmatter_io.py`) | If the manual-entry record ends up written as frontmatter rather than JSONL | Only relevant if the planner chooses a markdown-frontmatter shape for the manual disclosure record; CONTEXT.md flags the storage format as an open forward-looking question Phase 3 will settle, so this phase's script should write to a format-agnostic append function it can swap later. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `curl_cffi` | `requests`/`httpx` with manual TLS fingerprint spoofing | Re-verified today: not viable. `curl_cffi` bundles the impersonation profiles (`chrome`, `chrome131`, `chrome136`, `safari18_0`) as compiled `curl-impersonate` builds; hand-rolling JA3 spoofing on top of `httpx` is strictly more code for the same or worse result. |
| `tenacity` | Hand-rolled `time.sleep` + `random.uniform` retry loop | `tenacity`'s `wait_random_exponential` + `stop_after_attempt`/`stop_after_delay` composability is exactly the "paced, jittered, bounded" shape ACCESS-02 specifies, and it is already a named project dependency — reimplementing it is the kind of hand-rolling the Don't Hand-Roll section below warns against. |
| `playwright` (when eventually implemented) | `selenium` | Not evaluated for this phase since implementation is explicitly deferred (D-05); `playwright` remains the named choice from `STACK.md` and nothing found here changes that recommendation. |

**Installation (this phase's additions only):**
```bash
uv add "curl_cffi>=0.16.0" "tenacity>=9.1.4" "pydantic-settings>=2.15.0"
uv add --optional browser "playwright>=1.62.0"   # dependency group only -- do not run `playwright install` this phase
```

**Version verification (executed 2026-08-10):**
```
curl_cffi        0.16.0   (PyPI, unchanged since 2026-08-01)
tenacity         9.1.4    (PyPI)
playwright       1.62.0   (PyPI)
pydantic-settings 2.15.0  (PyPI; STACK.md recorded 2.14.2 on 2026-08-05)
```

## Architectural Responsibility Map

This project's own architecture is a four-plane split (data / compute / judgment / state), not a web-tier split — that vocabulary is used here instead of Browser/API/CDN, since it is the one the codebase and `CLAUDE.md` already enforce.

| Capability | Primary Plane | Secondary Plane | Rationale |
|------------|---------------|------------------|-----------|
| TLS-impersonating IDX fetch (ACCESS-01/02/03) | Data | — | Pure I/O against an external Cloudflare-gated source; no judgment, no persistence decision made here |
| STALE_DATA degradation (ACCESS-04) | Data | Compute | The fetch layer *decides* to degrade (data plane), but the typed result it returns is consumed by compute-plane callers (Phase 3's ETL, later the trigger engine) that must branch on it — this phase only needs to define the shape, not the consumers |
| Playwright fallback stub (ACCESS-05) | Data | — | Same plane as the primary fetcher; it is an alternate `Fetcher` implementation behind the same protocol, not a new architectural surface |
| Manual disclosure entry (ACCESS-06) | State | Data | The script's *output* lands in a git-backed store (state plane, same category as `positions/*.md` and `ledger/predictions.jsonl`), but its *trigger condition* ("the automated disclosure feed is blocked") is a data-plane failure signal |
| Secrets loading (OPS-08) | Cross-cutting / infra | — | Not one of the four planes — it is a deployment concern that every plane's runtime code depends on equally |
| Host provisioning decision (Spike 1 outcome) | Infra (outside the four-plane model) | — | The blueprint's four planes describe the *application*; where it runs is a separate axis. Note this explicitly for the planner: Spike 1's host choice does not itself belong to any of the four planes and should not be forced into one. |

**Sanity-check for the planner:** nothing in this phase's scope belongs in the judgment plane (no LLM calls, no ratings) — ACCESS-01 through ACCESS-06 and OPS-08 are all data/state/infra concerns. If any Phase 2 plan task involves an LLM call or a rating-adjacent decision, that is a scope violation against `CLAUDE.md`'s architectural constraint ("Analysts may not emit ratings... no boundary crossing").

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|--------------|-----|
| TLS/JA3 browser fingerprint spoofing | A custom `ssl.SSLContext` + cipher-suite-ordering hack on top of `httpx` | `curl_cffi` with `impersonate="chrome"` | This is a solved, actively-maintained problem (`curl-impersonate` upstream) with real adversarial pressure from Cloudflare on both sides; a hand-rolled fingerprint will drift out of date the next time Chrome's TLS ClientHello shape changes, silently reintroducing 403s |
| Paced retry with jitter | `time.sleep(random.uniform(2, 5))` in a raw `while` loop | `tenacity` (`wait_random_exponential`, `stop_after_attempt`, `retry_if_exception_type`) | Composable, testable (tenacity supports deterministic test doubles), and already a named project dependency — a hand-rolled loop duplicates it for no benefit and is one more thing to unit-test from scratch |
| Challenge-page detection | Regex-matching arbitrary HTML snippets for "you might be blocked" | Explicit two-part check: `content-type` header is not `application/json`, **and** `"Just a moment" in response.text` for the specific Cloudflare JS-challenge case (distinct from a generic block per `STACK.md` §3.1) | The distinction between "transient challenge, back off longer" and "genuine block, different failure" is load-bearing for correct backoff behavior — collapsing it to one regex loses that signal |
| .env parsing | A hand-written `.env` line-splitter | `pydantic-settings`'s built-in `.env` support (`env_file=".env"`) | Already the project's adopted config library per `STACK.md`; also gets typed validation for free, catching a malformed secret at startup rather than at first use |

**Key insight:** every "don't hand-roll" item in this phase is a case where the naive version *looks* like it works (a regex passes today's challenge page, a sleep loop paces requests today) but degrades silently the moment the adversarial surface (Cloudflare) or the operational surface (a new challenge-page template) shifts. This is the same "arithmetically consistent but wrong" failure shape `PITFALLS.md` warns about for corporate actions — pick libraries with maintainers who track the adversary, not code that happened to pass a manual test once.

## Architecture Patterns

### System Architecture Diagram

```
                    ┌─────────────────────────────┐
                    │   Phase 3 ETL (not this      │
                    │   phase's scope -- consumer  │
                    │   of the interface below)    │
                    └──────────────┬────────────────┘
                                   │ calls
                                   ▼
                    ┌─────────────────────────────┐
                    │  Fetcher protocol             │
                    │  engine/ingest/idx_fetch.py    │
                    └──────────────┬────────────────┘
                                   │ implemented by
                 ┌─────────────────┴─────────────────┐
                 ▼                                     ▼
   ┌───────────────────────────┐        ┌───────────────────────────┐
   │ CurlCffiFetcher (primary)  │        │ PlaywrightFetcher (stub)   │
   │ - impersonate="chrome"     │        │ - raises NotImplementedError│
   │ - session warm-up (GET a   │        │ - satisfies ACCESS-05 only  │
   │   real page first)         │        └───────────────────────────┘
   │ - Referer matches warm-up  │
   └──────────────┬──────────────┘
                  │ wrapped in
                  ▼
   ┌───────────────────────────────────────────────┐
   │ tenacity retry (paced, jittered, bounded)       │
   │  - 1-5s jitter between attempts (ACCESS-02)     │
   │  - stop_after_attempt / stop_after_delay hard cap│
   └──────────────┬──────────────────────────────────┘
                  │ each response classified BEFORE json.loads
                  ▼
   ┌───────────────────────────────────────────────┐
   │ Response classifier (ACCESS-03)                 │
   │  content-type == application/json?  -> parse     │
   │  "Just a moment" in body?           -> retry-able │
   │  anything else / retries exhausted  -> StaleData  │
   └──────────────┬──────────────────────────────────┘
                  │
        ┌─────────┴─────────┐
        ▼                   ▼
  Ok(parsed JSON)      StaleData(feed, reason)   <- ACCESS-04, named per feed
        │                   │
        └─────────┬─────────┘
                  ▼
     Typed result returned to caller -- never raises past this boundary


  Separate path, same repo convention as scripts/build_ledger.py:

  ┌───────────────────────┐   CLI prompts    ┌───────────────────────┐
  │ Operator runs script    │ ───────────────▶│ scripts/manual_        │
  │ when disclosure feed    │  (ticker, date,  │ disclosure_entry.py    │
  │ is blocked (ACCESS-06)  │  title, type,    │  - validates via a     │
  └───────────────────────┘   URL)            │    Pydantic model       │
                                               │  - appends a record     │
                                               │  - git add + commit     │
                                               │    (matches build_      │
                                               │    ledger.py's git()    │
                                               │    subprocess helper)   │
                                               └───────────────────────┘
```

### Recommended Project Structure

```
engine/
├── ingest/                    # currently .gitkeep only -- this phase populates it
│   ├── __init__.py
│   ├── idx_fetch.py           # Fetcher protocol + CurlCffiFetcher + PlaywrightFetcher stub
│   ├── result.py              # StaleData / Ok result types (ACCESS-04)
│   └── classify.py            # response classification (ACCESS-03) -- kept separate so it is
│                               # independently unit-testable against recorded fixture responses
│                               # (a saved challenge-page HTML body, a saved real JSON body)
scripts/
└── manual_disclosure_entry.py # ACCESS-06, D-07 -- follows build_ledger.py's git()-subprocess
                                # -helper + discover-then-write-then-commit shape
```

### Pattern 1: Fetcher Protocol with a Wired-But-Unimplemented Fallback

**What:** An abstract `Fetcher` interface with one concrete `curl_cffi` implementation and one stub implementation that exists only to satisfy ACCESS-05's "no refactor needed" requirement.
**When to use:** Any IDX or KSEI HTTP call in this and future phases should go through this interface, never a direct `curl_cffi.Session()` call inline in ETL code.
**Example:**
```python
# Source: pattern synthesized from CLAUDE.md §3.1's verified recipe + STACK.md §3.1;
# Protocol shape follows the project's existing style (engine/schema/position.py uses
# Annotated/Literal typing throughout -- mirrored here for consistency).
from __future__ import annotations
from typing import Protocol

class Fetcher(Protocol):
    def fetch_json(self, path: str, *, referer_page: str) -> "FetchResult": ...

class CurlCffiFetcher:
    """Primary implementation. See CLAUDE.md §3.1 for the verified recipe this wraps."""
    def __init__(self, base_url: str = "https://www.idx.co.id") -> None:
        from curl_cffi import requests
        self._base = base_url
        self._session = requests.Session(impersonate="chrome")
        self._warmed_pages: set[str] = set()

    def _warm_up(self, page: str) -> None:
        if page not in self._warmed_pages:
            self._session.get(self._base + page, timeout=40)
            self._warmed_pages.add(page)

    def fetch_json(self, path: str, *, referer_page: str) -> "FetchResult":
        self._warm_up(referer_page)
        resp = self._session.get(
            self._base + path,
            headers={
                "Referer": self._base + referer_page,
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json, text/plain, */*",
            },
            timeout=60,
        )
        return classify_response(resp, feed=path)  # ACCESS-03, see Pattern 2


class PlaywrightFetcher:
    """ACCESS-05 stub. Do not implement this phase (D-05) -- only the ladder rung, if
    Spike 1 fails and the ladder is actually walked to this rung, gets real code here."""
    def fetch_json(self, path: str, *, referer_page: str) -> "FetchResult":
        raise NotImplementedError(
            "Playwright fallback is wired but unimplemented per ACCESS-05 / D-05. "
            "Implement only after Spike 1 fails and the fallback ladder (D-04) reaches "
            "this rung."
        )
```

### Pattern 2: Content-Type Classification Before `json.loads` (ACCESS-03)

**What:** Every response is classified into exactly one of three outcomes before any JSON parsing is attempted, so a challenge page can never surface as a `JSONDecodeError`.
**When to use:** Every single IDX fetch, no exceptions — this is the fix for `STACK.md` §3.6's named canonical symptom.
**Example:**
```python
# Source: pattern derived from STACK.md §3.6 ("If you do not check content-type,
# json.loads raises JSONDecodeError at char 0 -- catch this explicitly, it is the
# canonical symptom") and CLAUDE.md §3.6's identical framing.
import json
from dataclasses import dataclass

@dataclass(frozen=True)
class Ok:
    data: object

@dataclass(frozen=True)
class StaleData:
    feed: str
    reason: str          # e.g. "cloudflare_challenge" | "hard_block" | "non_json_response"
    retriable: bool       # True for a transient challenge, False for e.g. a 404-shaped 503

FetchResult = Ok | StaleData

def classify_response(resp, *, feed: str) -> FetchResult:
    content_type = resp.headers.get("content-type", "")
    if "application/json" not in content_type:
        if "Just a moment" in resp.text:
            # Distinct condition from a generic block -- STACK.md §3.1: "a different
            # condition from a genuine block, and should trigger a longer backoff"
            return StaleData(feed=feed, reason="cloudflare_challenge", retriable=True)
        return StaleData(feed=feed, reason="non_json_response", retriable=False)
    try:
        return Ok(data=json.loads(resp.text))
    except json.JSONDecodeError as e:
        # Should be unreachable given the content-type check above; if it fires,
        # the content-type header itself was misleading -- treat as non-retriable
        # and surface loudly rather than silently retrying forever.
        return StaleData(feed=feed, reason=f"malformed_json_despite_header: {e}", retriable=False)
```

### Pattern 3: Tenacity Retry with Jitter and a Hard Cap (ACCESS-02)

**What:** Paced, jittered, bounded retry wrapping the fetch call.
**When to use:** Wraps `CurlCffiFetcher.fetch_json`, not the classifier — the classifier's `StaleData(retriable=False)` result should short-circuit further retries.
**Example:**
```python
# Source: tenacity 9.1.4 public API (wait_random_exponential, stop_after_attempt,
# stop_after_delay); parameters chosen to match STACK.md §3.1's empirically observed
# rate ceiling ("1 per 2-5 seconds with jitter... ~15 requests before a JS challenge").
from tenacity import (
    retry, retry_if_result, stop_after_attempt, stop_after_delay,
    wait_random_exponential,
)

def _should_retry(result: FetchResult) -> bool:
    return isinstance(result, StaleData) and result.retriable

@retry(
    retry=retry_if_result(_should_retry),
    wait=wait_random_exponential(min=2, max=30),   # jittered; min matches the 2-5s pacing floor
    stop=(stop_after_attempt(5) | stop_after_delay(120)),  # hard cap -- ACCESS-02's "bounded"
)
def fetch_with_retry(fetcher: Fetcher, path: str, referer_page: str) -> FetchResult:
    return fetcher.fetch_json(path, referer_page=referer_page)
```

### Anti-Patterns to Avoid

- **Catching `JSONDecodeError` and retrying blindly:** treats a genuine block the same as a transient challenge; the classifier (Pattern 2) must run first so retry logic only ever sees a typed result, never a raw parse failure.
- **Retrying a `non_json_response` / hard-block result:** `StaleData(retriable=False)` exists specifically so `tenacity`'s `retry_if_result` predicate stops immediately rather than burning the retry budget on something that will never succeed — burning retries here is what turns one blocked feed into a cascading slowdown of the whole backfill.
- **Building the manual-entry script to write directly into `announcements` storage:** that storage does not exist yet (Phase 3, not designed). CONTEXT.md flags this explicitly as a forward-looking constraint — write to a small, self-contained format (e.g. its own JSONL file under `ledger/` or a new top-level `disclosures/manual/`) that Phase 3 can migrate into whatever `announcements` ends up being, rather than guessing Phase 3's schema now.

## Common Pitfalls

### Pitfall 1: The single-session Spike 1 pass criterion (D-03) is a deliberate, narrower bar than the original research

**What goes wrong:** A plan or verification step written against `SUMMARY.md` Part 5's original wording ("repeated across multiple sessions over several days") would incorrectly flag a single clean session as an incomplete test.
**Why it happens:** `SUMMARY.md` and `STACK.md` predate CONTEXT.md's D-03, which is a deliberate operator deviation, not a correction of an error.
**How to avoid:** Treat D-03's wording as authoritative for this phase's pass/fail gate: "if one paced run completes without the Cloudflare JS challenge becoming persistent, treat that as a pass." Multi-day reputation decay is explicitly reclassified as a post-launch operational concern, not a phase-blocking gate.
**Warning signs:** A verification task that asks "did Spike 1 run repeatedly over multiple days" — that question no longer applies to this phase's acceptance bar.

### Pitfall 2: The notasi khusus cross-validation page is itself Cloudflare-gated (new finding this session)

**What goes wrong:** A plan that treats Spike 2's cross-validation fetch (`https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus`) as a "just fetch the page" step will hit the same 403 the summary endpoint hits, because it's the same domain and the same bot-management layer.
**Why it happens:** Prior research (`STACK.md`/`SUMMARY.md`) named "the notasi khusus page" as the cross-validation target but never located its URL or tested reachability. This session located the URL (`https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus`) and confirmed live (2026-08-10) that a plain request 403s.
**How to avoid:** Spike 2's implementation must reuse the same warmed `curl_cffi` session/`Fetcher` abstraction Spike 1 builds — it is not a separate, simpler fetch. Budget it as "one more page behind the same gate," not as an independent risk.
**Warning signs:** A Spike 2 task written to use `requests.get()` or `httpx.get()` directly against the notasi khusus URL.

### Pitfall 3: Hetzner CX22 pricing has drifted since `STACK.md`'s research pass

**What goes wrong:** `STACK.md`/`CLAUDE.md` cite Hetzner CX22 at "~$5/mo." A live search today found Hetzner raised prices April 2026; CX22 is now reported around **€3.99/mo (~$4.35–4.59/mo)** — actually still under the earlier figure in USD terms at current exchange rates, but the underlying number has changed and should not be treated as a fixed constant if this phase's timeline stretches.
**Why it happens:** Infra pricing pages are not versioned artifacts; a five-day-old research pass can already be stale on pricing even when it's current on everything else.
**How to avoid:** If Spike 1 fails and D-02's Hetzner CX22 fallback is actually provisioned, re-check the live price at `hetzner.com/cloud` at provisioning time rather than trusting either this document's or `STACK.md`'s cached figure. Confidence: MEDIUM — figure aggregated from secondary sources (Better Stack, VPSforDev, ComparEdge), not Hetzner's own pricing page directly (not fetched this session).
**Warning signs:** A plan or budget doc hardcoding "$5/mo" as a locked number rather than "~$5/mo, verify at provisioning time."

### Pitfall 4: If the Hetzner default-region fallback (D-02) fails, Singapore is a real next rung, not a hypothetical

**What goes wrong:** D-02 says "if Cloudflare scores the Hetzner IP poorly, that result itself justifies moving to a closer region next" without naming a concrete region. A plan that treats this as open-ended risks stalling on "which region" mid-incident.
**Why it happens:** `STACK.md` named "Vultr Jakarta, DigitalOcean Singapore" as the region-upgrade comparison point, but Hetzner's own regional footprint wasn't checked against that.
**How to avoid:** Hetzner operates a Singapore region (confirmed live 2026-08-10 — 6 total regions: 2 Germany, 2 USA, 1 Finland, 1 Singapore) at the same CX-line pricing tier. If D-02's default (Hetzner's default region, likely Germany/Finland) scores poorly with Cloudflare, re-provisioning the *same* CX22 tier in Hetzner's Singapore region is a same-vendor, same-price, closer-to-the-Jakarta-Cloudflare-edge next step — cheaper to try than jumping to a different vendor (Vultr/DigitalOcean) first.
**Warning signs:** None yet — this only matters if D-02's first VM attempt fails, which is itself contingent on Spike 1 failing on the operator's own machine first (D-01).

### Pitfall 5: The manual-entry script's output format is a forward-reference, not a design decision this phase should make

**What goes wrong:** Over-designing `scripts/manual_disclosure_entry.py`'s output schema to match a guessed future `announcements` table shape wastes effort and risks locking in a wrong shape before Phase 3 exists.
**Why it happens:** ACCESS-06 and DATA-14 (Phase 3's "Announcements are ingested with content-hash deduplication") are related but not the same requirement, and CONTEXT.md's code_context section explicitly flags the mismatch risk.
**How to avoid:** Keep this phase's manual-entry record self-contained and simple (ticker, date, title, announcement type, URL if any — per D-07's field list) in its own file/format, with an explicit note in the script's docstring that Phase 3 will decide how it merges into whatever `announcements` storage becomes. Do not attempt content-hash dedup logic in this phase — that's DATA-14's job, not ACCESS-06's.
**Warning signs:** A plan task that tries to design the `announcements` Postgres schema as part of Phase 2.

## Code Examples

See Architecture Patterns above — Patterns 1–3 are the load-bearing code examples for this phase (`Fetcher` protocol, content-type classifier, `tenacity`-wrapped retry). One additional pattern follows for the manual-entry script, matching the existing `scripts/build_ledger.py` convention observed directly in the repo:

### Manual Disclosure Entry Script Skeleton (ACCESS-06, D-07)

```python
# Source: pattern matches scripts/build_ledger.py's git()-subprocess-helper +
# discover/validate/write/commit shape, read directly from this repo 2026-08-10.
from __future__ import annotations
import subprocess, sys
from pathlib import Path
from pydantic import BaseModel, ConfigDict

REPO_ROOT = Path(__file__).resolve().parents[1]

def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()

class ManualDisclosureEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    date: str
    title: str
    announcement_type: str
    url: str | None = None
    entered_reason: str = "automated disclosure feed blocked"  # ACCESS-06 provenance

def prompt_entry() -> ManualDisclosureEntry:
    # D-07: a handful of questions, CLI prompt, not a template file
    return ManualDisclosureEntry(
        ticker=input("Ticker: ").strip().upper(),
        date=input("Date (YYYY-MM-DD): ").strip(),
        title=input("Title: ").strip(),
        announcement_type=input("Announcement type: ").strip(),
        url=input("URL (blank if none): ").strip() or None,
    )

def main(argv: list[str]) -> int:
    entry = prompt_entry()
    # append to a self-contained store -- see Anti-Patterns: do not guess Phase 3's schema
    # ... append + git add + git commit, following build_ledger.py's commit pattern ...
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|-------------------|---------------|--------|
| Treat IDX scraping as routine HTTP ETL | TLS-fingerprint impersonation required, session-warmed, rate-ceiling-aware | Established in `STACK.md`'s 2026-08-05 research pass; re-confirmed unchanged 2026-08-10 | No change in direction this phase — the finding is stable, just needs to be *implemented* now, not re-discovered |
| yfinance's `auto_adjust` default | Now `True` since yfinance 0.2.51 — but yfinance is explicitly out of this phase's scope (Phase 3) | Documented in `PITFALLS.md` Pitfall 2 | Not directly relevant to Phase 2, but the manual-entry script and fetch layer should not accidentally import yfinance — keep the two concerns separate |

**Deprecated/outdated:** Nothing in this phase's stack is deprecated. `curl_cffi`, `tenacity`, `playwright`, and `pydantic-settings` are all current, actively maintained releases as of 2026-08-10.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|----------------|
| A1 | The 17-code notasi khusus table (B, M, E, A, D, L, S, C, Q, Y, F, G, V, N, K, I, X) is complete and current | Pitfall 2 / Spike 2 context | Sourced from a third-party mirror (`docs.bions.id`), cross-referenced against a WebSearch summary of the official page's content — not fetched directly from `idx.co.id` this session (it's Cloudflare-gated, as noted). Spike 2's actual execution must fetch the official page directly via the `Fetcher` abstraction and treat this table as a hypothesis to confirm, not a settled fact. |
| A2 | Hetzner CX22 is currently ~€3.99/mo (~$4.35–4.59/mo) | Pitfall 3 | Aggregated from secondary pricing-comparison sites, not Hetzner's own pricing page directly. If wrong, it only affects budget bookkeeping, not the technical decision — D-02 names CX22 as the default fallback regardless of exact price, and it stays well under the $50/mo infra budget at any of the cited figures. |
| A3 | `tenacity`'s `retry_if_result` + `wait_random_exponential` composition is the idiomatic way to encode "retry on `StaleData(retriable=True)`, stop on `retriable=False`" | Pattern 3 | Based on `tenacity`'s documented public API, not verified against a Context7 doc fetch or a runnable test in this session (no Context7 MCP tool was available; CLI fallback (`ctx7`) was not invoked because `tenacity`'s retry-predicate API is stable across major versions and well-documented in training data). Low risk — if the exact predicate composition is wrong, it fails at test time during implementation, not silently. |

## Open Questions

1. **Does the operator's current machine's egress IP actually pass Spike 1?**
   - What we know: `STACK.md`'s original successful test was from "a residential/office IP with a Jakarta Cloudflare edge (`cf-ray: …-CGK`)." D-01 assumes the operator's current machine is similarly situated.
   - What's unclear: Whether the operator's actual current network matches that profile (residential/office, Jakarta-edge routing) — this research session's own sandbox is clearly *not* that profile (confirmed 403 on a plain request, consistent with datacenter-class egress).
   - Recommendation: This is exactly what Spike 1 exists to test empirically — no amount of research substitutes for running it. Flag for the planner: the first executable task in this phase should be running the fetch module against the operator's real machine, not assuming D-01's premise holds.

2. **Does the located notasi khusus page (`/id/perusahaan-tercatat/notasi-khusus`) contain a decodable letter-position mapping, or only prose descriptions per company?**
   - What we know: The URL exists and is Cloudflare-gated (confirmed). Third-party sources describe it as listing companies currently carrying each notation, plus general code meanings.
   - What's unclear: Whether the page's actual HTML structure makes it straightforward to cross-validate the `Remarks` fixed-width string's letter *positions* against known-flagged tickers, or whether it requires additional parsing work to extract a company-to-codes mapping.
   - Recommendation: Treat as part of Spike 2's execution work, not something resolvable by further research — the page must be fetched (via the `Fetcher` abstraction, per Pitfall 2) and its actual structure inspected before the decode approach can be finalized.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|--------------|-----------|---------|----------|
| Python 3.13 / `uv` | All of this phase's code | ✓ | Confirmed via `pyproject.toml` (`requires-python = ">=3.13,<3.14"`) | — |
| `curl_cffi` | ACCESS-01 | Not yet installed | 0.16.0 available on PyPI | None needed — add via `uv add` |
| `tenacity` | ACCESS-02 | Not yet installed | 9.1.4 available on PyPI | None needed — add via `uv add` |
| `playwright` (package only, not browser binaries) | ACCESS-05 (stub only) | Not yet installed | 1.62.0 available on PyPI | Add as optional dependency group; do **not** run `playwright install chromium` this phase (D-05) |
| `pydantic-settings` | OPS-08 | Not yet installed | 2.15.0 available on PyPI | None needed — add via `uv add` |
| `git` CLI | ACCESS-06 (commit pattern) | ✓ | Already used throughout the repo (`scripts/build_ledger.py`) | — |
| `gh` CLI | Referenced in RUNBOOK.md for repo/branch operations | ✓ | Already used in Phase 1 (`RUNBOOK.md` GOV-01/GOV-04 commands) | — |
| Operator's own machine, residential/office network egress | Spike 1 (D-01) | **Unverified from this research session** | — | This is the thing Spike 1 exists to test; this session's own network egress (datacenter-class, confirmed 403) is explicitly *not* a stand-in for it |
| Hetzner Cloud account/VM | D-02 fallback, contingent on Spike 1 failing | Not provisioned | CX22, ~€3.99/mo per live search (verify at provisioning time) | Singapore region available at same tier if the default region scores poorly with Cloudflare (Pitfall 4) |

**Missing dependencies with no fallback:** None — every library named above is a routine `uv add`.

**Missing dependencies with fallback:** Playwright's browser binaries are deliberately not installed this phase (ACCESS-05 stub-only); the fallback is "implement later if Spike 1 fails and the ladder reaches that rung" (D-04/D-05), which is itself the documented fallback, not a gap.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | `pytest` 9.1.1+ (already configured, `testpaths = ["engine/tests"]` in `pyproject.toml`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `uv run pytest engine/tests/test_idx_fetch.py -x` (new test file this phase adds) |
| Full suite command | `uv run pytest -q` (matches CI's `tests` job) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|---------------------|--------------|
| ACCESS-01 | Warmed session + `Referer` produce the expected request shape | unit (mock `curl_cffi.Session`) | `pytest engine/tests/test_idx_fetch.py::test_warm_up_precedes_fetch -x` | ❌ Wave 0 |
| ACCESS-02 | Retry is paced, jittered, and bounded | unit (`tenacity` with a fake clock / attempt counter) | `pytest engine/tests/test_idx_fetch.py::test_retry_bounded -x` | ❌ Wave 0 |
| ACCESS-03 | A saved challenge-page HTML fixture never reaches `json.loads` unguarded | unit (fixture-based, no network) | `pytest engine/tests/test_classify.py::test_challenge_page_classified_not_parsed -x` | ❌ Wave 0 |
| ACCESS-04 | Exhausted retries return `StaleData` naming the feed, never raise | unit | `pytest engine/tests/test_idx_fetch.py::test_exhausted_retries_degrade -x` | ❌ Wave 0 |
| ACCESS-05 | `PlaywrightFetcher.fetch_json` raises `NotImplementedError` with a clear message | unit | `pytest engine/tests/test_idx_fetch.py::test_playwright_stub_not_implemented -x` | ❌ Wave 0 |
| ACCESS-06 | Manual-entry script validates input via Pydantic and appends + commits | integration (uses the existing `scratch_repo` git fixture from `engine/tests/conftest.py`) | `pytest engine/tests/test_manual_disclosure_entry.py -x` | ❌ Wave 0 |
| OPS-08 | `.env` loads into typed settings; a missing required var fails loudly at startup, not at first use | unit | `pytest engine/tests/test_settings.py::test_missing_env_var_fails_fast -x` | ❌ Wave 0 |
| Spike 1 pass/fail | One paced session against the actual candidate host completes without persistent challenge | manual-only, single execution (not a repeatable automated test by nature — see D-03) | N/A — operator runs the fetch module live and records the outcome in `STATE.md`/`RUNBOOK.md` | — |
| Spike 2 pass/fail | `Remarks` decode agrees with the notasi khusus page for a dozen known-flagged tickers | manual-only, single execution, same reasoning as Spike 1 | N/A — operator runs the decode against fetched live data and records agreement/disagreement | — |

### Sampling Rate

- **Per task commit:** `uv run pytest engine/tests/test_idx_fetch.py engine/tests/test_classify.py -x` (fast, no network, fixture-based)
- **Per wave merge:** `uv run pytest -q` (matches CI's `tests` job exactly)
- **Phase gate:** Full suite green before `/gsd-verify-work`, **plus** both spikes' pass/fail verdicts recorded in `STATE.md`/`RUNBOOK.md` — the spikes themselves are not pytest-automatable (they require live network access to a Cloudflare-gated host and, for Spike 1, a specific egress-IP condition that CI runners cannot reproduce), so they are the one part of this phase's verification that stays manual by design.

### Wave 0 Gaps

- [ ] `engine/tests/test_idx_fetch.py` — covers ACCESS-01, ACCESS-02, ACCESS-04, ACCESS-05
- [ ] `engine/tests/test_classify.py` — covers ACCESS-03; needs two fixture files (a saved real `GetStockSummary` JSON response, a saved Cloudflare challenge-page HTML body) — capture these live during Spike 1 execution rather than fabricating them, so the fixture matches what production actually returns
- [ ] `engine/tests/test_manual_disclosure_entry.py` — covers ACCESS-06; can reuse the existing `scratch_repo`/`scratch_remote` fixtures from `engine/tests/conftest.py` directly, no new fixture infrastructure needed
- [ ] `engine/tests/test_settings.py` — covers OPS-08
- [ ] Framework install: none — `pytest` is already configured and working (Phase 1's CI `tests` job runs it)

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|----------------|---------|---------------------|
| V2 Authentication | No | This phase introduces no user-facing authentication surface — IDX/KSEI endpoints require no credentials (D-06 confirms this explicitly) |
| V3 Session Management | Marginal | The `curl_cffi` warm-up session (`__cf_bm`/`_cfuvid` cookies, 30-min TTL) is a *scraping* session, not an application session — no ASVS session-management control applies in the traditional sense, but the session object should not be logged (cookies are effectively bearer tokens against Cloudflare's bot score) |
| V4 Access Control | No | Single-user system, no multi-party access surface introduced this phase |
| V5 Input Validation | Yes | The manual-entry CLI script (ACCESS-06) is the one place this phase accepts operator input; validate via the `ManualDisclosureEntry` Pydantic model (`extra="forbid"`), matching the project's existing pattern in `engine/schema/position.py` and `prediction.py` |
| V6 Cryptography | No | No encryption-at-rest is introduced this phase — D-06 explicitly rejects age/sops for now; secrets live in plaintext `.env` with 600 permissions, which is a documented, accepted risk (see Known Threat Patterns below), not a gap this phase needs to close |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-------------------------|
| Plaintext `.env` readable by any process running as the same OS user | Information Disclosure | 600 permissions (D-06) is the accepted mitigation for a single-user host; this is a deliberate, documented risk acceptance, not an oversight — do not "fix" it with age/sops in this phase without a new operator decision, since D-06 explicitly locked this |
| Secret committed accidentally to git despite `.gitignore` | Information Disclosure | Already covered by Phase 1's GOV-03 (gitleaks, full-history scan on every push) — this phase adds no *new* secret-scanning surface, but any new `.env.example`-style template file this phase creates must contain only placeholder values, never a real key, or it will (correctly) trip gitleaks |
| SSH access to the eventual Hetzner VM (if D-02's fallback is provisioned) | Elevation of Privilege / Spoofing | Standard SSH key-based auth, no password auth — not explicitly locked by CONTEXT.md's decisions but is the uncontroversial default; flag for the planner as a task if/when the VM is actually provisioned (contingent on Spike 1 failing) |
| Cloudflare misidentifying the fetch traffic as malicious and escalating the IP's reputation score over time | Denial of Service (against the system's own future access) | This is precisely what D-03 reclassifies as a post-launch operational concern rather than a phase gate — the mitigation is operational (accept `STALE_DATA` days, alert, manual re-run) rather than a security control to build now |

## Sources

### Primary (HIGH confidence — verified live in this session, 2026-08-10)
- `curl https://www.idx.co.id/en` — `403`, confirming the Cloudflare gate is still active five days after `STACK.md`'s original finding
- `curl https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus` — `403`, confirming Spike 2's cross-validation target is behind the same gate (new finding — this URL was not previously located)
- PyPI JSON API — `curl_cffi` 0.16.0, `tenacity` 9.1.4, `playwright` 1.62.0, `pydantic-settings` 2.15.0, all fetched directly
- Direct `Read` of `engine/schema/position.py`, `engine/schema/prediction.py`, `engine/journal/frontmatter_io.py`, `scripts/build_ledger.py`, `scripts/lookup_ref_price.py`, `engine/tests/conftest.py`, `.github/workflows/ci.yml`, `RUNBOOK.md`, `.gitignore`, `pyproject.toml` — all read directly from the repository this session

### Secondary (MEDIUM confidence)
- WebSearch: Hetzner CX22 current pricing (aggregated from Better Stack, VPSforDev, ComparEdge — not Hetzner's own pricing page directly)
- WebSearch: Hetzner Cloud region list confirming a Singapore region exists alongside Germany/Finland/USA
- WebSearch + WebFetch (`docs.bions.id`): the 17-letter notasi khusus code table — third-party mirror, not the official IDX page itself (which is Cloudflare-gated and was not fetched this session)

### Tertiary (LOW confidence, carried forward from prior research, not re-verified this session)
- `STACK.md`/`CLAUDE.md`'s claim that Hetzner's default region has a "Jakarta-edge-ish" Cloudflare routing profile comparable to the residential test — not independently re-verified

### Inherited from prior research (already HIGH confidence, cross-checked not re-derived)
- `.planning/research/STACK.md` §3.1, §4, §6 — IDX access recipe, rate ceiling, hosting economics
- `.planning/research/SUMMARY.md` Part 5 — Spike 1/2/3 pass/fail criteria (Spike 3 is out of this phase's scope, Phase 9)
- `.planning/research/PITFALLS.md` Pitfall 13 — free-tier data source decay
- `CLAUDE.md` §3.1, §3.6 — same access recipe as distilled into project instructions

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — every library version re-verified live against PyPI this session, all current
- Architecture: HIGH — patterns follow the project's own existing conventions (`Protocol`/dataclass results, Pydantic `extra="forbid"` models, `git()` subprocess helper), directly observed in the repo, not invented
- Pitfalls: MEDIUM-HIGH — the access-layer pitfalls (content-type check, single-session criterion) are HIGH confidence (directly sourced/re-verified); the notasi khusus decode table (A1) is MEDIUM (third-party source, not yet fetched from the official gated page)

**Research date:** 2026-08-10
**Valid until:** ~7 days for the Cloudflare-gate-still-active finding and library versions (fast-moving adversarial surface + routine patch cadence); ~30 days for the architectural patterns and hosting economics (stable unless Hetzner or Cloudflare change behavior again)
