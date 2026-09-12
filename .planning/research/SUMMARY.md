# Project Research Summary

**Project:** VINN v2.0 — Cloud, Technical Depth & Idea Generation
**Domain:** Subsequent-milestone integration against a shipped, single-user IDX equity-research system (VINN v1.0) — cloud migration of two MCP servers + managed Postgres, a remote-git CAS redesign, a four-tier deterministic technical-analysis engine, a universe screener, a no-ground-truth reflection agent, mobile OAuth delivery, and removal of three risk checks.
**Researched:** 2026-09-12
**Confidence:** MEDIUM-HIGH overall. HIGH wherever grounded in VINN's own code/build history (the split-brain analysis, the concentration-cap blast radius, library maintenance-status checks). MEDIUM on Neon/Cloud Run operational specifics. LOW-MEDIUM, explicitly, on GitHub GraphQL CAS behavior under concurrent/ambiguous-outcome writers — no production prior art exists for this design, and none was found by this research either.

## Executive Summary

VINN v2.0 is not a new product — it is seven feature groups bolted onto a system that already works, several of which directly test the one property that made v1.0 trustworthy: that every write has exactly one authoritative home and every claim is falsifiable. Three of the seven are genuinely large builds (Cloud Run + Neon migration with a resurrected GraphQL CAS, a four-tier deterministic TA engine, and a 963-ticker weekly screener); the other four (mobile delivery, weekly digest, reflection agent, concentration-cap removal) are smaller but each cuts against the project's stated behavioral premise — **the system's job is to stay silent** — in ways that must be designed against explicitly, not assumed to resolve themselves.

The recommended approach, converging across all four research files: (1) treat the CAS redesign as a standalone spike with a named fallback, gating nothing else and gated by nothing else, because it is the one component with no engineering precedent and a real risk of silent data corruption if built casually; (2) build the TA engine tier-by-tier reusing VINN's existing pivot infrastructure, with a `confirmed_date` column and walk-forward (not snapshot-only) golden tests decided before Tier 1 ships, because the natural implementation path silently leaks future information into "current" evidence; (3) treat the screener's `nothing_qualified` circuit breaker as the feature's primary acceptance criterion, not a safety net, with a two-gate (rank AND absolute floor) design that structurally prevents a top-3-of-963 result from always existing; and (4) do not let any of the four smaller features quietly add friction-reducing convenience (a proactive mobile push, a looser lessons-file claim, a rendering gap left over from cap removal) that increases action frequency, because that is this project's named primary failure mode.

Two hard numbers, verified directly against the running system rather than assumed, materially change the sizing story both PROJECT.md and CLAUDE.md carried forward stale: the live Postgres database is **26 MB**, not the ~135 MB/1.1M-row figure both documents state (that figure was always a full-963-ticker-universe projection that was never realized, because `universe/tracked.yml` tracks 7 tickers). This means Neon Free's 0.5 GB ceiling is not the constraint for existing data — it's used at roughly 5% of capacity — and the cloud migration itself is not storage-gated. The only thing that changes this picture is the screener's universe-wide computation, which a naive extrapolation puts at 1.5–2 GB+, comfortably exceeding Neon Free by 3–4x. At Neon Launch's $0.35/GB-month, that is roughly $1/month — trivially inside the $50 budget — so this is a deliberate scope/cost design choice for the roadmap to make explicitly (transient compute vs. minimal persistence vs. pay), not a blocker.

## Key Findings

### Recommended Stack

STACK.md's single most load-bearing correction is architectural, not a library pick: Cloud Run's own "deploy a remote MCP server" tutorial defaults to IAM-gated (`--no-allow-unauthenticated`) ingress, which is the *wrong* shape for this project — Claude's mobile/desktop custom connectors have no GCP identity and cannot satisfy an IAM check. The correct pattern is `--allow-unauthenticated` at Cloud Run's ingress layer with FastMCP's own `GitHubProvider` (an `OAuthProxy` pre-configured for GitHub, since GitHub doesn't support Dynamic Client Registration) as the sole application-layer gate. This must be validated with a throwaway deploy as the literal first task of the cloud phase.

