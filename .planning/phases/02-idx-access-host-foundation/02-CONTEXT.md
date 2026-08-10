# Phase 2: IDX Access & Host Foundation - Context

**Gathered:** 2026-08-10
**Status:** Ready for planning

<domain>
## Phase Boundary

Prove IDX data is reachable at backfill pace from wherever this system will actually run, make the hosting decision on evidence rather than assumption, and give every access failure mode a named degraded state instead of a crash. Two named spikes gate this phase and the rest of the data plane: Spike 1 (egress-IP/Cloudflare durability) and Spike 2 (`Remarks` field decode). Both already have written pass/fail criteria in `.planning/research/SUMMARY.md` Part 5 — this discussion does not change those criteria, it decides how the operator wants to execute against them.

</domain>

<decisions>
## Implementation Decisions

### Spike 1 execution

- **D-01:** Run Spike 1 first from the operator's own current machine/network (residential/office IP), not a rented VM. This is the free, fast smoke test — if it fails even here, no other host will do materially better without the friendlier-ASN escalation.
- **D-02:** If a VM later turns out to be needed, try the cheap default first — Hetzner CX22 (~$5/mo), as named in `STACK.md` §4, rather than immediately paying more for a Southeast-Asia-region host (Vultr Jakarta, DigitalOcean Singapore). If Cloudflare scores the Hetzner IP poorly, that result itself justifies moving to a closer region next — it isn't a wasted step.
- **D-03:** Spike 1's pass/fail verdict is decided from a **single clean paced session**, not the "repeated across multiple sessions over several days" bar `SUMMARY.md` Part 5 originally specified. If one paced run completes without the Cloudflare challenge becoming persistent, treat that as a pass and move on. Any later reputation degradation (e.g. the IP starts getting challenged more after weeks of daily production use) is handled as an **operational issue post-launch** — a `STALE_DATA` day, an alert, a manual re-run — not as a phase-blocking gate re-opened retroactively. **This is a deliberate deviation from the research document's stated criterion; downstream planning and verification should treat "one clean session" as satisfying Spike 1, not flag it as an incomplete test.**

### Fallback ladder

- **D-04:** If the single-session Spike 1 run fails (persistent challenge, not a transient one), work the fallback ladder from `SUMMARY.md` Part 5 in order: (a) friendlier-ASN VM → (b) Playwright headless Chromium → (c) accept the degradation and go yfinance-only for price data. Don't skip rungs — `value`, `frequency`, foreign flow, and flags are worth preserving as long as reasonably possible, per `CLAUDE.md`'s explicit statement that yfinance can't compute `adtv20_idr` or detect rights issues.
- **D-05:** The Playwright fallback interface stays **wired but unimplemented** in this phase, exactly as the roadmap's ACCESS-05 success criterion states. Build the actual browser-automation code only if Spike 1 genuinely fails and the ladder is actually walked to that rung — don't pre-build it speculatively even though the single-session approach (D-03) carries somewhat more risk of an inconclusive first result.

### Secrets storage

- **D-06:** VM SSH access and any future `.env` values live in a plain `.env` file with restrictive (600) permissions on the host, gitignored — matching the pattern already established in the repo (`.env`, `.env.*`, `secrets/` are already in `.gitignore` from Phase 1). No encryption-at-rest tooling (age/sops) and no OS-keychain-only approach for now. IDX and KSEI endpoints themselves require no credentials, so the actual secret surface this phase introduces is small (mainly SSH access to whatever host is provisioned).

### Disclosure-feed manual entry (ACCESS-06)

- **D-07:** The manual-entry path is a **CLI prompt** — a script that asks the operator a handful of questions (ticker, date, title, announcement type, URL if any) when the automated disclosure feed is blocked, and appends a structured record. It should commit the result directly, consistent with the project's git-native, low-friction style. Not a hand-edited markdown/YAML template, and not routed through ad-hoc chat with Claude — a dedicated script.

### Claude's Discretion

