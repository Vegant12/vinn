# Phase 6: Daily Brief & Ledger Automation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-22
**Phase:** 06-daily-brief-ledger-automation
**Areas discussed:** Data gap tiers & rating refusal, No-LLM assessment text, Override mechanism design, Ledger automation & scorecard

---

## Data Gap Tiers & Rating Refusal

| Option | Description | Selected |
|--------|-------------|----------|
| T_COMMODITY stub for non-mining tickers | Structural — permanent non-event per Phase 5 D-12 | ✓ |
| Sectors/vendor API fields (all tiers) | Structural — paid-only, permanently absent on free tier | |
| KSEI monthly ownership between publish dates | Structural — expected monthly staleness | |

**User's choice:** T_COMMODITY stub only, for STRUCTURAL.
**Notes:** multiSelect question; user selected a single option rather than all applicable — treated as the defining example rather than an exhaustive list.

| Option | Description | Selected |
|--------|-------------|----------|
| STALE_DATA from a failed IDX fetch | Degraded — today's fetch failed, retry likely succeeds | ✓ |
| yfinance reconciliation mismatch flagged, IDX still used | Degraded — integrity alert, IDX remains authoritative | |
| Announcement feed fetch failure | Degraded — CA calendar may be incomplete | |

**User's choice:** STALE_DATA from failed IDX fetch only, for DEGRADED.

| Option | Description | Selected |
|--------|-------------|----------|
| Any input field the fired trigger's rule directly reads is missing/stale (Recommended) | Narrow, mechanical, traces trigger_id to required fields | ✓ |
| Any gap anywhere for that ticker on that date refuses | Broader, noisier | |

**User's choice:** Narrow/mechanical rule.

| Option | Description | Selected |
|--------|-------------|----------|
| Structural = silent, omitted entirely (Recommended) | Degraded = inline caution; Blocking = explicit refusal block | ✓ |
| All three tiers always listed in a standing section | More auditable, works against 30-second read | |

**User's choice:** Structural silent, per recommendation.

---

## No-LLM Assessment Text

| Option | Description | Selected |
|--------|-------------|----------|
| Trigger name + specific evidence values (Recommended) | Mechanical, from stored evidence dict | ✓ |
| Trigger name + threshold + static description lookup table | More readable, needs maintained description strings | |
| Just trigger name and ticker | Minimal, no explanation | |

**User's choice:** Trigger name + evidence values.

| Option | Description | Selected |
|--------|-------------|----------|
| No — section placement alone is sufficient (Recommended) | Reuses existing always_escalates/muted classification | ✓ |
| Yes — add a short reason code | More explicit, requires new derived field | |

**User's choice:** No reason code needed.

---

## Override Mechanism Design

| Option | Description | Selected |
|--------|-------------|----------|
| Append-only JSONL log, ledger/overrides.jsonl (Recommended) | Mirrors event_log.py pattern, git-diffable | ✓ |
| New Postgres table | Queryable but breaks git-audit-trail property | |
| Both — JSONL authoritative, Postgres derived cache | More complex, second write path | |

**User's choice:** Append-only JSONL log.

| Option | Description | Selected |
|--------|-------------|----------|
| A risk_verdict (BLOCK→proceed anyway) | RISK-06 verdict override | ✓ (initial) |
| A trigger's materiality/escalation classification | Reclassify always_escalates/muted call | (initial: not selected) |
| BRIEF-09's rating-change refusal itself | Highest-stakes override type | (initial: not selected) |

**User's initial choice:** risk_verdict override only.
**Follow-up:** Flagged as a scope conflict against REQUIREMENTS.md OVR-01 wording ("an assessment, a materiality judgment, or a risk block" — three categories). Asked whether to narrow scope explicitly or build all three.

| Option | Description | Selected |
|--------|-------------|----------|
| All three types in scope — build all now (Recommended) | Matches OVR-01 as written; low marginal cost once mechanism exists | ✓ |
| Risk_verdict only — explicitly narrow scope | Would require a REQUIREMENTS.md scope note | |

**User's final choice:** All three override types in scope (reversed the initial narrowing).

| Option | Description | Selected |
|--------|-------------|----------|
| Muting = standing policy edit; overrides = one-time reasoned events (Recommended) | Complementary, not overlapping | ✓ |
| Unified — override with reason proposes a mute entry | Risks silently loosening ruleset | |

**User's choice:** Complementary, not unified.

---

## Ledger Automation & Scorecard

| Option | Description | Selected |
|--------|-------------|----------|
| Scan predictions.jsonl daily for matures_at <= today AND graded_at IS NULL (Recommended) | Simple date-comparison scan | ✓ |
| Grading as a new trigger type in Phase 5's engine | More uniform, couples concerns | |

**User's choice:** Daily scan.

| Option | Description | Selected |
|--------|-------------|----------|
| OHLCV close on matures_at + IHSG index_daily close (Recommended) | Straightforward lookups, no grader change | ✓ |
| Multi-day average around matures_at | More robust, requires grader contract change | |

**User's choice:** Single-day close lookups.

| Option | Description | Selected |
|--------|-------------|----------|
| Overall hit rate + graded count vs threshold | Minimum LEDGER-05/06 requirement | ✓ |
| Breakdown by rating type (BUY/STRONG_BUY vs SELL/STRONG_SELL) | Segmented raw counts | ✓ |
| Breakdown by conviction level (1-5) | Cross-references conviction-scale.md | ✓ |

**User's choice:** All three (multiSelect, all selected).

| Option | Description | Selected |
|--------|-------------|----------|
| policy/IPS.md, as a new dated declared value (Recommended) | Matches existing dated-policy-value convention | ✓ |
| Hardcoded constant in generation code | Simpler but breaks convention | |

**User's choice:** Declared in IPS.md.

---

## Claude's Discretion

- Exact markdown structure/section ordering of the brief beyond BRIEF-03..09 and Appendix A.1/A.2
- File naming convention for `reports/daily/{date}.md`
- Internal implementation of the trigger-to-required-fields lookup for BRIEF-09
- Exact JSONL field names for `ledger/overrides.jsonl`

## Deferred Ideas

None. One scope-narrowing attempt (OVR-01 limited to risk_verdict only) was caught mid-discussion and reversed rather than silently accepted or deferred.