**Core technologies:**
- `fastmcp>=4.0.3` (up from 3.4.5) — stateless-session primitives fit the new no-local-disk Cloud Run design; auth-provider classes survive the 3→4 bump per multiple sources, but smoke-test before relying on it
- `GitHubProvider` (FastMCP OAuth) — free, already-adopted identity (the repo IS the state; the operator already has a GitHub account), no per-MAU billing, versus WorkOS/Descope which solve a multi-tenant problem this single-operator system doesn't have
- Neon Postgres (Free → Launch PAYG) — free tier doubled its compute allowance (50→100 CU-h) since v1.0's research; realistic paid-tier cost if it binds is $1–6/month, not a budget concern
- Raw `httpx` against GitHub's GraphQL API for `createCommitOnBranch` — no mainstream Python GitHub client (PyGithub, github3.py) wraps GraphQL mutations, and one mutation doesn't justify a new dependency
- `trendln` (S/R reference, MIT, actively released April 2026) and `smartmoneyconcepts` (BOS/CHoCH reference, MIT, commits through April 2026) — **dev-time cross-validation references only, never runtime dependencies** of `engine/compute`/`engine/ta`; both fail this project's own `ENGINE_VER`/golden-file discipline because they're externally versioned pre-1.0 packages
- ntfy hosted (`ntfy.sh`) as primary push, Telegram bot as fallback — both free; ntfy's iOS delivery mechanism could not be independently confirmed this session (source blocked fetch) and is flagged as the first thing to validate with a real test notification

**Explicitly rejected:** `PatternPy`/`chart_patterns` (both dead since 2024, no commits in 2+ years, no clear license), `min-instances≥1` on Cloud Run (~$50/month alone, the entire budget), IAM-gated Cloud Run ingress, `StaticTokenVerifier` for the newly-public servers, APNs direct integration.

### Expected Features

**Must have (table stakes, given the surrounding capability already exists):**
- Weekly digest as a zero-token, pure-compute-plane aggregation (identical discipline to the existing quiet-day daily brief) — an LLM narrative pass is not justified by anything in this feature and would be scope creep
- Screener output landing only in `watchlist/` with a schema-enforced `disposition: candidate_for_research` field — never `positions/`, never a rating, reusing the A-tier evidence-only contract exactly
- IDX-specific screener pre-filters (liquidity floor on `adtv20_idr`, board/UMA/suspension exclusion, minimum trading history, data-completeness gate) applied as a hard pre-filter *before* ranking, not a post-hoc quality check
- Mobile pull/push as a transport change over already-designed v1.0 delivery content (INT-01 Q&A, DELIV-01/04 quiet/action-day bodies) — not a redesign

**Should have (differentiators):**
- The four-tier TA engine (market structure/BOS-CHoCH, S/R zones, breakout quality, 13 chart patterns, RSI/MACD divergence over real pivots, failed-breakout detection, momentum/structure conflicts, multi-timeframe alignment, setup synthesis) — the largest single build in v2.0, and genuinely differentiating because no monitoring-only competitor does deterministic idea generation this way
- The reflection agent producing `policy/lessons.md` from thesis diffs/override log/R3 artifacts, scoped to process-conformance only ("did the reasoning follow the rules") — no surveyed system (Fatebook, Metaculus, trading-journal templates) formalizes this before graded outcomes exist

**Defer / descope candidates (flagged explicitly by FEATURES.md, not a general recommendation to cut):**
- **Cup and Handle** — "the weakest-founded pattern in the entire list for deterministic detection"; the U-vs-V-shape test has no agreed objective definition anywhere in the surveyed literature. Recommend shipping last with the lowest confidence ceiling of the pattern family, or descoping outright.
- **The single composite technical evidence score** — ship only if a defensible, documented weighting exists; otherwise expose the decomposed sub-scores only. An undocumented weighting is exactly the "Technical score = 87/100" the operator's own brief preemptively rejects.

