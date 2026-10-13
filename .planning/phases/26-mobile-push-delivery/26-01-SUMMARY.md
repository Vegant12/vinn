---
phase: 26-mobile-push-delivery
plan: 01
subsystem: mcp-auth
tags: [fastmcp, auth, ci-gate, multiauth]
requires: []
provides:
  - CITokenVerifier / ToolScopeMiddleware / CI_CLIENT_ID (mcp_servers/_common/ci_token.py)
  - build_auth/build_middleware ci_gate opt-in flag (default off)
  - Settings fields mcp_ci_token_sha256, push_channel, ntfy_topic, telegram_bot_token, telegram_chat_id
affects: [26 later plans (push sender, CI gate)]
tech-stack:
  added: []
  patterns: [hashed static bearer token via TokenVerifier, client-id-keyed AuthMiddleware subclass]
key-files:
  created: [mcp_servers/_common/ci_token.py, engine/tests/test_ci_token_scope.py]
  modified: [engine/config.py, mcp_servers/_common/auth.py]
key-decisions:
  - "D-04: CI principal keyed on client_id vinn-ci-toollist; no sub claim so operator_only also denies it"
  - "ci_gate with no hash raises ValueError at startup (fail closed)"
requirements-completed: [DELIV-08, DELIV-09]
duration: 20min
completed: 2026-10-13
---

# Phase 26 Plan 01: CI list-only token Summary

Hashed (SHA-256, constant-time) CI bearer token accepted alongside GitHub OAuth via MultiAuth, with a ToolScopeMiddleware that gives the CI principal an unfiltered tools/list and denies every call/read/prompt; proven in-process.

## Tasks
1. Settings + CITokenVerifier + ToolScopeMiddleware: bf18f6f
2. Opt-in ci_gate wiring in build_auth / build_middleware: 78df9df

## Verification
`uv run pytest engine/tests/test_ci_token_scope.py engine/tests/test_idx_journal_auth.py` green (21 tests). Assumption A6 closed by a real FastMCP Client run with the token injected via the SDK `auth_context_var`: CI lists 2/2 tools, call raises, operator unchanged, stranger sees nothing.

## Deviations from Plan
- Tests are sync wrappers around `asyncio.run` because the repo has no pytest-asyncio/anyio plugin (matches existing test style). No functional deviation.

## Known Stubs
None.

## Gap fix (post-deploy)
Live deploy returned 403 `insufficient_scope` to the CI token. Cause: `MultiAuth` inherits the GitHubProvider `required_scopes` (`read:user`) and the MCP SDK's HTTP-layer RequireAuthMiddleware checks them; the CI AccessToken had `scopes=[]`, so it was rejected before ToolScopeMiddleware. The in-process tests injected the token via `auth_context_var` and bypassed that layer. Fix: `build_ci_verifier(settings, scopes)`; `build_auth` passes `GITHUB_SCOPES` (no circular import). The principal remains list-only because ToolScopeMiddleware keys on `CI_CLIENT_ID`. Regression test `engine/tests/test_ci_token_http.py` drives the real ASGI app (POST /mcp): list OK, call denied, wrong/missing bearer 401; verified red before the fix, green after. Commit: 03eb5ef.

## Self-Check: PASSED
