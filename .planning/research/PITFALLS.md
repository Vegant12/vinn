# Pitfalls Research — v2.0 Cloud, Technical Depth & Idea Generation

**Domain:** Migrating a working, single-operator IDX equity-research system to a split local/cloud topology; replacing a proven filesystem CAS with an unbuilt remote-git CAS design; building a large deterministic TA engine and a universe screener on top of it; adding a no-ground-truth reflection agent; removing shipped risk controls; adding mobile push — all inside a system whose explicit primary failure mode is "produces more action than it should."
**Researched:** 2026-09-12
**Confidence:** MEDIUM-HIGH overall. HIGH where grounded in VINN's own build history (Phase 8's proven local CAS, Phase 10's quiet-day acceptance, the v1.0 pitfalls research this document reactivates). MEDIUM on Cloud Run/Neon split-topology specifics (verified against Neon/GitHub docs, not against VINN's own traffic). LOW-MEDIUM on GitHub GraphQL CAS behavior under concurrent writers specifically — this remains, as PROJECT.md itself says, a design with no production prior art, and this research could not manufacture that prior art either.

> **Reading order.** This document is organized by the milestone's seven feature groups, in the order the risk actually compounds: the two infrastructure changes (cloud migration, CAS redesign) are foundational — if they are wrong, everything built on top inherits the wrongness silently. The TA engine and screener are the largest net-new surface area. The reflection agent, risk-check removal, and mobile delivery are smaller in code volume but each cuts directly against the system's stated behavioral premise — **the system's job is to stay silent** — and that tension is called out explicitly wherever it appears, not smoothed over.
>
> **One tag used throughout:**
> - **[STAY-SILENT]** — pitfalls that make the >80% quiet-day target and <40% turnover target *harder to hit*, not just harder to build. Nine pitfalls carry this tag. Where a feature is inherently in tension with the behavioral premise, this document says so rather than assuming the tension will resolve itself in implementation.

---

## Critical Pitfalls

### Pitfall 1: Residential-to-cloud ETL amplifies exactly the failure modes Phase 11 just finished fixing

**What goes wrong:**

The Mac keeps ETL (correctly — Cloudflare egress reputation is the one thing empirically proven not to survive a move). But the *targets* of that ETL — `idx-journal`'s writes and the compute layer's reads/writes to Postgres — move to Cloud Run + Neon. Phase 11 spent an entire phase (five real production defects, nine days of observation) making the Mac's local pipeline reliable against `launchd` PATH bugs, sleep/wake gaps, and a chart-publish lag. Moving the write target off-box reopens categories of failure Phase 11 had just closed, on a network path that has never been load-bearing before:

- **The nightly job now depends on the Mac's residential upload bandwidth and its ISP's routing to Cloud Run/Neon's region**, not just its ability to reach idx.co.id. A `daily_engine.py` run that used to fail only if IDX/BI/KSEI/yfinance were unreachable can now fail if the operator's home network has a bad evening, completely independent of data-source health. This is a *new* failure class layered under the ones Phase 11 already fixed, not a replacement for them.
- **Every write in the pipeline becomes a network round-trip with a real chance of partial completion.** `daily_engine.py::run_date()` currently does five ETL sources plus two compute steps plus a commit in one process, on one machine, against one local Postgres. Over a residential link to Neon, a mid-run network blip after step 4 of 7 leaves Postgres in a state the run_log doesn't yet reflect — a new species of the exact `PARTIAL` problem Phase 11's OPS-04 watchdog exists to catch, but with a failure surface (home ISP) the watchdog was never built to reason about.
- **Latency compounds across the pipeline, not just per-query.** `indicators` computation for the watchlist, `ohlcv_flow`/`ticker_flags`/`announcements` writes, and the `adjust` step are today local-Postgres-fast (sub-millisecond round trips). Add even 30-80ms of WAN RTT to a cloud Postgres and a loop that issues hundreds of small queries (one row at a time, one ticker at a time) turns from seconds into minutes. **This is a batching problem that has never had to exist before** — the ETL code was written assuming localhost.
- **A cloud endpoint that "should be reachable" and isn't produces silent partial failure more easily than a local Postgres that's simply down.** Local Postgres down is a connection refused, loud and immediate (Phase 11 observed exactly this, three times, correctly caught by OPS-04). A cloud Postgres that's autosuspended (see Pitfall 2), rate-limited, or reachable-but-slow can make individual statements time out non-deterministically, and whether that manifests as `FAILED`, `PARTIAL`, or a silently short-circuited step depends on exactly which `step()` call it happens inside.

**Why it happens:**

Because "the database moved to the cloud" reads as an infrastructure change, and the temptation is to point the existing connection string at Neon and consider the migration done. The pipeline's logic never assumed a WAN link because it never had one; nothing in `daily_engine.py` currently accounts for network-partition-shaped failure between the ETL host and the write target, because that failure mode didn't exist until this migration creates it.

**How to avoid:**

1. Batch every write path that currently loops row-by-row against Postgres — `ohlcv`, `indicators`, `announcements`, `ticker_flags` upserts — into multi-row `INSERT ... ON CONFLICT` statements before the migration ships, not after latency makes it visible. Measure round-trip count per `run_date()` invocation today (local) as a baseline; the cloud version should not increase round-trip *count*, only round-trip *latency*, and the combination must still fit inside the existing scheduling window (20:00/22:00 WIB fallback).
2. Add a **network-partition-aware run_log status** distinct from the existing FAILED/PARTIAL/OK/SKIPPED taxonomy, or extend PARTIAL's cause field, so a watchdog reading `run_log` can distinguish "Neon was slow/unreachable" from "IDX was Cloudflare-gated" from "a bug." These have different remediation paths and currently would all collapse into the same alert.
3. **Time-box every remote write.** A statement timeout and an overall step timeout on every DB-writing step, so a degraded network produces a fast, loud FAILED rather than a `daily_engine.py` process that hangs past the 20:00→22:00 fallback window and collides with `skip_if_complete`'s same-day-rerun guard (built in Phase 11 for a different problem, but now load-bearing for this one too).
4. Run the actual migration's first real week with the existing OPS-04 external dead-man's-switch watchdog **unmodified**, specifically to see whether it produces false negatives against this new failure class before hardening it further. Do not assume Phase 11's watchdog design generalizes to a WAN-connected database without evidence.
5. Before cutover, run one full week of `daily_engine.py` against the *cloud* Neon instance while ETL still writes locally-first as a fallback path (dual-target, feature-flagged), so a Neon-side outage during the trial period doesn't cost a real trading day's brief.

**Warning signs:**
- `run_date()` wall-clock time increasing by more than the added WAN RTT would predict (batching regression)
- Any run_log row where `status` doesn't match what actually happened in Postgres (partial-write ambiguity)
- OPS-04 watchdog silent on a night the operator's home network was actually down
- A rerun of `skip_if_complete` skipping a day whose cloud-side writes didn't actually all land

**Phase to address:** Cloud migration phase — before Cloud Run/Neon cutover, as an explicit acceptance gate (batched writes, timeout budget measured, one trial week run dual-target).

---

### Pitfall 2: Neon's autosuspend collides with both the nightly batch job and the always-on MCP servers, in opposite ways

**What goes wrong:**

Neon Free autosuspends compute after 5 minutes of inactivity; cold start from suspend is documented at roughly 300ms-1s to first query, longer under load. Two very different consumers hit this database, with two very different bad outcomes:

- **The nightly ETL job is a cold-start-every-time consumer.** It runs once (or twice, with the 22:00 fallback) per day, each run separated by 22+ hours — Neon will have suspended long before the next run. Every single nightly invocation pays the cold-start tax on its *first* query, and if the pooler or driver used by `engine/` doesn't retry on the connection-not-ready window, the very first `step()` in `run_date()` can fail spuriously on a machine and a database that are both actually fine. This reads exactly like a transient network blip (Pitfall 1) but has a completely different fix (retry-with-backoff on cold start, not a network timeout).
- **The MCP servers are a keep-alive-shaped consumer wired to a scale-to-zero database.** `idx-data` and `idx-journal` on Cloud Run with `min-instances=0` will themselves cold-start on the first mobile/desktop request of the day — and if that request lands during Neon's suspended window, the *first* tool call an operator makes from their phone (which is precisely the moment DELIV-02/03's pull-based delivery is supposed to feel instant) pays two cold starts stacked: Cloud Run's and Neon's. Neon's own documentation explicitly recommends **disabling autosuspend for production workloads that need consistent responsiveness** — which directly costs money against the declared infra budget, or is a corner deliberately not cut, in which case the corner cutting shows up as latency the first time the operator actually uses the mobile feature that justified this whole migration.
- **Connection pooling interacts with both problems non-obviously.** Neon's pooled endpoint (PgBouncer) exists specifically to mask cold starts for warm-path traffic, but the *first* connection into an idle pool still pays wake latency; pooling helps steady-state QPS, not the "one request after 20 hours idle" shape that both the nightly job and the first-mobile-query-of-the-day actually have. Using the pooled connection string does not eliminate this migration's actual latency risk — it only looks like it does.
- **Sizing risk compounds this.** The live database already holds 1.1M+ OHLCV rows plus indicators/announcements/financials; Neon Free's 0.5GB storage ceiling (flagged in STATE.md's own Blockers/Concerns) may already be exceeded, forcing Neon Launch (pay-as-you-go) before this pitfall is even reached — at which point autosuspend behavior on a paid plan needs re-verification, since Free and Launch/Scale tiers document different defaults and configurability.

**Why it happens:**

Because "the database is now managed, someone else worries about uptime" is the entire appeal of the migration, and autosuspend is opt-out rather than opt-in on the tiers that fit the stated budget — so the default behavior of the free/cheap tier is silently in tension with the two specific traffic shapes (once-daily batch, and pull-on-demand mobile) this migration exists to serve.

**How to avoid:**

1. Measure actual database size against Neon Free's 0.5GB limit *before* choosing a tier — this is a five-minute check that determines whether autosuspend behavior is even configurable for this project.
2. Wrap every database-opening call in `engine/` and both MCP servers with an explicit retry-on-cold-start (a handful of retries with short backoff specifically for connection-refused/timeout on the *first* query of a session) rather than relying on the driver's default behavior, which was written assuming an always-on local Postgres.
3. Treat the first mobile MCP request of each day as a known-slow path in the UX: either accept and document the latency (a push notification is not the same promise as an instant chat response), or pay for Scale-tier's configurable/disabled autosuspend specifically for the MCP-facing branch while keeping ETL's target on a cheaper always-suspend-eligible branch if Neon's branching model supports different autosuspend policy per branch — verify this rather than assuming it.
4. Add a synthetic daily "wake" ping timed a few minutes before the scheduled ETL run, so the batch job's first real query isn't also the wake-up query — cheap, and removes one variable from debugging a failed run.
5. Re-run the IND-05 corporate-action replay test and the golden-snapshot indicator suite against the *cloud* database as an explicit gate before cutover — not just against local Postgres in CI — because connection pooling and prepared-statement behavior differ enough between PgBouncer transaction-pooling mode and a direct local connection to occasionally break ORM/driver assumptions (session-level settings, prepared statements) that were never exercised before.

