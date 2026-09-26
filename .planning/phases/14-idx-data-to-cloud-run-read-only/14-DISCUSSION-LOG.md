# Phase 14: idx-data to Cloud Run (read-only) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-09-26
**Phase:** 14-idx-data-to-cloud-run-read-only
**Areas discussed:** GCP project setup, Throwaway validation deploy, CLOUD-07 proof mechanics

---

## Gray Area Selection

Four candidate gray areas were presented; the operator selected three:

| Option | Description | Selected |
|--------|-------------|----------|
| GCP project setup | Does a GCP project/billing account already exist, or does this phase create one? | ✓ |
| GitHub OAuth App scope | How strict should the single-operator authorization gate be? | |
| Throwaway validation deploy | What counts as proof that --allow-unauthenticated + GitHubProvider gates access, before the real deploy? | ✓ |
| CLOUD-07 proof mechanics | How should "Cloud Run unavailable" be demonstrated for the pipeline-independence proof? | ✓ |

**GitHub OAuth App scope** was not selected — deferred to Claude's Discretion in CONTEXT.md.

---

## GCP Project Setup

**Q1: Do you already have a Google Cloud account/project for VINN, or does this phase need to create one from scratch?**

| Option | Description | Selected |
|--------|-------------|----------|
| Need to create one | No GCP project exists; phase includes full creation + billing + API enablement | |
| I have a personal GCP account, no project yet | Existing account with billing already set up, no project for VINN yet | ✓ |
| Already provisioned | A GCP project for VINN already exists | |

**User's choice:** "I have a personal GCP account, no project yet"

**Q2: What should the GCP project be named/IDed for VINN?**

| Option | Description | Selected |
|--------|-------------|----------|
| vinn (or vinn-\<random suffix\>) | Matches existing project brand rename (idx-research → vinn) | ✓ |
| Claude's discretion | Let the plan pick a sensible unique project ID at execution time | |

**User's choice:** "vinn (or vinn-<random suffix>)"

**Q3: Billing: is a GCP billing account already linked to your personal account, or does that need setting up too?**

| Option | Description | Selected |
|--------|-------------|----------|
| Already linked | New project just needs to be linked to existing billing account | ✓ |
| Needs setup | Manual, human-only step to be called out as a prerequisite task | |

**User's choice:** "Already linked"

**Notes:** No project exists yet, but the account and billing infrastructure are ready — the plan only needs `gcloud projects create` + API enablement, not a full signup/billing flow. Region (`us-west1`) is not re-litigated here — already fixed by Phase 13.

---

## Throwaway Validation Deploy

**Q1: What should the throwaway deploy be?**

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal stub server | Separate small FastMCP server, one dummy tool, own disposable Cloud Run service | ✓ |
| Real idx-data, disposable revision | Deploy the real server from day one and treat the first deploy as validation | |

**User's choice:** "Minimal stub server"

**Q2: What counts as "proof" that the OAuth gate works, for this throwaway deploy?**

| Option | Description | Selected |
|--------|-------------|----------|
| Both directions | Prove unauthenticated rejection AND a real Claude client completing OAuth + calling the tool | ✓ |
| Unauthenticated rejection only | Just prove the bare-HTTP-call rejection; defer full client round-trip to the real deploy | |

**User's choice:** "Both directions"

**Notes:** The stub server is explicitly disposable — torn down once both directions are proven, replaced (not run alongside) by the real `idx-data` deploy.

---

## CLOUD-07 Proof Mechanics

**Q1: How should "Cloud Run unavailable" be induced/observed?**

| Option | Description | Selected |
|--------|-------------|----------|
| Deliberately induced outage | Scale idx-data to zero for one real overnight run, confirm pipeline completes untouched | |
| Architectural walkthrough + passive observation | Document the direct-Neon code path; rely on a coincidental future outage if one occurs | |

**User's initial response:** "what is your recommendation?" — treated as a request for Claude's analysis before deciding, not an "Other" freeform answer.

**Claude's recommendation:** Deliberately induce the outage. Rationale given: SC #5 in ROADMAP.md explicitly requires live proof, not architectural inference, matching this project's established evidence bar from Phases 11-13 (real overnight launchd fires, real disposable-repo CAS spikes — never code-review-only claims). Passive observation risks indefinite delay if no coincidental outage occurs. Recommended pairing the deliberate outage test with a short written rationale note (belt and suspenders), not proof-by-assertion alone.

**Follow-up confirmation — "Recommendation: deliberately induce the outage... Go with that?"**

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, induce it deliberately | Matches established evidence bar; scale/disable idx-data for one overnight fire | ✓ |
| No, architecture + passive observation is enough | Skip the deliberate outage | |

**User's choice:** "Yes, induce it deliberately"

---

## Claude's Discretion

- GitHub OAuth App authorization scope (whether to add an operator-allowlist check beyond GitHub's own OAuth flow)
- Secret naming/organization inside GCP Secret Manager; whether the cross-environment rotation-date tracking file gets built in this phase
- Whether the throwaway stub server is committed to the repo as a permanent fixture or written and discarded

## Deferred Ideas

None — discussion stayed within phase scope.
