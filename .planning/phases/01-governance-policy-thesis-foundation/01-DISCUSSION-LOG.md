# Phase 1: Governance, Policy & Thesis Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-06
**Phase:** 01-governance-policy-thesis-foundation
**Areas discussed:** Current holdings & theses, IPS policy numbers, Conviction scale & calibration, Security ID & repo mechanics

---

## Current Holdings & Theses

Free-form gathering (no fixed option set — this is real portfolio data, not a design choice).

**User's initial input:**
| Ticker | Entry date | Rating | Conviction | Weight |
|---|---|---|---|---|
| BBCA | 2025-12-19 | HOLD | 3 | 28.7% |
| BBRI | 2026-06-10 | BUY | 4 | 42.2% |
| CBDK | 2026-03-02 | HOLD | 3 | 9.6% |

Theses given informally per ticker (see CONTEXT.md D-01–D-03 for full text).

Initial invalidators given by the user ("sell at take-profit or when chart shows downtrend") were flagged as *not* valid thesis invalidators — they're mechanical exit rules, not falsifiable fundamental evidence. Claude proposed draft fundamental invalidators per ticker.

**User's choice:** "Propose reasonable defaults" — Claude drafted invalidators for all three tickers (recorded in CONTEXT.md D-01–D-03), flagged for the user to sanity-check against actual filings before the position files are finalized.

**Follow-up:** Confirmed the three weight percentages (80.5% combined) are of total *equity portfolio*, with cash a separate 19.5% — not percent of total net worth.

---

## IPS Policy Numbers

### Position sizing caps

| Option | Description | Selected |
|--------|-------------|----------|
| Use blueprint defaults (8%/4%/30%/55%) | Recommended, conservative | |
| I want different numbers | | ✓ |

**User's choice:** Custom numbers — single position 30% (15% if conviction ≤ 3), sector 50%, top-5 90%.

**Notes:** Substantially looser than the blueprint's defaults. Even so, BBCA (28.7% at conviction 3) and BBRI (42.2%) both still breach their applicable caps, and BBCA+BBRI together breach the 50% sector cap if grouped as Financials.

### Grandfather resolution

| Option | Description | Selected |
|--------|-------------|----------|
| Trim opportunistically | No forced selling; new purchases blocked in breached names | |
| Hard glide path | Committed reduction schedule to a stated date | |
| Freeze only | No forced/planned trims; breach stays open-ended | ✓ |

**User's choice:** Freeze only.

### Turnover ceiling

| Option | Description | Selected |
|--------|-------------|----------|
| ≤ 30%/year → pause new entries | Conservative | ✓ |
| ≤ 50%/year → pause new entries | More rebalancing room | |
| I'll specify different numbers | | |

**User's choice:** ≤ 30%/year, pause new entries on breach.

### Minimum holding period

| Option | Description | Selected |
|--------|-------------|----------|
| 30 days | | |
| 90 days | | |
| No minimum | Only stop-loss/always-escalating triggers gate exit | ✓ |

**User's choice:** No minimum.

### Monthly token budget

| Option | Description | Selected |
|--------|-------------|----------|
| $20/month | Tight, fits v1 (M0–M3) scope | ✓ |
| $50/month | Matches infra budget figure | |
| I'll specify a different number | | |

**User's choice:** $20/month.

### Exclusions

| Option | Description | Selected |
|--------|-------------|----------|
| None for now | Leave `universe/excluded.yml` empty | ✓ |
| I have specific exclusions | | |

**User's choice:** None for now.

---

## Conviction Scale & Calibration

### Conviction → probability mapping

| Option | Description | Selected |
|--------|-------------|----------|
| Standard curve: 55/62/70/78/87% | Gradual, avoids top-end overconfidence | ✓ |
| Steeper curve: 50/60/70/80/90% | Round numbers, wider spread | |
| I'll specify different numbers | | |

**User's choice:** Standard curve (55/62/70/78/87%).

### UNCALIBRATED banner threshold

| Option | Description | Selected |
|--------|-------------|----------|
| 20 graded predictions | Common floor for a usable estimate | ✓ |
| 10 graded predictions | Lower bar, noisier | |
| I'll specify a different number | | |

**User's choice:** 20 graded predictions to drop the banner. User also specified, unprompted, that the first formal calibration review should happen after 50 graded predictions spanning at least a year — recorded as D-17 in CONTEXT.md.

---

## Security ID & Repo Mechanics

### Internal security ID

| Option | Description | Selected |
|--------|-------------|----------|
| UUID at first_covered | No external dependency | ✓ |
| ISIN lookup | Real-world stable ID, adds a data dependency | |

**User's choice:** UUID at first_covered.

### CI tooling / secret-scanning preference

| Option | Description | Selected |
|--------|-------------|----------|
| Claude's discretion | Pick a standard free tool during planning/execution | ✓ |
| I have a preference | | |

**User's choice:** Claude's discretion.

---

## Claude's Discretion

- Per-position `horizon`, `fair_value`/`fv_method`, `buy_zone`, `stop`, `targets` — not captured in this discussion; flagged as required user input during actual position-file authoring rather than invented here.
- Historical `ref_price` sourcing mechanics for the three backdated ledger rows.
- Secret-scanning tool selection (leaning gitleaks or equivalent).
- Sector taxonomy source for the Financials sector-cap check, pending Phase 3's real IDX sector data.

## Deferred Ideas

None raised during discussion.
