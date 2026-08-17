# Phase 4: Adjusted Series, Indicators & Grading Primitives - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-17
**Phase:** 04-adjusted-series-indicators-grading-primitives
**Areas discussed:** CA replay gate (2-vs-3 rights issues), LEDGER-03 hit definition, indicators storage shape, engine_ver enforcement mechanism

---

## CA replay gate — only 2 of 3 rights issues exist

| Option | Description | Selected |
|--------|-------------|----------|
| No — proceed with 2, document the gate exception | Revise IND-05's threshold to ≥2 real rights issues with an explicit, dated exception matching GOV-04's precedent | ✓ |
| Yes, I know one — let me name it | Operator supplies a third real rights issue | |
| Broaden the gate to include a split/bonus | Use BBCA's 1:5 split as the third replay case instead of a strict third RIGHTS event | |

**User's choice:** No third rights issue available. Proceed with 2.

**Follow-up: how to document the exception**

| Option | Description | Selected |
|--------|-------------|----------|
| Same pattern as GOV-04 | Leave ROADMAP.md wording as-is, build the replay test parameterized for N cases, accept the gap as a formal override in 04-VERIFICATION.md | ✓ |
| Revise ROADMAP.md now | Edit Phase 4's success-criterion text in this session to say "at least two" | |

**User's choice:** Same pattern as GOV-04 — no ROADMAP.md edit now; formal override at verification time.

**Follow-up: split/reverse/bonus coverage (DATA-07's other action types)**

| Option | Description | Selected |
|--------|-------------|----------|
| Golden-file / unit tests only | Splits/bonus are arithmetically simple; golden tests against real BBCA/PTRO splits suffice, no full replay-gate treatment | ✓ |
| Same 3-assertion replay treatment | Run the identical turnover/ex-date-return/volatility assertions against split cases too | |

**User's choice:** Golden-file/unit tests only — the heavier replay-gate treatment stays reserved for rights issues.

**Notes:** This is the single highest-stakes decision in this session — ROADMAP.md's literal
wording requires "at least three real historical IDX rights issues" and Phase 3 confirmed only 2
exist across all 7 tracked tickers, with the automated post-retention cross-check finding no
third. Resolved by following the exact precedent Phase 1 set for GOV-04's branch-protection gap.

---

## LEDGER-03 — prediction grader "hit" definition

| Option | Description | Selected |
|--------|-------------|----------|
| Alpha-relative | hit = sign(alpha) agrees with rating direction (BUY/STRONG_BUY: alpha>0; SELL/STRONG_SELL: alpha<0) | ✓ |
| Raw return direction | hit = sign(raw_return) agrees with rating direction, ignoring IHSG | |

**User's choice:** Alpha-relative — rewards genuine stock-picking over general market beta.

**Follow-up: HOLD rating**

| Option | Description | Selected |
|--------|-------------|----------|
| HOLD is never graded — hit stays null | Not a falsifiable directional bet; excluded from hit-rate stats | ✓ |
| HOLD hits if alpha stays within a small band | e.g. \|alpha\| < threshold counts as "correctly called no major move" | |

**User's choice:** HOLD is never graded — `hit` stays null for matured HOLD predictions.

**Notes:** No existing doc defined this formula before this session; it was fully open. STRONG_BUY
vs BUY and STRONG_SELL vs SELL use the identical sign rule — no separate magnitude bar — left as
Claude's discretion since conviction's magnitude signal already lives in the separate Brier-score
mechanism (`policy/conviction-scale.md`), not in this boolean.

---

## Indicators storage shape

| Option | Description | Selected |
|--------|-------------|----------|
| Typed columns | Matches CLAUDE.md's tech-stack recommendation; simple SQL comparisons for Phase 5's trigger engine | ✓ |
| JSONB payload | Matches blueprint §5.1's literal shape; flexible but pushes extraction cost onto every query | |

**User's choice:** Typed columns.

**Follow-up: adtv20_idr provenance**

| Option | Description | Selected |
|--------|-------------|----------|
| Source-tagged constant | One computation path exists (median of IDX-reported turnover); fixed source value is enough | ✓ |
| Per-row provenance column | In case a future fallback computation path is ever needed | |

**User's choice:** Source-tagged constant — no per-row branching needed since only one computation path exists today.

---

## engine_ver enforcement mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| syrupy | Actively maintained pytest snapshot plugin, simple assert API | ✓ |
| pytest-golden | The other CLAUDE.md-named option, less actively maintained | |

**User's choice:** syrupy.

**Notes:** The mechanism itself (snapshot the full indicator payload, fail on diff without an
engine_ver bump) was already specified in CLAUDE.md's tech-stack doc — only the tool choice was
open.

---

## Claude's Discretion

- TERP adjustment formula mechanics and the cumulative multiplicative-factor convention across
  compounding corporate actions
- Ex-date-return tolerance value for the replay gate
- IDX lot-size/tick-size band conventions (research question, not a preference)
- Exact numeric column types/precision for the new `indicators` table (follow `ohlcv`/`flow`
  conventions already in `infra/schema.sql`)
- STRONG_BUY/BUY and STRONG_SELL/SELL using the identical hit sign-rule (no extra magnitude bar)

## Deferred Ideas

None — discussion stayed within phase scope. No pending todos matched Phase 4.
