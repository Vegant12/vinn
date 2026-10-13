# Phase 26: Mobile & Push Delivery - Context

**Gathered:** 2026-10-13
**Status:** Ready for planning

<domain>
## Phase Boundary

The daily brief, weekly digest and screener output reach the operator's iPhone as a push notification, and the mobile connector is read-only by a reviewed, written allowlist that CI checks against the deployed service. Digest and screener *content* ships in Phase 27; this phase builds only their delivery path.
</domain>

<decisions>
## Implementation Decisions

### Read-only enforcement (DELIV-08, DELIV-09)
- **D-01:** The mobile/desktop connector is a **separate read-only Cloud Run service** that mounts only read tools. Write tools do not exist on that URL (enforced by absence, not by a filter). The existing `idx-journal` service keeps its write tools for routines/desk use; Claude Code stdio is unchanged.
- **D-02:** The written allowlist lives in the repo (`policy/` file; exact name/format is planner's choice) and is the reviewed source of truth.
- **D-03:** CI calls the **deployed** read-only service's `tools/list` and fails on any difference from the allowlist, in either direction (extra or missing tool), by analogy to `.github/workflows/repo-visibility.yml`.
- **D-04:** CI authenticates with a **static, narrowly-scoped bearer token** accepted by the read-only service for `tools/list` only, stored as a GitHub Actions secret. It must not grant any tool call. Add it to the secret-rotation tracking list.
- **D-05:** Phase 14/16 auth carries over: FastMCP `GitHubProvider` OAuth + `Vegant12` numeric-ID allowlist, fail closed, OAuth bookkeeping in Neon, no secret in any cloud-environment variable visible to a routine.

### Push channel selection (DELIV-06)
- **D-06:** Device is **iPhone**. ntfy's iOS delivery path is unconfirmed in research, so test it first.
- **D-07:** The channel is chosen from a real test, not a preference: a **real scheduled job** (launchd or Cloud Scheduler) sends a test to **both ntfy and Telegram** on the installed phone apps. Pass = arrives on the lock screen with the app closed, within a stated latency, on **two separate days**. The result and chosen channel are recorded before any production push depends on it.

### Daily push content and ack (DELIV-05)
- **D-08:** Push body is **headline + link only, no position detail**: the same quiet/action headline as today's `compose()` output plus a link to the brief. Tickers, sizes and convictions never transit the third-party relay.
- **D-09:** Phone push is **added** alongside the Mac `alerter`; both fire from the same `compose()` output. `ack_at` stays Mac-only (no phone Acknowledge, no new write surface). Phone read-rate is not measured; record this as a known gap.
- **D-10:** Action-day-only notification discipline is preserved exactly (one push per run day, none on holidays/SKIPPED).

### Weekly digest and screener delivery (DELIV-07)
- **D-11:** **One combined weekend push** (Saturday morning WIB) covering digest and screener.
- **D-12:** A "nothing changed" week or a `nothing_qualified` screener result sends **no push**; the artifacts are still committed and readable by asking.

### Claude's Discretion
- Allowlist file name/format; static-token mechanics and rotation entry.
- INT-03 (asking VINN about the book from mobile/desktop with thesis + indicators + policy together): not discussed; planner/researcher should treat the read-only service plus the existing idx-data connector as the surface and verify it live.
- Whether a weekly-job failure/absence alert is added (silence on quiet weeks makes "quiet" and "broken" indistinguishable). Recommended: mirror the daily watchdog; flag to the operator in planning.
- Reconcile wording: the roadmap says "no notification on quiet days" but `notify_daily.py` currently sends a self-contained quiet-day body and DELIV-02 was never observed live. Planner must confirm which behavior the phone push follows and surface it rather than silently picking.
- Where the push is dispatched from (Mac launchd after the daily run vs Cloud Scheduler).
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Delivery
- `scripts/notify_daily.py` — pure `compose()` and `alerter` dispatch to extend with a phone channel
- `scripts/ack_callback.py` — `ack_at` mutation guard (stays Mac-only)
- `.planning/REQUIREMENTS.md` §Delivery, §Interactive — DELIV-05..09, INT-03

### Connector scope and CI
- `.github/workflows/repo-visibility.yml` — pattern for the tool-scope CI gate
- `.planning/phases/14-idx-data-to-cloud-run-read-only/14-CONTEXT.md` — OAuth/GitHubProvider pattern, secrets rule
- `.planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-CONTEXT.md` — allowlist D-05/D-06, read-tool list, OAuth KV table
- `.planning/research/SUMMARY.md` — ntfy vs Telegram, unconfirmed iOS delivery
- `.planning/research/PITFALLS.md` — secret-rotation sprawl, friction-increasing pushes

### Project
- `.planning/ROADMAP.md` Phase 26 success criteria; `CLAUDE.md` regulatory constraint (output is never shared or published)
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `compose()` in `scripts/notify_daily.py`: pure Notification builder; add a second transport without changing composition.
- `repo-visibility.yml`: template for a deployed-state CI gate.
- Phase 14/16 FastMCP auth module and Neon OAuth KV: reuse for the read-only service.

### Established Patterns
- Compose is pure, dispatch is the only side effect; list-argv dispatch, never shell strings.
- Live-observed proof over architectural inference (validation deploy first, then replace).

### Integration Points
- Daily engine run log row feeds the daily push; Phase 27 digest/screener jobs feed the weekend push.
</code_context>

<specifics>
## Specific Ideas

No specific requirements beyond the decisions above.
</specifics>

<deferred>
## Deferred Ideas

- Phone-side Acknowledge / phone read-rate measurement: adds a write surface; revisit after DELIV-08 is proven.
</deferred>

---

*Phase: 26-mobile-push-delivery*
*Context gathered: 2026-10-13*