### Architecture Approach

The house style — pure compute functions with a thin Postgres shell, one version stamp per compute family, golden/replay-tested — extends cleanly to `engine/ta/*` (a new sibling package to `engine/compute`/`engine/risk`, one small module per tier, strict one-directional Tier-N-imports-Tier-<N dependency, its own `TA_ENGINE_VER`). Every TA output materializes once (daily for the ~6-10 dispatched tickers, weekly for the full universe) into typed Postgres tables — never computed at MCP-tool-call time — because the same `get_technical_setup` read path must serve both the daily A2 caller and the weekly screener without two divergent performance profiles.

**Major components:**
1. `engine/ta/{timeframe,structure,levels,breakouts,patterns,confirmation,setups}.py` — the four-tier TA stack, reusing VINN's existing `pivot_high`/`pivot_low` (Williams fractals, k=2) as the single shared foundation across structure, levels, patterns, and divergence
2. `engine/journal/backend.py` — a `JournalBackend` Protocol with `LocalCloneBackend` (Mac) and `GraphQLBackend` (Cloud Run) implementations, replacing `engine/journal/cas.py`'s current filesystem-only assumptions
3. `engine/screener/rank.py` + `scripts/screener.py` — a new sibling entry point (not a mode flag on `daily_engine.py`), deterministic zero-token universe ranking feeding a ≤3-name shortlist through a new dispatch-plan shape (a screener candidate has no `TriggerRow`)
4. `mcp_servers/idx_data/tools/technical.py` — two new bundled tools (`get_technical_setup`, `get_technical_levels`), matching the existing `get_indicators` bundling precedent rather than one raw tool per tier

### Critical Pitfalls

1. **The split-brain / journal-write problem (the single highest-priority finding of this research round).** ARCHITECTURE.md proved by direct code reading that `scripts/daily_engine.py`'s `_commit_brief`/`_persist_run_log`/`_write_graded` never call `engine.journal.cas.write_with_cas` — they only take the advisory `flock`, which protects nothing once a remote Cloud Run GraphQL writer exists against the same `origin/main` ref with no shared primitive. PITFALLS.md independently rates the GraphQL CAS redesign the highest-risk item in the milestone: the dangerous case isn't two writers racing (the CAS handles that by design) — it's **a single writer whose own request outcome is unknown** after a dropped connection, where a naive retry looks identical to a real conflict. Avoid by: treating the CAS spike as the literal first task of the cloud phase, non-parallelizable, with success defined as "a deliberately injected lost-response scenario resolves correctly, verified by re-reading real git history" — not "a commit lands"; embedding a caller-generated idempotency token in every commit message; batching every multi-file logical transaction into one GraphQL call; and bringing `daily_engine.py`/`record_override.py` onto the *same* `JournalBackend` discipline (a `LocalCloneBackend` that fetches and fast-forward-checks against `origin/main` before every commit) before Cloud Run's `idx-journal` is pointed at the production repo. **Name the fallback in advance:** if the spike fails, keep `idx-journal`'s write path local (Mac retains the clone + flock) and move only reads + `idx-data` to Cloud Run.

2. **Pivot confirmation lag leaks future information into "current" structure claims (repainting).** A Williams fractal at k=2 isn't knowable until 2 bars after it forms; every downstream TA layer (structure, BOS/CHoCH, patterns, divergence, multi-timeframe alignment) inherits this lag, and it is easy to treat a pivot as known at its formation date rather than its confirmation date. The bug produces plausible, well-formatted output every time — there is no error, no null. Avoid by storing both `formation_date` and `confirmed_date` and keying every "what did we know as-of-today" consumer off the latter; and by writing golden tests that *walk forward* through a historical window using only data through each date, not a static snapshot — a meaningfully harder and more valuable test than the TA request's own testing section asks for.

