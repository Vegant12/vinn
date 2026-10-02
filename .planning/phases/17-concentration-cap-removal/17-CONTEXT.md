# Phase 17: Concentration Cap Removal - Context

**Gathered:** 2026-10-02
**Status:** Ready for planning
**Decision basis:** Operator answered "go with Claude's recommendation" for all four gray areas. Every decision below is a Claude-recommended default, not an individually confirmed operator choice. Planner/researcher should surface any that look wrong.

<domain>
## Phase Boundary

Retire the single-position (incl. conviction<=3), sector and top-5 concentration caps from the risk engine, plus `grandfather.py` and its schema module. Preserve the reasoning for removal on the record. Verify every consumer of the removed checks' output degrades gracefully. Liquidity, ticker-flag and correlated-cluster checks are untouched. No new capabilities (no replacement informational concentration metric is added as new scope).
</domain>

<decisions>
## Implementation Decisions

### Quiet-day rate (RISK-10)
- **D-01:** Annotate the 68.25% as pre-removal with a dated note (2026-10-02) in `05-CALIBRATION.md`, STATE.md and the CI comment at `.github/workflows/ci.yml:201`, landing in the same change as the code deletion.
- **D-02:** Re-measure against the post-removal check set only if the existing replay/calibration harness can do it without new infrastructure; if re-measured, the new number needs a fresh dated operator sign-off (same discipline as Phase 10). If not cheap, annotation alone satisfies RISK-10.

### Audit-trail archive (RISK-08, RISK-11)
- **D-03:** Retired tests (`test_grandfathered.py` and the cap-specific cases in `test_risk_checks.py`, `test_risk_engine.py`, `test_risk_verdict_schema.py`, `test_policy_docs.py`) move to an archive directory outside the pytest collection path (e.g. `engine/tests/archive/` excluded via config, or `docs/archive/`), with a README stating why the caps existed and why they were removed. Not deleted.
- **D-04:** `policy/grandfathered_breaches.yml` and the IPS "Grandfathered Breaches" section are preserved in the archive and in git history, not left live.
- **D-05:** Historical `risk_verdicts` rows with removed `check_id`s are kept. The DB CHECK constraint and the `grandfathered` column/constraint in `infra/schema.sql` must still admit existing rows; narrowing the `CheckId` Literal in code (`engine/schema/risk_verdict.py`) must not break reading history. Planner/researcher to choose the migration shape (additive-safe, no row deletion).
- **D-06:** `RISK_RULESET_VER` gets a major bump (a check removed, per `engine/risk/version.py`) to 2.0.0, with `test_ruleset_ver.py` snapshot updated in the same commit.

### IPS.md rewrite (RISK-09)
- **D-07:** `policy/IPS.md` states plainly that no position-size limit applies. The conviction-linked sizing rows go with the rest of the table. Liquidity, ticker flags, turnover ceiling and holding period sections stay.
- **D-08:** The dated reasoning for removal (2026-10-02) is kept in IPS.md as a short "Position Sizing — removed" section so it is on the record, with the old table preserved in the archive. Do not delete the reasoning.

### Brief / consumer degradation (SC #4)
- **D-09:** When cap output is absent, the brief omits the concentration section cleanly, with no blank heading, no exception, no stale data. A single neutral line ("No position-size limits apply (IPS)") is acceptable only if a render path would otherwise have an empty risk block.
- **D-10:** No informational/non-gating concentration display is added (that would be new scope). Deferred.
- **D-11:** Consumers to verify against a stubbed absence: `engine/brief/render.py`, `engine/brief/contracts.py`, `engine/brief/load.py`, `mcp_servers/idx_data/tools/triggers_risk.py`, `scripts/record_override.py`, `scripts/daily_engine.py`, `engine/schema/override.py`, `mcp_servers/envelope.py`.

### Claude's Discretion
- Exact archive location and migration shape (D-03, D-05); exact wording of the IPS removal section; whether D-02 re-measure is feasible.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/ROADMAP.md` — Phase 17 goal and 5 success criteria
- `.planning/REQUIREMENTS.md` — RISK-07..RISK-12
- `.planning/research/PITFALLS.md` (~lines 360-380) — why the 68.25% figure goes stale on removal and the two remediation options
- `.planning/STATE.md` — Phase 10 acceptance of 68.25% (2026-09-02)

### Code and policy touched
- `engine/risk/checks.py` — `CHECK_ORDER`, `_CHECK_FUNCS`, the three cap checks
- `engine/risk/engine.py`, `engine/risk/limits.py`, `engine/risk/book.py`, `engine/risk/portfolio.py`
- `engine/risk/grandfather.py`, `engine/schema/grandfathered.py`, `policy/grandfathered_breaches.yml` — retired
- `engine/schema/risk_verdict.py` — `CheckId` literal to narrow
- `engine/risk/version.py` — `RISK_RULESET_VER` bump procedure
- `infra/schema.sql` (~line 300) — `risk_verdicts` DDL and CHECK constraints
- `policy/IPS.md` — Position Sizing and Grandfathered Breaches sections
- `positions/BBCA.md`, `positions/BBRI.md`, `positions/CBDK.md` — reference grandfathering
- `.github/workflows/ci.yml` (~line 201) — quiet-rate comment
- `RUNBOOK.md` — references cap/grandfather machinery
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `CHECK_ORDER` / `_CHECK_FUNCS` registry in `engine/risk/checks.py`: removal is deleting entries plus functions.
- `test_ruleset_ver.py` snapshot test enforces the version bump.

### Established Patterns
- Risk plane versioned independently of `TRIGGER_RULESET_VER`; every (check_id, subject) pair writes per evaluated date.
- Policy docs are test-checked (`test_policy_docs.py`), so IPS edits need matching test updates.

### Integration Points
- Brief load/render/contracts, `triggers_risk` MCP tool, override recording, daily engine.
</code_context>

<specifics>
## Specific Ideas

No specific requirements; operator deferred to Claude's recommendations.
</specifics>

<deferred>
## Deferred Ideas

- Non-gating informational concentration display in the brief (new capability, own phase if wanted).
</deferred>

---

*Phase: 17-concentration-cap-removal*
*Context gathered: 2026-10-02*
