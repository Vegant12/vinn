---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
reviewed: 2026-10-02T00:00:00Z
depth: standard
files_reviewed: 25
files_reviewed_list:
  - .dockerignore
  - .gcloudignore
  - engine/config.py
  - engine/journal/backend.py
  - engine/journal/frontmatter_io.py
  - engine/journal/graphql_backend.py
  - engine/journal/message.py
  - engine/journal/paths.py
  - engine/ledger/store.py
  - infra/cloud_run.json
  - mcp_servers/_common/__init__.py
  - mcp_servers/_common/auth.py
  - mcp_servers/_common/client_storage.py
  - mcp_servers/idx_data/auth.py
  - mcp_servers/idx_data/client_storage.py
  - mcp_servers/idx_journal/backends.py
  - mcp_servers/idx_journal/health.py
  - mcp_servers/idx_journal/server.py
  - mcp_servers/idx_journal/tools/reads.py
  - mcp_servers/idx_journal/tools/writes.py
  - pyproject.toml
  - scripts/deploy_cloud_run.py
  - scripts/probe_graphql_journal.py
  - scripts/provision_cloud_run_db_role.py
  - scripts/verify_no_plaintext_secrets.py
findings:
  critical: 0
  warning: 5
  info: 5
  total: 10
status: issues_found
---

# Phase 16: Code Review Report

**Reviewed:** 2026-10-02
**Depth:** standard
**Files Reviewed:** 25
**Status:** issues_found

## Summary

The auth layer is sound: GitHubProvider is the authentication gate, redirect URIs are pinned, the allowlist keys on the numeric `sub`, and startup fails closed on missing settings. Secrets reach Cloud Run only as `--set-secrets` references. All repo paths in the tools come from the `^[A-Z]{4}$` Ticker type or fixed literals and pass through `validate_repo_path`, and every GraphQL value travels as a variable. CAS is enforced twice (token check at read, then `expectedHeadOid`). No critical issues were found. The main concerns are in idempotency correctness on partial failures: the idem token can be spoofed by LLM-supplied text in the commit headline, and the ambiguous-outcome paths can report a false "nothing was written". The aggregate request-time budget is also not bounded.

## Warnings

### WR-01: Idempotency token can be spoofed through caller-controlled text in the headline

**File:** `engine/journal/message.py:43-47` (also `mcp_servers/idx_journal/tools/writes.py:182-187, 352-354, 570-581`)
**Issue:** The headline embeds the first 100 characters of the caller-supplied `reason`/`note` before the real `[idem:<uuid4>]` suffix. `extract_idem_token` uses `IDEM_RE.search`, which returns the FIRST match. A reason (LLM output, possibly prompt-injected) containing `[idem:<valid uuid4>]` makes `require_idem_token` return the fake token. Two consequences:
- `_resolve_ambiguous` counts the wrong token. If the fake token is one already in history, `landed == 1` is reported as success for a commit that never happened.
- The real token is not what is counted, so double-landing detection is silently disabled.
**Fix:** Take the last match, and strip the marker from user text.
```python
def extract_idem_token(message: str) -> str | None:
    headline = message.partition("\n")[0]
    matches = IDEM_RE.findall(headline)
    return matches[-1] if matches else None
```
In `build_message`, also replace `"[idem:"` in `subject` with `"[idem-"`, and have `commit()` verify that the headline ends with `[idem:{token}]`.

### WR-02: Second ambiguous outcome reports "nothing was written" although the resend may still land

**File:** `engine/journal/graphql_backend.py:729-733`
**Issue:** After the resend is also ambiguous (timeout or 5xx), resolution found 0 matches, and the code raises `BackendUnavailable("commit did not land after one retry; nothing was written")`. The resend request may still be in flight server-side, so the claim is unproven. The tool layer maps `BackendUnavailable` to a plain "journal backend unavailable", which invites a blind retry. The retry then hits CASConflict or, for `write_analysis_artifact`, a silent `no_change`.
**Fix:** Raise `AmbiguousCommitOutcome` with the idem token in the message, so the caller is told to inspect `git log` before retrying.
```python
if resent:
    raise AmbiguousCommitOutcome(
        f"commit {idem} unresolved after one resend; it may still land -- inspect history"
    )
```

### WR-03: A rejected resend can mask the fact that the first attempt landed

**File:** `engine/journal/graphql_backend.py:692-700, 721-733`
**Issue:** If attempt 1 times out and is still processing, the two resolve reads see 0 matches and the resend goes out. If attempt 1 then lands, the resend fails with the stale-head error and raises `CASConflict("HEAD moved ...")`. The caller is told to re-read and retry, but the commit did land. For `commit_decision` the retry re-renders against the new head and, because the ledger append is not idempotent, appends a second prediction row. `update_position` and `append_event` are protected only by the pre-diff in `_changed`. `append_event` would append a duplicate event row, because that pre-diff compares whole-file bytes against a head that now already contains the row.
**Fix:** On `rejected` after `resent=True`, run `_resolve_ambiguous` once more. If the token is found, return success. Otherwise raise `CASConflict`.

