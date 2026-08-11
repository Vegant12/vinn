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

**Named extensions:** `.csv`, `.pdf`, `.png`, `.parquet` (GOV-02) — broker statements, position
screenshots and exported price data are the primary leak vector for a repo whose state is a
corpus of rated recommendations.

**Extended denylist (D-22), nine more:** `.xlsx`, `.xls`, `.zip`, `.jpg`, `.jpeg`, `.gif`,
`.webp`, `.db`, `.sqlite`. Same leak risk (spreadsheets, screenshots, archived exports, local
databases). Added preemptively — extending the list *after* a violating file is committed means
rewriting history, which GOV-04 forbids outright.

**Size cap:** any tracked blob over 1,048,576 bytes (1 MiB) fails, regardless of extension.

**Command:**

```bash
uv run python -m engine.checks.repo_hygiene
```

Exits 0 with `GOV-02 OK: N tracked blobs clean.` on a clean tree; exits 1 and prints one
`::error title=GOV-02::...` line per violation otherwise. Scans `git ls-tree -r -l HEAD`
whole-tree (never `git diff`), so it also catches pre-existing violations and needs no
per-directory logic.

**`watchlist/.gitkeep` passes.** `.gitkeep` has no file suffix
(`PurePosixPath("watchlist/.gitkeep").suffix == ""`), so the denylist ignores it untouched — the
same is true of `positions/.gitkeep`.

**Enforcement layers:** the pre-commit hook (plan 01-09) is the only *preventive* layer — it can
be bypassed with `--no-verify`. CI is the authoritative *detective* layer and cannot be bypassed
by a local flag.

## GOV-03 — secret scanning

**Tool:** gitleaks v8.30.1, the MIT-licensed CLI, installed as a pinned release binary — **not**
the `gitleaks-action`, which has been proprietary since v2.0.0. Installed locally via
`brew install gitleaks`.

**Local command:**

```bash
gitleaks git . --no-banner --redact --exit-code 1
```

Scans the full commit history (`fetch-depth: 0` in CI, plan 01-09) so a secret introduced in any
past commit is caught, not just the working tree.

**Why not GitHub-native secret scanning:** private repositories require the paid **GitHub Secret
Protection** add-on (~$19/active committer/month), which does not fit the project's <$50/month
infra budget for a single-user repo.

**Standing rule: narrow allowlist rules only, never a baseline file.** `--baseline-path` pins a
findings report and silently suppresses anything matching an already-known finding — including a
real secret committed later that happens to resemble one already on the baseline. An allowlist
rule in `.gitleaks.toml` is auditable in a diff; a baseline file is not. See `.gitleaks.toml`'s
`[extend] useDefault = true` plus its single `security_id` allowlist.

**The `security_id` allowlist deliberately spans both `positions/` and `watchlist/`.** A UUID v4
`security_id` field is not a credential (STATE-08 / D-18), and a promotion (`git mv`) carries the
same UUID across the directory boundary unchanged (D-25/STATE-10) — scoping the allowlist to
`positions/` alone would turn the first real `watchlist/*.md` entry into a false-positive CI
failure, long after anyone remembers why.

**Known gitleaks 8.30.1 behaviour (recorded for the next person who reaches for
`AKIAIOSFODNN7EXAMPLE`):** the built-in default ruleset carries a global stopword regex
(`'''.+EXAMPLE$'''`) that allowlists any secret literally ending in the word `EXAMPLE` — this
means AWS's own canonical placeholder access key `AKIAIOSFODNN7EXAMPLE` never fires on its own,
verified empirically against this repository's gitleaks binary. The negative test
(`engine/tests/test_gitleaks.py::test_planted_aws_key_is_detected`) keeps the canonical key in
the fixture (for readability/intent) but pairs it with a separate high-entropy secret string that
the default `generic-api-key` rule does flag, so the test still proves end-to-end detection.

## GOV-04 — history integrity

**Plan tier, determined by probe, 2026-08-08 04:20 UTC:**

```bash
gh api -X PUT "repos/Vegant12/idx-research/branches/main/protection" --input - <<'JSON'
{
  "required_status_checks": {"strict": true, "contexts": ["hygiene", "secrets", "schema", "tests"]},
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_linear_history": true,
  "block_creations": false,
  "required_conversation_resolution": false
}
JSON
```

Response: `HTTP 403 {"message":"Upgrade to GitHub Pro or make this repository public to enable this feature.","documentation_url":"https://docs.github.com/rest/branches/branch-protection#update-branch-protection"}`

This account is on **GitHub Free**. Branch protection for a private repository is a paid feature.
GOV-04's acceptance criterion is therefore **detected**, not enforced. No workaround was attempted
and no plan upgrade was taken.

**Which controls are enforced server-side and which are only detected.** GitHub Actions cannot
block a push — a workflow runs after the ref has already moved. On this plan, success criterion
1's phrase "fails CI before it lands" is restated honestly as: the local pre-push hook prevents
it, and CI fails loudly if the hook was bypassed.

**The bypass.** `git push --no-verify` defeats the local hook. Say so rather than pretending
otherwise — for a single disciplined operator that is an acceptable control; it is not a control
against an adversary.

**The recovery command**, which is the actually valuable output:

```bash
git push --force-with-lease origin <before-sha>:main
```