**Warning signs:**
- The first `daily_engine.py` step failing intermittently with a connection error that clears on retry
- A mobile MCP query taking multiple seconds on the first call of a session and appearing "hung" to the operator
- Database size approaching 0.5GB before month 2
- Golden-snapshot indicator tests passing locally but producing different floating-point results against the pooled cloud connection (a real, if rare, PgBouncer/session-state class of bug)

**Phase to address:** Cloud migration phase — sizing check and cold-start retry logic as build tasks; a documented, accepted latency budget for the first mobile query of the day as an explicit sign-off item, not a discovered surprise.

---

### Pitfall 3: Secrets, clocks, and logs now live in four places, and debugging becomes an archaeology exercise

**What goes wrong:**

Today, everything relevant to a failure is in one place: the operator's Mac, one `launchd` log, one local Postgres, one `.env`. After this migration, a single bad night can involve:

- **The Mac** (ETL, `launchd`, its own `.env`, its own clock)
- **Cloud Run** (two services, each with its own env vars / Secret Manager bindings, its own logs in Cloud Logging, its own cold-start clock)
- **Neon** (its own connection logs, autosuspend timestamps, a separate project-level dashboard)
- **GitHub** (the GraphQL CAS commits, PAT/App credentials, its own rate-limit clock)

Four places to check, four different logging UIs, four different places a credential can silently expire, and — this is the part that actually bites — **no single timeline**. Phase 11's entire value was diagnosing failures by reading one coherent log in one place; that diagnostic model does not survive this migration unless something is built to replace it. Concretely:

- **Secrets sprawl asymmetrically.** The Mac's `.env` (typed `Settings`, fail-fast, 600-permission-gated — a real, working control) has no equivalent enforcement mechanism on Cloud Run's Secret Manager bindings or in GitHub Actions secrets. A credential rotated in one place and not the other doesn't fail loudly — it fails the *next* time that specific credential is used, which for a GitHub PAT used only by the CAS write path might be days later, on the one write that actually needed it.
- **Clock skew is not hypothetical here.** `commit_decision()`'s atomicity guarantee, `thesis_hash` resolution, and the daily brief's "as-of" timestamps all currently assume one clock. Cloud Run instances, Neon's server clock, and the Mac's clock can each drift independently (Cloud Run cold-start instances have historically shown clock-sync edge cases immediately after startup). A `thesis_hash_commit` recorded with a Cloud-Run-side timestamp a few seconds before or after the Mac-side ETL run that referenced it is a real, if narrow, source of the exact "written record doesn't match what actually happened" failure this project treats as unacceptable (per the core value: "never lose a thesis or the reasoning behind it").
- **No single owner of "is the system healthy right now."** Today `reports/status.md` and OPS-04's watchdog answer that question from one machine's perspective. After migration, "healthy" requires correlating Mac-side ETL success, Cloud-Run-side MCP availability, and Neon-side reachability — and if any one of the three degrades while the other two look fine, the existing single-signal watchdog reports green while the system is actually broken for, e.g., every mobile query.

**Why it happens:**

Because each component is provisioned and debugged in isolation during the migration (get Cloud Run working, then get Neon working, then get the CAS working), and nobody explicitly builds the cross-environment correlation layer, because it isn't a "feature" — it's the tax the split topology imposes on every future debugging session.

**How to avoid:**