### WR-04: Rate-limit backoff is unbounded in aggregate against the 300 s Cloud Run request timeout

**File:** `engine/journal/graphql_backend.py:305-315, 701-707`; `scripts/deploy_cloud_run.py:200`
**Issue:** The class docstring claims reads and the mutation "never stack their backoffs". They can. The pre-diff `read_files` may sleep up to 3 x 60 s, and `_send_mutation` may then sleep another 3 x 60 s. On top of that, `assert_journal_writable` and `_read_at_tokens` run first, and `write_analysis_artifact` loops up to `journal_cas_max_attempts` (3). Cloud Run kills the request at 300 s mid-commit, which is exactly the lost-response case the idempotency machinery exists to handle, with the caller seeing no structured error.
**Fix:** Introduce a per-`commit()` deadline (for example `time.monotonic() + 240`). Raise `BackendUnavailable` instead of sleeping when the remaining budget is smaller than the wait. Correct the docstring.

### WR-05: HTTP 200 with GraphQL errors and no data is treated as a definitive failure even when the outcome is unknown

**File:** `engine/journal/graphql_backend.py:252-259, 710-719`; `mcp_servers/idx_journal/tools/writes.py:225-226`
**Issue:** GitHub can answer a mutation with HTTP 200 and `errors` of type `SERVICE_UNAVAILABLE`, or "Something went wrong while executing your query", after the work may have been applied. `classify_outcome` maps any unrecognized error to `"error"` and raises `GraphQLCommitError`, which the tool reports as "GitHub rejected the commit". That is a definitive-sounding message for an unknown outcome, and it skips the idem resolution.
**Fix:** In `classify_outcome`, return `"ambiguous"` when `errors` is present, `createCommitOnBranch` is null, and the error type or message matches `SERVICE_UNAVAILABLE`, `timeout`, `something went wrong` or `internal`. Keep `"error"` only for clear validation or permission errors.

## Info

### IN-01: Stale-head classifier is broad and can turn unrelated errors into CASConflict

**File:** `engine/journal/graphql_backend.py:198-208`
**Issue:** The markers `"expectedheadoid"` and `"but expected"` match any error that merely mentions the field, for example a malformed-oid validation error. These surface as `CASConflict` ("re-read and retry"), which is misleading and can cause pointless retry loops in `write_analysis_artifact`. A malformed `expected_head` also reaches the backend unvalidated in `commit()`; the tools constrain it with a regex, but `daily_engine` callers may not.
**Fix:** Rely on `_STALE_RE` and a `FORBIDDEN`-type check. Validate `expected_head` against `^[0-9a-f]{40}$` in `GraphQLBackend.commit`.

### IN-02: `validate_repo_path` accepts several degenerate paths

**File:** `engine/journal/paths.py:19-30`
**Issue:** The following all pass: `"."`, `"a/./b"`, `"a//b"` (the returned string is the original, not the normalized one) and nested or case-variant `.git` components (`x/.git/config`, `.GIT/x`). Today every caller composes paths from fixed fragments, so this is not exploitable, but the function advertises itself as "the single repo-path guard".
**Fix:** Reject empty or `.` parts and any part whose `casefold()` is `.git`.
```python
parts = path.split("/")
bad = any(p in ("", ".", "..") or p.casefold() == ".git" for p in parts)
```

### IN-03: `append_event.report_path` pattern allows `..` segments

**File:** `mcp_servers/idx_journal/tools/writes.py:703`
**Issue:** `^reports/[A-Za-z0-9/._-]+\.md$` accepts `reports/../x.md`. It is a display-only value, so there is no traversal. It could still land misleading links in the event log.
**Fix:** Add a negative lookahead, `^reports/(?!.*\.\.)[A-Za-z0-9/._-]+\.md$`, or check with `validate_repo_path`.

### IN-04: The shared DB role gives idx-journal broader access than it needs

**File:** `scripts/provision_cloud_run_db_role.py:50, 125-134`; `mcp_servers/_common/client_storage.py:73-77`
**Issue:** idx-journal reuses `IDX_POSTGRES_DSN` (the `idx_data_ro` role), which has SELECT on all market-data tables and DML on both services' KV tables. The journal service only needs its own KV table. Fernet keys are per-service, so cross-service token forgery is not feasible, but a leaked journal credential is wider than necessary.
**Fix:** Use a separate role and DSN secret for idx-journal, granted DML on `mcp_oauth_kv_journal` only.

### IN-05: The deploy script prints argv; `--allowed-github-ids-override` is unvalidated

**File:** `scripts/deploy_cloud_run.py:134-138, 277`
**Issue:** The override bypasses the numeric-id check until the server starts. The server does fail closed on a bad value via `parse_allowed_github_ids`, so this is only a fail-late convenience issue. Separately, `infra/cloud_run.json` hardcodes the allowlist id and OAuth client ids. Those are not secrets, but they are committed.
**Fix:** Call `parse_allowed_github_ids` on the effective value in `build_env` so a bad id fails at deploy time.

---

_Reviewed: 2026-10-02_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
