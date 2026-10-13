# Phase 26: Mobile & Push Delivery - Research

**Researched:** 2026-10-13
**Domain:** FastMCP 4.x Cloud Run read-only connector + CI tool-scope gate; phone push transport (ntfy / Telegram) from launchd
**Confidence:** MEDIUM-HIGH (repo structure HIGH; fastmcp mechanics HIGH from installed source 4.0.10; ntfy hosted-iOS path MEDIUM, and it is exactly what D-07's test must settle)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** The mobile/desktop connector is a **separate read-only Cloud Run service** that mounts only read tools. Write tools do not exist on that URL (enforced by absence, not by a filter). The existing `idx-journal` service keeps its write tools for routines/desk use; Claude Code stdio is unchanged.
- **D-02:** The written allowlist lives in the repo (`policy/` file; exact name/format is planner's choice) and is the reviewed source of truth.
- **D-03:** CI calls the **deployed** read-only service's `tools/list` and fails on any difference from the allowlist, in either direction (extra or missing tool), by analogy to `.github/workflows/repo-visibility.yml`.
- **D-04:** CI authenticates with a **static, narrowly-scoped bearer token** accepted by the read-only service for `tools/list` only, stored as a GitHub Actions secret. It must not grant any tool call. Add it to the secret-rotation tracking list.
- **D-05:** Phase 14/16 auth carries over: FastMCP `GitHubProvider` OAuth + `Vegant12` numeric-ID allowlist, fail closed, OAuth bookkeeping in Neon, no secret in any cloud-environment variable visible to a routine.
- **D-06:** Device is **iPhone**. ntfy's iOS delivery path is unconfirmed in research, so test it first.
- **D-07:** The channel is chosen from a real test, not a preference: a **real scheduled job** (launchd or Cloud Scheduler) sends a test to **both ntfy and Telegram** on the installed phone apps. Pass = arrives on the lock screen with the app closed, within a stated latency, on **two separate days**. The result and chosen channel are recorded before any production push depends on it.
- **D-08:** Push body is **headline + link only, no position detail**: the same quiet/action headline as today's `compose()` output plus a link to the brief. Tickers, sizes and convictions never transit the third-party relay.
- **D-09:** Phone push is **added** alongside the Mac `alerter`; both fire from the same `compose()` output. `ack_at` stays Mac-only (no phone Acknowledge, no new write surface). Phone read-rate is not measured; record this as a known gap.
- **D-10:** Action-day-only notification discipline is preserved exactly (one push per run day, none on holidays/SKIPPED).
- **D-11:** **One combined weekend push** (Saturday morning WIB) covering digest and screener.
- **D-12:** A "nothing changed" week or a `nothing_qualified` screener result sends **no push**; the artifacts are still committed and readable by asking.

### Claude's Discretion
- Allowlist file name/format; static-token mechanics and rotation entry.
- INT-03: treat the read-only service plus the existing idx-data connector as the surface and verify it live.
- Whether a weekly-job failure/absence alert is added. Recommended: mirror the daily watchdog; flag to the operator in planning.
- Reconcile wording: roadmap says "no notification on quiet days" but `notify_daily.py` sends a quiet-day body and DELIV-02 was never observed live. Planner must confirm which behavior the phone push follows and surface it rather than silently picking.
- Where the push is dispatched from (Mac launchd after the daily run vs Cloud Scheduler).

### Deferred Ideas (OUT OF SCOPE)
- Phone-side Acknowledge / phone read-rate measurement: adds a write surface; revisit after DELIV-08 is proven.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DELIV-05 | Daily brief reaches phone as push | Section "Push dispatch": pure `to_phone()` over `compose()`, dispatched from `notify_daily.main` on the Mac |
| DELIV-06 | Channel chosen only after real E2E test from a real scheduled job | Section "Channel probe": launchd probe job, both channels, human-observed lock-screen result, recorded file gates production |
| DELIV-07 | Weekly digest + screener reach phone on own cadence | Section "Weekend push": transport-only `notify_weekly.py` + Saturday launchd + silence rules + absence alert |
| DELIV-08 | Mobile connector read-only by written allowlist | Section "Read-only service": new `idx-journal-ro` module mounting `reads.register` only, read-scoped PAT |
| DELIV-09 | CI asserts deployed tool scope == allowlist | Section "CI gate": `tools/list` via fastmcp Client + CI-only bearer verifier + guard middleware |
| INT-03 | Ask VINN from mobile/desktop; answers cite thesis+indicators+policy | Section "INT-03": two connectors, live manual verification + tool-call logging as evidence |
</phase_requirements>

## Summary

Everything the phase needs is a thin extension of existing code. `idx-data` is already read-only (18 tools, all reads) and already deployed behind `GitHubProvider`. `idx-journal` registers 8 read tools (`reads.register`) and **5** write tools (`writes.register`: `update_position`, `append_event`, `write_analysis_artifact`, `commit_decision`, `write_lessons`) in `mcp_servers/idx_journal/server.py::_register_all`. Phase 16's CONTEXT said "four write tools"; the code has five. The allowlist must be generated from the code, not from that doc. [VERIFIED: codebase grep]

D-01 is implemented by a new module `mcp_servers/idx_journal_ro/server.py` that is a copy of `idx_journal/server.py` with `writes.register` removed, deployed as a third entry in `infra/cloud_run.json` through the unchanged `scripts/deploy_cloud_run.py` (one image, `IDX_MCP_MODULE` selects the module; `Dockerfile` needs no change). Defence in depth: give that service a **read-only** fine-grained GitHub PAT (Contents: read) so even a registration bug cannot write.

The one genuinely tricky piece is D-04. In fastmcp 4.0.10, `AuthMiddleware.on_list_tools` **filters** the list using the same check that guards calls, and `operator_only` checks the numeric `sub`. A CI token that is not the operator would therefore see an EMPTY `tools/list` (not an error), and a naive "allow it" check would also allow calls. The fix is a small `AuthMiddleware` subclass keyed on the token's `client_id`: CI principal gets an unfiltered list and is denied everything else; operator behaves exactly as today. This must be proven by an in-process test before deploy.

For push, hosted ntfy's iOS path is the unconfirmed risk and Telegram has the better auth model (bot token required to send; topic-as-password on ntfy). Both are tested in a launchd probe; neither provides a delivery receipt, so the pass criterion is human-observed and recorded in a file that production code checks. Dispatch from the Mac (inside `notify_daily.main`) because the run-log row, brief, `.env` and launchd already live there.

**Primary recommendation:** New `idx-journal-ro` service (reads only, read-only PAT) + CI-only hashed bearer token verified by a `MultiAuth` verifier and a client-id-keyed `AuthMiddleware` subclass; push dispatched from the Mac via a pure `to_phone()` and a transport function reused by the probe, daily and weekly jobs; channel selection gated by a recorded probe result.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Read-only connector scope | API/Backend (Cloud Run FastMCP) | CI (GitHub Actions) | Scope enforced by tool absence on the service; CI verifies deployed state |
| Allowlist source of truth | Repo (`policy/`) | — | Reviewed in git, matches "diff history is the product" |
| tools/list drift gate | CI (GitHub Actions) | Deploy script (post-deploy check) | Same role as repo-visibility.yml |
| Daily push composition | Mac engine (pure `compose`) | — | Run-log row and brief are Mac/git artifacts |
| Push dispatch | Mac (launchd -> notify_daily) | Third-party relay (ntfy/Telegram) | Reuses existing dispatch side-effect site, `.env` secrets |
| Weekly push | Mac (launchd Saturday) | Relay | Phase 27 content; transport only here |
| Push-channel probe | Mac launchd job | Operator's phone | D-07 demands real scheduled job -> real app |
| Mobile Q&A (INT-03) | Claude mobile/desktop connectors | idx-data + idx-journal-ro | Surface is two read-only connectors |
| Absence detection (weekly) | CI cron (GitHub Actions) | — | Mirrors daily-watchdog; Mac cannot detect its own absence |

## Standard Stack

### Core (all already in `pyproject.toml`; no new runtime deps required)
| Library | Version | Purpose | Why |
|---------|---------|---------|-----|
| fastmcp | 4.0.10 installed, `>=4.0.8,<5` | `MultiAuth`, `TokenVerifier`, `AuthMiddleware`, `Client` | [VERIFIED: .venv import + source read] Provides every needed primitive |
| httpx | existing (0.28.x) | POST to ntfy.sh / Telegram API | Already used for non-IDX HTTP; list-argv-style discipline = fixed URL, no shell |
| pydantic-settings | existing | New settings (`push_*`, `mcp_ci_token_sha256`) | Matches `engine/config.py` fail-fast pattern |
| pytest | 9.1.1 (`engine/tests`) | All tests | existing |

### Supporting
| Tool | Purpose | Note |
|------|---------|------|
| `gcloud` 578.0.0, `gh`, `alerter`, `uv`, `curl` | Deploy, secrets, Mac notification | [VERIFIED: command -v] all present on this Mac |
| `hmac.compare_digest`, `hashlib.sha256` (stdlib) | CI token compare | Do not use `StaticTokenVerifier`: its own docstring says "Never use this in production - tokens are stored in plain text" and it stores the token itself |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New service (D-01, locked) | Tag/filter on idx-journal | Locked out; filter != absence |
| ntfy | Telegram | Chosen only by D-07 test. Prior: Telegram has real auth (bot token to send, private chat); ntfy hosted free relies on topic-as-password |
| Mac dispatch | Cloud Scheduler + Cloud Run job | Needs run-log/brief access from cloud (GitHub read token, new job); adds a 4th secret environment. Only justified if Mac-awake risk is unacceptable for the weekend push |

**Installation:** none. `uv sync --frozen` already covers it.

## Architecture Patterns

### System Architecture Diagram

```
 DAILY PUSH
 launchd 20:00/22:00 WIB -> run_daily.sh -> daily_engine.run_date
   -> commits brief + run_log row
   -> notify_daily.main(--date)
        read_run_log -> compose(row) -> Notification|None   (pure, unchanged)
              |-> alerter dispatch (unchanged; ack stays Mac-only)
              '-> to_phone(notification,row,brief_url) -> PhonePush|None  (pure, NEW)
                       -> push_transport.send(PhonePush) [httpx POST]  (only side effect)
                              -> ntfy.sh/<secret-topic>  OR  api.telegram.org/bot<T>/sendMessage
                                    -> FCM/APNs (ntfy) | Telegram -> iPhone lock screen
                       failure => stderr + rc 0 (never fails the run)

 WEEKEND PUSH
 launchd Sat 08:00 WIB -> notify_weekly.main -> read Phase-27 summary inputs
   -> compose_weekly() -> None if (digest nothing-changed AND screener nothing_qualified)
   -> same push_transport.send     ;  GH Actions Sat cron: weekly-watchdog (absence alert)

 READ-ONLY CONNECTOR + CI GATE
 Claude mobile/desktop --OAuth(GitHubProvider, sub in allowlist)--> idx-journal-ro (reads only)
                                                              \-> idx-data (already read-only)
 GH Actions (repo-visibility-style) --Bearer CI token--> idx-journal-ro /mcp
        initialize + tools/list  -> unfiltered list for CI principal
        diff(list, policy/mobile-tool-allowlist.yml) -> fail on extra OR missing
        CI principal tools/call -> denied by guard middleware
```

### Recommended Project Structure
```
mcp_servers/idx_journal_ro/{__init__,server}.py   # reads.register only
mcp_servers/_common/ci_token.py                   # CITokenVerifier + ToolScopeMiddleware
policy/mobile-tool-allowlist.yml                  # D-02 (see format below)
scripts/check_tool_scope.py                       # shared by CI + post-deploy
scripts/push_transport.py (or engine/delivery/)   # send(PhonePush); probe CLI
scripts/notify_weekly.py                          # transport-only weekend job
launchd/com.idxresearch.pushprobe.plist, ...weeklypush.plist
.github/workflows/tool-scope.yml, weekly-watchdog.yml
.planning/phases/26-.../26-PUSH-CHANNEL-RECORD.md # D-07 evidence; code reads chosen channel
```
Keep `compose()` and `Notification` untouched; add new pure functions beside them. Put the transport in a module importable by tests with an injected `post` callable (same pattern as `run=`/`ack=`/`opener=` in `notify_daily.main`).

### Pattern 1: Read-only server module
**What:** Copy of `idx_journal/server.py`; `_register_all` imports only `reads`. Label `service_label="idx-journal-ro"`, `FastMCP("idx-journal-ro", ...)`. `validate_http_settings` message mentions Contents read/write; the ro variant should require a PAT but not claim write.
**Config:** new `infra/cloud_run.json` entry (`module`, `secret_prefix: vinn-idx-journal-ro`, own `github_oauth_client_id`, `allowed_github_ids: 135119143`, `oauth_kv_table: mcp_oauth_kv_journal_ro`, `extra_secrets: {IDX_GITHUB_TOKEN: vinn-idx-journal-ro-github-token, IDX_MCP_CI_TOKEN_SHA256: vinn-idx-journal-ro-ci-token-sha256}`). `secrets_flag` already supports `extra_secrets` with the `^IDX_[A-Z0-9_]+$` rule. [VERIFIED: deploy_cloud_run.py]
**Operator prerequisites (cannot be automated):** a third GitHub OAuth App (callback = new service URL; existing apps are per-service), read-only fine-grained PAT, Secret Manager secrets, and add `mcp_oauth_kv_journal_ro` to `KV_TABLES` in `scripts/provision_cloud_run_db_role.py` (hardcoded 2-tuple at line 50) so the DB role gets access. Follow the Phase 14/16 "validation deploy first, then replace" pattern: deploy, verify live, only then point the connector at it.
**Existing idx-journal on Cloud Run:** remove it from the claude.ai mobile/desktop connector list (it keeps writes for routines/desk). Otherwise "read-only on the phone" is false in practice. Add this as an explicit verification step.

### Pattern 2: CI-only token, tools/list only (D-04) -- the load-bearing design
**Facts from source (fastmcp 4.0.10):**
- `MultiAuth(server=<GitHubProvider>, verifiers=[...])` tries the server first, then verifiers; routes/OAuth metadata come from the server. [VERIFIED: `.venv/.../server/auth/auth.py` L636+]
- `AuthMiddleware.on_list_tools` runs the check per tool and **drops** tools that fail; it does not raise. `on_call_tool/on_read_resource/on_get_prompt` enforce the same check. STDIO is skipped. [VERIFIED: `.../middleware/authorization.py`]
- `operator_only` in `_common/auth.py` returns False for any token whose `sub` is not allowlisted, so a CI token would get `tools: []` under the existing middleware. [VERIFIED]
- `AccessToken.client_id` is available via `get_access_token()`; `StaticTokenVerifier` shows the claim shape (`AccessToken(token, client_id, scopes, claims=...)`).

**Design:**
1. `CITokenVerifier(TokenVerifier)`: `verify_token(token)` -> compute `sha256(token)`, `hmac.compare_digest` against `settings.mcp_ci_token_sha256` (hex); on match return `AccessToken(token=..., client_id="vinn-ci-toollist", scopes=[], claims={"ci": True})` with **no `sub`**. Server stores only the hash (Secret Manager), so env/log exposure of the server does not reveal the token. Missing setting => verifier not mounted (fail closed: CI gate then fails loudly, which is correct).
2. `build_auth` returns `MultiAuth(server=GitHubProvider(...), verifiers=[CITokenVerifier])` for the ro service only. Do not change the idx-data / idx-journal behaviour (`build_auth` keeps a flag, default off).
3. `ToolScopeMiddleware(AuthMiddleware)`: if `get_access_token().client_id == CI_CLIENT_ID`: `on_list_tools` returns the unfiltered `call_next` result; `on_call_tool`, `on_read_resource`, `on_get_prompt`, list resources/prompts/templates return empty or raise `AuthorizationError`. Otherwise `super()`. Make the guard the only middleware on this service so ordering cannot matter.
4. Also add a tool-name-only logging middleware on `on_call_tool` (stderr -> Cloud Logging); it doubles as INT-03 evidence (Cloud Run request logs alone show only `POST /mcp`).
**Residual:** the HTTP transport itself accepts the CI token for `initialize`, which is harmless. Test explicitly that CI token + `tools/call get_position` fails. Confidence MEDIUM until the in-process test exists (my reading of source, not yet executed).

### Pattern 3: Allowlist file (D-02) and CI gate (D-03)
Format (Claude's discretion, recommended): `policy/mobile-tool-allowlist.yml`
```yaml
# Reviewed source of truth for tools exposed to Claude mobile/desktop. CI compares the DEPLOYED services.
services:
  idx-journal-ro:   # exactly mcp_servers/idx_journal/tools/reads.py registrations
    - get_position
    - list_positions
    - list_watchlist
    - read_policy
    - get_open_predictions
    - read_analysis_artifacts
    - journal_health
    - get_lessons
  idx-data:         # optional second section; idx-data is already read-only
    - get_quote  # ... 18 names; generate from code, do not hand-type
forbidden: [update_position, append_event, write_analysis_artifact, commit_decision, write_lessons]
```
`forbidden` is a belt-and-braces assertion: independent of the diff, any tool with a write name fails the job and gives a readable error. Include `idx-data` in the gate too (INT-03 depends on it; D-03 says "the deployed read-only service" -- covering both costs one extra request). [Names verified by grep; 8 reads, 5 writes, 18 idx-data tools.]

Gate script (`scripts/check_tool_scope.py`, reused by workflow and by a post-deploy step): use `fastmcp.Client(url, auth=<token>)` -> `list_tools()` (handles initialize, `Accept` negotiation and stateless HTTP; raw JSON-RPC over `curl` needs the `Accept: application/json, text/event-stream` header and is more brittle). Compute `set(actual) - set(allowed)` and `set(allowed) - set(actual)`; print both; exit 1 if either is non-empty. Retry with backoff up to ~90 s for Cloud Run cold start (`--min-instances=0`, `--timeout=300`); distinguish "unreachable" from "drift" in the error title. Verify the exact `Client` `auth=` bearer-string behaviour with Context7/docs in the first task (not exercised here). [ASSUMED: `Client(url, auth="<token>")` sends a Bearer header]

Workflow `tool-scope.yml`, modelled on repo-visibility.yml: triggers `push` (paths: `mcp_servers/**`, `policy/mobile-tool-allowlist.yml`, `infra/**`), `workflow_dispatch`, `schedule` daily off-the-hour; `permissions: contents: read`; secrets `VINN_CI_TOOLSLIST_TOKEN` + URL from `infra/cloud_run.json` (project number is not secret). Use `::error title=...::` annotations. Note a push that changes tools before redeploy will fail by design (deployed state is what is tested); document "deploy, then re-run" in RUNBOOK. The daily schedule backstop catches out-of-band drift.

### Pattern 4: Push dispatch (DELIV-05, D-08..D-10)
- Add pure `to_phone(notification: Notification, row: RunLogRow, *, brief_url: str | None) -> PhonePush | None` next to `compose()`. Same title string and the headline-only message; never include `tickers_covered`. **Caution:** today's quiet-day message embeds `len(tickers_covered)` (a count, not tickers) and the PARTIAL/FAILED message embeds `row.errors[0][:80]`, which can contain arbitrary text (could include ticker/path). Phone body for failures must be the count only ("N step(s) failed"), not the error string. [VERIFIED: notify_daily.py compose]
- `PhonePush(title, body, click_url, priority)`; transport formats per channel. ntfy: `POST https://ntfy.sh/<topic>` with `Title`, `Click`, `Priority` headers, body text; hosted limit 4096 bytes [CITED: docs.ntfy.sh/publish]. Telegram: `POST https://api.telegram.org/bot<token>/sendMessage` JSON `{chat_id, text, disable_web_page_preview: true}`; response `ok` boolean [CITED: core.telegram.org/bots/api, request shape; sendMessage param list not re-read here -- ASSUMED].
- Link: `https://github.com/Vegant12/vinn/blob/main/reports/daily/<date>.md` (remote `origin` = `Vegant12/vinn`, private repo: opens in the GitHub app only for the operator). The existing `open_url` is `file://` and useless on a phone. Reveals only owner/repo/path to the relay.
- Dispatch inside `notify_daily.main` after composing, injected `phone_send=` callable for tests; any exception/non-2xx is logged to stderr and returns 0 (T-07-24 spirit: delivery never fails the run). Settings (`SecretStr`, never logged): `IDX_PUSH_CHANNEL` (`ntfy|telegram|none`, default none), `IDX_NTFY_TOPIC`, `IDX_TELEGRAM_BOT_TOKEN`, `IDX_TELEGRAM_CHAT_ID`. Default `none` + the probe-record gate = nothing production depends on an unchosen channel.
- `daily_engine` already skips re-notify via `skip_if_complete` on an OK day; PARTIAL->retry may push twice. Accept and document.

### Quiet-day behavior: surface to operator (do NOT pick silently)
Conflict: Roadmap SC2 and DELIV-01 wording say no notification on quiet days; code sends a quiet banner (title "no change"); D-10 says "preserved exactly". Recommendation for the planner to put to the operator as a checkpoint question: **phone push = action days + PARTIAL/FAILED only; no phone push on quiet or SKIPPED days** (matches roadmap, minimizes friction per PITFALLS, quiet-vs-broken is covered because FAILED/PARTIAL push and the GH watchdog alerts on absence). Mac `alerter` stays exactly as is. The alternative (phone mirrors quiet banner) is a one-line change in `to_phone`. Record the answer in the plan.

### Pattern 5: Weekend push (DELIV-07, D-11, D-12) -- transport only
- `scripts/notify_weekly.py`: `compose_weekly(digest, screener) -> PhonePush | None` pure; returns None when digest is "nothing changed" AND screener is `nothing_qualified` (D-12). Define the input as a tiny typed dataclass/JSON contract (e.g., `{"digest_changed": bool, "digest_headline": str, "screener_status": "candidates"|"nothing_qualified", "candidate_count": int}`) that Phase 27 will populate; Phase 26 ships it with fixture-driven tests and a no-op when the input file is absent. Combined headline only; link to `reports/weekly/<date>.md`.
- Scheduling hazard (VERIFIED): `pmset -g sched` shows exactly one repeating event, `wakepoweron 7:55PM weekdays only`; RUNBOOK says `pmset repeat` allows exactly one. The Mac is therefore **not woken on Saturday morning**; launchd fires missed calendar intervals on next wake (coalesced), so a Saturday 08:00 job fires late or when the operator opens the Mac. Options for planner: (a) accept, plus absence alert; (b) Friday-evening run computes the weekend inputs and the Saturday job is scheduled push via ntfy's server-side delayed delivery (hosted ntfy supports a delay header [ASSUMED from training; verify at docs.ntfy.sh/publish "Scheduled delivery"]; Telegram has no equivalent) -- only viable if ntfy wins D-07; (c) Cloud Scheduler job (adds cloud-side read access to the repo). Recommend (a) with the weekly watchdog, and name option (b) as a follow-up; this needs operator acknowledgement.
- Absence alert (Discretion item): add `weekly-watchdog.yml` (GitHub Actions, Saturday evening WIB cron) that checks the weekly artifact for the week exists in git (not a push receipt: quiet weeks legitimately send no push). Phase 27 supplies the artifact path; Phase 26 can ship the workflow with the check parameterized and skipped until the artifact exists, or defer the workflow to Phase 27 and record that decision. Recommended: ship it in Phase 27 where the artifact exists, but state in Phase 26 plan that quiet == broken until then.

### Anti-Patterns to Avoid
- Using the operator OAuth path for CI (needs a browser) or committing the CI token.
- Registering write tools and filtering them out (violates D-01).
- Sending `row.errors[0]`, tickers, sizes or convictions to the relay (D-08).
- Making the push result affect the run's exit status or `ack_at`.
- Choosing the channel in code before the probe record exists.
- Building shell strings for curl/gcloud (project rule: list argv).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| MCP protocol client for the gate | raw JSON-RPC over curl | `fastmcp.Client` | Handles initialize, SSE/JSON responses, stateless HTTP |
| Token verification plumbing | custom ASGI auth | `MultiAuth` + `TokenVerifier` subclass | Keeps `GitHubProvider` routes intact |
| Token compare | `==` | `hmac.compare_digest` over SHA-256 | Timing safety, hash-at-rest |
| Secret injection | env literals | `extra_secrets` / `--set-secrets` in `deploy_cloud_run.py` | CLOUD-06 by construction |
| Notification retries/queueing | outbox or retry daemon | single best-effort POST (+1 retry) | One push per day; watchdog covers absence |
| Weekly absence monitor | custom phone ack | GH Actions cron like daily-watchdog | Existing pattern |

**Key insight:** enforcement by *absence* plus a *deployed-state* diff is the whole design; any filter-based or conventions-based control is exactly what the locked decisions rule out.

## Runtime State Inventory
Not a rename/refactor phase. Omitted. (New state created: Secret Manager secrets x3, GitHub Actions secret x1, one GitHub OAuth App, Neon table `mcp_oauth_kv_journal_ro`, Mac `.env` push settings, two launchd agents.)

## Common Pitfalls

### Pitfall 1: CI token sees an empty tool list and the gate "passes" or "fails" misleadingly
**What goes wrong:** `operator_only` filters `tools/list` for non-allowlisted principals; empty list vs allowlist gives "missing: everything" or, if the allowlist were also empty, a false pass.
**How to avoid:** `ToolScopeMiddleware` (above); gate asserts `len(actual) > 0` and the allowlist is non-empty; unit test proves CI token lists N tools and cannot call.
**Warning signs:** CI reports every tool "missing".

### Pitfall 2: Static token that grants more than list
**What goes wrong:** Token accepted at the transport layer lets `tools/call` through because the only authz check was `sub in allowlist` (it has no `sub`, so actually denied) or a future refactor loosens it.
**How to avoid:** Explicit deny in the guard + test `call_tool` with CI token fails. Also a periodic live negative check in the gate script (attempt `get_position`, expect denial).

### Pitfall 3: Cold start makes CI flaky
**How to avoid:** retry/backoff within a time budget; `timeout-minutes` on the job; distinguish unreachable vs drift.

### Pitfall 4: Deployed drift after push
**What goes wrong:** Code merged but not redeployed => gate red; or deployed stale code (STATE.md notes idx-data/idx-journal still run pre-Phase-17 code until redeployed). **How to avoid:** deploy script step + RUNBOOK ordering; gate is intentionally about deployed state.

### Pitfall 5: ntfy topic-as-password and hosted iOS delivery
**What goes wrong:** Anyone who learns the topic can read and publish; docs say a random topic name is "as good as a good password" with a 60-burst/1 per 10 s limit, and server logs retain topic names and IPs [CITED: docs.ntfy.sh/faq]. iOS: docs describe instant iOS delivery via Firebase->APNs for the upstream path (self-hosted servers send only a message-ID poll and the app fetches content; hosted ntfy.sh's own-message path is not explicitly described in the docs I could read) and mention an iOS app "bare bones and a little buggy" [CITED: docs.ntfy.sh/config, /faq]. **How to avoid:** >=128-bit random topic stored as `SecretStr`, headline-only body (D-08), real probe on the installed app; re-subscribe the topic if nothing arrives (documented known issue) [CITED: docs.ntfy.sh/known-issues].

### Pitfall 6: Telegram specifics
Bot token in `.env` is a send credential for the bot; chat_id obtained after the operator messages the bot (`getUpdates`); content transits Telegram servers unencrypted at rest relative to bots (no E2E for bot chats) [ASSUMED]. Bot can only message chats that started it, which is a stronger access model than ntfy's.

### Pitfall 7: launchd probe realities (from RUNBOOK)
launchd cannot wake the Mac; stdout/stderr paths must be on the boot volume; PATH needs `/opt/homebrew/bin`; plist hours are system-local. Reuse the plist template/installation procedure (`launchd/com.idxresearch.dailyengine.plist`, RUNBOOK "Phase 7"). Schedule the probe inside the existing awake window (e.g., 20:05 WIB weekdays) on two different days, or add a one-off `StartCalendarInterval` with Day/Month.

### Pitfall 8: Silent weekly = indistinguishable from broken (D-12)
See Weekend push; at minimum record the known gap.

### Pitfall 9: Secrets sprawl (PITFALLS.md #3)
Add rows to the rotation-tracking file/RUNBOOK rotation sections for: CI token (GH Actions secret + sha256 in Secret Manager; rotate = generate, hash, `gcloud secrets versions add`, `restart idx-journal-ro`, update GH secret), the ro PAT, push topic/bot token, and the third OAuth App secret. Note the RUNBOOK rule: restart required after every secret rotation.

## Code Examples

### Guard middleware skeleton (verify against source before use)
```python
# Source: fastmcp 4.0.10 server/middleware/authorization.py (read) + server/auth/auth.py MultiAuth
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import AuthMiddleware

CI_CLIENT_ID = "vinn-ci-toollist"

class ToolScopeMiddleware(AuthMiddleware):
    def _is_ci(self) -> bool:
        t = get_access_token()
        return t is not None and t.client_id == CI_CLIENT_ID

    async def on_list_tools(self, context, call_next):
        if self._is_ci():
            return await call_next(context)      # unfiltered: the CI gate must see everything
        return await super().on_list_tools(context, call_next)

    async def on_call_tool(self, context, call_next):
        if self._is_ci():
            raise PermissionError("ci principal may list tools only")  # use fastmcp's AuthorizationError
        return await super().on_call_tool(context, call_next)
    # same deny for on_read_resource / on_get_prompt; empty for list_resources/prompts/templates
```
(`get_access_token` import path and the exact exception type to confirm against the installed package in task 1; `authorization.py` already imports both.)

### CI gate core
```python
import asyncio, os, sys, yaml
from fastmcp import Client

async def deployed_tools(url: str, token: str) -> set[str]:
    async with Client(url, auth=token) as c:       # [ASSUMED] bearer-string auth form
        return {t.name for t in await c.list_tools()}

actual = asyncio.run(deployed_tools(url, os.environ["VINN_CI_TOOLSLIST_TOKEN"]))
allowed = set(yaml.safe_load(open("policy/mobile-tool-allowlist.yml"))["services"]["idx-journal-ro"])
extra, missing = actual - allowed, allowed - actual
if extra or missing:
    print(f"::error title=MOBILE TOOL SCOPE DRIFT::extra={sorted(extra)} missing={sorted(missing)}")
    sys.exit(1)
```

### Push transport (ntfy)
```python
# Source: docs.ntfy.sh/publish (headers Title, Priority, Click; 4096-byte message limit)
httpx.post(f"https://ntfy.sh/{topic}", content=body.encode(), headers={"Title": title, "Click": url, "Priority": "default"}, timeout=10)
```
Non-ASCII in headers (the title contains an em dash) needs care: ntfy accepts RFC 2047-style encoded headers or JSON publishing; prefer **JSON publish** (`POST https://ntfy.sh/` with `{"topic","title","message","click","priority"}`) [ASSUMED from training; verify in docs] to avoid header-encoding bugs.

## Channel probe design (DELIV-06 / D-07)
- `scripts/push_probe.py --channel ntfy|telegram` sends a body containing a UTC `sent_at` and probe id, nothing sensitive; `push_probe` run by a **launchd** agent (not by hand) on two different days, firing both channels a few minutes apart.
- Neither service returns a device-delivery receipt (publish 200 / Telegram `ok:true` only prove relay acceptance) [VERIFIED reasoning from docs]. So the pass criterion is operator observation: lock screen, app closed, phone locked, with a stated latency threshold (planner must propose one, e.g., <= 60 s, and the operator confirms). Record `{day, channel, sent_at, seen_at, latency_s, app_closed, locked, pass}` x2 per channel in `26-PUSH-CHANNEL-RECORD.md` plus chosen channel.
- Automated test asserts: probe CLI composes the right request per channel (injected transport), the launchd plist template parses (`plutil -lint`), and **production dispatch refuses to enable unless the record file declares a chosen channel with 2 passing days** (a test reading the record and the setting). This is the code-level guard for "recorded before any production push depends on it".
- Decision rule for the plan: pick ntfy only if it passes on both days and the operator accepts topic-as-password given headline-only content; otherwise Telegram. If both pass, prefer Telegram for the auth model (planner may state this prior; the operator confirms).

## INT-03 verification
- Surface: `idx-data` + `idx-journal-ro` connectors on claude.ai (OAuth via `CLAUDE_REDIRECT_URIS`, both pinned callback hosts already cover claude.ai and claude.com). Custom connectors are added at the account level and appear in the mobile app [CITED: support.claude.com custom connectors article via CLAUDE.md STACK refs; mobile-specific behavior ASSUMED -- verify live].
- Live check script (manual, recorded in a verification doc): from Claude mobile and from Claude desktop, ask a fixed question on a real position, e.g. "What is my thesis on <TICKER>, what do current indicators say, and what do my policy limits say about sizing?" Pass = answer cites (a) thesis text via `get_position`, (b) live indicators via `get_indicators`/`get_technical_setup`, (c) policy via `read_policy`/`get_risk_report`. Evidence: tool-name log lines in Cloud Logging for both services (from the logging middleware) + screenshots. Also try "commit a decision for <TICKER>" and record that no write tool exists.
- Gotcha: STATE.md says the deployed services still run pre-Phase-17 code; redeploy idx-data before INT-03 or `read_policy` will advertise stale names. Operator action.
- Keep tool descriptions/`instructions` on the ro server telling the model that it is read-only and which tool answers which question; low effort, improves multi-source answers.

## State of the Art

| Old | Current | Impact |
|-----|---------|--------|
| `StaticTokenVerifier` for tokens | custom hashed-token verifier | avoids plaintext-at-rest |
| Mac-only alerter | alerter + phone relay | D-09 |
| (unknown) ntfy iOS | Firebase->APNs push, poll-fetch model for self-hosted | test decides |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `fastmcp.Client(url, auth="<token>")` sends Bearer | CI gate | Use `BearerAuth`/headers instead; trivial |
| A2 | ntfy JSON publish (`POST /` with JSON body) works on hosted ntfy.sh | Transport | Fall back to header-encoded publish |
| A3 | ntfy hosted supports delayed delivery (Delay header) | Weekend push (b) | Option (b) unavailable |
| A4 | Telegram bot messages are not E2E and sendMessage params (`chat_id,text,disable_web_page_preview`) | Pitfall 6 | Minor |
| A5 | Custom connectors added on claude.ai appear and work in the mobile app | INT-03 | INT-03 fails live; Phase 14 may already have confirmed mobile -- check 14 verification record |
| A6 | `AuthMiddleware` subclass override approach lets CI see an unfiltered list (read from source, not executed) | Pattern 2 | Need alternative (separate middleware replacing AuthMiddleware) |
| A7 | launchd coalesces and fires missed calendar jobs on wake | Weekend push | RUNBOOK text agrees ("coalesce into a single run on next wake") -- low risk |
| A8 | Hosted ntfy.sh iOS message path publishes content via Firebase->APNs (docs I could read describe the self-hosted poll-request path only) | Channel | That is what D-07 tests |
| A9 | Telegram per-chat send rate (~1 msg/s) is irrelevant at 1-2 msgs/day | Transport | None |

## Open Questions (RESOLVED)

1. **Quiet-day phone behavior** (RESOLVED) -- action + failure only as default; operator confirms in Plan 08 Task 2 step 2 (`PHONE_PUSH_QUIET_DAYS`, Plan 04).
2. **Weekend wake** -- `pmset repeat` has one slot (weekday 19:55). Saturday 08:00 job runs only if the Mac is awake. Accept (a), or pursue ntfy delay / cloud dispatch? (RESOLVED) -- accept (a): Saturday push fires late on next wake; recorded as a known gap in Plan 05 docstring and Plan 08 RUNBOOK; Plan 08 Task 2 step 5 makes the operator acknowledge it.
3. **Does the allowlist also cover idx-data?** Recommended yes (second section); D-03 literally names only "the read-only service". (RESOLVED) -- yes, both services are covered (Plans 03/07/08 gate and logging cover idx-data and idx-journal-ro).
4. **Was mobile ever live-confirmed in Phase 14/16?** Check `14-*` verification docs and RUNBOOK for a recorded mobile test; INT-03 may reuse the pattern. (RESOLVED) -- yes: 14-VERIFICATION.md (CLOUD-03, row 3) and 14-08-SUMMARY.md record that the operator connected the idx-data `VINN` connector on desktop and on Claude mobile (~40 min later, no re-auth) and called a read tool, log-corroborated. Mobile custom connectors are therefore proven live for the OAuth pattern; the idx-journal-ro connector and the three-source cited answer are still verified fresh in Plan 08 Task 3 (INT-03).
5. **Latency threshold** for D-07 pass: planner to propose, operator to confirm. (RESOLVED) -- proposed 60 s in Plan 04 record file; operator confirms in Plan 06 (`threshold_confirmed: true`).
6. **Weekly watchdog placement** (Phase 26 vs 27). (RESOLVED) -- deferred to Phase 27 (planner decision 4); recorded as a known gap in Plans 05 and 08.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| gcloud | deploy/secrets | yes | 578.0.0 | — |
| gh | CI secret mgmt | yes | — | — |
| alerter | Mac notification | yes | installed | — |
| uv / python venv | tests | yes | fastmcp 4.0.10 | — |
| iPhone + ntfy app + Telegram app | D-07 probe | not verifiable from here | — | operator must install; blocking for DELIV-06 |
| Telegram bot (BotFather) / ntfy topic | probe | not created | — | operator step |
| Third GitHub OAuth App; read-only PAT | DELIV-08 service | not created | — | operator steps, blocking |
| Mac awake on Saturday AM | DELIV-07 | no (pmset weekdays only) | — | see Open Question 2 |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 (+ syrupy present) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`, `testpaths=["engine/tests"]`, markers `integration`, `live` |
| Quick run command | `uv run pytest engine/tests/test_notify_daily.py engine/tests/test_idx_journal_auth.py -x` |
| Full suite command | `uv run pytest` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DELIV-05 | `to_phone` returns None for SKIPPED, headline-only body, no tickers/error text; dispatch failure returns rc 0 | unit | `uv run pytest engine/tests/test_notify_phone.py -x` | Wave 0 |
| DELIV-05 | alerter path unchanged (compose byte-identical) | unit | `uv run pytest engine/tests/test_notify_daily.py -x` | exists |
| DELIV-06 | probe CLI builds correct request per channel; production enable guard reads record file | unit | `uv run pytest engine/tests/test_push_probe.py -x` | Wave 0 |
| DELIV-06 | real scheduled job -> real phone, 2 days x 2 channels | manual-only (no delivery receipt exists) | record in 26-PUSH-CHANNEL-RECORD.md | Wave 0 |
| DELIV-07 | `compose_weekly` None on nothing-changed + nothing_qualified; one combined push otherwise | unit | `uv run pytest engine/tests/test_notify_weekly.py -x` | Wave 0 |
| DELIV-08 | ro server registers exactly the 8 read tools; no write names; startup fails closed without PAT/OAuth/allowlist | unit (in-process FastMCP `Client`) | `uv run pytest engine/tests/test_idx_journal_ro.py -x` | Wave 0 |
| DELIV-08 | allowlist file == tools registered in code (read-only server) | unit | same file | Wave 0 |
| DELIV-09 | CI token lists all tools, cannot `call_tool`; wrong/missing token rejected; operator behavior unchanged | unit | `uv run pytest engine/tests/test_ci_token_scope.py -x` | Wave 0 |
| DELIV-09 | gate script: extra tool -> exit 1, missing -> exit 1, equal -> 0, empty list -> fail | unit (mock client) | `uv run pytest engine/tests/test_check_tool_scope.py -x` | Wave 0 |
| DELIV-09 | deployed service matches allowlist | live (CI) | `uv run python scripts/check_tool_scope.py` | Wave 0 |
| INT-03 | mobile + desktop cited-answer check | manual-only (requires Claude apps); evidence = Cloud Logging tool-name lines + screenshots | verification doc | Wave 0 |

### Sampling Rate
- **Per task commit:** the touched test file(s), `-x`
- **Per wave merge:** `uv run pytest`
- **Phase gate:** full suite green + `tool-scope` workflow green against the deployed service + recorded probe and INT-03 evidence before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/test_notify_phone.py`, `test_push_probe.py`, `test_notify_weekly.py`
- [ ] `engine/tests/test_idx_journal_ro.py`, `test_ci_token_scope.py`, `test_check_tool_scope.py` (model on `test_idx_journal_auth.py`, offline lazy asyncpg pool)
- [ ] `policy/mobile-tool-allowlist.yml` and a test that derives the code-side tool names for comparison
- [ ] negative test proving a deliberately added write tool fails the gate (mutation-style, DELIV-09 "proven to fire")
- Framework install: none

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | GitHubProvider OAuth; CI hashed bearer token; fail closed on missing settings |
| V3 Session Management | limited | stateless HTTP; FastMCP JWT + Neon KV (existing) |
| V4 Access Control | yes | numeric-id allowlist (operator); CI principal list-only guard; read-only PAT; tool absence |
| V5 Input Validation | yes | Pydantic settings; allowlist YAML `safe_load`; fixed URLs for push |
| V6 Cryptography | yes | SHA-256 + `compare_digest`; secrets via Secret Manager; never hand-roll |
| V7/V9 Logging/Comms | yes | log tool names only, never args/tokens; HTTPS only |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Leaked CI token used to call tools | Elevation | list-only guard, hash at rest, rotation entry, negative test |
| Write tool leaks onto mobile surface | Tampering | absent from ro module, read-only PAT, CI diff + `forbidden` list |
| ntfy topic guessed/leaked | Info disclosure | 128-bit random topic as SecretStr, headline-only body, rotate by new topic |
| Telegram bot token leaked | Spoofing | `.env` 600 perms, rotate via BotFather |
| Sensitive data to third-party relay | Info disclosure | D-08 content rule + test asserting no tickers/error text |
| Secret in logs/CI output | Info disclosure | gitleaks already in ci.yml; GH secrets masking; never echo token |
| Third OAuth App redirect abuse | Spoofing | `CLAUDE_REDIRECT_URIS` pinned (existing) |
| Repo going public via link in push | Info disclosure | repo-visibility gate exists; link is to a private repo path |

## Project Constraints (from CLAUDE.md)
- Repo must stay private; output never shared or published (push content is headline-only, link is to the private repo).
- No dual-write; theses authoritative in git, read through journal MCP, never a Postgres cache (ro service reads via GraphQLBackend, Neon only for OAuth bookkeeping).
- Infra under $50/month: a third Cloud Run service at `min-instances=0` is free-tier; ntfy/Telegram free.
- If journal MCP unreachable, LLM pipelines abort (ro service is for humans; do not wire routines to it).
- Use list argv, never shell strings; never print to stdout in `mcp_servers/` (stdio protocol rule; use logging).
- FastMCP 3/4 docs only; SSE deprecated; streamable HTTP.
- GSD workflow: file edits go through GSD commands (execute-phase).
- Free-tier only; Python 3.13; ruff/mypy conventions.

## Sources

### Primary (HIGH)
- Codebase: `mcp_servers/_common/auth.py`, `idx_journal/server.py`, `idx_journal/tools/{reads,writes}.py`, `idx_data/server.py`, `scripts/deploy_cloud_run.py`, `infra/cloud_run.json`, `Dockerfile`, `scripts/notify_daily.py`, `.github/workflows/{repo-visibility,daily-watchdog,ci}.yml`, `RUNBOOK.md` (rotation, launchd), `launchd/`, `pmset -g sched`
- Installed fastmcp 4.0.10 source: `server/middleware/authorization.py`, `server/auth/auth.py` (MultiAuth), `server/auth/providers/jwt.py` (StaticTokenVerifier)

### Secondary (MEDIUM)
- https://docs.ntfy.sh/faq/ (topic-as-password, rate limit, iOS app caveat)
- https://docs.ntfy.sh/config/ (iOS upstream/poll-request mechanism: only message ID sent upstream; instant delivery via Firebase -> APNs)
- https://docs.ntfy.sh/publish/ (headers, 4096-byte limit)
- https://docs.ntfy.sh/known-issues/ (iOS issues; re-subscribe fix)
- https://core.telegram.org/bots/api (URL shape; sendMessage section not retrievable in fetch)

### Tertiary (LOW)
- Training knowledge for Telegram sendMessage params, ntfy JSON publish and delayed delivery (tagged ASSUMED)

## Metadata

**Confidence breakdown:**
- Standard stack / reuse path: HIGH (read the code)
- CI-token/middleware design: MEDIUM (source-read, to be proven by test)
- ntfy hosted iOS delivery: MEDIUM-LOW (unconfirmed by design; D-07 resolves)
- Weekend scheduling constraint: HIGH (`pmset` observed)
- INT-03 mobile behavior: MEDIUM-LOW (live-only)

**Research date:** 2026-10-13
**Valid until:** 2026-11-12 (fastmcp 4.x and ntfy iOS app move fast; re-check fastmcp pin and ntfy docs)