1. Before writing any Cloud Run/Neon code, write down — in `RUNBOOK.md`, where Phase 7/11's PATH-bug and lag fixes already live — exactly which logs to check, in what order, for each of the failure classes this migration introduces. Do this as a design document *before* the first real production failure forces it to be written under pressure.
2. Put a **secret rotation date** next to every credential in a single tracked file (extending the existing credential-expiry calendar-reminder practice from v1.0's operational pitfalls) covering all four environments, not just the Mac's.
3. Stamp every written artifact (run_log rows, journal commits, MCP tool responses) with **UTC**, never a component-local wall clock, and derive any WIB-facing display from that UTC value at render time — this was already the correct pattern for the existing WIB/timezone pitfall and now also closes the cross-environment clock-skew gap for free.
4. Build one aggregating health check — even a simple script the operator runs manually at first — that queries Mac ETL's last run_log row, Cloud Run's service health endpoint, and a trivial Neon `SELECT 1`, and reports all three together. Do this before relying on the split topology for anything that matters, precisely because no single existing watchdog spans all three today.
5. Treat "the operator can debug this alone, from any single location, in under the same time it takes today" as an explicit acceptance criterion for the migration — not a nice-to-have.

**Warning signs:**
- Any incident where the fix requires opening more than two of the four environments' dashboards
- A credential that works on the Mac but not from Cloud Run (or vice versa) discovered only when a call fails
- A `thesis_hash_commit` or run_log timestamp that looks inconsistent with the actual event order when reconstructed by hand
- The operator describing a failure as "I don't know which part broke"

**Phase to address:** Cloud migration phase — as a documentation and tooling deliverable alongside the infrastructure work, not deferred to "we'll figure it out when something breaks."

---

### Pitfall 4: Retrying a GraphQL commit mutation is not idempotent, and "at-least-once" retry semantics over an "at-most-once" commit API produces duplicate or phantom writes

**What goes wrong:**

This is the single highest-risk item PROJECT.md itself names, and it deserves the specificity PROJECT.md doesn't give it. The old design — local clone, `flock`, `write_with_cas` — was proven against a real two-writer race (Phase 8) because a filesystem lock is a genuinely blocking primitive: a second writer physically cannot proceed until the first releases. `createCommitOnBranch` + `expectedHeadOid` is not that. It is a single network call with normal network failure modes, wrapped around a git-native compare-and-swap:

- **The dangerous case is not "two writers race and one loses" — GraphQL's `expectedHeadOid` mismatch handles that cleanly, by design, the same way the old flock did.** The dangerous case is **a single writer whose own request outcome is unknown.** If `commit_decision()` (or any journal write) issues the mutation and the connection drops *after* GitHub processes it but *before* the response returns, the caller has no way to distinguish "my commit succeeded, I just didn't hear back" from "my commit failed outright." A naive retry-on-timeout resubmits the same intent with the same `expectedHeadOid` — which by now is stale (the first attempt already advanced HEAD), so the retry fails with a head-mismatch error that looks *exactly* like a real concurrent-writer conflict. The caller cannot tell, from that error alone, "someone else wrote first" from "I wrote first and I'm now colliding with myself."
  - **This is a strictly harder failure mode than the flock-based design ever had**, because the flock design's failure boundary was a single process on a single machine with a filesystem that either has the lock or doesn't — there was no "did my own write actually happen" ambiguity to begin with.
- **The fix is not "make retries idempotent" in the usual sense** (there is no idempotency key on this mutation) — **it is "on any ambiguous outcome, re-fetch HEAD and inspect the latest commit's content before deciding what to do next."** If the latest commit on the branch already matches the write this caller intended (same file content, same intended thesis_hash, ideally a caller-chosen idempotency marker embedded in the commit message), treat it as success and move on. If it doesn't match, it's a genuine conflict and the caller must re-read state and reapply its logic — the same "abort and alert, never merge" posture the old design already committed to (PROJECT.md's own JRNL-02 hard rule), just requiring one more read-after-write step that the flock design never needed.
- **Non-idempotent retries under naive backoff create duplicate commits, not corrupted state, which is its own hazard.** A duplicate commit that re-applies the same field change twice is not silently wrong the way a lost write would be — but it *does* pollute the "a thesis change should be readable as a commit" audit trail (the project's own stated diff-history value proposition) with noise, and if the duplicate commit's message or `thesis_hash` diverges even slightly from the first (e.g., a different timestamp embedded in the commit body), downstream consumers keying on `thesis_hash` now have two candidate blobs for what should be one logical event.
- **A "single transaction" from VINN's perspective may not be a single GraphQL mutation.** `commit_decision()` today writes thesis + event row + prediction row **in one local git commit** — that atomicity is exactly what JRNL-04 tested and proved. `createCommitOnBranch` *does* support multiple file changes (additions/deletions) in one mutation, so the atomicity is technically preservable — but only if the implementation is disciplined enough to always batch related file changes into one mutation call. The obvious, easy-to-write-by-accident version — three separate calls for three separate files because that maps more naturally onto three separate Python functions — silently reintroduces the exact "no dual-write, every fact has one authoritative home" violation the architecture forbids, via a partial-multi-file-write window between calls that the old flock design structurally could not have.
- **Rate limiting mid-transaction is a real, documented behavior, not a hypothetical.** GitHub's GraphQL API applies both primary (points-based) and *secondary* rate limits, and the secondary limit specifically targets rapid sequential mutations against the same resource — exactly the shape of a retry loop hammering the same branch after a transient failure. A naive retry-immediately-on-error loop can itself trigger the secondary limit, at which point every subsequent retry attempt fails for a *different* reason than the one that triggered the first retry, and a log reading "write failed" three times in a row looks identical whether the cause was three real conflicts or one conflict followed by two self-inflicted rate-limit failures.

**Why it happens:**

Because "compare-and-swap on a git ref" sounds like a solved distributed-systems pattern, and in the strict sense of "does the mutation reject a stale `expectedHeadOid`" it is. What is *not* solved, and has no published prior art for this specific API, is the client-side protocol for handling ambiguous outcomes on top of that primitive — because most systems that use `createCommitOnBranch` are doing occasional, human-triggered, single-shot automation (a bot opening one PR) rather than a serialized, high-integrity, every-day-of-the-year write path where a lost acknowledgment has to be resolved automatically and correctly, unattended, at 20:00 WIB with nobody watching.

**How to avoid:**

1. **Spike this before anything depends on it — literally the first thing built in the cloud-migration phase, exactly as STATE.md's own Blockers/Concerns already flags.** The spike's success criterion should not be "a commit lands" (that's the easy 80%) — it should be **"a deliberately injected network failure between mutation-send and response-receive resolves correctly on retry, with no duplicate commit and no lost write, verified by re-reading the resulting git history."**
2. Embed a caller-generated idempotency token (a UUID, or a deterministic hash of the intended write's logical content) in every commit message produced by this path. On any ambiguous outcome, the retry logic's first move is: fetch the current HEAD, read the latest commit's message, and check for that token before doing anything else. This is the load-bearing mechanism that makes "did my write actually land" answerable at all.
3. Batch every multi-file logical transaction (`commit_decision()`'s thesis+event+prediction triad, in particular) into a **single** `createCommitOnBranch` call with multiple `FileChanges` entries — never split a logical transaction across sequential mutations. Write this as an explicit code-review rule, not just a design intention, because the natural Python decomposition pulls toward splitting it.
4. Wrap retries in exponential backoff **and** respect `Retry-After`/secondary-rate-limit signals explicitly — do not retry-immediately on any 403/200-with-rate-limit-error response. Treat a rate-limit response as its own outcome category, distinct from "conflict" and distinct from "success," in the CAS state machine.
5. Because there is no local emulator for this API, build a **contract test that runs against a real, disposable GitHub repo** (a scratch repo the way Phase 8's flock CAS was proven against a scratch repo) as part of CI or a pre-cutover gate — not a mocked GraphQL client. A mocked client can only prove your code sends the request you think it sends; it cannot prove anything about GitHub's actual behavior under rate limiting, network partition, or concurrent writers, which is precisely what's unverified here.
6. Explicitly test the two-writer race this design is supposed to replace — two processes attempting `createCommitOnBranch` against the same branch with overlapping `expectedHeadOid` values, verifying exactly one succeeds and the other receives a clean, distinguishable conflict error, mirroring the test that validated the old flock design. If this project cannot construct that test against the real API, that is itself the honest answer to "does this design work," and should be recorded as such rather than assumed.
7. **Name the fallback explicitly and in advance, not after a failure in production.** If the spike above fails — if ambiguous-outcome resolution cannot be made reliable against GitHub's actual API behavior — the documented fallback is: keep `idx-journal`'s *write* path local (the Mac retains a git clone + flock exactly as today) while only its *read* path and `idx-data` move to Cloud Run/OAuth. This costs the "always-on write access from a phone" capability but preserves the one component with a proven design. Decide, before building, whether that's an acceptable degradation or a genuine blocker, so the decision is made deliberately rather than by running out of runway mid-migration.

**Warning signs:**
- Any retry-on-timeout logic that doesn't first check current HEAD content before resubmitting
- A `createCommitOnBranch` call site touching only one file when the logical operation spans several
- CAS tests that mock the GraphQL client instead of hitting a real scratch repo
- A commit history showing two near-identical commits seconds apart with no operator action in between
- No documented answer to "what happens when the mutation succeeds but we never see the response"

**Phase to address:** Cloud migration phase (CAS redesign) — as the first spike, gating everything else that depends on remote journal writes. This is not parallelizable with the rest of the cloud migration; treat it as a hard prerequisite.

---

### Pitfall 5: Williams-fractal pivots and multi-timeframe patterns are inherently backward-looking, and it is easy to build an engine that quietly leaks that lookahead into "current" evidence

**What goes wrong:**

A Williams fractal at `k=2` requires two bars *after* the pivot bar to confirm it is a local high/low — the pivot is not knowable at the time it occurs, only in hindsight, two bars later. VINN already computes `pivot_high`/`pivot_low` this way (correctly, presumably lagged). Everything the TA implementation request builds *on top* of these pivots inherits the same confirmation lag, and the risk is that a downstream layer — market structure, S/R zones, pattern detection, divergence — treats a pivot as "known" as of its formation date rather than as of its confirmation date (formation + k bars), which silently manufactures information the market didn't have yet:

- **Market structure sequencing (HH → HL → HH, BOS, CHoCH) is the most exposed layer**, because it is defined entirely in terms of pivot sequences. If "as of today" structure is computed using the most recent pivot *candidate* before it's confirmed, a structure classification can flip after the fact as later bars either confirm or reject that candidate — which is repainting by definition, even if no single number is ever edited retroactively in storage. The observable symptom is identical to classic repainting: what the system said "as of" a date, if recomputed today, would be different — even though nothing was "fixed," the confirmation simply arrived later.
- **This directly threatens the golden-snapshot testing strategy the TA request itself demands.** A golden test that pins "structure as of date D" using data available *through* date D + k (because that's what was in the historical database when the test was written) is not actually testing what the live system would have said in real time on date D, when only data through D was available. The only correct golden test is one that explicitly truncates the input series at D and confirms the output matches what a live run on date D would have produced — a meaningfully harder (and more valuable) test than "does this function return the same JSON blob it returned last time," and the TA request's own testing section does not distinguish between the two.
- **Multi-timeframe alignment compounds the lag.** A weekly bar isn't "closed" until Friday; a monthly bar isn't closed until month-end. A daily engine run mid-week that treats the in-progress weekly bar's pivot/structure state as equivalent to a closed bar's is manufacturing a false confirmation days early — and because weekly/monthly structure is explicitly meant to give "higher-timeframe support/resistance" to the daily read, an unclosed higher-timeframe bar treated as closed can make daily evidence look more confirmed than it is, in exactly the direction that increases action-item pressure (a "bullish weekly + bullish daily" alignment claim is worth more to A2's narrative than a "provisional, week not yet closed" caveat — and the provisional case is the one that's easy to build wrong by accident).
- **Chart-pattern validation (Tier 2) inherits this transitively**, since every pattern in the TA spec (double top/bottom, H&S, triangles, wedges, cup-and-handle) is defined in terms of pivot sequences and neckline/trendline construction from those pivots. A pattern that "completes" the moment its defining pivots exist, without accounting for the k-bar confirmation lag on the *most recent* pivot in the pattern, will report patterns as confirmed slightly before the market data actually confirms them — a subtle version of exactly the "repainting" failure the TA request explicitly worries about (it says "avoid superficial shape similarity," but doesn't name this specific temporal-leakage variant, which is the more dangerous one because it looks perfectly rigorous in every snapshot test that doesn't specifically check for it).

**Why it happens:**

Because it is very easy, when building on top of an already-computed `pivot_high`/`pivot_low` column, to forget that the column's *existence* at row D doesn't mean the pivot was *knowable* at row D — the data is there, indexed by formation date, and nothing in a straightforward join or lookback window naturally reminds the implementer to shift by `k`. The bug produces plausible, well-formatted, internally-consistent output every time, which is precisely why it's dangerous — there's no error, no null, nothing that looks wrong in a single run.

**How to avoid:**

1. **Store pivots with both a `formation_date` and a `confirmed_date` (= formation_date + k trading days), and make every downstream consumer key off `confirmed_date`, never `formation_date`, when asking "what did we know as of today."** This is a schema decision, cheap now, expensive to retrofit once structure/pattern/divergence code is all built against the wrong column.
2. Write the golden-test harness to **explicitly replay each fixture as-of a historical date using only data through that date** — not "run the function once and snapshot the output" but "walk forward day by day through a historical window and confirm no earlier day's stored evidence changes when later days' data becomes available." This is the actual test for repainting, and it is a meaningfully different (and more expensive) test than a static snapshot; budget for it explicitly rather than assuming the existing golden-file pattern covers it.
3. For multi-timeframe structure, gate weekly/monthly evidence on **bar closure**, not calendar proximity — an in-progress weekly bar contributes no confirmed structure/pivot evidence until the week closes, and the alignment summary should say so explicitly (`weekly: provisional, bar not yet closed`) rather than silently treating partial data as final.
4. Add an explicit CI assertion: recomputing structure/patterns/divergence for any historical date using the *live-at-that-date* dataset must match what's stored as having been reported for that date. Any mismatch is a repainting bug, full stop, the same discipline the CA replay test already applies to corporate actions.
5. Document the k-bar confirmation lag prominently in every artifact that surfaces a pivot-derived claim — "this pivot low confirmed 2 sessions after it printed" is a one-line disclosure that costs nothing and removes an entire class of misplaced confidence in "this pattern is confirmed today" when what's true is "this pattern's defining pivot was confirmed two sessions ago, using two sessions of hindsight that were, at the time, unavailable."

**Warning signs:**
- Structure classification for a historical date changing when the golden test is regenerated after new data arrives
- Any function computing "current structure" that reads `pivot_high`/`pivot_low` without checking a confirmation-date column
- A pattern reported as "confirmed" on the same day its defining pivot was formed (should be impossible if k-bar lag is respected)
- Weekly/monthly alignment evidence present mid-week without a "provisional" qualifier

**Phase to address:** TA engine phase — as a schema and testing-methodology decision made before Tier 1 (market structure) is built, since every later tier depends on it.

---

### Pitfall 6: Chart-pattern and setup-confidence scores are unfalsifiable by construction, and golden tests can only prove determinism, not correctness

**What goes wrong:**

The TA implementation request is unusually self-aware about this risk — it explicitly says not to build "Technical score = 87/100" unless every component is defined, and to distinguish developing/confirmed/invalidated patterns. That discipline is necessary but not sufficient, because of a problem the request doesn't fully confront: **there is no ground truth for "is this really a double bottom" or "is this confidence score correct."** Unlike the corporate-action replay test (where IDX's own published `harga teoritis` gives an external, independently-verifiable correct answer) or the indicator golden-file tests (where a known mathematical formula gives a checkable correct answer), pattern recognition and confidence scoring have no equivalent external oracle:

- **A golden/snapshot test on a chart pattern only proves the code is deterministic and reproducible — it does not, and cannot, prove the pattern classification is *right*.** If the double-bottom detector is subtly wrong (too loose, too strict, miscalibrated separation/symmetry thresholds), the golden test will pass forever, because it's testing "does this code produce the same output it produced last time," not "is this output a correct description of chart geometry." The TA request's own testing section asks for exactly this kind of test and nothing more — which means the tests that will exist are necessarily the tests that cannot catch the failure mode this pitfall describes.
- **Parameter thresholds (minimum pivot separation, similarity tolerance for a double top's two peaks, neckline slope tolerance, symmetry bounds for a triangle) will inevitably be tuned against whatever historical examples are available** — which for VINN today means a 3-name book (BBCA, BBRI, CBDK) plus whatever the screener surfaces from the 963-ticker universe once it exists. Tuning thresholds until "the patterns I can see by eye on these names get detected" is classic overfitting to a tiny, non-representative sample, and it will not be visible as overfitting because the golden tests built against those exact same names will, tautologically, pass.
- **A confidence score built from a weighted combination of sub-signals (pivot quality, symmetry, volume confirmation, MTF alignment) is a scoring *function*, not a *measurement*, no matter how transparently the weights are documented.** The TA request's own guidance — "decomposable into components," "A2 should inspect underlying evidence rather than relying solely on the final score" — is the right mitigation, but it only works if A2's prompt and R3's synthesis logic actually route around the score rather than anchoring on it, which is a discipline that has to be verified in practice (does A2 actually reference "pivot_quality: low, symmetry: 0.6" in its prose, or does it just say "confidence: high" and stop there), not assumed from the schema's existence.
- **Patterns that fire constantly become noise, and the failure is silent because each individual firing looks legitimate.** With 13 pattern families across daily/weekly/monthly timeframes on even the existing 3-name book, and dozens more names once the screener exists, the *base rate* of "some pattern is technically present somewhere" approaches "almost always" unless thresholds are deliberately conservative — and conservative thresholds are exactly what gets loosened first when the operator's early impression is "the engine barely detects anything, is this working?" That impulse — tune until it finds things — is the direct mechanism by which overfitting and noise-generation happen, and it happens *after* ship, during ordinary use, not during the build.

**Why it happens:**

Because deterministic code that produces a structured, confident-looking output is easy to mistake for measurement, especially inside an architecture whose central discipline is "the compute plane is the trusted layer, the LLM plane is not." That discipline is correct for *arithmetic* (an RSI computed by code is objectively either right or wrong against the formula) but does not transfer to *pattern classification*, where the compute plane's own output is itself a judgment call encoded as a threshold, and the architecture's trust boundary doesn't distinguish between those two very different kinds of "deterministic."

**How to avoid:**

1. **Explicitly label pattern/confidence output as a classification, not a measurement, everywhere it's surfaced** — in schema field names, in A2's evidence payload, and in any documentation — so the distinction the four-planes architecture draws between compute-plane-truth and judgment-plane-opinion doesn't get accidentally erased by pattern detection *looking* like the same kind of deterministic fact as an RSI value.
2. Build the negative-case test suite the TA request asks for ("correct rejection when the shape is insufficient," "no-pattern cases") using **synthetic, hand-constructed series with a known, unambiguous right answer** (a textbook-shaped double bottom, and a series that is deliberately *not* one), not just real historical tickers — because real tickers can't provide a ground-truth label, only a plausibility check.
3. Track and report a **pattern firing rate** per family, per timeframe, across the actual watchlist/universe, the same way TRIG-06 tracks the quiet-day rate — if any single pattern family fires on, say, more than 10-15% of ticker-days, that is itself evidence the thresholds are too loose, and the number should be visible and monitored from the first production week, not discovered anecdotally months later.
4. Freeze pattern-detection thresholds **before** looking at the screener's universe-wide output, and treat any subsequent threshold change as requiring the same `ENGINE_VER` bump and golden-snapshot review discipline as an indicator change — do not let "the screener surfaced too many/too few candidates" become an unaccountable backdoor into retuning pattern thresholds without going through that discipline.
5. If a technical evidence score is built at all, require that A2's prompt/rubric be explicitly tested (not just schema-validated) to confirm it discusses the decomposed components in its output, not just the aggregate number — this is the direct, checkable version of "A2 should be able to inspect the underlying evidence."

**Warning signs:**
- Pattern-detection thresholds changed after looking at how many patterns fire on real data, with no `ENGINE_VER` bump or documented rationale
- A pattern family firing on more than roughly 1 in 10 ticker-days
- A2's output referencing a confidence label ("high," "moderate") without ever citing the underlying component that drove it
- Golden tests exist only for real historical tickers, none for hand-constructed synthetic edge cases
- No standing metric anywhere tracking pattern-firing rate the way TRIG-06 tracks quiet-day rate

**Phase to address:** TA engine phase — pattern-firing-rate instrumentation and the synthetic-fixture test suite should ship in the same phase as the first pattern family, not retrofitted after all 13 are built.

---

### Pitfall 7: A much richer evidence payload makes A2 sound more confident and write more, without making its analysis more correct — and this is measurable, not speculative

**What goes wrong:**

The v1.0 pitfalls research already established (Pitfall 11, this system's own prior research) that FAITH-class benchmarks show LLM accuracy on financial data collapsing from ~95% on simple lookups to near-zero on multivariate calculation, and that the realistic hallucination mode is not a fabricated citation but a citation to a real artifact paired with a subtly wrong derived number. The TA enhancement multiplies the amount of structured evidence A2 receives by roughly an order of magnitude — market structure, zones, breakout classification, MTF alignment, 13 pattern families with confidence scores, volume confirmation, divergence, failed-breakout detection, conflicts, setups, scenarios, entry/target/invalidation zones, and (optionally) a technical evidence score — all before a single word of A2's actual prose is written. This directly reactivates and amplifies that prior finding:

- **More evidence inputs does not mean more correct synthesis — it means more surface area for the exact "real citation, wrong derived number" failure mode**, because A2 must now correctly restate figures across a much larger evidence set (a zone's price bounds, a pattern's neckline level, a divergence's pivot values, a setup's invalidation price) rather than the smaller set it worked with before. Every additional structured field is a new opportunity for a margin-restated-wrong-order-of-magnitude-style error, and the citation-resolution CI check this project's own prior research recommends (verify the cited value against the cited artifact, not just verify the citation resolves) has to scale to cover every new evidence type, or the check's coverage silently degrades relative to the evidence surface even while nominally "passing."
- **Longer, more structured evidence produces longer, more confident-*sounding* prose, independent of whether the underlying signal quality improved.** The example output in the TA request itself — "The daily structure remains bullish... An ascending triangle is detected with high confidence... Weekly structure is also bullish, providing higher-timeframe support. However, RSI shows bearish divergence..." — reads as a materially more authoritative-sounding paragraph than anything A2 could produce today, purely because there is more to cite, not because any individual claim is better-evidenced than before. This is precisely the mechanism Pitfall 10 (automation bias) in this project's own prior research warns about: every design choice that makes output look more rigorous also makes over-trust more likely, and this milestone's single largest change to A2's evidence surface is exactly such a choice.
- **Conflicting evidence (the TA request's own Tier 3 "momentum/structure conflicts" feature) can be reported faithfully by A2 and still read as more decisive than it is**, if A2's prose resolves a stated conflict with confident-sounding language even while correctly avoiding BUY/SELL/valuation terms — "represents a momentum warning rather than a confirmed reversal" (the TA request's own example sentence) is compliant with the evidence-tier restriction and still functions rhetorically as a soft directional lean, especially once it's read by an operator primed by everything upstream to expect the report to mean something.
- **This compounds directly with the screener** (Pitfall 9 below): if the TA engine's evidence set is the primary ranking input for a weekly shortlist, and A2's job is to narrate that shortlist with markedly richer evidence than it has ever had before, the combination is structurally the most persuasive-sounding output this system has ever produced — at the exact moment (idea generation into a system with a stay-silent mandate) where persuasiveness should be treated as a risk indicator, not a quality indicator.

**Why it happens:**

Because "give the analyst more evidence" is an intuitively correct instinct for improving analysis quality, and the counterintuitive finding — from this project's own prior research, not new evidence — is that evidence *volume* and analysis *correctness* are only weakly coupled for LLMs on financial data, while evidence volume and *apparent* confidence are strongly coupled. Nothing about the architecture (evidence-tier-only, cited claims, no rating language) prevents the second coupling; it only prevents the most crude form of the first-order harm (an outright rating), not the subtler rhetorical version.

**How to avoid:**

1. Extend this project's existing citation-*resolution* CI check (not just citation-presence) to cover every new structured evidence type the TA engine introduces, as a hard requirement before A2 is allowed to consume any of it — a zone's price bound, a pattern's neckline, a divergence's referenced pivot value, a setup's invalidation level must each resolve against the deterministic artifact that produced it, with numeric equality checked, not just a reference existing.
2. Add an explicit **length/density cap** on A2's technical-analysis output, proportional to (not scaling linearly with) the size of the new evidence payload — the point is analysis quality, and this project's own prior research already flags that longer output correlates with more uncited assertion and falling report-read-rate; a 10x richer evidence set is not license for 10x longer prose.
3. Extend the "hedged-confident language ban" this project's prior research already recommends for A-tier rubrics (no "clearly," "obviously," "strongly suggests") to explicitly cover the *new* rhetorical surface this enhancement creates — phrases that functionally resolve a stated conflict ("warning rather than confirmed reversal," "developing but not yet confirmed") should be checked in CI the same way rating language already is, because they are the natural rhetorical escape valve for an agent that isn't allowed to say BUY/SELL but is now equipped with enough structured evidence to imply a lean anyway.
4. Track fact-retention and confidence-calibration metrics (this project's own prior research already proposed logging fact-retention across multi-agent rounds) specifically before-vs-after this TA enhancement ships — compare A2's citation density and hedge-language frequency in the month before the new evidence set lands against the month after, as a direct, measurable check on whether "more evidence" produced "more confident" independent of "more correct."
5. Do not treat "A2 evidence-only restrictions remain enforced" (item 10 in the TA request's own deliverables list) as satisfied merely by re-running the existing rating-language CI check unchanged — the new rhetorical surface described above is not caught by a check built for a smaller evidence payload, and the deliverable should require demonstrating the check still catches synthetic violations constructed specifically against the new evidence types.

**Warning signs:**
- A2's average technical-analysis output length increasing materially after the TA enhancement ships, with no corresponding increase in report-read-rate
- Any cited technical claim (a zone bound, a neckline, a pivot value) that doesn't numerically match its source artifact
- Confident-sounding conflict-resolution language passing the existing rating-language CI check because it avoids the literal banned words
- Operator behavior shifting toward acting on A2's technical read more readily than before, with no corresponding change in the reflection agent's or ledger's evidence that this is warranted

**Phase to address:** TA engine phase (citation-resolution coverage, length caps, rhetoric checks built alongside the evidence types they must police) — verified again at the screener phase, where this risk compounds.

---

### Pitfall 8: Multi-timeframe resampling silently mixes adjustment regimes and corporate-action-contaminated bars, reactivating Pitfall 1/5 of the v1.0 research at a coarser grain

**What goes wrong:**

This project's own prior research (v1.0 Pitfalls 1 and 5) already established, with hard evidence, that rights issues and ARA/ARB regime changes corrupt volatility measures computed across the transition, and that adjustment must be self-computed and applied consistently. Building weekly/monthly bars from the existing daily adjusted series reactivates both problems at a coarser, easier-to-miss grain:

- **A weekly or monthly bar spanning an ex-date is a blend of two price regimes by construction**, the same way a 60-day daily window spanning an ex-date is — except a weekly candle's open/high/low/close are aggregated from five very different daily bars, and if even one of those five days sits on the wrong side of an unresolved adjustment, the *entire weekly candle* is contaminated, not just one day's return. A pattern or structure classification built on weekly bars is therefore more exposed to a single bad adjustment than the daily-only analysis this project already tested and fixed for.
- **Resampling must decide, explicitly, whether it aggregates raw or adjusted daily bars — and getting this wrong is invisible in exactly the same way Pitfall 2 (v1.0) describes for `auto_adjust`.** If the resampling code aggregates whichever `close` column happens to be in scope without an explicit, tested decision, a later change to how `adj_factor` is computed or stored (entirely plausible, since this milestone touches ratio de-cumulation and other adjacent data work) can silently change what "weekly close" means with no error and no obviously broken output — the exact failure shape the v1.0 research spent its most detailed pitfall warning about.
- **The IND-05 corporate-action replay test gate, which is CI-enforced on every push for the daily series, has no equivalent for the new weekly/monthly series** unless one is explicitly built. Shipping a multi-timeframe engine without extending that gate means the single most valuable regression test this project has is silently scoped to only one of the three timeframes the new engine introduces.
- **ARA/ARB regime segmentation (v1.0 Pitfall 5) matters even more at weekly/monthly grain**, because a weekly volatility measure spanning a regime boundary (e.g., the April 2025 asymmetric-band change) blends two structurally different volatility ceilings into one number, and a "60-week" or "60-month" lookback (if any threshold is expressed that way) spans regime history even more readily than a 60-*day* daily lookback already does.

**Why it happens:**

Because resampling daily bars into weekly/monthly bars reads as a mechanical, almost trivial pandas operation (`resample('W')`), and it's easy to treat it as orthogonal to the adjustment-correctness work this project already did carefully for the daily series — when in fact it inherits every one of that work's open questions at a coarser grain, and adds a new one (which underlying series to resample) that didn't previously need deciding.

**How to avoid:**

1. Explicitly resample from the **self-computed adjusted series** (`close × adj_factor`, never a raw or vendor-adjusted column), and write this decision down as a one-line comment at the resampling call site referencing this project's own v1.0 Pitfall 2 finding, so a future edit doesn't accidentally regress it.
2. Extend the existing CA replay test (or write a parallel one) to assert the same invariants — adjusted-turnover equals raw-turnover, ex-date return within a bounded range — **at weekly and monthly grain**, using the same real historical IDX rights issues already in the daily test's fixture set, before the multi-timeframe engine is considered done.
3. Extend the price-band-regime table (v1.0 Pitfall 5's `price_band_regime`) to be queryable at weekly/monthly grain, and explicitly exclude or flag any higher-timeframe window that spans a regime boundary from volatility-derived pattern/structure thresholds, the same discipline already recommended for the daily `T_MOVE` threshold.
4. Add an explicit ENGINE_VER-gated golden test asserting that a weekly bar computed today, recomputed after a corporate action affecting one of its constituent days is properly adjusted, produces the same weekly OHLC — i.e., the resampling step is provably a pure function of the (correctly adjusted) daily series, not something that can drift independently of it.

**Warning signs:**
- A weekly/monthly pattern or structure classification changing after an unrelated adjustment-factor recomputation, with no corresponding daily-series change
- No CA replay test exists for anything above daily grain
- Resampling code that references `close` without a comment or type distinguishing raw from adjusted
- A volatility-based weekly/monthly threshold spanning a known ARA/ARB regime boundary in its lookback window

**Phase to address:** TA engine phase, specifically the multi-timeframe (Tier 1, item 4) work — as a build-time task, not a follow-up, since it's cheaper to get the adjustment decision right before 13 pattern families are built on top of it than to retrofit afterward.

---

### Pitfall 9: The screener is a 963-ticker multiple-comparisons machine, and it is wired directly into a system whose explicit job is to stay silent **[STAY-SILENT]**

**What goes wrong:**

Running any threshold-based setup detector across ~963 tickers every week is, structurally, a hypothesis test repeated 963 times. Even a well-calibrated per-ticker false-positive rate compounds fast at that scale: a setup detector tuned to fire on "only" 2% of ticker-weeks under normal conditions will still produce roughly 19 false "qualifying" candidates across the universe in an average week, purely from multiple-comparisons arithmetic, before any real signal is considered. This is the direct expansion of a risk this project's own decision record already partially names (SEED-001's gate being circular) but doesn't fully unpack:

- **The screener inherits every free-tier and thin-liquidity distortion this project's own v1.0 research already catalogued (Pitfalls 3, 6, 18) — but at 963x the surface area instead of 3-14 watchlist names.** Full-call-auction stocks, flat/zero-volume names, and derived-not-measured turnover all produce spurious "technical setups" at a scale where manual review of every candidate (the mitigation that works fine for 3 holdings) is not a viable backstop — the screener's whole purpose is to *replace* manual review of the universe with automated ranking, which means its false-positive handling has to be structural, not "the operator will notice."
- **Backtested or eyeballed thresholds on a screener are exceptionally prone to look-ahead bias**, because the natural workflow for tuning a screener is "run it against history, see what it would have flagged, check whether those flags did well, adjust thresholds" — and every step of that workflow uses information (what actually happened next) that the live screener will never have. This is a more dangerous version of the pattern-threshold-overfitting risk in Pitfall 6, because a screener's thresholds directly gate whether an LLM analyst pass is spent on a name at all, making the overfitting's consequence "which ideas get generated," not just "which pattern gets labeled."
- **"The template always fills" — the operator's own already-identified failure mode — is the single most likely outcome of an under-specified `nothing_qualified` circuit breaker**, and this project's own Key Decisions table already flags it as the binding safeguard rather than a nice-to-have. A screener built to always produce a weekly shortlist (because "no output this week" feels like the pipeline failed, the same psychological pull v1.0 Pitfall 8 already documented for the daily brief) will, under any schedule pressure or ambiguous-threshold design, quietly relax its bar until it always finds three names — at which point the `nothing_qualified` breaker becomes decorative, exactly the way v1.0's own research warned generic alerting becomes wallpaper when it never has teeth.
- **This is the single feature in the entire milestone most directly opposed to the stated behavioral premise.** Everything else in v2.0 either preserves or (in the TA engine's case) deepens *existing* monitoring; the screener is the first capability in this project's history whose entire purpose is to generate ideas about names the operator does not currently hold and has not asked about. A system whose measured quiet-day rate (68.25%) already sits below its own 80% target, and whose stated primary failure mode is exactly "produces more action than it should," is adding a weekly idea-generation feature in the same milestone. That is not automatically wrong — SEED-001's gate was reasonably judged circular — but it means the screener's own success metric cannot be "did it find good ideas," it has to be **"did it avoid increasing turnover beyond the IPS ceiling,"** and that framing needs to be explicit in the screener's own acceptance criteria, not left implicit and assumed to follow from good engineering.

**Why it happens:**

Because a screener is, by genre convention, supposed to find things — that's the entire point of the feature category, and every instinct in building one pulls toward "surface more candidates" rather than "prove almost nothing qualifies." Combined with the psychological pressure any generative feature creates to justify its own existence with visible output, this is a feature type that actively resists the discipline this specific project needs from it.

**How to avoid:**

1. **Treat the `nothing_qualified` circuit breaker as the primary acceptance criterion for the screener phase, not a safety net bolted on afterward** — the phase is not done until there's evidence the breaker actually fires under realistic conditions, not just evidence that the ranking pipeline runs.
2. **Instrument and report the qualification rate from the very first run**, the same way TRIG-06 tracks the quiet-day rate: what fraction of the 12-week trial period produced zero, one, two, or three qualifying names. If it is at-or-near-three every single week, that is itself the signal the threshold is wrong — stated in STATE.md's own Blockers/Concerns, and worth repeating as an explicit numeric target (e.g., a majority of weeks should qualify fewer than the maximum, or the design is suspect) rather than a vague "it should vary."
3. **Any threshold used to gate the screener's shortlist must be tuned only against data strictly prior to the tuning date, and validated against a held-out later period before being trusted** — the standard walk-forward discipline against look-ahead bias, applied here because a screener's tuning workflow is exactly the shape most prone to it.
4. **Explicitly cap the screener's effect on turnover, structurally, not just by policy.** Route every screener-surfaced candidate through the exact same minimum-holding-period and IPS turnover-ceiling machinery this project's own prior research recommended for the daily brief (v1.0 Pitfall 8) — a new position sourced from the screener is not exempt from the cooldown/turnover discipline that already governs everything else, and this should be enforced in the engine, not left to the operator's discretion under the excitement of a new idea.
5. **Apply the full liquidity/FCA/thin-name exclusion logic this project already built for the watchlist (v1.0 Pitfalls 3, 6, 18) as a hard pre-filter before any ranking happens**, not as a post-hoc quality check on whatever the ranking surfaces — the cheapest fix, per the v1.0 research's own conclusion, is never letting untradeable names compete for a ranking slot at all.
6. **Report the screener's own false-positive rate estimate, even a rough one, alongside its output** — e.g., "at this week's threshold, historical backtest suggests roughly N% of qualifying candidates over a trailing period did not sustain the setup" — so the operator sees an explicit calibration signal rather than a bare, confident-looking shortlist.

**Warning signs:**
- The shortlist is at its maximum size (3) in most or all of the first 12 weeks
- Screener-sourced candidates entering positions faster or more often than watchlist-sourced ones, with no corresponding change in win rate (unmeasurable for a long time given the ledger's current size, but the *turnover* comparison is measurable immediately)
- Any threshold tuning session that references what a candidate's price did *after* the candidate would have been flagged
- FCA-board or sub-Rp-50 or thin-liquidity names appearing in the shortlist at all
- Turnover ceiling breaches correlating in time with screener output

**Phase to address:** Weekly digest and screener phase — `nothing_qualified` instrumentation and turnover-ceiling routing are launch-blocking acceptance criteria, not follow-up work.

---

### Pitfall 10: The reflection agent will produce fluent, well-cited-looking lessons from a ledger that cannot yet support them — and a document that looks authoritative on nothing is worse than no document

**What goes wrong:**

This project's own v1.0 research already established the relevant forecasting-practice findings in detail (Tetlock's +31% hindsight-recall inflation, the wrong-side-of-maybe fallacy, the requirement that feedback be timely to produce calibration improvement) — this milestone reactivates all of them, sharpened by one new fact: the ledger holds **3 predictions, 0 graded**, and the milestone's own decision record already names this honestly for the *statistical* half of M5 while shipping the *narrative* half anyway. The specific new risk this creates:

- **A reflection agent reading thesis changes, overrides, and R3 artifacts can construct a perfectly fluent, well-organized `policy/lessons.md` with zero grounding in outcome data**, because none of its inputs — thesis diffs, override log entries, R3 synthesis text — are themselves graded against what actually happened to the price or the thesis afterward. It can say "R3 correctly weighted the NIM concern" or "the override to hold through the dividend cut proved prudent" in prose that reads exactly like an evidence-based retrospective, while being, in the strict sense, **narrative fitting** — a story constructed after the fact that feels explanatory regardless of whether it identifies a real pattern or just narrates whatever happened to occur.
- **This is precisely the "wrong-side-of-maybe" fallacy at the level of an entire document rather than a single prediction.** A thesis-change narrative is almost always interpretable, after the fact, as either "the system correctly adapted" or "the system correctly held firm" — both readings are available for almost any outcome, and a reflection agent with no calibration data to check itself against has no mechanism to distinguish a genuinely earned lesson from a coin-flip narrated confidently in one direction.
- **Because the document is titled `policy/lessons.md` and lives in `policy/` alongside `IPS.md` and `conviction-scale.md` — documents this project treats as load-bearing and authoritative — it inherits their authority by association**, even though its actual epistemic status (zero graded predictions behind it) is categorically different from the documents it sits next to. This is a documentation-architecture risk, not just a content risk: *where* the file lives shapes how much the operator trusts what's in it, independent of whether that trust is earned.
- **Serious forecasting practice (Tetlock's Good Judgment Project, and the broader superforecasting literature this project's own prior research already cites) treats reflection as strictly downstream of scored, resolved forecasts — never as a parallel, independent activity that can proceed ahead of grading.** The entire point of "keep a scorecard, then reflect on the scorecard" is that reflection without resolved outcomes has nothing to correct itself against; it is *practice without feedback*, which this project's own prior research already flags (v1.0 Pitfall 7) as actively entrenching bad patterns rather than neutrally doing nothing. Shipping the reflection agent now, while explicitly *not* shipping the statistical half, means building the half of M5 that the forecasting literature says is least trustworthy in isolation, while correctly declining to build the half that would make it trustworthy.
- **A subtler version of this risk: the reflection agent could quietly start functioning as an unaccountable rating mechanism.** If `policy/lessons.md` says things like "the system tends to underweight dividend-cut signals" or "R3's WEAKENED calls have generally proven directionally sound," that is a de facto calibration claim smuggled into a document that was scoped as narrative-only precisely because real calibration isn't ready — and it would be happening in a document R-tier or judgment-tier agents might read as established policy on a future run, quietly reintroducing the exact "N agents agreeing is one model's prior restated N times" problem this project's own prior research names for debate, except now temporally rather than structurally distributed (today's reflection agent become tomorrow's unquestioned prior).

**Why it happens:**

Because "write down what we've learned" feels like an unambiguous good and a low-risk one — it's prose, not a trading action — and because the milestone's own decision record already did the hard, honest work of separating narrative from statistics; the residual risk is not that this separation was wrong, but that *narrative alone*, done well, can still look like more than it is, and nothing about "this isn't the statistical half" stops a fluent document from being read as more authoritative than its actual evidentiary basis supports.

**How to avoid:**

1. **Put a version of the `UNCALIBRATED` banner (already a v1.0-recommended, cheap, load-bearing pattern) at the top of `policy/lessons.md` itself** — something explicit like "N predictions graded to date: 0. Every observation below is drawn from process review (did the reasoning follow the rules), not from outcome review (was the reasoning right). Treat accordingly." This single sentence is the cheapest and most important prevention available and should not be optional.
2. **Scope the reflection agent's inputs and outputs to process-conformance questions only, explicitly excluding any outcome-quality claim**, until the ledger has enough graded predictions to support one. "Did A2 cite its sources correctly," "did R3 respect the two-analyst-per-ticker routing rule," "did the override log's mandatory-reason field get filled meaningfully or with a placeholder" are all legitimate, gradeable-today questions. "Was R3's WEAKENED call on BBCA correct" is not, and the agent's own prompt/rubric should structurally prevent it from answering questions of the second kind — enforced the same way the A/R-tier boundary is enforced elsewhere in this project: by tool access and schema, not by asking nicely in a system prompt.
3. **Require every claim in `policy/lessons.md` to cite the specific artifact it's drawn from** (a thesis diff commit, an override log entry, an R3 file), with the same citation-resolution discipline (not just presence) this project's prior research already recommends for R-tier claims generally — a lesson with no traceable source is exactly the "narrative fitting" failure mode in its purest form.
4. **Set an explicit, dated trigger for re-scoping the reflection agent once real grading exists** — e.g., "at the first calibration review (the ledger's own declared 50-graded bar, or an earlier interim checkpoint the operator sets), review every existing entry in `policy/lessons.md` against what the ledger's grading actually shows, and mark or remove any lesson the outcome data contradicts." Without this trigger, a narrative-only document accumulates for a year or more and nothing ever forces it to reconcile with reality once reality becomes available.
5. **Do not let the reflection agent write anything resembling a probability, a hit-rate estimate, or a comparative "tends to be right/wrong" claim** — that is calibration language, and this milestone has explicitly and correctly decided calibration isn't ready. Enforce this as a CI-checkable rule (a pattern check for probability-flavored language, the same class of check already used for rating-language and hedged-confidence bans) rather than trusting a system prompt instruction alone.

**Warning signs:**
- Any sentence in `policy/lessons.md` that reads as a verdict on whether a past call was right, rather than a description of whether the process was followed
- The document growing without any accompanying growth in the ledger's graded-prediction count
- A future agent's prompt or context referencing `policy/lessons.md` as settled fact about system behavior
- No `UNCALIBRATED`-style banner, or a banner present but not updated to reflect the current graded count
- The operator describing the lessons file as telling them something about whether the system is "good," rather than whether it followed its own rules

**Phase to address:** Reflection agent phase — the process-only scoping and the banner are launch requirements, not hardening to add later; the dated re-scoping trigger should be written down at the same time the agent ships, tied to the ledger's existing 50-graded threshold or an earlier interim date the operator sets explicitly.

---

### Pitfall 11: Removing RISK-01/04 quietly invalidates the calibration history, the brief's rendering assumptions, and the audit trail explaining why the caps existed — deleting shipped code is a bigger blast radius than deleting a function

**What goes wrong:**

STATE.md's own Blockers/Concerns already correctly flags this as "not a config flag" — the risk here is in the specific, easy-to-miss ways a tested, shipped safety control's removal propagates beyond the lines of code that get deleted:

- **`05-CALIBRATION.md`'s 68.25% quiet-day rate was measured *with RISK-01 in the risk-check loop*.** RISK-01's single-position/sector/top-5 concentration caps firing (or not firing) on the existing 3-name book is part of what the trigger/risk engine actually did during that measurement window. Removing RISK-01 changes the risk engine's output on every historical day the calibration was measured across — which means the 68.25% figure, and the dated 2026-09-02 operator sign-off that formally accepted it, describes a system configuration that will no longer exist after this change ships. Either the number needs a footnote making this explicit, or (more rigorously) the calibration needs to be re-measured against the post-removal risk-check set before the operator can be said to have knowingly accepted a number that actually describes the new system.
- **The daily brief's risk section almost certainly has rendering logic that assumes RISK-01's output fields exist** (a concentration percentage, a breach/pass verdict, a grandfathering note) — even if the *check* is removed cleanly, a rendering path with no defensive handling for "this section's data source no longer exists" can produce a blank section, a rendering exception, or (worse, silently) a section that renders stale cached data from before the removal, none of which is caught by "the risk check no longer runs," which is the thing that's easy to verify, versus "every consumer of the risk check's output degrades gracefully," which is the thing that's easy to skip verifying.
- **RISK-04's grandfathering machinery is not just dead code once the caps it excuses are gone — it's a machine for interpreting a specific historical state (BBCA/BBRI's real concentration breach, dated and reasoned in `policy/IPS.md`) that the audit trail should preserve even after the machinery is deleted.** Deleting the code *and* the reasoning it encoded, with nothing left explaining why grandfathering existed or what specific breach it was built to excuse, erodes exactly the "never lose a thesis or the reasoning behind it" core value this project states as its central purpose — except applied to the *risk policy's* own history rather than a position's thesis.
- **Orphaned tests are not neutral — a test suite with dead assertions for RISK-01/04 either fails loudly (good, forces a decision) or, if simply deleted along with the code, erases the historical record of what those checks were actually verified to do**, which matters if a future operator (or a future version of this same operator, months later) wants to understand why concentration limits were ever enforced in the first place, or reconsiders reintroducing them.
- **`policy/IPS.md`'s Position Sizing section going stale is a distinct risk from the code going stale** — PROJECT.md's own Key Decisions table already commits to rewriting rather than silently deleting that section, which is the right instinct; the risk is that the rewrite happens as a separate, lower-priority task from the code change, and ships out of sync with it (the code removed before the policy document catches up, or vice versa), leaving a window where the two disagree about what the system's own rules actually are.

**Why it happens:**

Because "remove three risk checks" reads, at the code level, as a deletion — a small, satisfying, net-negative-lines-of-code change — and deletions don't get the same scrutiny additions do, even though removing a safety control from a running system has a larger and more subtle blast radius than adding one, precisely because everything downstream was built assuming the control's presence.

**How to avoid:**

1. **Re-run the TRIG-06 quiet-day-rate calculation against the post-removal risk-check configuration before treating the removal as complete**, and either get a fresh, dated operator sign-off on the new number (the same discipline Phase 10 already established for the *original* 68.25% acceptance) or explicitly document that the removal is judged not to materially change the historical rate and why.
2. **Audit every brief-rendering path that reads risk-check output for a defensive-missing-section case** before deleting the checks themselves — write the rendering-side defensive handling first, verify it degrades gracefully (no exception, no stale-data leak, a clear "removed by policy decision" note if a section simply no longer applies) against a *stubbed* absence of RISK-01/04 output, then remove the checks.
3. **Do not delete the RISK-01/04 test files — move them to an explicitly archived/historical location (or mark them skipped with a comment linking to the removal decision and its rationale) rather than deleting them outright**, preserving the record of what was verified and why without leaving live, dead assertions in the active suite.
4. **Rewrite `policy/IPS.md`'s Position Sizing section in the same change as the code removal, not as a follow-up task** — PROJECT.md's Key Decisions table already commits to this in principle; treat "policy doc and code are never out of sync, even briefly, across a commit boundary" as the literal acceptance criterion, not just an intention.
5. **Preserve the grandfathering machinery's *reasoning* (why BBCA/BBRI's concentration was grandfathered, when, under what expectation of eventual resolution) in a clearly-dated historical note even after the *mechanism* is deleted** — this can live in `policy/IPS.md`'s revision history, a changelog entry, or a dedicated historical-decisions file, but it should not simply cease to exist because the code that once enforced it is gone.
6. **Treat this removal as requiring the same before/after evidence discipline this project already applies to additions** — a diff showing risk-engine output on a fixed historical window, before and after the removal, confirming the only change is the absence of the three named checks and nothing else shifted incidentally.

**Warning signs:**
- The daily brief's risk section rendering blank, erroring, or showing stale data after the removal ships
- `05-CALIBRATION.md`'s 68.25% figure still being cited as current without a note about the risk-check configuration change
- RISK-01/04 test files simply absent from the repository with no trace of what they once verified
- `policy/IPS.md`'s Position Sizing section and the actual running risk-check code disagreeing about what checks exist, even briefly
- No dated record anywhere explaining why the original concentration caps existed, once the code enforcing them is gone

**Phase to address:** Concentration-cap removal phase — the calibration re-measurement, defensive rendering audit, and policy-doc rewrite should all land in the same change as the code removal, not staged across separate follow-up work.

---

### Pitfall 12: Mobile push turns a system deliberately designed to be quiet into one that buzzes a pocket, and a phone is structurally the wrong place to make the decisions this system defers to a human

**What goes wrong:**

This is the pitfall most directly in tension with the system's stated behavioral premise, and it deserves to be named plainly rather than treated as a pure delivery-mechanics problem:

- **A push notification is a stronger attention trigger than a committed markdown file the operator chooses to open.** This project's own v1.0 research (Pitfall 8) already established, with real evidence (Barber & Odean's attention-driven-trading findings, directly cited), that the daily brief's *existing* delivery already risked functioning as an attention-generating mechanism, and the mitigation adopted — notify only on action days, never on quiet days — was built specifically to counter this. **A phone push notification is a materially stronger version of the exact mechanism that mitigation exists to defuse.** Even a notification that fires only on action days (per the existing DELIV-01 design) lands with more immediacy, more interruption, and less friction-before-reading than a desktop alerter banner the operator sees only when at their Mac — the same content, delivered through a channel engineered by the entire mobile-notification industry to maximize immediate attention capture.
- **The security surface changes qualitatively, not just incrementally, the moment OAuth makes the MCP servers reachable from Claude mobile/desktop.** This project has, until now, never had a public-internet-facing endpoint of any kind — every prior MCP interaction ran locally or through a scheduled headless session on the operator's own machine. An OAuth-authenticated, publicly-reachable Cloud Run endpoint is a new attack surface for a system whose entire content is, in the project's own words, "a corpus of rated, conviction-scored recommendations" — precisely the content this project's regulatory constraint says must never be shared or published. A compromised OAuth token, a misconfigured scope, or a connector granted broader tool access than intended (this project's own prior research on Claude Code Routines already flags that connectors can use every tool including writes without asking, by default) could expose or mutate exactly the private, rated, non-distributable corpus the private-repo CI check exists to protect — except now the exposure vector is a live network service instead of a repo-visibility setting, and the existing GOV-01-style CI check has no equivalent for "is the MCP OAuth configuration scoped correctly."
- **A push notification arriving on a phone invites exactly the decision-making context this project's whole design (minimum holding periods, mandatory override reasons, deliberate cooldowns) is built to slow down.** The entire point of a written, git-committed thesis with falsifiable invalidators is to make decisions in a considered, documentable way — not in the fifteen seconds between an incoming notification and swiping it away or acting on it from a phone, away from the fuller context (open positions, IPS limits, prior overrides) more naturally reviewed at a desk. Making the system reachable and actionable from a phone doesn't just add convenience — it adds a decision-making mode this project has never had to design guardrails against before, because it never previously existed.
- **Notification fatigue is a real and separate risk on top of the above**, independent of the attention-mechanism concern: any push channel that fires more often than the operator wants to be interrupted trains the same "stop reading the alert" behavior this project's own v1.0 research already documented for scheduled-job alerting generally (Pitfall 12) — except here the cost of being ignored is higher, because the content being ignored is specifically the action-required cases the whole system exists to surface.

**Why it happens:**

Because "let me check this from my phone" is a genuinely useful, low-risk-sounding convenience feature in almost every other kind of system, and it's easy to reason about mobile delivery purely as a UX/infrastructure problem (does the push arrive reliably, does the OAuth flow work) without connecting it back to the behavioral premise this specific project has spent real engineering effort (cooldowns, quiet-day delivery, minimum holding periods) protecting.

**How to avoid:**

1. **Preserve the existing action-day-only notification discipline exactly, and treat any proposal to notify more often (e.g., "just let me check in whenever") as a regression against the behavioral premise, not a feature request to accommodate.** Mobile delivery should not, by itself, be a reason to loosen the notify-only-on-action-days rule this project already earned through the v1.0 research and DELIV-01's design.
2. **Explicitly design the mobile/push surface as read-and-review, not read-and-act.** A push notification's deep link should open the brief for reading; any action the operator takes as a result (an override, a rating change) should route through the same mandatory-free-text-reason, `commit_decision()`-gated path that already exists — never a mobile-optimized shortcut that skips friction the desktop path has. If a phone-native shortcut for overrides is ever considered, it should be held to a higher bar of deliberate friction than the existing path, not a lower one.
3. **Scope the OAuth connector as narrowly as this project's own prior research already recommends for exactly this scenario** — split read-only (`idx-data`) and read-write (`idx-journal`) access at the connector level, and explicitly exclude `idx-journal`'s write tools from any routine or connector configuration that doesn't specifically need them, per this project's own prior research on Claude Code Routines' default-enabled tool access.
4. **Add a CI or deployment-time check analogous to the existing repo-visibility check, but for the OAuth-facing MCP surface** — something that asserts the deployed connector's granted scopes match an explicit, reviewed allowlist, so a scope drift doesn't happen silently the way a repo-visibility flip could before that check existed.
5. **Treat the mobile-delivery feature's own success metric as "the operator's behavior around trade frequency and minimum holding period is unchanged, not merely convenient"** — instrument turnover and the minimum-holding-period discipline specifically in the weeks after mobile delivery ships, the same way the screener's turnover effect should be tracked, since both features carry the same structural risk relative to the behavioral premise.
6. **Document explicitly, in policy, that action items requiring judgment (an override, a rating change, an invalidator judgment call) are expected to be made from a full-context review, not from a phone in isolation** — not enforceable in code, but worth writing down for the same reason the "disagreement ritual" mitigation for automation bias in v1.0's research is worth writing down: a stated norm, even an unenforced one, is a real and cheap mitigation.

**Warning signs:**
- Any proposal to notify on quiet days "since it's easy now that we have push"
- The mobile path allowing an override or rating change with less friction (fewer required fields, no mandatory reason) than the desktop path
- OAuth connector scopes broader than the minimum needed, discovered only during a security review rather than checked automatically
- Turnover or minimum-holding-period metrics shifting in the weeks after mobile delivery ships, with no corresponding change in market conditions
- The operator describing having acted on something "from my phone, in the moment" as routine rather than exceptional

**Phase to address:** Mobile/push delivery phase — the notify-discipline preservation and OAuth scope-check are launch requirements; the turnover/behavioral instrumentation should be watched starting the week this feature ships, not retrofitted after a drift is noticed.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|---|---|---|---|
| Point the existing connection string at Neon and call the migration done | Fast cutover | Row-by-row write loops become minutes-long under WAN latency; no batching, no cold-start retry | Never — batch writes and add cold-start retry before cutover |
| Split `commit_decision()`'s multi-file transaction into separate `createCommitOnBranch` calls because it maps more naturally onto separate Python functions | Simpler call sites | Reintroduces the exact partial-multi-file-write / dual-write hazard the architecture forbids | Never |
| Retry a failed GraphQL mutation immediately, same request, no HEAD re-check | Simple retry loop | Cannot distinguish "I already succeeded" from "someone else wrote first"; risks duplicate commits or lost writes | Never without an idempotency token and a HEAD-content check first |
| Build pattern/structure code directly against `pivot_high`/`pivot_low`'s formation date | Simpler joins, no new columns | Silent lookahead leakage into "current" structure and pattern claims | Never — add and use a confirmed-date column from the start |
| Tune pattern-detection thresholds by eyeballing the existing 3-name book | Patterns "look right" quickly | Overfits to a non-representative sample; golden tests built against the same names can't catch it | Only as a first draft, with synthetic fixtures and a firing-rate check required before ship |
| Resample daily bars into weekly/monthly without re-deciding raw-vs-adjusted explicitly | Trivial pandas call | Silently reactivates the v1.0 auto_adjust/rights-issue corruption at a coarser, harder-to-spot grain | Never |
| Let the screener's shortlist size vary organically without instrumenting the qualification-rate distribution from day one | Nothing extra to build up front | "Template always fills" becomes invisible until months of turnover data make it obvious the hard way | Never — instrument from run 1 |
| Let `policy/lessons.md` include any hit-rate, probability, or "tends to be right" language | Feels like richer, more useful lessons | Smuggles unearned calibration into a document scoped explicitly to avoid it | Never before real graded predictions exist |
| Delete RISK-01/04 test files outright along with the code | Cleaner test suite | Erases the record of what those checks verified and why they existed | Never — archive/skip with a linked rationale instead |
| Loosen the notify-only-on-action-days rule because mobile push makes notifying easier | Feels like using the new capability fully | Directly reactivates the attention-driven-trading risk this project's own research already spent effort mitigating | Never |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|---|---|---|
| **Neon (cloud Postgres)** | Assume the pooled connection string eliminates cold-start latency for all traffic shapes | Pooling helps steady-state QPS; the "first query after long idle" shape (nightly batch, first mobile query of the day) still pays wake latency — retry explicitly on cold start |
| **Neon (cloud Postgres)** | Migrate without checking the current database size against the free tier's 0.5GB ceiling | Measure size first; it may already force a paid tier decision before autosuspend behavior is even reachable as a design question |
| **Cloud Run (MCP servers)** | Assume `min-instances=0` cold start and Neon's autosuspend cold start are independent, additive-but-manageable | They stack on the first request of the day; either accept and document the latency or budget for disabling autosuspend on the MCP-facing branch |
| **GitHub GraphQL `createCommitOnBranch`** | Mock the GraphQL client in tests instead of exercising a real scratch repo | Build a contract test against a real, disposable repo — a mocked client cannot prove anything about rate limiting, network partition, or concurrent-writer behavior |
| **GitHub GraphQL `createCommitOnBranch`** | Retry on any error with the same `expectedHeadOid`, no state re-check | Re-fetch HEAD and inspect the latest commit's content/idempotency token before retrying or declaring conflict |
| **GitHub GraphQL API (rate limits)** | Retry-immediately in a tight loop after a secondary-rate-limit response | Respect `Retry-After` explicitly; treat rate-limit responses as a distinct outcome category from both "success" and "conflict" |
| **Claude mobile/desktop OAuth connector** | Grant the connector default access to every configured MCP tool, including `idx-journal` writes, for convenience | Scope connectors narrowly; exclude write tools from any connector/routine that doesn't specifically need them |
| **A2 / TA evidence payload** | Let A2 consume new structured evidence types without extending the citation-resolution CI check to cover them | Every new evidence type (zones, patterns, divergence pivots, setups) must be covered by the numeric-equality citation check before A2 is allowed to cite it |
| **Weekly/monthly resampling** | Resample whichever `close` column happens to be in scope | Explicitly resample the self-computed adjusted series only, with a comment referencing the v1.0 adjustment-discipline finding |
| **Screener threshold tuning** | Tune thresholds by checking what a backtested candidate did afterward | Tune only on data strictly prior to the tuning date; validate against a later, untouched period before trusting the threshold |

## Performance Traps

*Scale is still modest — a 3-5 name book, a ~963-ticker universe touched weekly (not daily), daily bars. The traps here are about latency and correctness under a new network topology and a new evidence volume, not raw throughput.*

| Trap | Symptoms | Prevention | When It Breaks |
|---|---|---|---|
| Row-by-row DB writes over a WAN link to Neon | `run_date()` wall-clock time balloons far beyond added RTT | Batch every write path into multi-row upserts before cutover | Immediately on cutover if unaddressed |
| Cold-start-on-every-invocation for a once-daily batch job | Spurious first-step failures that clear on retry | Explicit retry-with-backoff on the very first query of each run; a pre-run wake ping | Immediately, every night, until fixed |
| Screener ranking 963 tickers with unbounded per-ticker LLM-adjacent compute | Weekly run time and token cost creeping | Compute-plane ranking at zero tokens for the full universe; LLM touches only the shortlist of ≤3, per the milestone's own design decision | The first week the screener runs against the full universe, if the zero-token discipline isn't actually enforced in code |
| Multi-timeframe pattern recomputation over full history on every run | Job duration creeping as more tickers/timeframes are added | Incremental compute keyed on `ENGINE_VER` and new bars only, mirroring the existing indicator-recompute discipline | As soon as weekly/monthly joins the existing daily recompute load |
| Repeated GraphQL mutations retried in a tight loop after a transient failure | Secondary rate-limit errors compounding on top of the original failure | Exponential backoff, explicit `Retry-After` handling, and a capped retry budget per logical transaction | The first sustained network hiccup during a real write-heavy run |

## Security Mistakes

| Mistake | Risk | Prevention |
|---|---|---|
| OAuth connector granted default access to every MCP tool including `idx-journal` writes | A compromised mobile session or misconfigured scope can mutate the thesis/ledger corpus from the public internet | Split read-only and read-write servers at the connector level; explicitly exclude write tools from routines/connectors that don't need them |
| No deployment-time check on the MCP OAuth scope configuration | Scope drift ships silently, unlike the existing repo-visibility CI check which would catch an equivalent drift for the repo | Add an explicit scope-allowlist check analogous to the existing GOV-01 repo-visibility gate |
| Secrets in four environments (Mac `.env`, Cloud Run Secret Manager, Neon credentials, GitHub PAT/App) rotated on inconsistent schedules | A credential rotated in one place silently breaks the one write path that still depends on the old value, discovered only on next use | A single tracked rotation-date file spanning all four environments, extending the existing credential-expiry practice |
| GitHub PAT/App credential used for the CAS write path over-scoped beyond the single branch/repo it needs | A compromised token has broader blast radius than the CAS design requires | Scope the credential to the minimum repo/branch permission the `createCommitOnBranch` path actually needs |
| Publicly-reachable Cloud Run MCP endpoint treated as equivalent-risk to the prior local-only, scheduled-headless-session design | The system's first-ever public network attack surface is added without a corresponding first-ever external security review | Treat the OAuth cutover as requiring its own explicit security review, not an extension of existing local-only trust assumptions |

## UX Pitfalls

*The user is one person, on a Mac and now also a phone; the interface is markdown reports, chat, and now push.*

| Pitfall | User Impact | Better Approach |
|---|---|---|
| Push notification fires with the same immediacy regardless of whether it's a genuine action-required day | Reactivates the attention-driven-trading mechanism this project's own research already spent effort mitigating | Preserve action-day-only notification discipline exactly; treat any loosening as a regression |
| Mobile path allows an override with less friction than desktop (fewer required fields, faster tap-through) | Decisions this system is designed to slow down get made faster from a phone, in the wrong context | Route every action through the same mandatory-reason, `commit_decision()`-gated path regardless of device |
| A2's technical-analysis prose grows longer and more confident purely because it has more to cite | Reads as more authoritative without being more correct; erodes the "evidence-tier only" boundary rhetorically even while respecting it literally | Cap length/density; extend hedge-language and rating-language CI checks to the new evidence surface |
| Screener shortlist always fills to its maximum | Trains the operator to expect and act on weekly ideas regardless of actual quality | Instrument and report the qualification-rate distribution from run 1; treat a rate near 100% as a bug, not a feature |
| `policy/lessons.md` reads with the same authority as `IPS.md`/`conviction-scale.md` | Unearned trust in narrative-only conclusions drawn from zero graded predictions | A prominent, accurate `UNCALIBRATED`-style banner naming the actual graded count, updated automatically |
| Daily brief's risk section renders blank or stale after RISK-01/04 removal | Looks like a bug or a data gap rather than a deliberate policy change | Explicit, reviewed "no longer applicable by policy decision" rendering, not a silent absence |

## "Looks Done But Isn't" Checklist

- [ ] **Cloud-migrated ETL:** Often "works" in a quick manual test but never load-tested against realistic WAN latency for a full `run_date()` invocation — verify total wall-clock time against a documented budget, not just "it completed"
- [ ] **Neon cutover:** Often sized against today's row count only — verify against the free tier's actual storage ceiling and re-confirm after a realistic backfill, not just the current dataset
- [ ] **GraphQL CAS:** Often tested only for the happy path (a clean write with no contention) — verify a deliberately injected response-loss scenario resolves correctly by re-reading git history, not by trusting the retry "probably worked"
- [ ] **GraphQL CAS:** Often tested with a mocked client — verify the contract test hits a real, disposable GitHub repo
- [ ] **Market-structure/pivot code:** Often built directly against pivot formation dates — verify a confirmed-date column exists and every downstream consumer uses it, not the formation date
- [ ] **Golden tests for TA engine:** Often snapshot-only (same output as last time) — verify at least one test explicitly replays a fixture using only data available as-of a historical date and confirms no repainting
- [ ] **Pattern-confidence scoring:** Often validated only against real historical tickers — verify synthetic, hand-constructed positive and negative fixtures exist for every pattern family
- [ ] **Multi-timeframe resampling:** Often assumes whichever `close` column is in scope — verify the resampling code explicitly documents and tests raw-vs-adjusted-series choice
- [ ] **CA replay test coverage:** Often scoped to daily bars only — verify an equivalent replay test exists at weekly/monthly grain before the multi-timeframe engine ships
- [ ] **Screener `nothing_qualified` breaker:** Often present in code but never observed to actually fire — verify it has fired at least once in a realistic trial period, not just that the code path exists
- [ ] **Screener turnover routing:** Often assumed to inherit the existing minimum-holding-period/cooldown machinery — verify a screener-sourced candidate is actually routed through the same checks as a watchlist-sourced one, in code, not by assumption
- [ ] **Reflection agent scoping:** Often drifts from "process conformance" into "outcome quality" language over time — verify a CI check exists for probability/hit-rate-flavored language, not just a one-time prompt review
- [ ] **RISK-01/04 removal:** Often verified only by "the check no longer fires" — verify every brief-rendering path that consumed its output degrades gracefully, and that `05-CALIBRATION.md`'s quiet-day figure is either re-measured or explicitly annotated as pre-removal
- [ ] **Mobile OAuth scope:** Often granted broadly "to make it work" during initial setup and never revisited — verify the deployed scope matches a written, reviewed allowlist
- [ ] **Mobile notification discipline:** Often loosened quietly once push is technically easy — verify the shipped behavior still matches the action-day-only rule under real production conditions, not just the design intent

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---|---|---|
| GraphQL CAS produces a duplicate commit | MEDIUM | Identify the duplicate via idempotency-token comparison; the git history is append-only so no data is lost, but downstream `thesis_hash` consumers referencing the wrong duplicate need manual reconciliation |
| GraphQL CAS silently drops a write (response lost, retry logic absent or wrong) | HIGH | The only recovery is re-deriving intended state from upstream sources (the position file's prior state, the event log) and re-issuing the write by hand — this is exactly why the spike-first, idempotency-token-first prevention matters |
| Neon sizing exceeded mid-migration | LOW-MEDIUM | Upgrade to Neon Launch (documented as the accepted fallback in STATE.md); re-verify autosuspend behavior on the new tier before assuming the migration is complete |
| Weekly/monthly bars found to be built on the wrong (raw vs adjusted) series after ship | MEDIUM-HIGH | Recompute with an `ENGINE_VER` bump; re-run the CA replay test at weekly/monthly grain; review any pattern/structure calls made during the corrupted window |
| Pattern-detection thresholds discovered to have been tuned against the current 3-name book only | MEDIUM | Rebuild threshold-tuning using synthetic fixtures and a held-out validation period; re-run the full golden suite with an `ENGINE_VER` bump; do not treat existing golden snapshots as ground truth for correctness, only for reproducibility |
| Screener's `nothing_qualified` breaker never fires in the trial period | LOW to fix, MEDIUM to notice | Tighten thresholds against a walk-forward validation set; the trial period's own turnover data is the real signal — check it even if nobody flagged the breaker issue directly |
| `policy/lessons.md` found to contain outcome-quality claims | LOW | Strike the offending claims; add the CI language check that should have caught them; this is cheap precisely because the document is prose, not code with downstream dependents |
| RISK-01/04 removal found to have broken brief rendering | LOW-MEDIUM | Add the defensive rendering that should have shipped with the removal; no data is lost, but the gap between removal and fix is a period the brief was silently degraded |
| Mobile notification discipline found to have drifted (notifying on quiet days) | LOW to fix, MEDIUM to undo behaviorally | Revert to action-day-only immediately; the harder recovery is any turnover increase that occurred during the drift window, which cannot be undone, only measured and accounted for going forward |

## Pitfall-to-Phase Mapping

| # | Pitfall | Prevention Phase | Verification |
|---|---|---|---|
| 1 | Residential-to-cloud ETL latency/partial-failure amplification | Cloud migration phase | One full trial week run dual-target (local + cloud) before cutover; batched-write round-trip count measured, not assumed |
| 2 | Neon autosuspend vs. nightly-batch and mobile-pull traffic shapes | Cloud migration phase | Cold-start retry logic exercised deliberately; database size checked against tier ceiling before cutover |
| 3 | Secrets/clock/log sprawl across four environments | Cloud migration phase | A cross-environment health check exists and is used at least once before cutover is declared complete |
| 4 | GraphQL CAS retry/idempotency/rate-limit failure modes | Cloud migration (CAS) phase — first spike, hard prerequisite | A deliberately injected lost-response scenario resolves correctly against a real scratch repo, verified by re-reading git history |
| 5 | Pivot lookahead / repainting in market structure and patterns | TA engine phase, before Tier 1 ships | A walk-forward golden test proves no historical-date output changes as later data arrives |
| 6 | Unfalsifiable pattern/confidence scoring, overfitting to the existing 3-name book | TA engine phase | Synthetic positive/negative fixtures exist per pattern family; a pattern-firing-rate metric is live from the first ship |
| 7 | Richer evidence payload increases A2's apparent confidence without increasing correctness | TA engine phase, re-verified at screener phase | Citation-resolution CI check extended to every new evidence type; length/hedge-language checks pass against synthetic violations |
| 8 | Multi-timeframe resampling mixes adjustment regimes | TA engine phase (Tier 1, multi-timeframe item) | CA replay test extended to weekly/monthly grain, using the same real historical rights issues already in the daily fixture set |
| 9 | Screener as a multiple-comparisons machine wired into a stay-silent system | Weekly digest and screener phase | `nothing_qualified` breaker observed to actually fire in a realistic trial; turnover-ceiling routing verified in code |
| 10 | Reflection agent produces fluent lessons with no outcome grounding | Reflection agent phase | `UNCALIBRATED`-style banner present and accurate; CI check blocks probability/hit-rate language; a dated re-scoping trigger is written down |
| 11 | Risk-check removal blast radius (calibration, rendering, audit trail) | Concentration-cap removal phase | Quiet-day rate re-measured or explicitly annotated; brief rendering degrades gracefully against a stubbed absence; RISK-01/04 tests archived, not deleted |
| 12 | Mobile push reactivates attention-driven trading; new public attack surface | Mobile/push delivery phase | Notification behavior matches action-day-only rule under real conditions; OAuth scope matches a written, reviewed allowlist |

---

## Sources

**VINN's own prior research and build history (HIGH confidence — this project's own verified findings)**
- `.planning/milestones/v1.0-research/PITFALLS.md` — the twenty v1.0 pitfalls this document explicitly reactivates and extends for v2.0's specific new surface area (rights-issue/adjustment corruption, ARA/ARB regime contamination, thin-liquidity indicator distortion, hindsight bias and the falsification loop, automation bias, citation-hallucination-via-presence-checking, alert fatigue)
- `.planning/PROJECT.md` — Current Milestone, Key Decisions (the CAS-design history: proven local flock in Phase 8, the explicit "no production prior art" note on the GraphQL redesign, the screener gate being found circular, the calibration deferral reasoning), Constraints, behavioral-premise framing
- `.planning/STATE.md` — Blockers/Concerns naming the CAS filesystem loss, Cloudflare egress risk, Neon 0.5GB sizing, `nothing_qualified` as a gate not a metric, `ENGINE_VER` discipline, and concentration-cap removal blast radius as the six risks this milestone itself already flagged
- `VINN Technical Analysis Enhancement — Implementation Request.md` — the operator's own stated constraints against overfitting, against arbitrary scoring, and for evidence-tier-only A2 output, which this document verifies against rather than assumes will be self-enforcing

**Cloud infrastructure (MEDIUM confidence — official docs, not verified against VINN's own production traffic)**
- Neon documentation on connection latency, auto-suspend/scale-to-zero behavior, and connection pooling — https://neon.com/docs/connect/connection-latency, https://neon.com/blog/using-neons-auto-suspend-with-long-running-applications
- GitHub GraphQL API rate-limit documentation (primary points-based limit and secondary rate limits triggered by rapid sequential mutations) — https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api
- GitHub community discussion on `createCommitOnBranch` usage patterns — https://github.com/orgs/community/discussions/24599

**Forecasting/behavioral-finance literature (HIGH confidence — peer-reviewed, already verified and cited in this project's own v1.0 research; reapplied here to the reflection agent and screener)**
- Tetlock, *Expert Political Judgment*; Tetlock & Gardner, *Superforecasting* — hindsight-bias inflation, wrong-side-of-maybe fallacy, feedback-timeliness requirement for calibration
- Barber & Odean and related attention-driven-trading literature, as already cited in v1.0's own Pitfall 8 — reapplied here to mobile push as a stronger version of the same mechanism

**Explicitly marked as inference, not sourced**
- The specific latency/failure-mode predictions for VINN's own `daily_engine.py` under WAN conditions (Pitfalls 1-3) — reasoned from the codebase's documented current behavior plus general distributed-systems practice, not measured against VINN's actual cloud traffic, which does not yet exist
- The GraphQL CAS failure-mode analysis (Pitfall 4) — reasoned from GitHub's documented API behavior plus general distributed-systems CAS practice; **this project's own PROJECT.md already states plainly that no production prior art exists for this specific design, and this research did not find any either**
- The pattern-firing-rate and screener-qualification-rate numeric thresholds suggested throughout — reasoned analogies to this project's own TRIG-06 quiet-day-rate precedent, not independently derived or benchmarked

---
*Pitfalls research for: VINN v2.0 — Cloud, Technical Depth & Idea Generation milestone*
*Researched: 2026-09-12*