`<before-sha>` is printed by the `history-integrity` job's failure annotation as
`github.event.before`.

**Why this matters more here than in a normal repo:** `thesis_hash` values in
`ledger/predictions.jsonl` point at historical blobs, so an unnoticed history rewrite silently
invalidates the prediction ledger.

**The upgrade path, stated neutrally and not taken:** GitHub Pro at $4/month (8% of the $50 infra
budget; Actions allowance rises 2,000 → 3,000 min/mo) converts GOV-04 from documented-and-detected
to server-side enforced and makes required status checks possible. No upgrade is assumed or
recommended by this phase.

## Local setup

A fresh machine needs, in order:

```bash
uv python install 3.13
uv sync
uv tool install pre-commit
pre-commit install --hook-type pre-commit --hook-type pre-push
brew install gitleaks
```

`pre-commit install --hook-type pre-commit --hook-type pre-push` is a **required** step, not
optional developer hygiene — on GitHub Free it is the only preventive layer that exists. Without
it, every one of the six checks below runs only after a push has already reached the remote.

## The six checks and what each proves

| Module | Requirement | Layer | Runs on |
|---|---|---|---|
| `repo_hygiene` | GOV-02 | pre-commit + CI `hygiene` | every push, whole tree |
| gitleaks | GOV-03 | pre-commit + CI `secrets` | every push, full history |
| `validate_positions` | STATE-04 | pre-commit + CI `schema` | every push |
| `validate_watchlist` | STATE-09 | pre-commit + CI `schema` | every push — **unfiltered**, because it must catch a *deleted* `watchlist/` |
| `event_log` | STATE-07 | CI `event-log` | pushes only, guarded on `created`/`forced` |
| `security_identity` | STATE-08 + STATE-10 | pre-commit + CI `event-log` | **every event**, no guard; needs `fetch-depth: 0` |

`security_identity` is the enforcement half of STATE-10. The `git mv` promotion recipe above is
the procedure half, and it is documentation — git records no rename, so no check can verify the
mechanism (RESEARCH §L.2.1).

## OPS-08 -- secrets outside version control

**Setup on any host:**

```bash
cp .env.example .env
chmod 600 .env
$EDITOR .env          # set IDX_EGRESS_LABEL at minimum
uv run python -c "from engine.config import load_settings; print(load_settings().egress_label)"
```

The last line is the startup smoke test -- it fails loudly if a required setting is missing or
the file mode is wrong, rather than failing later at first use.

**Every setting:**

| Setting | Env var | Required | Secret |
|---|---|---|---|
| `egress_label` | `IDX_EGRESS_LABEL` | yes | no |
| `base_url` | `IDX_BASE_URL` | no (default `https://www.idx.co.id`) | no |
| `pace_min_seconds` | `IDX_PACE_MIN_SECONDS` | no (default 2.0) | no |
| `pace_max_seconds` | `IDX_PACE_MAX_SECONDS` | no (default 5.0) | no |
| `ssh_key_path` | `IDX_SSH_KEY_PATH` | no | path only, key stays outside the repo |
| `github_token` | `IDX_GITHUB_TOKEN` | no | **yes** -- `SecretStr`, masked in reprs |

**Accepted risk (D-06):** the `.env` is plaintext and readable by any process running as the
same OS user. 600 permissions is the whole mitigation, and it is a deliberate, recorded
acceptance for a single-user host -- not an oversight. Do not introduce age/sops or an OS
keychain without a new operator decision. `engine/config.py` refuses to load a `.env` whose
mode has any group or other bit set.

**If the D-02 Hetzner VM is provisioned:** SSH must be key-based only --
`PasswordAuthentication no` and `PermitRootLogin prohibit-password` in `sshd_config`, key
generated locally and never committed (`*.pem` and `*.key` are already gitignored). This is the
standard control for the SSH threat named in 02-RESEARCH.md's Security Domain table and applies
only if Spike 1 fails and the ladder actually reaches that rung (D-04).

IDX and KSEI require no credentials; there is no API key to rotate in this phase.

## Spike 1 — IDX access verdict

**VERDICT: PASS** (2026-08-11), host `operator-macbook-home` (operator's own MacBook, home
network) — 1250/1250 requests `ok`, zero challenges, `cf-ray` edge `CGK` throughout. No VM
provisioned; D-02's Hetzner fallback is unspent. Full evidence and the hosting decision:
`.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md`. Re-run if reliability ever
degrades: `uv run python scripts/spike_idx_access.py --requests 250`.

## Spike 2 — Remarks decode verdict

**VERDICT: FAIL** (2026-08-11), host `operator-macbook-home`. `decode_remarks`'s 17-letter
`SPECIAL_NOTATION_CODES` hypothesis agreed with the official notasi khusus page for roughly 0-3
of 12 tickers tested; the majority showed missing-from-page or extra-decoded-code disagreement.
Phase 3's flag source is confirmed as the fallback: `flags_from_listing_board()` on
`ListingBoard == "Watchlist"` plus `GetAnnouncement` filtering on
`JenisPengumuman`/`PerihalPengumuman` for UMA/suspension — `decode_remarks` stays in the tree as
a diagnostic only. Full evidence: `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md`.
Re-run: `uv run python scripts/spike_remarks_decode.py --limit 12`.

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
