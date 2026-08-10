# Phase 2: IDX Access & Host Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-10
**Phase:** 02-idx-access-host-foundation
**Areas discussed:** Spike execution, Fallback ladder patience, Secrets storage approach, Disclosure-feed manual-entry UX

---

## Spike execution — where/how to run it

| Option | Description | Selected |
|--------|-------------|----------|
| My current machine/network first | Quick, free smoke test on residential/office connection before spending anything | ✓ |
| Rent a VM immediately | Skip local test, go straight to a candidate production host | |
| Both in parallel | Run local and rented-VM tests simultaneously to compare | |

**User's choice:** My current machine/network first
**Notes:** None beyond the selection.

| Option | Description | Selected |
|--------|-------------|----------|
| Try the cheap default first | Hetzner CX22 (~$5/mo), not Southeast-Asia-based but cheap | ✓ |
| Go straight to a Southeast Asia region | Vultr Jakarta / DigitalOcean Singapore, costs more but matches egress-IP geography finding | |
| I already have a VM/provider in mind | User names their own | |

**User's choice:** Try the cheap default first

| Option | Description | Selected |
|--------|-------------|----------|
| 3-5 days | Matches research's own bar for reputation-degradation testing | |
| 1-2 days | Faster verdict, more uncertainty | |
| Single session, decide fast | One paced run today; later degradation handled operationally | ✓ |

**User's choice:** Single session, decide fast
**Notes:** This deviates from `SUMMARY.md` Part 5's literal "repeated across multiple sessions over several days" criterion. Captured as an explicit, deliberate deviation in CONTEXT.md D-03 so downstream planning/verification treats it as satisfied, not incomplete.

---

## Fallback ladder patience

| Option | Description | Selected |
|--------|-------------|----------|
| Work the ladder in order | friendlier-ASN VM → Playwright → yfinance-only, preserving data as long as possible | ✓ |
| Skip straight to Playwright | Bypass the friendlier-ASN VM rung | |
| Accept yfinance-only sooner | Don't chase the ladder if the first attempt fails | |

**User's choice:** Work the ladder in order

| Option | Description | Selected |
|--------|-------------|----------|
| Wired but unimplemented, as scoped | Matches ACCESS-05's roadmap wording exactly | ✓ |
| Implement it for real in this phase | More work now, removes a round-trip later | |

**User's choice:** Wired but unimplemented, as scoped

---

## Secrets storage approach

| Option | Description | Selected |
|--------|-------------|----------|
| Plain .env file, 600 permissions, gitignored | Simple, matches existing repo pattern | ✓ |
| Encrypted at rest (age/sops) | More defensible if VM/disk is compromised, adds decrypt step | |
| OS keychain / SSH agent only | No files on the VM beyond runtime-injected env vars | |

**User's choice:** Plain .env file, 600 permissions, gitignored

---

## Disclosure-feed manual-entry UX

| Option | Description | Selected |
|--------|-------------|----------|
| CLI prompt | Script asks a few questions, appends structured record, commits directly | ✓ |
| Hand-edit a template file | Markdown/YAML template filled in manually, validated before commit | |
| Ask Claude in chat | No dedicated script, reuse the interactive chat surface | |

**User's choice:** CLI prompt

---

## Claude's Discretion

- Exact CLI prompt wording/field order for the manual-entry script
- Exact retry/backoff parameters within ACCESS-02's stated bounds
- Location within `engine/ingest/` for the fetch abstraction and Playwright stub
- Whether the Spike 1 test script is throwaway or reusable — planner's call

## Deferred Ideas

None — discussion stayed within phase scope.
