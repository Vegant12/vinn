# RUNBOOK

Operator record of which governance controls are enforced vs merely detected, and the
procedures a human runs by hand. Populated incrementally across Phase 1's plans.

## Repository

- Owner: `Vegant12`
- Name: `idx-research`
- Visibility: `private`
- Standing verification command:

```bash
gh api repos/Vegant12/idx-research --jq .private
```

This MUST print `true`. If it does not, see the GOV-01 recovery procedure below immediately.

## GOV-01 — repository visibility

**This is detection, not prevention.** GitHub offers no per-repo visibility lock on a personal
account, and the default `GITHUB_TOKEN` used by Actions carries no `administration` scope — a
workflow cannot flip the repository back to private on its own without a separate
administration-scoped credential (see "Rejected hardening" below).

- **Detection latency:** seconds, via the `.github/workflows/repo-visibility.yml` workflow's
  `on: public` trigger, which fires the instant the repository's visibility changes. A `push`
  trigger re-asserts the invariant on every push. A `01:17 UTC` daily cron is the backstop in
  case the `public` event is ever missed or Actions itself was disabled.
- **Manual recovery:**

```bash
gh repo edit Vegant12/idx-research --visibility private --accept-visibility-change-consequences
```

- **The uncomfortable truth:** reverting to private does **not** un-publish. Forks, GitHub's
  events firehose, and third-party mirrors retain whatever was visible while the repository was
  public. The recovery procedure is therefore "flip it back to private, *then* assess what was
  exposed" — not "flip it back and consider the incident closed."
- **Known decay risk:** GitHub auto-disables scheduled workflows after 60 days with no new
  commits to the repository. This applies to the `01:17 UTC` cron backstop. From Phase 6 onward
  a brief is committed every trading day, which keeps the workflow alive; during Phases 1–5,
  development commits are frequent enough that this has not yet been observed as a problem, but
  it is worth checking if a long gap in commits is ever expected.
- **Rejected hardening (auto-revert):** an auto-revert step that force-flips the repository back
  to private on failure was considered and explicitly **rejected for Phase 1**. It requires
  storing a fine-grained PAT scoped to this repository with `Administration: write` as a repo
  secret — a credential whose blast radius (repo administration) is disproportionate to the
  30-second manual action it would save. Revisit only if this becomes a recurring incident.

## Repository structure — positions/ vs watchlist/

- `positions/` is **ever-held**: `status: HOLDING | SOLD`. A sold holding stays put and gains
  `exit_date`, `exit_reason`, `final_return_pct`, `thesis_outcome`, `lessons_learned` — it is
  never deleted and never moved to a third directory (D-26).
- `watchlist/` is **never-bought**: `status: WATCHLIST | REJECTED`. A rejected name stays put
  with `rejected_date` and `rejection_reason` — the research is not lost (D-26).

### Promotion recipe (required procedure, STATE-10)

```bash
# Promotion: watchlist -> holding. ONE commit.
git mv watchlist/ASII.md positions/ASII.md
$EDITOR positions/ASII.md   # status: WATCHLIST -> HOLDING; date_added -> first_covered;
                            # drop watch_priority/reasons_not_buying; ADD rating, thesis_status,
                            # analyst_coverage, position_cap_pct, current_weight_pct, stop, targets,
                            # flags, adtv20_idr; ADD "## Levels logic" and "## Event log" sections.
                            # DO NOT touch security_id.
git add -A && git commit -m "[promote] ASII watchlist -> holding"
# Then, separately (thesis_hash needs the committed blob):
#   record the prediction-ledger row. A promotion is the moment LEDGER-01 applies.
```

### What CI actually enforces, stated honestly (D-31, RESEARCH §L.2.1)

`git mv` and `cp`+`git rm` in one commit produce a **byte-identical tree SHA** — git stores no
rename record, so "used `git mv`" is not checkable, and any check claiming to enforce it would
be theatre. What CI enforces instead is *content*: `security_id` appears exactly once across
`positions/ ∪ watchlist/`, a ticker basename appears in at most one directory, and a file's
`security_id` equals its value at first appearance in either directory
(`engine/checks/security_identity.py`, plan 01-08). The `git mv` recipe above remains the
required procedure — it is documentation of good practice, not a control that CI verifies.

## GOV-02 — forbidden file types and size

_(populated in plan 01-02)_

## GOV-03 — secret scanning

_(populated in plan 01-02)_

## GOV-04 — history integrity

_(populated in plan 01-09)_

## Local setup

_(populated in plan 01-09)_

## Account security

Manual checklist item: confirm 2FA is enabled on the `Vegant12` GitHub account at
https://github.com/settings/security. This cannot be verified programmatically — the local
OAuth tokens lack the `user` scope needed to read account security settings via `gh api`. 2FA on
this account is the root of the entire confidentiality story (ASVS V6): every other control in
this document assumes the account itself has not been taken over.

## Known Phase-7 conflict

If branch protection is ever applied with `enforce_admins: true`, the Phase 6/7 automation that
auto-commits a daily brief to `main` will be blocked. Plan a bypass (a deploy key with a ruleset
bypass actor, or a `claude/`-prefixed branch plus auto-merge) rather than discovering it at
17:15 WIB when the daily brief fails to commit.