3. **Golden/snapshot tests prove determinism, not correctness — and pattern/confidence scores have no external oracle.** Unlike the CA replay test (IDX's own published theoretical price is ground truth) or indicator golden files (a known formula is ground truth), "is this really a double bottom" has no equivalent. A subtly miscalibrated detector will pass its own golden tests forever, and thresholds tuned against VINN's existing 3-name book are classic small-sample overfitting that the very same golden tests, tautologically, cannot catch. Avoid by building the negative-case/synthetic-fixture suite (hand-constructed series with a known right answer) rather than only real tickers, freezing thresholds *before* looking at screener-wide output, and tracking a pattern-firing-rate metric from week one — a pattern firing on >10-15% of ticker-days is itself evidence the threshold is wrong.

4. **The screener is a 963-ticker multiple-comparisons machine wired directly into a system whose job is to stay silent.** Even a well-calibrated 2% per-ticker false-positive rate produces ~19 spurious "qualifying" candidates a week from arithmetic alone, and the single most likely failure mode — "the template always fills" — is exactly the pattern this project's own decision record already names. The fix, converging across FEATURES/ARCHITECTURE/PITFALLS: the shortlist requires *both* a rank cutoff (top 3) *and* an absolute, pre-declared score floor cleared before tuning, instrumented and reported from run 1 the same way TRIG-06 tracks quiet-day rate — and any threshold change after seeing how many candidates fire must go through the same `ENGINE_VER`-bump discipline as an indicator change, not a silent backdoor retune.

5. **Concentration-cap removal has a concrete, enumerated blast radius larger than the deleted functions.** ARCHITECTURE.md maps it to 3 risk-check functions, 2 schema modules, 1 whole retiring module (`grandfather.py`), 2 policy files, and 6+ test files. PITFALLS.md adds the sharper point: the 68.25% quiet-day rate Phase 10 formally signed off on **was measured with these checks still in the loop** — removing them changes the historical risk-engine output the sign-off describes, so the number needs re-measurement or an explicit dated annotation, not silent staleness. Brief-rendering paths, test files (archive, don't delete — preserve the audit trail per the project's own core value), and `policy/IPS.md` must all update in the same change as the code removal, not as follow-up work.

## Implications for Roadmap

### Phase 1: Cloud foundation — sizing, and the CAS spike (gates the write-path track only)
**Rationale:** Everything cloud-related depends on knowing whether Neon fits and whether the GraphQL CAS design is viable at all; the CAS spike has no production prior art and must be proven or explicitly abandoned before anything is built on top of it.
**Delivers:** Neon provisioning sized against the verified 26 MB baseline (not the stale 135 MB figure) plus an explicit, budgeted decision on the screener's universe-wide storage approach (transient compute / minimal persistence / pay ~$1/mo for Launch); a standalone, isolated GraphQL CAS spike against a throwaway scratch repo proving (or disproving) that a deliberately injected lost-response scenario resolves correctly.
**Avoids:** Pitfall 4 (CAS ambiguous-outcome retries), and the Neon-sizing pitfall (measure before committing to a tier).

### Phase 2: idx-data to Cloud Run (read-only, ships before idx-journal)
**Rationale:** Matches v1.0's own precedent — de-risk the deployment story on a server where a bug cannot corrupt state, before wiring the write-capable server.
**Delivers:** Streamable-HTTP `idx-data`, `--allow-unauthenticated` ingress + `GitHubProvider` OAuth as the actual gate (validated via throwaway deploy first), min-instances=0.
**Uses:** STACK.md §1 (FastMCP 4.0.3, GitHubProvider); Architecture Pattern 2 (materialize once, serve many).

### Phase 3: Split-brain fix on the Mac (must land before idx-journal's production cutover)
**Rationale:** This is not optional hardening — it's the prerequisite that makes Phase 4 safe to ship at all, per the linked ARCHITECTURE/PITFALLS finding above.
**Delivers:** `engine/journal/backend.py`'s `JournalBackend` Protocol; `daily_engine.py`'s `_commit_brief`/`_persist_run_log`/`_write_graded` and `record_override.py` moved onto `LocalCloneBackend` with a fetch-and-fast-forward-check before every commit.
**Addresses:** Critical Pitfall 1.

### Phase 4: idx-journal to Cloud Run via GraphQLBackend (depends on Phase 1's spike succeeding)
**Rationale:** Only proceed if Phase 1's spike passed; otherwise execute the named fallback (write path stays local).
**Delivers:** The four `idx-journal` write tools refactored from mutate-then-commit to render-then-commit; idempotency tokens in every commit message; batched multi-file transactions; rate-limit-aware backoff.
**Implements:** ARCHITECTURE Pattern 4.

### Phase 5: Concentration-cap removal (parallel with cloud track, zero cross-dependency)
**Rationale:** Independent of everything cloud/TA-related; can run in parallel to keep the milestone moving.
**Delivers:** Three risk checks and their grandfathering machinery retired, with the calibration re-measurement, defensive-rendering audit, and `policy/IPS.md` rewrite landing in the *same* change as the code removal — not staged after.
**Avoids:** Critical Pitfall 5.

### Phase 6: Reflection/lessons agent (parallel, zero cross-dependency)
**Rationale:** Works purely off git history — no DB, TA, or cloud dependency at all; lowest-risk large-ish feature in the milestone.
**Delivers:** `policy/lessons.md`, scoped to process-conformance claims only, with an `UNCALIBRATED`-style banner naming the actual graded-prediction count (currently 0) and a CI-checkable ban on probability/hit-rate language.
**Avoids:** Pitfall 10 (fluent lessons with no outcome grounding).

### Phase 7: TA engine, Tiers 1-4 (depends only on Neon schema from Phase 1)
**Rationale:** The largest build in the milestone; sequence structure → levels → breakouts → patterns → confirmation → setups strictly, since Tier 4 composes all prior tiers by construction.
**Delivers:** `engine/ta/*`, new typed Postgres tables, `TA_ENGINE_VER`, the `confirmed_date` pivot column and walk-forward golden-test harness decided *before* Tier 1 ships (not retrofitted), synthetic positive/negative fixtures per pattern family, a live pattern-firing-rate metric.
**Avoids:** Critical Pitfalls 2 and 3.

### Phase 8: A2 integration (depends on Phase 7)
**Rationale:** Validate the TA engine against real daily use before the screener (a much larger consumer) depends on it.
**Delivers:** `get_technical_setup`/`get_technical_levels` MCP tools; citation-resolution CI check extended to every new evidence type (numeric equality, not just presence); length/hedge-language caps on A2's now-much-richer evidence surface.
**Avoids:** Pitfall 7 (richer evidence → more confident-sounding, not more correct, prose).

### Phase 9: Mobile/push delivery (depends on Phases 1-4's cloud track)
**Rationale:** Infrastructure-heavy, design-light — v1.0 already solved the delivery *content* problem; this is transport relocation.
**Delivers:** OAuth connector wiring split read-only/read-write at the server level; a real ntfy test notification (or Telegram fallback) validated before depending on it; an explicit, reviewed OAuth-scope allowlist analogous to the existing repo-visibility CI gate.
**Avoids:** Pitfall 12 (mobile convenience reactivating attention-driven trading; the new public attack surface).

### Phase 10: Weekly digest and screener (depends on Phase 7 fully; largest unmeasured unknown in the milestone)
**Rationale:** Sequence the digest (near-zero risk, pure aggregation) ahead of the screener (highest behavioral-premise risk); the screener additionally needs an explicit cost-measurement spike (time the per-ticker compute loop over even 100 of the 963 tickers) before committing to a weekly cadence design.
**Delivers:** Zero-token weekly digest; universe-wide daily OHLCV/flow ETL (request cost stays flat — one `GetStockSummary` call covers the whole universe — only per-ticker *compute* scales); `engine/screener/rank.py` + `policy/screener.md` with the two-gate (rank AND floor) design; `nothing_qualified` instrumented as a first-class metric from run 1; a new `add_watchlist_entry` existence-based write tool; screener-sourced candidates routed through the *same* minimum-holding-period/turnover machinery as watchlist-sourced ones.
**Addresses:** FEATURES.md §1 (screener funnel), Critical Pitfall 4.

### Phase Ordering Rationale

- The CAS spike is placed first and treated as non-parallelizable because it is the one component with no engineering precedent (LOW-MEDIUM confidence, explicitly) and the highest cost-of-being-wrong (silent data corruption in the one system whose entire value proposition is "never lose a thesis").
- The Mac split-brain fix is sequenced *before* the cloud journal cutover, not after, because it is the prerequisite that makes the cutover safe — building the cloud side first and fixing the Mac side "later" is exactly the ordering that would let the bug ship to production.
- TA engine precedes both A2 integration and the screener because both are consumers of it; the screener specifically is sequenced last because it is simultaneously the largest unmeasured compute cost (963x the per-ticker loop) and the single feature most opposed to the project's own behavioral premise — it should not be built until the machinery underneath it (TA engine, correct pivots, the confirmed-date discipline) is already proven correct at small scale.
- Cap removal and the reflection agent are pulled forward and run in parallel with the cloud track specifically because they have zero technical dependency on it, keeping total milestone wall-clock time down without compromising the sequencing that actually matters (cloud/CAS, TA-before-screener).

### Research Flags

Phases likely needing deeper research during planning:
- **CAS redesign (Phase 1/4):** No production prior art for GraphQL `createCommitOnBranch` under concurrent/ambiguous-outcome writers exists anywhere researchers could find — this needs its own spike-as-research, not a documentation lookup, and the fallback decision should be made explicit before implementation starts.
- **TA engine (Phase 7), specifically the walk-forward/repainting test methodology:** the TA request's own testing section doesn't distinguish snapshot-only tests from as-of-date replay tests; the correct methodology needs to be designed, not looked up.
- **Screener (Phase 10):** threshold-validation methodology (walk-forward, not backtest-and-eyeball) and the exact floor-value declaration process need domain-specific design; the per-ticker compute cost is also empirically unmeasured and needs a timed spike, not an estimate.
- **Mobile OAuth security review (Phase 9):** this is the project's first-ever public-internet-facing endpoint; PITFALLS.md flags that no research file examined what an equivalent "scope allowlist" CI check should assert — this needs to be designed fresh, by analogy to the existing repo-visibility gate, not sourced.

Phases with standard, already-documented patterns (safe to skip a dedicated research-phase step):
- **Cloud Run/Neon provisioning (Phase 1/2):** official docs fetched live, HIGH confidence on the numeric limits and configuration shape.
- **Concentration-cap removal (Phase 5):** ARCHITECTURE.md already enumerates every touched file concretely from direct code reading — this is an execution task, not a research task.
- **Reflection agent (Phase 6):** the governing discipline (Annie Duke's "resulting," process-not-outcome review) is well-established decision-journaling literature; the VINN-specific scoping rules are already fully specified in FEATURES.md/PITFALLS.md.
- **Weekly digest (Phase 10, digest half only):** pure aggregation over already-typed data; no new pattern to research.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH on library/API existence, versions, and pricing (PyPI/GitHub API/official docs fetched live 2026-09-12); MEDIUM on a few Cloud Run/FastMCP interaction specifics that returned nav-shell-only content to the fetch tool |
| Features | MEDIUM-HIGH — HIGH on pattern-detection numeric conventions (multiple independent implementations converge) and the behavioral-premise risk analysis (direct extension of v1.0's own verified research); MEDIUM on weekly-digest/reflection-agent design (no close domain analogue exists, synthesized from adjacent literature) |
| Architecture | HIGH — the split-brain analysis, the concentration-cap blast radius, and the component/dependency mapping are all derived from directly reading VINN's own current source code side by side, not inferred from docs; MEDIUM on Neon/Cloud Run operational specifics not yet spiked |
| Pitfalls | MEDIUM-HIGH — HIGH where grounded in VINN's own build history (Phase 8's proven local CAS, Phase 10's quiet-day acceptance); MEDIUM on Cloud Run/Neon split-topology specifics (verified against official docs, not VINN's own traffic); **explicitly LOW-MEDIUM on GraphQL CAS behavior under concurrent writers — no production prior art exists, and this research did not manufacture that prior art either** |

**Overall confidence:** MEDIUM-HIGH, with one explicitly named low-confidence load-bearing item (the GraphQL CAS design) that all four research files independently flag and that the roadmap must treat as a spike, not an assumption.

### Gaps to Address

- **ntfy's hosted iOS delivery mechanism** could not be independently confirmed (a key source 403'd); the first mobile-delivery task must be a real test notification from a real scheduled job to a real installed app before anything depends on it — Telegram bot is the named zero-cost fallback.
- **No official GitHub-documented file-count/payload-size limit specific to `createCommitOnBranch`** was found; only a third party's self-imposed 100-file default exists. Not currently a risk given VINN's actual write shape (2-3 files/commit), but worth re-checking if the write shape ever grows.
- **Whether `origin/main`-anchored CAS via `expectedHeadOid` correctly rejects a genuine two-writer race** (the exact test that validated the old flock design) has not been run against the real API — this is explicitly named as a required pre-cutover test, not yet executed.
- **The exact per-ticker compute wall-clock cost of the screener's daily pipeline (adjust → indicators → TA tiers) run 963x** is unmeasured; ARCHITECTURE.md names this the "largest unmeasured unknown in the milestone" and recommends a timed dry run over even 100 tickers before committing to a weekly cadence design.
- **Whether the Neon free tier's autosuspend behavior is configurable per-branch** (so ETL and MCP-facing traffic could have different policies) was not verified — PITFALLS.md flags this as something to check rather than assume.
- **Cup and Handle's dwell-time-near-low proxy and the composite technical evidence score's weighting** are this project's own inventions, not industry standards — both need an explicit operator decision (ship at reduced confidence / ship with documented weighting / descope) rather than being silently implemented as if they were settled conventions.

## Notes for Requirements Definition — Items Needing an Explicit Operator Decision

These are not implementation details; each is a genuine choice point the research surfaced without a single correct answer, and each should be resolved before or during requirements scoping rather than left to whoever implements the phase:

1. **CAS fallback commitment.** If the Phase 1 GraphQL spike fails its stated success criterion, is "keep `idx-journal`'s write path local, move only reads to Cloud Run" an acceptable permanent degradation, or does the milestone's mobile-write goal require a different fallback? Decide before the spike, not after seeing its result.
2. **Screener storage/cost tradeoff.** Given the verified 26 MB baseline and the ~1.5-2 GB+ naive extrapolation for universe-wide TA/indicators: transient-compute-only, minimal-persistence, or pay ~$1-6/month for Neon Launch? This is now a deliberate, cheap choice rather than a blocker — but it needs to be made explicitly, not discovered mid-phase.
3. **Cup and Handle's disposition.** Ship at a capped low-confidence ceiling (never solely driving a "high confidence" setup classification), or descope from v2.0 entirely, per the operator's own stated concern about shape-matching that only looks rigorous.
4. **The composite technical evidence score's disposition.** Ship only if a defensible, documented weighting is produced during the phase; otherwise ship the decomposed sub-scores only and defer the composite. This decision point should be named in the requirements, not left to be decided silently during implementation.
5. **Screener's exact absolute score floor and rank cutoff** must be declared in `policy/screener.md` before the first production run, with the explicit acknowledgment that adjusting it after seeing "the screener never returns anything" requires re-justifying the original threshold, not just lowering it.
6. **The 68.25% quiet-day-rate re-measurement after concentration-cap removal** — re-run and get a fresh dated sign-off, or explicitly annotate the existing figure as pre-removal? Requires an operator decision, not just an engineering task.
7. **Reflection agent's minimum-occurrence floor and re-scoping trigger date** (e.g., "≥3 instances before generalizing," "re-review every lesson at the ledger's 50-graded bar or an earlier date I set") should be operator-set constants, written into policy, not implicit judgment calls left to the agent's prompt.
8. **Mobile OAuth connector scope** — confirm explicitly that `idx-journal` write tools are excluded from any connector/routine that doesn't specifically need them, as a reviewed, written allowlist, not a default "grant everything to make it work."
9. **ntfy vs. Telegram as the primary mobile push channel** — decide after (not before) the first real end-to-end test notification; this is empirically unresolved, not a preference.
10. **Mac ETL's WAN-write batching and cold-start retry budget** for the Neon migration — the acceptance criterion for "the migration is done" should be agreed as a measured wall-clock budget, not "it completed once in testing."

## Sources

### Primary (HIGH confidence)
- Direct reads of VINN's own source: `scripts/daily_engine.py`, `engine/journal/cas.py`, `mcp_servers/idx_journal/*`, `mcp_servers/idx_data/*`, `engine/risk/*`, `engine/brief/render.py`, `.claude/agents/a2.md`, `policy/IPS.md`, `universe/tracked.yml`, `infra/schema.sql`, `.planning/PROJECT.md`, `.planning/STATE.md`
- PyPI JSON API and GitHub REST API, fetched live 2026-09-12, for every version/maintenance-status claim in STACK.md (`fastmcp`, `trendln`, `smartmoneyconcepts`, `PatternPy`, `chart_patterns`, `rsi-divergence-detector`)
- Official docs fetched live: `gofastmcp.com` (auth providers, changelog), `docs.cloud.google.com` (Cloud Run tutorial/limits), `neon.com/docs` (connection/pooling), `docs.github.com` (GraphQL rate limits)
- Orchestrator's own direct measurement of the running `idx-postgres` container (postgres:18, database `idx`), 2026-09-12: 26 MB total, per-table breakdown as stated in the Executive Summary

### Secondary (MEDIUM confidence)
- WebSearch-synthesized, cross-referenced against ≥2 independent sources: Neon free-tier limits aggregators, Cloud Run min-instances pricing, ntfy/Pushover/Telegram comparisons, WorkOS pricing
- Decision-journaling and forecasting literature (Annie Duke; Tetlock/Gardner) as applied to the reflection agent, already partially verified in v1.0's own research and reapplied here
- The GraphQL `createCommitOnBranch` mutation shape — corroborated by three independent secondary sources (a GitHub Community Discussion worked example, a DeepWiki analysis, the 2021 changelog announcement) since the canonical schema reference pages returned JS-rendered nav-shells only

### Tertiary (LOW confidence, flagged rather than asserted)
- ntfy hosted-service iOS delivery mechanism as distinct from self-hosted (403 on the most specific source)
- Official GitHub-documented file-count/payload-size limit specific to `createCommitOnBranch` (none found; only a third party's self-imposed default)
- GraphQL CAS behavior under concurrent writers / ambiguous outcomes — no production prior art found anywhere, by any of the four researchers

---
*Research completed: 2026-09-12*
*Ready for roadmap: yes*
