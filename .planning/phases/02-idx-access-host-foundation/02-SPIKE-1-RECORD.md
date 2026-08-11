# Spike 1 — Egress-IP / Cloudflare durability

**Run date:** 2026-08-11
**Host / egress label:** operator-macbook-home (operator's own MacBook, Darwin, on their home
network — residential, not datacenter)
**Requests attempted:** 1250   **Pass bar:** one clean paced session (D-03, deliberate deviation
from .planning/research/SUMMARY.md Part 5's multi-day wording — see 02-RESEARCH.md Pitfall 1)

VERDICT: PASS

## Evidence

| Metric | Value |
|---|---|
| total | 1250 |
| ok | 1250 |
| challenge | 0 |
| hard_block | 0 |
| http_error | 0 |
| exhausted | 0 |
| longest_consecutive_failure_streak | 0 |
| cf-ray edge(s) observed | CGK (Jakarta — matches the reference profile CLAUDE.md 3.1 cites) |

Per-request log: `spike1-log.jsonl` (1251 rows: 1250 per-request rows + 1 summary row).
Captured fixtures: `engine/tests/fixtures/idx_stock_summary_sample.json` yes,
`engine/tests/fixtures/idx_challenge_page.html` no.

A preliminary 10-request smoke test (`--requests 10`, logged separately, not the official
1250-request evidence above) also passed cleanly before the full run was started, per the
checkpoint's step 2.

## Hosting decision

The operator's own machine (operator-macbook-home) is the candidate production host for the IDX
scraper. No VM is provisioned. D-02's Hetzner CX22 fallback remains unspent — the single clean
1250/1250 session gives no reason to walk the fallback ladder (D-04) at all.

## What this does and does not settle

- Settles: Phase 3's backfill design may assume paced `curl_cffi` access from
  operator-macbook-home works at 1250-request scale. All 1250 requests resolved to `ok` with a
  Jakarta (`CGK`) Cloudflare edge and zero challenge/block outcomes.
- Does not settle: long-horizon reputation decay. Per D-03 that is a post-launch OPERATIONAL
  concern — a STALE_DATA day, an alert, a manual re-run — not a phase gate to be reopened.
- Does not settle: whether a *different* host would pass. Re-running from a new host requires a
  new `IDX_EGRESS_LABEL` and a new row in this record.
- Does not settle: challenge-page classification against a real captured body — this run never
  produced one. `engine/tests/fixtures/idx_challenge_page.html` was never captured, and the
  fidelity tests over it (`test_real_challenge_page_classifies_as_challenge`,
  `test_challenge_fixture_carries_no_cloudflare_tokens`) skip rather than fail for exactly this
  reason. A clean pass may never produce a challenge page, and that is itself a result, not a gap
  to fabricate.

## If this later degrades

Re-run `uv run python scripts/spike_idx_access.py --requests 250` and append a dated row to the
Evidence table. If the verdict flips to FAIL in production, walk D-04's ladder from rung (a);
re-check Hetzner's live price at hetzner.com/cloud rather than trusting any cached figure
(02-RESEARCH.md Pitfall 3), and try Hetzner's Singapore region before changing vendor (Pitfall 4).