- Exact CLI prompt wording/field order for the manual-entry script.
- Exact retry/backoff parameters within the bounds `ACCESS-02` already specifies (paced, jittered, bounded).
- Where within `engine/ingest/` the fetch abstraction and Playwright stub interface live.
- Whether the Spike 1 local-machine test script is a throwaway (like `scripts/lookup_ref_price.py` in Phase 1) or a reusable module — planner's call based on whether it's later reused as the actual paced fetcher.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### IDX access recipe and rate ceiling
- `.planning/research/STACK.md` §3.1 — "IDX official JSON endpoints — PRIMARY source, Cloudflare-gated," including "The working recipe" and "The rate ceiling — plan for it"
- `CLAUDE.md` §3.1 — same recipe as distilled into project instructions; the working curl_cffi recipe, rate ceiling, egress-IP note

### Spike criteria (authoritative, do not rewrite without operator sign-off)
- `.planning/research/SUMMARY.md` Part 5 — "Spikes That Must Happen Before Committing." Spike 1 and Spike 2 pass/fail criteria and fallback ladders are defined here. D-03 in this file records the one deliberate deviation (single-session vs. multi-day) for Spike 1's execution, not its underlying criterion text.

### Hosting options and cost
- `CLAUDE.md` §4 ("Database — plain Postgres, not TimescaleDB") and §6 ("Compute hosting") for the VM-vs-managed tradeoffs and the $5/mo Hetzner CX22 figure referenced in D-02
- `.planning/research/STACK.md` §4 — same content, primary source

### Free-tier limits and degradation behavior
- `CLAUDE.md` §3.6 — "Free-tier limits at a glance — and what breaks when you hit them," specifically the IDX `/primary/` endpoints row (Cloudflare JS challenge behavior, the canonical `JSONDecodeError` symptom to catch explicitly)
- `.planning/research/PITFALLS.md` Pitfall 13 — "Free-tier data source decay — Yahoo blocking and IDX site changes"

### Secrets and account security
- `RUNBOOK.md` "Account security" section — 2FA note, secrets-outside-version-control posture already established in Phase 1
- `.gitignore` — `.env`, `.env.*`, `secrets/` already present (Phase 1, plan 01-01)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/ingest/` — already scaffolded (currently just `.gitkeep`), per blueprint §4 layout from Phase 1. This is where the IDX fetch abstraction and Playwright stub interface belong.
- `.gitignore` — `.env`, `.env.*`, `secrets/` already excluded, so D-06's plain-.env approach needs no new gitignore work.
- `scripts/hooks/`, `scripts/build_ledger.py`, `scripts/lookup_ref_price.py` — establish the project's existing pattern for small, single-purpose operator-facing scripts (Phase 1 precedent for what a "throwaway but tested" script looks like).

### Established Patterns
- `tenacity` is named in the stack as the retry/backoff library for IDX fetches (`CLAUDE.md` Supporting Libraries table) but is not yet in `pyproject.toml` — Phase 2 is where it gets added.
- `curl_cffi` is likewise named but not yet a dependency — same.
- Pydantic v2 + strict mypy is the established typing discipline from Phase 1; the fetch abstraction and any new schemas (e.g. a manual disclosure-entry record) should follow the same discriminated-union / `extra="forbid"` patterns used in `engine/schema/position.py` and `watchlist.py` where applicable.

### Integration Points
- Whatever `STALE_DATA` degradation mechanism gets built here is what Phase 3's market-data ETL will call into — the abstraction needs to be usable, not just present.
- The manual-entry CLI script's output format needs to be compatible with whatever `announcements` storage Phase 3 builds (not yet designed) — flag this as a forward-looking constraint for the planner, not something to resolve now.

</code_context>

<specifics>
## Specific Ideas

No specific UI/format examples were given beyond the CLI-prompt preference for manual entry (D-07) — open to standard approaches for the actual field list and prompt flow.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. No todos existed to cross-reference.

</deferred>

---

*Phase: 02-idx-access-host-foundation*
*Context gathered: 2026-08-10*
