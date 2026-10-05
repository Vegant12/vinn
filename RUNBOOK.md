# RUNBOOK

Operator record of which governance controls are enforced vs merely detected, and the
procedures a human runs by hand. Populated incrementally across Phase 1's plans.

## Repository

- Owner: `Vegant12`
- Name: `vinn`
- Visibility: `private`
- Standing verification command:

```bash
gh api repos/Vegant12/vinn --jq .private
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
gh repo edit Vegant12/vinn --visibility private --accept-visibility-change-consequences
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
gh api -X PUT "repos/Vegant12/vinn/branches/main/protection" --input - <<'JSON'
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

## Phase 13 — GraphQL CAS spike verdict

**VERDICT: PASS** (2026-09-15), host `operator-macbook-home`. All three scenarios
(baseline, lost-response, two-writer-race) ran once against the real GitHub GraphQL API
and a real disposable private repo (`Vegant12/vinn-cas-spike`, since deleted), verified
against real git history rather than the HTTP response. The lost-response case resolved a
genuinely ambiguous outcome via re-read (idempotency token found exactly once, stable
across two re-reads); the two-writer-race case produced exactly one winner and one loser
correctly classified `stale_head` — after fixing a one-line classifier gap that had
misread GitHub's real conflict-error wording as unrecognized. **Operationally: the
`GraphQLBackend` design is viable and Phase 16 may cut `idx-journal`'s write path over to
`createCommitOnBranch` + `expectedHeadOid`, subject to Phase 15 landing first.** Full
evidence and rationale: `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md`.

## Account security

Manual checklist item: confirm 2FA is enabled on the `Vegant12` GitHub account at
https://github.com/settings/security. This cannot be verified programmatically — the local
OAuth tokens lack the `user` scope needed to read account security settings via `gh api`. 2FA on
this account is the root of the entire confidentiality story (ASVS V6): every other control in
this document assumes the account itself has not been taken over.

## Phase 3 — the data plane

**Starting and stopping Postgres:**

```bash
docker compose up -d postgres     # starts the local Postgres 18 container (idx-postgres)
docker compose down               # stops the container, KEEPS the data volume (idx_pgdata)
docker compose down -v            # stops the container AND DESTROYS the data volume
```

**`docker compose down -v` destroys every row this phase's backfill loaded.** There is no
confirmation prompt. Recovering means re-running the full multi-hour paced backfill
(`scripts/backfill_phase3.py`, ~1,250 IDX requests at 2-5s pacing) from zero — do not run
`-v` on a whim, and never as part of a routine restart.

**Applying the schema** (idempotent — every statement is `CREATE TABLE IF NOT EXISTS` /
`CREATE OR REPLACE`, safe to re-run against a database that already has data):

```bash
psql "$IDX_POSTGRES_DSN" -f infra/schema.sql
```

**Creating the integration-test database and setting `IDX_POSTGRES_TEST_DSN`:**

```bash
docker compose exec postgres psql -U idx -d idx -c "CREATE DATABASE idx_test;"
# then in .env:
#   IDX_POSTGRES_TEST_DSN=postgresql://idx:<same-password>@127.0.0.1:5433/idx_test
```

This is a genuinely separate, disposable database — the per-module ETL integration tests
(e.g. `engine/tests/test_etl_run_log.py`) write throwaway rows into it and the shared
`pg_conn` pytest fixture (`engine/tests/conftest.py`) TRUNCATES every fact table on teardown
after each test. `engine/tests/test_phase3_coverage.py` (below) deliberately does NOT use
`pg_conn` for exactly this reason — see that file's module docstring.

**Running the full backfill:**

```bash
uv run python scripts/backfill_phase3.py --dry-run   # confirm the plan and the estimate first
uv run python scripts/backfill_phase3.py              # the real run
```

Expected wall-clock: several hours (`--dry-run` prints a live estimate; as of this plan the
5-year, 7-tracked-ticker range estimates to roughly 2.5-3 hours, dominated by the two
daily-cadence IDX-paced stages, `ohlcv_flow` and `ticker_flags`, at ~1,250 requests each,
2-5s apart). Ctrl-C is safe at any point — every stage's own module gates on
`(source, run_key)` in `etl_run_log`, so re-running the identical command re-issues no
request for work already marked `OK`; a bare re-run IS the resume procedure, no `--resume`
flag needed.

**Running a single source directly** (bypasses the orchestrator, useful for retrying one
dead feed without re-walking the others):

```bash
uv run python -m engine.etl.ihsg --help
uv run python -m engine.etl.ohlcv_flow --help
uv run python -m engine.etl.announcements --help
uv run python -m engine.etl.ticker_flags --help
uv run python -m engine.etl.ownership --help
uv run python -m engine.etl.macro --help
uv run python -m engine.etl.financials --help
uv run python -m engine.etl.corporate_actions --help
uv run python -m engine.etl.reconcile --help
```

**Checking coverage** (what is loaded and what is missing, against the `trading_days`
oracle — never a weekday calculation):

```bash
uv run python scripts/backfill_phase3.py --coverage-only
```

**The daily-cadence subset — now wired IN-PROCESS, not run as shell commands.** As of Phase
11 (OPS-01, D-04) `scripts/daily_engine.py` runs these itself, in this order, when `--ingest`
resolves on: `ihsg --top-up` BEFORE the trading-day gate, then `ohlcv_flow`, `ticker_flags`,
`announcements`, `reconcile`, then `engine.compute.adjust` and `engine.compute.indicators`,
then the trigger/risk/brief/notify chain. `scripts/run_daily.sh` and the `launchd` plist are
unchanged; the new steps live inside the same `.venv`-bound process. The commands below are
the manual equivalents, kept for debugging a single feed in isolation — running them by hand
is not part of the daily procedure any more:

```bash
uv run python -m engine.etl.ihsg --top-up
uv run python -m engine.etl.ohlcv_flow --start <yesterday> --end <today>
uv run python -m engine.etl.ticker_flags --start <yesterday> --end <today>
uv run python -m engine.etl.announcements --start <yesterday> --end <today>
uv run python -m engine.etl.reconcile
uv run python -m engine.compute.adjust
uv run python -m engine.compute.indicators
```

**Backup** — a `pg_dump` writing OUTSIDE the repo (a dump is not committable: GOV-02's
denylist covers `.zip`/`.db`/`.sqlite` and the spirit of the rule extends to any bulk export;
the 1 MiB cap alone would reject a real dump of this size regardless):

```bash
pg_dump "$IDX_POSTGRES_DSN" -Fc -f ~/idx-backups/idx-$(date +%Y%m%d).dump
```

## Phase 13 — Neon cutover

A Neon Free project (`vinn`, `aws-us-west-2`/Oregon) was provisioned and local Postgres was
dumped and restored into it, with every table's row count independently reconciled (CLOUD-05; see
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-NEON-SIZING.md` for the region pairing,
sizing table and screener-storage budget, and
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-neon-reconciliation.txt` for the raw
before/after diff and RTT samples). **`IDX_POSTGRES_DSN` still points at local Postgres today** —
the DSN flip to Neon is plan 13-06's decision, taken only after the WAN-write budget is measured.

**Which DSN is used for what:**

- `IDX_NEON_DSN_UNPOOLED` — migrations only (`pg_dump`/`pg_restore` need session consistency;
  the `-pooler.` endpoint runs PgBouncer in transaction mode and cannot give it).
- `IDX_NEON_DSN_POOLED` — everyday application traffic once 13-06 flips the cutover (host
  contains `-pooler.`).
- `IDX_POSTGRES_DSN` — still local Postgres, unchanged by this phase.

**Re-running the migration tool** (idempotent — `--dump`/`--restore` can be re-run any time; the
migration is not wired into CI, it is an operator-run tool invoked by hand):

```bash
uv run python scripts/migrate_to_neon.py --dump         # pg_dump local -> var/neon/vinn.dump
uv run python scripts/migrate_to_neon.py --restore       # pg_restore into Neon (refuses -pooler.)
uv run python scripts/migrate_to_neon.py --verify-only    # read-only per-table row-count diff,
                                                            # exit 0 iff every table reconciles --
                                                            # the only accepted proof of a
                                                            # successful cutover, never
                                                            # pg_restore's exit code alone
uv run python scripts/migrate_to_neon.py --all            # dump, restore, verify in one call
```

**Pausing/resuming the nightly job around a re-cutover** — bracket any repeat dump/restore with
this pair so no nightly run writes locally between the dump and the verification:

```bash
launchctl bootout   gui/$(id -u)/com.idxresearch.dailyengine                              # pause
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist  # resume
launchctl print     gui/$(id -u)/com.idxresearch.dailyengine                               # inspect
```

**Rollback** (if Neon proves unreachable or too slow after 13-06 eventually flips the DSN):

1. Revert `IDX_POSTGRES_DSN` in `.env` to `postgresql://idx:<password>@127.0.0.1:5433/idx`.
2. Confirm `docker compose ps postgres` shows `idx-postgres` healthy.
3. Re-run `uv run python scripts/daily_engine.py --date <date> --force` to prove local writes work.
4. Data-divergence caveat: any night written to Neon after the flip is missing locally — a
   rollback restores the write target, it does not back-fill the gap; re-run those specific dates
   against the local DSN afterward.

Local Postgres is not torn down by this phase and remains a warm rollback target.

## Phase 13 — WAN-write budget

CLOUD-04's write path is flipped. **As of 2026-09-15, the daily engine and ETL write to Neon**:
`IDX_POSTGRES_DSN` in `.env` holds the same value as `IDX_NEON_DSN_POOLED` (verify with
`uv run python -c "from engine.etl.db import resolve_dsn; print('pooler' in resolve_dsn())"`,
which must print `True`). Full derivation, the measured cold/warm decomposition and the operator's
decision are in
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-WAN-BUDGET.md`.

**The three agreed ceilings:**

- Warm batch (Neon pooled endpoint, branch already awake): **60.0 s**
- Cold batch + connect (Neon Free autosuspends after 5 min idle; implies a 30 s cold-start-tax
  budget): **90.0 s**
- Whole nightly run, checked against `ledger/run_log.jsonl`'s `duration_s`: **900.0 s**

**Re-measuring the WAN-write budget** (e.g. after a Neon plan change, a region change, or if a
nightly run starts running long):

```bash
uv run python scripts/measure_wan_write.py --warm
# then wait >= 7 minutes with zero Neon traffic before:
uv run python scripts/measure_wan_write.py --cold
```

Each prints `VERDICT: PASS` or `VERDICT: FAIL` against the ceilings above and appends evidence to
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl`. Never pass
`--skip-idle-check` outside of deliberately reproducing a known-warm number — it defeats the
honesty of the cold measurement.

**What an over-budget nightly run looks like:** a `ledger/run_log.jsonl` row with `status="OK"`
(or `"PARTIAL"`) and `duration_s` above 900.0. A `status="SKIPPED"` row for calendar-staleness or
missing-chart reasons (see Phase 11 known limits, below) is not a budget failure regardless of its
own `duration_s` — those runs exit before reaching the database writes this budget covers.

**If a real run does exceed 900.0 s:** treat it as a budget FAIL and roll back — see the
Rollback steps above (revert `IDX_POSTGRES_DSN` to local, confirm `docker compose ps postgres`
shows `idx-postgres` healthy, re-run `daily_engine.py --force` locally) and
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-NEON-SIZING.md` section 7 for the full
data-divergence caveat. Do not average an over-budget run into a later "usually fine."

**Open item:** the first real post-flip nightly `OK` run has not yet been observed (today's forced
attempt hit the unrelated calendar-staleness SKIP described below, before reaching any database
write). Whoever next sees the nightly job fire successfully should confirm its `duration_s` against
the 900.0 s ceiling and update `13-WAN-BUDGET.md` if it does not hold.

## Phase 14 — idx-data on Cloud Run

`idx-data` is now ALSO a live, permanent, publicly-reachable Cloud Run service, in addition to the
local stdio path both MCP servers already use (see "MCP Services (idx-data, idx-journal)" below).
This section covers only the Cloud Run half; the stdio half is unchanged.

### What runs where

- `idx-data` runs on **Cloud Run** in `us-west1`, `min-instances` absent (implicit scale-to-zero),
  `maxScale=1`, ingress `all` with `--allow-unauthenticated`. Ingress is intentionally open at the
  network layer — **GitHubProvider OAuth plus a numeric-GitHub-id allowlist is the actual gate**,
  not network ACLs.
- It reads Neon exclusively as `idx_data_ro`, a role proven SELECT-only by
  `scripts/provision_cloud_run_db_role.py --check`.
- **Local Claude Code is unaffected.** It still talks to `idx-data`/`idx-journal` over stdio via
  `.mcp.json`, spawned per session — see "MCP Services (idx-data, idx-journal)" below. The Cloud Run
  deployment is a second, additive access path (for Claude desktop/mobile), not a replacement.
- The Mac's ETL and the daily engine talk to Neon **directly**, never through Cloud Run. Cloud Run's
  only job is serving read tools to Claude clients that cannot reach the Mac.

### Deploy / redeploy / restart

```bash
uv run python scripts/deploy_cloud_run.py deploy idx-data      # full (re)deploy
uv run python scripts/deploy_cloud_run.py restart idx-data     # new revision, same image/config
uv run python scripts/deploy_cloud_run.py url idx-data         # print both URL forms
```

**A `restart` is required after every secret rotation.** Secret Manager references resolve
`:latest` at container-instance start, not continuously — an already-running instance keeps using
whatever value it read at boot, and a scale-to-zero-then-cold-start eventually picks up the new
version on its own, but do not rely on that timing. Restart explicitly.

After every deploy or restart, run all three verify commands before trusting the service:

```bash
P=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_id'])")
N=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_number'])")
uv run python scripts/verify_oauth_gate.py "https://idx-data-$N.us-west1.run.app"
uv run python scripts/verify_no_plaintext_secrets.py --service idx-data --region us-west1 --project "$P"
uv run python scripts/provision_cloud_run_db_role.py --check --project "$P"
```

All three must exit 0. If `deploy_cloud_run.py url idx-data` prints a `WARNING: computed base_url
... does not match actual status.url`, both URLs are live and route to the same service — this is
a known, harmless quirk of the two URL-forming conventions (project-number form vs. the
Cloud-Run-assigned form), not a deploy failure.

### Connecting Claude

Connector name: `VINN`. URL: `https://idx-data-<N>.us-west1.run.app/mcp` (get `<N>` from
`deploy_cloud_run.py url idx-data`, or `infra/cloud_run.json`'s `project_number`).

Desktop: Settings -> Connectors -> Add custom connector -> enter name and URL -> Add -> Connect ->
approve the FastMCP consent page -> authorize `VINN idx-data (production)` on GitHub (`read:user`
scope only).

Mobile: connectors added on desktop/web are account-level and should already be listed in the
Claude mobile app; enable `VINN` in a new chat. No separate GitHub sign-in is expected if the
connector was already authorized on desktop — the OAuth grant persists in Neon-backed
`client_storage`, not in Cloud Run process memory, and survives a scale-to-zero cold start (proven
live in plan 14-08's Task 2; see `14-08-SUMMARY.md`).

### Diagnosing a failure, in order

1. `uv run python scripts/verify_oauth_gate.py https://idx-data-<N>.us-west1.run.app` — a FAIL here
   means a server or deploy problem (not a client-side issue). Fix before going further.
2. `gcloud run services logs read idx-data --region=us-west1 --project=<P> --limit=100` — look for
   `Application startup complete.` with no traceback. A `psycopg.OperationalError` here means a bad
   DSN or a Neon-side problem (wrong role, autosuspend, network).
3. Request statuses:
   ```bash
   gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="idx-data" AND httpRequest.requestUrl:"/mcp"' --project=<P> --freshness=6h --format=json
   ```
   Distinguish expected 401s (no-auth/invalid-bearer probes) from unexpected 5xx.
4. `uv run python scripts/provision_cloud_run_db_role.py --check --project <P>` — a FAIL means the
   `idx_data_ro` role's grants have drifted (e.g. an accidental `GRANT INSERT`); this is a Neon-side
   fix, not a Cloud Run redeploy.
5. If everything above passes but Claude shows "Connected, no tools" — check the open Claude
   connector preview issues (`14-RESEARCH.md` Pitfall 4) before changing any server code. This has
   been observed as a client-side bug, not a server fault.
6. An `idx-data authz denied` line in the Cloud Run logs means the authenticated GitHub id is not
   present in `infra/cloud_run.json`'s `idx-data.allowed_github_ids` — this is the allowlist working
   as designed, not a bug.

### Rotation

- **GitHub OAuth client secret**: generate a new one on the GitHub OAuth App page (`VINN idx-data
  (production)`), then:
  ```bash
  pbpaste | gcloud secrets versions add vinn-idx-data-github-oauth-client-secret --project=<P> --data-file=-
  pbcopy < /dev/null
  ```
  then `restart idx-data`.
- **DB role password** (`idx_data_ro`): re-run `uv run python scripts/provision_cloud_run_db_role.py
  --project <P>` (no `--check`), which rotates the password and updates the Secret Manager DSN
  secret, then `restart idx-data`.
- **JWT signing key / storage encryption key**: rotating either one invalidates **every issued
  connector token and all stored OAuth state**, so the operator must reconnect the `VINN` connector
  (desktop and mobile both) afterward. For a single-operator system this is an acceptable, if
  slightly annoying, cost — do not treat it as an outage.

### Rollback / disable

```bash
uv run python scripts/deploy_cloud_run.py ingress idx-data internal
```

Blocks the public internet from reaching `idx-data` within seconds — the fast kill switch if the
service ever needs to come down (compromised credential, unexpected cost spike, etc.). Local stdio
usage is completely unaffected, since it never goes through this ingress path. Re-enable with:

```bash
uv run python scripts/deploy_cloud_run.py ingress idx-data all
```

### Known limits (Phase 14)

- **`get_peers` returns no peers on Cloud Run.** `positions/` and `watchlist/` are deliberately
  excluded from the deployed image (plan 14-02) so the cloud service never holds a stale copy of
  the thesis corpus. Use `get_peers` via local Claude Code (stdio) instead.
- **The first call after idle pays a Cloud Run cold start, plus a possible Neon autosuspend wake**
  (Neon Free autosuspends after 5 minutes idle) — the combined latency on a cold call can be several
  seconds. Not a bug; expected scale-to-zero behavior.
- **GitHub token verification calls `api.github.com` on every request** — FastMCP's verification
  cache is off by default for this deployment. A GitHub API outage or rate-limit would surface as
  auth failures even with a valid, previously-working token.
- **Claude connector preview bugs exist** — see `14-RESEARCH.md` Pitfall 4 for the known class of
  client-side "Connected, no tools" issues, which are not server-side problems.
- **The CLOUD-07 proof (whatever that phase's continuous-monitoring/alerting requirement covers) is
  recorded in plan 14-09**, not here.

## Phase 16 — idx-journal on Cloud Run

`idx-journal` is now ALSO a Cloud Run service, in addition to the stdio path in `.mcp.json`. This
section covers the Cloud Run half and what changed for stdio. It is modelled on "Phase 14 —
idx-data on Cloud Run" above; read that first for the shared verify and rotation mechanics.

### What runs where

- `idx-journal` runs on **Cloud Run** in `us-west1`, `min-instances=0`, `max-instances=1`, ingress
  `all` with `--allow-unauthenticated`. **GitHubProvider OAuth plus the numeric-GitHub-id allowlist
  (135119143) is the actual gate**, not network ACLs.
- It uses `GraphQLBackend`: **no git clone and no disk**. Reads are GraphQL queries at a head oid;
  every write is ONE `createCommitOnBranch` mutation guarded by `expectedHeadOid`, carrying an
  idempotency token (`[idem:<uuid>]`) in the commit message.
- **Mac stdio is unchanged in `.mcp.json`** and is now push-strict and read-at-HEAD (D-10): a failed
  push rolls the commit back, and uncommitted working-tree edits are invisible to the tools.
- The two writers (Mac stdio via `LocalCloneBackend`, Cloud Run via `GraphQLBackend`) are both
  CAS-guarded against `origin/main`.
- OAuth bookkeeping lives only in the Neon table `mcp_oauth_kv_journal` (D-11). Journal DATA never
  touches Postgres: theses stay authoritative in git.

### Deploy / redeploy / restart

```bash
uv run python scripts/deploy_cloud_run.py deploy idx-journal
uv run python scripts/deploy_cloud_run.py restart idx-journal
uv run python scripts/deploy_cloud_run.py url idx-journal
```

After every deploy or restart run the three verify commands from the Phase 14 section with
`--service idx-journal` (and the idx-journal URL for the OAuth gate check):

```bash
P=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_id'])")
N=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_number'])")
uv run python scripts/verify_oauth_gate.py "https://idx-journal-$N.us-west1.run.app"
uv run python scripts/verify_no_plaintext_secrets.py --service idx-journal --region us-west1 --project "$P"
uv run python scripts/provision_cloud_run_db_role.py --check --project "$P"
```

Re-running DB role provisioning rotates the `idx_data_ro` password, so it implies
`restart idx-data` as well.

### Connecting Claude

Connector name: `VINN journal`. URL: `https://idx-journal-323878773208.us-west1.run.app/mcp`. GitHub
OAuth App: `VINN idx-journal (production)`. Add it exactly as in Phase 14's "Connecting Claude".

This connector can WRITE theses and the prediction ledger. Remove it from any routine that must not
mutate state.

### When a Cloud Run write is refused

| Message contains | Meaning | Do this |
|---|---|---|
| `CASConflict ... tokens are head-wide` | `main` moved since your tokens were issued. Tokens are head-wide: ANY commit on main, including the Mac's daily brief, invalidates them | Re-read with `get_position` and retry with the new tokens. Expected, not a fault |
| `journal backend unavailable` | GitHub unreachable, a 401 from the token, or the GraphQL rate budget is spent | Check GitHub status and token expiry; wait and retry. Nothing landed |
| `commit outcome ambiguous -- inspect git log for the idem token` | The response was lost and a re-read could not confirm the commit | `git log --all --grep='idem:<token>'`. If the commit is there it landed; do not retry. If not, retry |
| `GitHub rejected the commit` | GitHub returned an error for the mutation (permissions, path, size) | Read the quoted GitHub message; nothing landed |
| `journal is not writable: ...` | `assert_journal_writable` found a reason (token, repo access, rate budget) | Read the listed reasons; each is actionable |

### Replica lag

A read right after a write may show the previous head. Safety holds regardless: the write-time CAS
(`expectedHeadOid`) rejects stale tokens. Retry after a few seconds.

### Rotation

- **GitHub PAT** (`vinn-idx-journal-github-token`): create a new fine-grained PAT with the same
  scope (`Vegant12/vinn` only), then
  ```bash
  pbpaste | gcloud secrets versions add vinn-idx-journal-github-token --project=<P> --data-file=-
  pbcopy < /dev/null
  ```
  then `deploy_cloud_run.py restart idx-journal`, then revoke the old PAT on GitHub.
- **OAuth client secret, JWT key, Fernet key**: as for idx-data (Phase 14 "Rotation") but restart
  `idx-journal`. Rotating the JWT or Fernet key requires reconnecting `VINN journal`.

### Rollback / disable

```bash
uv run python scripts/deploy_cloud_run.py ingress idx-journal internal
```

Mac stdio is unaffected. Re-enable with `... ingress idx-journal all`. A bad commit is fixed by a
forward-fix commit, never a force-push (GOV-04).

### Live contract test

Runs the backend contract suite against the private scratch repo `Vegant12/vinn-journal-contract`:

```bash
JOURNAL_CONTRACT_GITHUB_PAT="$(gcloud secrets versions access latest --secret=vinn-journal-contract-github-token --project=vinn-idx)" \
  uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend_live.py --run-live -q
```

### Known limits (Phase 16)

- Head-wide CAS makes a spurious `stale_head` more frequent across MCP calls: any commit on main
  invalidates every outstanding token.
- The GitHub GraphQL rate budget is counted in points per hour; health probes cost points too.
- Worst-case tool latency on an ambiguous commit outcome is about 5 s resolve delay plus one retry.
- `policy/` baked into the image is never read; policy reads go to GitHub at head.

### Live cutover evidence (2026-10-02)

- Revisions: deny-all `idx-journal-00002-zj4` was replaced (D-07) by `idx-journal-00003-9h5`
  with `IDX_MCP_ALLOWED_GITHUB_IDS=135119143`. verify_oauth_gate and verify_no_plaintext_secrets PASS.
- Reversible write pair from the remote connector `VINN journal` onto Vegant12/vinn main
  (pre-cutover head 2e03bba47a16):
  - `58073e9` journal(STATE-02): BBCA update name -- Phase 16 cutover proof: remote write via Cloud Run GraphQLBackend (will be reverted in the next call [idem:1c75e03a-f212-453e-ba3e-c0b71231c4cf]
  - `d013c19` journal(STATE-02): BBCA update name -- Phase 16 cutover proof: revert the probe name change [idem:62b78485-8282-472a-9329-7db1941de917]
  - Each token appears exactly once in history; `git diff 2e03bba origin/main -- positions/BBCA.md` is empty (net-zero); author is the PAT owner Vegant12.
- Stale-token refusal: operator confirmed refused; no third commit landed (verified from git). The refusal wording was not captured.
- Mac clone: local main carried 146 unpushed planning commits, so it had diverged from origin/main and
  LocalCloneBackend raised `JournalDiverged` (correct, refuses non-fast-forward). The operator merged
  origin/main into local main (nothing pushed); afterwards `read_head` no longer refuses (prints local
  HEAD 2afd537, which contains d013c19), BBCA content equals pre-cutover, and `check_journal` prints `True []`.
- Rollback drill (UTC): ingress `internal` at 03:45:02, `verify_oauth_gate --expect-unreachable` PASS (404);
  while disabled `check_journal` printed `True []` and `test_idx_journal_server_startup.py` passed;
  ingress `all` restored at 03:45:43, normal `verify_oauth_gate` PASS (401), ingress confirmed `all` at 03:46:22.
- Race and lost-response proofs: see 16-08's `16-LIVE-CONTRACT-RESULT.md`.

### SC #4 (fallback) — not triggered

Phase 13's spike PASSED (`13-CAS-SPIKE-RESULT.md`), so the named fallback (writes stay local) was
deliberately NOT shipped. This is a recorded decision, not an omission.

## Phase 11 — closing the historical gap (one-time, operator-run)

Run this ONCE, before letting the newly-wired daily job take over. It is deliberately not
part of the scheduled run (D-02): closing a multi-month hole is hundreds to thousands of
paced IDX requests and one to two hours of wall clock, and the unattended 20:00/22:00 job must
never launch that on its own.

**1. Measure the gap. Do not assume it.**

```bash
uv run python scripts/catchup_phase11.py --coverage-only
```

Read `RESOLVED CATCH-UP RANGE:` and the per-ticker table. If it reports an empty database,
stop — that is a first backfill (`scripts/backfill_phase3.py`), not a catch-up.

**2. See the plan before spending an hour on it.**

```bash
uv run python scripts/catchup_phase11.py --dry-run
```

**3. Run it. Interrupt it freely.**

```bash
uv run python scripts/catchup_phase11.py 2>&1 | tee -a var/catchup.out
```

Ctrl-C is safe. Every ETL stage gates on `(source, run_key)` in `etl_run_log`, and
`already_done()` returns True only for `status='OK'` — so re-running retries exactly the
work that did not complete and re-issues no request for work that did. Expect to run it
several times across a Cloudflare cooldown. A stage that fails is recorded and the others
continue; resume a single stage with `--only <stage>`.

Narrative log: `.planning/phases/11-schedule-data-compute-pipeline/catchup-log.jsonl`
(one flushed JSON object per stage attempt).

**4. Confirm the two criteria that define "closed".** Both are literal SQL checks, not
judgement calls:

```bash
uv run python scripts/catchup_phase11.py --coverage-only
```

- **Criterion 2** — the oracle and `ohlcv` are within one trading day of each other, and
  `ohlcv adj_factor NULL:` is `0`.
- **Criterion 3** — `indicators high_52w/low_52w NULL:` is `0` for every ticker-date the
  52-week window should cover.

If either still fails, re-run step 3 with `--only` for the stage that is short. Do not
proceed to the live-schedule handover (`.planning/phases/11-schedule-data-compute-pipeline/11-04-PLAN.md`)
until both read clean.

### Known limits (Phase 11)

- **corporate_actions is not in the daily chain or the catch-up.** 11-CONTEXT.md D-01
  names four ETL sources plus the two compute steps and nothing else. `adjust` reads
  `corporate_actions`, so a stale CA table produces a stale adjustment even when
  `adj_factor` is non-NULL. Refresh it manually
  (`uv run python -m engine.etl.corporate_actions --start ... --end ...`) whenever a tracked
  name announces a rights issue, split or bonus, and re-run
  `uv run python -m engine.compute.adjust`.
- **A late IHSG chart publication looks like a market holiday — confirmed empirically, not
  hypothetical, on THREE separate overnight fires.** 2026-09-02 and 2026-09-03 both recorded a
  SKIPPED row at the then-current 17:15 WIB fire time because `index_daily` had no row for
  today: `helper/GetIndexChart` had not yet published that day's own close. Both dates were
  confirmed real trading sessions (IHSG closed 6595.776 and 6667.891 respectively) whose data
  WAS present by ~09:26 WIB the following morning — a genuine ~1-day chart publish lag, not a
  data fault. **As a result the schedule was moved from 17:15 to 20:00 WIB — and on 2026-09-09
  the 20:00 WIB fire ALSO recorded SKIPPED** (`ledger/run_log.jsonl` row
  `started_at: 2026-09-09T20:00:08.752569+07:00`, `status: SKIPPED`), yet the chart WAS
  available by ~21:47 WIB on a manual check, putting the observed publish window at
  **20:00–21:47 WIB**. The SKIPPED rows were the self-heal working exactly as designed, not a
  fault. Guessing a fourth fixed time would repeat the same failure mode, so the mitigation
  actually taken is a **second fire at 22:00 WIB**, made safe by `run_date`'s
  `skip_if_complete` guard (see `launchd/com.idxresearch.dailyengine.plist` header for the full
  rationale, and Phase 7 step 3 below for the guard's own contract). A SKIPPED row does not
  alert (OPS-06), so check `reports/status.md` if briefs stop appearing on days the market was
  open.
- **A missing `alerter` binary silently kills the DELIV-01 desktop banner even on an
  otherwise-successful run — first observed on the 2026-09-10 20:00 WIB fire, which was
  otherwise the first fully successful end-to-end chain** (`commit_sha: c04ed0d`,
  `decisions: 4`, `status: OK`). Symptom: `~/Library/Logs/idxresearch/daily_engine.err.log`
  contains `notify: \`alerter\` not found -- install it with \`brew install
  vjeantet/tap/alerter\`; the run itself is unaffected`; `ack_at` stays `null` in that
  date's `ledger/run_log.jsonl` row even on an ACTION REQUIRED day; no banner ever appeared.
  It is easy to miss precisely because the run still records `status: OK` and the brief
  still commits and pushes — `notify_daily.py` treats a missing `alerter` as a non-event by
  design (T-07-24), so nothing in the run log, `reports/status.md`, or the OPS-04 watchdog
  flags it. The only in-band evidence is that one stderr line. **`ack_at: null` alone does
  NOT prove this failure** — an operator can simply not click a banner that did display —
  so the err.log line is the discriminating evidence, and it is what to check first. Cause:
  launchd's minimal `PATH` plus the plist's own PATH string omitting `/opt/homebrew/bin`,
  where `alerter` is installed. Fixed by adding `/opt/homebrew/bin` to the plist's
  `EnvironmentVariables` PATH (quick-260910-tb3) — the same root cause as the `uv` PATH fix
  above, a second instance of it.

### Phase 11 handover — what a normal evening now looks like

19:55 WIB the Mac wakes (`pmset repeat wakeorpoweron MTWRF`). At 20:00 `launchd` fires
`scripts/run_daily.sh`, which resolves today's WIB date and execs `daily_engine.py --date`. That
one process runs: `ihsg` top-up (before the trading-day gate), then `ohlcv_flow`,
`ticker_flags`, `announcements`, `reconcile`, `adjust`, `indicators`, then triggers, risk,
grading, the LLM step, the brief, the scorecard, one commit, the run-log row, the push, and one
notification. If the IHSG chart has not published yet, the run self-heals to a SKIPPED row (not
a crash) and a **second fire at 22:00 WIB** retries the whole thing — safe against duplicating
work because `run_date`'s `skip_if_complete` guard exits immediately on a date whose row is
already `status: OK`.

Observed duration on 2026-09-10 (the first fully successful end-to-end chain): **348s**
(the pre-Phase-11 baseline, without the ETL half, was 717s — faster here because this run had
fewer LLM decisions to analyse, not because the added ETL/compute work is free). Full evidence:
`.planning/phases/11-schedule-data-compute-pipeline/11-OPS-RECORD.md`.

If briefs stop appearing, check in this order:
1. `reports/status.md` — the last run's status and `skip_reason`. A run of SKIPPED days on
   weekdays the market was open, at BOTH the 20:00 and 22:00 fires, means the IHSG chart is
   publishing later than 22:00; the fallback time may need to move again.
2. `~/Library/Logs/idxresearch/daily_engine.err.log` — a `ModuleNotFoundError` here means
   `.venv` drifted; run `uv sync`. A `psycopg.OperationalError: connection refused` means the
   local Postgres container is down (confirmed to happen for real after a host reboot despite
   `restart: unless-stopped` — `docker compose up -d` recovers it, then re-run the catch-up
   before the next scheduled fire). A `notify: \`alerter\` not found` line means the desktop
   banner did not display even though everything else succeeded — check the plist's installed
   `EnvironmentVariables` PATH.
3. `uv run python scripts/catchup_phase11.py --coverage-only` — if the oracle has fallen more
   than a quarter behind again, the daily `--top-up` cannot recover it alone; re-run the
   catch-up.

**Known open items, not yet closed:** nothing keeps the Mac awake *between* the 20:00 and 22:00
fires if it re-sleeps (each fire's `caffeinate -s` covers only its own invocation); Docker
Desktop is not configured to launch at login, so the 2026-09-04–09-08 outage can recur after any
future reboot.

## Phase 5 — the trigger and risk engine

**Running it.**

```bash
# Trigger engine, one date or a range:
uv run python -m engine.triggers.engine --date 2026-08-17
uv run python -m engine.triggers.engine --start 2026-08-01 --end 2026-08-17
uv run python -m engine.triggers.engine --date 2026-08-17 --dry-run   # evaluate and print, write nothing

# Risk engine, one date or a range:
uv run python -m engine.risk.engine --date 2026-08-17
uv run python -m engine.risk.engine --start 2026-08-01 --end 2026-08-17
uv run python -m engine.risk.engine --date 2026-08-17 --dry-run       # evaluate and print, write nothing
```

Both engines require `IDX_POSTGRES_DSN` (or `--dsn`) and read positions straight from
`positions/*.md` via TRIG-05's `load_holdings()` — no journal service is involved. Both refuse a
non-trading date by design: pass a date the `trading_days` oracle recognises, or use `--start`/
`--end` and let the engine walk the trading-day range itself.

**What gets written.** `engine.triggers.engine` writes exactly one `trigger_runs` row per
evaluated date, always — even when nothing fired (D-07). That row's one-line reason
(`tickers_evaluated`/`trigger_count`/`muted_count`/`unevaluable_count`) is how "ran and found
nothing" stays distinguishable from "never ran," which both OPS-03 and OPS-04 need. Zero or more
`triggers` rows accompany it, one per fired rule per ticker. `engine.risk.engine` writes one
`risk_verdicts` row per `(check_id, subject)` per date — PASS rows included (RISK-06): a PASS is
itself a written fact, not the absence of a row.

The risk engine runs three checks: liquidity (RISK-02), ticker flags (RISK-03) and correlated cluster (RISK-05). Phase 17 (2026-10-02) retired the single-position, sector and top-5 caps and their grandfathering; historical `risk_verdicts` rows for those check ids are kept and are filtered out of the brief (see `docs/archive/phase-17-retired-caps/README.md`).

**Muting a trigger (TRIG-07).** Add an entry to `policy/muted_triggers.yml` naming exactly one
`ticker` and one `trigger_id`, with `added`, a mandatory future `expiry`, and a mandatory
non-empty `reason`. Commit it; the engine picks it up on the next run with no restart —
`engine.triggers.mutes.load_mutes()` reads the file fresh every call. `T_VALUE_DRY`, `T_STOP`,
`T_FLAG` and `T_AUTO_REJECT` (`engine.schema.trigger.ALWAYS_ESCALATING`) are rejected at load
time if named in a mute, and the run fails loudly — they bypass any suppression logic by design
(blueprint 7.2 HARD RULE / D-09). A muted trigger is still recorded in `triggers` with
`muted = TRUE`: a mute suppresses the *action*, never the *record*. There is no such thing as a
permanent mute — `expiry` has no default and must be strictly after `added`.

**Updating the portfolio value.** Edit `## Portfolio Value` in `policy/IPS.md`, keeping the two
bold lines (`**Total equity portfolio value:**` / `**As of:**`) in their exact existing format —
the parser fails loudly on any other shape. This figure feeds `T_VALUE_DRY` and the RISK-02
liquidity gate; a stale figure silently mis-sizes both, so refresh it whenever position weights
are refreshed.

**Changing a threshold.** A three-step discipline, all three in ONE commit, or CI fails:

1. Change the constant in `engine/triggers/thresholds.py`.
2. Bump `TRIGGER_RULESET_VER` in `engine/triggers/version.py`.
3. Append a lock entry with the digest printed by `uv run python -m engine.checks.ruleset_lock`
   to `engine/triggers/ruleset_lock.json`.

After landing the change, re-run the TRIG-06 gate
(`uv run pytest engine/tests/test_trigger_replay.py -q --run-integration`) and update
`.planning/phases/05-trigger-risk-engine/05-CALIBRATION.md` with the new numbers (the file now lives in git history only; see `.planning/STATE.md` Phase 17 note) — the record is
only useful if it stays current with what is actually deployed.

**Recapturing the replay fixtures.**

```bash
uv run python scripts/capture_replay_fixtures.py            # write the fixtures
uv run python scripts/capture_replay_fixtures.py --verify   # confirm the capture is internally consistent
uv run pytest engine/tests/test_trigger_replay.py -q --run-integration   # re-run the gate
```

`scripts/capture_replay_fixtures.py` enforces GOV-02's 1 MiB per-file limit itself and fails
rather than committing an oversized fixture file.

## Known limits (Phase 5)

| Limit | Cause | Consequence | Closed by |
|---|---|---|---|
| `T_COMMODITY` never evaluates | No coal/nickel price series is ingested anywhere in this phase (D-12) | One of seventeen rules contributes nothing on every evaluated date and shows up in `unevaluable_count` for every (ticker, date) pair | Commodity ingestion — a DATA-15-shaped backlog item, not Phase 5 scope |
| The Level-class rules (`T_ZONE_IN`, `T_STOP`, `T_TARGET`) report NOT_APPLICABLE for all three current positions | `buy_zone`, `stop` and `targets` are null on BBCA/BBRI/CBDK by explicit operator choice (01-CONTEXT.md D-06) | `T_STOP`, an always-escalating rule, has no subject today — the escalation hard rule is documented but not currently exercised by any live position | The operator setting levels on a position |
| The TRIG-06 quiet-day rate is a synthetic backtest | D-03: today's rules and today's position levels are held constant and projected backward over 252 real trading days | The measured rate is not a claim about historical behaviour — see `engine/tests/test_trigger_replay.py`'s module docstring and `format_report`'s own "synthetic backtest" wording | Only accumulating real forward coverage closes this; it cannot be closed by more tuning |
| `position_cap_pct` is still a required frontmatter field but no risk check reads it | The position-size caps were retired in Phase 17 (2026-10-02); removing the field is a wider schema change that was out of that phase's scope | Operators may see a cap value in `positions/*.md` that nothing enforces | Follow-up recorded in `.planning/STATE.md` |
| `T_VALUE_DRY`'s multiple (blueprint §7.2) and RISK-02's liquidity multiple (`policy/IPS.md`) are deliberately different numbers | Both were implemented exactly as written in their respective source documents, with no attempt made to reconcile them | An operator reading both surfaces sees two different liquidity multiples for what looks like the same concept | Any harmonisation is an operator decision, recorded in `policy/IPS.md` if made |

## Known data gaps (Phases 3-4)

`Tier` is `structural` (permanent — will never be filled by this system) or `degraded`
(temporary or partial — a later phase closes it, or it depends on an operator action that
may still happen). This is the same vocabulary BRIEF-08 will render in Phase 6, so this
register is directly reusable there rather than being re-derived.

| Gap | Requirement touched | Why | What we do instead | Tier |
|-----|---------------------|-----|---------------------|------|
| IDX `GetAnnouncement` retains nothing before ~2023-07-01 (`RETENTION_FLOOR`) | DATA-14 / DATA-05 | Feed limitation, confirmed empirically (03-08-SUMMARY.md) — not a code defect, not adjustable by pacing or retry | Pre-2023-07 corporate actions are manual-entry-only via `scripts/manual_ca_entry.py`, validated against the same `CorporateAction` schema an automated write would use | structural |
| yfinance does not adjust for IDX rights issues and carries no turnover/frequency/foreign-flow/flags | DATA-02 / DATA-03 / DATA-18 | Confirmed broken upstream (CLAUDE.md §3.3: BBRI.JK's Sept 2021 rights issue produces zero recorded corporate actions, `Close/AdjClose` flat at 1.4057 straight through the ex-date) | IDX `GetStockSummary` is the authority for `value`/`frequency`/foreign flow/flags; yfinance is used only for splits/dividends ingestion and the nightly `reconcile` cross-check (raw `Close` only, `Adj Close` never read) | structural |
| CBDK's property pre-sales / marketing-sales growth is absent from the `idx-cor` taxonomy | DATA-12 | Verified negative across 539 real tags in CBDK's own filing (03-11-SUMMARY.md) — not filed as an XBRL fact by this issuer, sourced instead from company presentations/press releases | Cannot be evaluated from `financials.payload`; the pre-sales-growth invalidator on CBDK's thesis has no automated data source | structural |
| CBDK's net gearing is not a filed tag | DATA-12 | Not an `idx-cor:` fact, but computable from interest-bearing debt and cash, which ARE tagged (03-11-SUMMARY.md `KNOWN_GAPS`) | Raw components are stored in `financials.payload`; the ratio computation is Phase 4's job, not Phase 3's | degraded |
| NIM, CASA ratio, and credit cost are not filed as XBRL facts for banks | DATA-12 | Banks (BBCA/BBRI) report an interest-income/deposit structure, not pre-computed ratios (03-11-SUMMARY.md `KNOWN_GAPS`) | Raw `InterestIncome`/`InterestExpenses`/deposit-category components are stored; Phase 4 computes NIM/CASA/credit-cost from them | degraded |
| IHSG (`index_daily`) is close-only, no OHLC | DATA-08 | The source (`GetApiData`/chart endpoint) publishes closes, not full OHLC bars | Sufficient for the trading-day oracle (`trading_days` view, row presence) and for benchmark returns; no per-bar range/gap analysis is possible on the index itself | structural |
| Auto-rejection regime confirmation gate | DATA-11 | `engine/etl/ticker_flags.py` refuses to stamp `auto_rejection_regime`/`limit_hit` for a date whose regime is `confirmed: false` in `policy/auto_rejection_regimes.yml`, writing NULL instead of guessing | As of 2026-08-15 (03-07-SUMMARY.md) all three regimes on file (`symmetric-baseline-pre2020`, `asymmetric-arb-covid-2020`, `symmetric-restored-2023`) are `confirmed: true`, so this gate is not currently active for any tracked date — recorded here because the mechanism can reopen the moment a fourth regime entry is added (e.g. after a future IDX circular) with `confirmed: false` until reviewed | degraded |
| Pre-retention real historical rights issues: 2 recorded, Phase 4's IND-05 replay gate needs 3 | DATA-05 | Only what the operator could recall and manually enter is capturable before the 2023-07 retention floor (03-13-SUMMARY.md); all 7 tracked tickers have now been reviewed (BBCA/BBRI/CBDK/PANI/PTRO/AMMN/RAJA) and no third pre-retention rights issue was identified | `ledger/manual_corporate_actions.jsonl` holds BBRI (2021-09-08, ratio 5523:1271, exact reduction of the operator's real 1,000,000,000:230,128,553) and PANI (2022-08-09, ratio 1:32); Phase 4 must plan against 2, not an assumed 3, until either a live backfill's post-retention `cross_check` turns up a third rights issue automatically for one of these 7 names, or the operator identifies one more pre-retention case | structural |
| IND-05 replay gate runs against 2 real rights issues, not the 3 ROADMAP.md criterion 1 asks for | IND-05 | Only two real pre-retention rights issues exist across the seven tracked tickers (03-13-SUMMARY.md), and the live backfill's automated post-retention cross-check found no third (03-15-SUMMARY.md). Sourcing a third would mean adding an 8th ticker purely to manufacture a fixture, which the operator declined (D-01) | `engine/tests/test_ca_replay.py::RIGHTS_FIXTURES` is parameterized; a third rights issue found later drops in as one tuple with no redesign. The 2-of-3 shortfall is accepted as a documented override in `04-VERIFICATION.md` following the GOV-04 precedent — ROADMAP.md's wording is deliberately not edited (D-02) | structural |
| Only one of the two replay fixtures actually discriminates | IND-05 | BBRI's subscription price (Rp3,400) sat close to its market price (Rp3,910), so dilution was ~2.4% and its unadjusted series passes both quantitative assertions (raw return -4.6036%, raw vol ratio 1.269). PANI's 1:32 at Rp500 is the stress case (raw -92.2269%, raw vol ratio 5.336) | Asserted explicitly by `test_bbri_alone_would_not_catch_a_missing_adjustment` so the fact stays visible; the negative control is run against PANI, the fixture that has teeth | structural |
| `index_daily` (the calendar oracle) is narrower than `ohlcv` at both ends | IND-06 | The oracle spans 2021-12-01 → 2026-07-31 while `ohlcv` spans 2021-08-18 → 2026-08-14 (verified 2026-08-17). A 52-week window needs both bounds inside the oracle's loaded range — 1,688 of 6,668 live `indicators` rows (25%) carry a NULL `high_52w`/`low_52w` for exactly this reason (verified 2026-08-17) | `window_52w` returns `None` — and `high_52w`/`low_52w` are stored NULL — rather than computing a partial-year high. `engine/compute/adjust.py::cum_close_before` deliberately uses ohlcv row presence, not `previous_trading_day`, so BBRI's 2021-09-08 ex-date is still adjustable | degraded |
| BONUS-share ratio semantics are assumed, not verified | DATA-07 | No real BONUS corporate action exists in `corporate_actions` (all share-ratio rows are SPLIT or RIGHTS as of 2026-08-17), so the additive convention — `old/(old+new)` — is unit-tested only (04-RESEARCH Assumption A3) | The assumption is flagged inline in `engine/compute/adjust.py::ratio_factor` with a pointer to A3 and an instruction to re-verify the source's convention before trusting an adjusted series across a real bonus issue | degraded |

## Phase 6 — the daily brief

**1. Produce today's brief.**

```bash
uv run python scripts/daily_engine.py --date 2026-08-21
```

This composes the trigger engine, the risk engine, LEDGER-04's maturity/grading scan and the
brief/scorecard render into one run, and prints one summary line:

```
2026-08-21 quiet=True decisions=0 graded=0 skipped_grades=0 committed=True errors=0
```

`quiet` is `False` when the brief carries at least one decision or risk breach; `decisions`
counts them. `graded`/`skipped_grades` are LEDGER-04's maturity scan for this date — a matured
prediction that could not be priced is `skipped`, not silently dropped. `committed` is `False`
only when a rerun produced byte-identical content (no empty commits). `errors` counts steps
that failed but did not prevent the brief from being written (T-06-36) — a nonzero count means
read the printed detail and the brief's own sections before trusting the day's numbers. The
script writes `reports/daily/{date}.md` and `reports/scorecard.md` and makes exactly one git
commit covering both files (and `ledger/predictions.jsonl` when a grade landed that day).

**2. Backfill a range of briefs.**

```bash
uv run python scripts/daily_engine.py --start 2026-08-01 --end 2026-08-21
```

Dates are resolved through the `trading_days` oracle, exactly like the Phase 5 engines — weekends
and exchange holidays are skipped automatically, never approximated from the calendar.

**3. Preview without writing.**

```bash
uv run python scripts/daily_engine.py --date 2026-08-21 --dry-run
```

Evaluates every step and returns the rendered markdown in the outcome, but writes no file, writes
no ledger update, and makes no commit.

**4. Reruns are safe.** Running the same `--date` again overwrites `reports/daily/{date}.md` in
place — there is no `-2` suffix and `reports/daily/` never holds more than one file per date
(OPS-03). If the rerun's content is byte-identical to what is already committed, the run makes no
commit at all (T-06-39): `git diff --cached --quiet` gates the commit before it happens.

**5. Record an override.**

```bash
uv run python scripts/record_override.py --date 2026-08-21
```

Three categories: `RISK_BLOCK` (proceeding past a risk_verdicts BLOCK anyway), `MATERIALITY`
(reclassifying a fired trigger's escalation call for this one instance), `GAP_REFUSAL` (forcing a
rating change through a BRIEF-09 blocking-data-gap refusal). The reason is free text and
mandatory — the schema rejects a blank one. This is **NOT** how to suppress a recurring trigger:
that is a standing policy edit to `policy/muted_triggers.yml`, not an override. An override is a
one-time, dated, reasoned record of disagreeing with the engine on one occasion; a mute is a
standing suppression of a specific (ticker, trigger_id) pair going forward. Never use one to do
the other's job.

**6. Respond to a LEDGER-07 warning.** The warning means a HOLDING position has no open
prediction — the CI `schema` job's `LEDGER-07 HELD positions have an open prediction` step will
print it. The fix is to write a prediction row (via `scripts/build_ledger.py`, or the Phase 8
journal once it exists), not to silence the check or add an exception. This is a warning, not a
gate, because there is a legitimate window between buying a name and writing its first prediction
row — but a `HOLDING` position without a prediction is invisible to the scorecard forever, so
close the gap promptly.

**7. Respond to a `RATING CHANGE REFUSED` block.** This means BRIEF-09 refused to let a fired
trigger drive a rating change because the field its evidence depends on is unevaluable or stale
for this date. Steps:
1. Read the named field in the block (`## Data gaps` names the exact field and trigger id).
2. Check whether the feed recovered — query `etl_run_log` for that date's `run_key` and the
   relevant `source`.
3. Rerun `scripts/daily_engine.py --date {date}` once the feed is fresh; the refusal clears
   automatically the next time that trigger's required fields are evaluable.
4. If the block is legitimate but you are overriding it anyway (you have independent evidence the
   rating change is warranted), record a `GAP_REFUSAL` override naming the trigger id and the
   blocked field — never edit the brief by hand.

## Known limits (Phase 6)

| Limit | Cause | Consequence | Closed by |
|---|---|---|---|
| The foreign-net figure covers `universe/tracked.yml`'s 7 tickers, not IDX's ~963-ticker exchange | D-14: `ohlcv`/`flow` are ingested for the tracked set only | The `## Market` section is labelled "Tracked-universe foreign net" and carries the tickers-contributed count precisely so it can never be misread as an exchange-wide statistic | New ETL scope to ingest `flow` for the full exchange — out of Phase 6 |
| `T_COMMODITY` never renders | Phase 5 D-12: no coal/nickel price series is ingested; the rule is classified STRUCTURAL and STRUCTURAL gaps are never shown (D-04) | `T_COMMODITY`'s absence from every brief is by design, not a missing-data bug | Commodity ingestion (a DATA-15-shaped backlog item) |
| The Level-class triggers (`T_ZONE_IN`, `T_STOP`, `T_TARGET`) have no subject | `buy_zone`/`stop`/`targets` are null on all three current positions by explicit operator choice | Those rules return NOT_APPLICABLE, which is a legitimate quiet outcome, deliberately not a data gap | The operator setting levels on a position |
| The scorecard reads UNCALIBRATED for well over a year | `policy/conviction-scale.yml`'s `uncalibrated_until_graded` threshold is 20 graded predictions, and the three current predictions mature in December 2026 and 2027 | `reports/scorecard.md` carries the UNCALIBRATED banner on every run until the 20th grade lands — this is the honest state of the data, not a defect in the scorecard generator | Time and more predictions maturing; cannot be closed by code |
| A longer market closure can leave a matured prediction ungraded | `grade_matured` resolves prices to the greatest `ohlcv.ts`/`index_daily.ts` on or before the target date within `MAX_PRICE_LOOKBACK_DAYS` (10 calendar days) | A prediction maturing inside a closure longer than the lookback window is reported as skipped (with the exact missing lookup named) rather than graded against a stale price | Increasing `MAX_PRICE_LOOKBACK_DAYS` is an operator decision if a real closure this long is ever observed |
| The brief is produced only when a human runs the command | Scheduling, delivery and the dead-man's switch are Phase 7 scope, not Phase 6 | No brief appears on a day nobody ran `scripts/daily_engine.py` | Phase 7's scheduler |

## Known Phase-7 conflict

If branch protection is ever applied with `enforce_admins: true`, the Phase 6/7 automation that
auto-commits a daily brief to `main` will be blocked. Plan a bypass (a deploy key with a ruleset
bypass actor, or a `claude/`-prefixed branch plus auto-merge) rather than discovering it at
20:00 WIB when the daily brief fails to commit.

## Phase 7 — unattended scheduling (OPS-01)

1. **Confirm the machine timezone** (07-RESEARCH.md A1 / Open Question 2):

```bash
sudo systemsetup -gettimezone     # expect: Time Zone: Asia/Jakarta
```

If this is NOT `Asia/Jakarta`, convert both 20:00 WIB and 22:00 WIB into local wall-clock time
and change the plist's ten `Hour`/`Minute` pairs accordingly before installing. `launchd` has no
timezone key; `StartCalendarInterval` is always system local time.

2. **Check for an existing repeating wake schedule first** (07-RESEARCH.md Pitfall 2 — `pmset`
allows exactly ONE repeating pair system-wide, and setting a new one silently replaces it):

```bash
pmset -g sched
```

If a repeating wake already exists (Time Machine, MDM), do not blindly overwrite it — reconcile
explicitly and record the decision here.

3. **Install:**

**The job fires twice each weekday: 20:00 WIB is the primary fire, 22:00 WIB the fallback.**
The fallback was added rather than moving a single fixed time a third time, because three
separate observations — 2026-09-02, 2026-09-03, and 2026-09-09 — have each shown the IHSG
chart unpublished at whatever fixed hour was chosen (full rationale in
`launchd/com.idxresearch.dailyengine.plist`'s header and the Phase 11 known-limit bullet
above). The second fire is safe alongside the first specifically because `run_date`'s
`skip_if_complete` guard (`scripts/daily_engine.py`) exits before any network call,
recomputation, commit or notification when the date's `ledger/run_log.jsonl` row is already
`OK` — and it still retries a `SKIPPED`/`PARTIAL`/`FAILED` date, which is exactly what the
fallback exists to do. Pass `--force` to `scripts/daily_engine.py` to defeat the guard and
re-run a date manually even though it is already `OK`. `sudo pmset` requires an interactive
password and **cannot be run by automation** — the operator must run it themselves, and its
wake time must always be set five minutes before the EARLIEST of the plist's fire times —
`MTWRF 19:55:00`, unchanged by this fallback fire.

```bash
mkdir -p "$HOME/Library/Logs/idxresearch"
sed -e "s|__REPO_ROOT__|$(pwd)|g" \
    -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
    -e "s|__UV_BIN_DIR__|$(dirname "$(which uv)")|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl print gui/$(id -u)/com.idxresearch.dailyengine | head -20
sudo pmset repeat wakeorpoweron MTWRF 19:55:00
pmset -g sched
```

The `__UV_BIN_DIR__` substitution exists because the local `.pre-commit-config.yaml` hooks invoke
a bare `uv`, and launchd's default `PATH` for this agent is only
`/usr/bin:/bin:/usr/sbin:/sbin` — so without it every automated `git commit` from
`daily_engine.py` exits 1 with "Executable `uv` not found", writing the run-log row and status
heartbeat to disk but never committing or pushing them. `which -a uv` on this machine returns
both `/Users/hovegant/.local/bin/uv` and `/opt/homebrew/bin/uv`; `dirname "$(which uv)"` picks
whichever the operator's shell actually resolves, so the command stays correct on a machine with
a different uv install. **Run the `sed` from a shell where `uv` is on PATH.** If `which uv` finds
nothing the token substitutes to an empty string, producing a leading `:` in PATH (which POSIX
reads as "current directory") — sanity-check the installed file with
`grep -A2 EnvironmentVariables ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist`
before bootstrapping.

The PATH string must also carry `/opt/homebrew/bin`, because `alerter` (DELIV-01's desktop
notifier) is invoked by bare name (`ALERTER = "alerter"` in `scripts/notify_daily.py`,
resolved via `subprocess.run`) and is installed there on this machine
(`brew install vjeantet/tap/alerter`). More generally: any Homebrew-installed executable
this pipeline calls by bare name belongs on this PATH — the `uv` and `alerter` entries are
two instances of the same rule, not two separate problems. Unlike `__UV_BIN_DIR__`,
`/opt/homebrew/bin` is a literal path, not a substituted token, so the `sed` command above
is unchanged by this fix. Use the same `grep -A2 EnvironmentVariables
~/Library/LaunchAgents/com.idxresearch.dailyengine.plist` sanity-check to confirm the
installed copy carries it.

**If the repo lives on an external/removable volume** (confirmed on this machine,
07-OPS-RECORD.md "Observed integrations"): `launchd`'s `posix_spawn` refuses to open
`StandardOutPath`/`StandardErrorPath` on that volume — it fails with exit 78 (`EX_CONFIG`,
"Operation not permitted") before the script even runs, regardless of whether the executed
program is trusted. `WorkingDirectory` and the script itself can stay on the external
volume; only the launchd-level stdout/stderr redirect targets cannot. This is why the
install command above writes logs to `~/Library/Logs/idxresearch/` on the boot volume
instead of the repo's own `logs/` directory, and why `ProgramArguments` names `/bin/sh`
explicitly rather than the script path directly.

If `logs/daily_engine.{out,err}.log` under the repo stays empty after a kickstart while
`~/Library/Logs/idxresearch/daily_engine.{out,err}.log` has content, this is that behavior —
not a regression.

4. **Named risk — the Mac must be awake** (07-CONTEXT.md D-01's Note, made explicit rather than
assumed away): `launchd` cannot wake a sleeping machine; `StartCalendarInterval` only fires when
the system is already awake, and multiple missed firings coalesce into a single run on the next
wake. Three layers, stated plainly:

- `pmset repeat wakeorpoweron MTWRF 19:55:00` wakes or powers on the Mac five minutes early.
- `caffeinate -s` inside `run_daily.sh` prevents an idle sleep mid-run.
- If the Mac is powered off at the wall, or the lid is closed on battery with the display shut
  and the machine is in standby beyond `pmset`'s reach, the run does not happen — and that is
  precisely the case the OPS-04 GitHub Actions watchdog exists to catch.
  A missed run is detected, not prevented. **Do not treat the scheduler as a guarantee.**
- **The two daily fires (20:00 and 22:00 WIB) are two independent `launchd` invocations, each
  wrapped in its own `caffeinate -s` for its own duration — there is no coverage gap WITHIN
  either run.** But nothing holds the Mac awake BETWEEN them: `pmset repeat` allows exactly one
  system-wide repeating wake pair, already spent on the 19:55 wake, so a second ~21:55 wake
  cannot be added alongside it. If the Mac idle-sleeps after the 20:00 run finishes, `launchd`
  defers the 22:00 fire to the next wake — 19:55 the FOLLOWING day, by which point
  `run_daily.sh` computes a different `$TODAY`, so the fallback silently does not happen. This
  is a real, unclosed residual risk, stated plainly rather than softened: the operator-side
  mitigation is to keep the Mac on mains power with automatic sleep disabled from 19:55 through
  22:00; OPS-04 catches the resulting absence either way, but does not prevent it.

5. **Uninstall / test:**

```bash
launchctl kickstart -p gui/$(id -u)/com.idxresearch.dailyengine   # fire it now, for testing
launchctl bootout gui/$(id -u)/com.idxresearch.dailyengine
sudo pmset repeat cancel
```

6. **Where output goes:** `~/Library/Logs/idxresearch/daily_engine.out.log` and
`daily_engine.err.log` (launchd stdout/stderr, outside the repo — see the external-volume
note above), plus the committed `reports/status.md` heartbeat and `ledger/run_log.jsonl`.

## Phase 7 — alert response (OPS-04/05/06)

Taken verbatim from `engine/checks/alert_gate.py`'s three D-07 conditions — this table and that
code must never drift apart.

| Alert | What it means | First thing to check | Fix |
|---|---|---|---|
| **`OPS-04: no run_log row for <date>`** | The pipeline did not run at all, **or it ran and committed locally but the push to `origin` failed** (07-REVIEW.md CR-01 — the watchdog only ever sees the remote), **or it ran fine but the automated `git commit` itself was rejected by a pre-commit hook (e.g. `uv` unresolvable under launchd's minimal PATH), so nothing was even committed locally** | In this order: was the Mac awake (`pmset -g log | grep -i wake | tail`); did `launchd` fire (`launchctl print gui/$(id -u)/com.idxresearch.dailyengine`); did the run crash (`tail -50 ~/Library/Logs/idxresearch/daily_engine.err.log`); **did it commit locally but fail to push** (`git log --format='%H %s' -3` locally vs. `git ls-remote origin main` — if local is ahead, it's a push failure, not a missed run — check `git push origin main` manually for the actual auth/network error); **did the commit itself fail** — check `git status --porcelain` for dirty `reports/status.md` / `ledger/run_log.jsonl` with no matching commit, the tell that a pre-commit hook rejected the automated commit | Re-run manually with `uv run python scripts/daily_engine.py --date <date>`; the run is idempotent and will replace, not duplicate, the row. If local is already ahead of `origin`, a bare `git push origin main` is enough — no need to re-run the pipeline. **For TODAY's date specifically**, a completed-`OK` run is now short-circuited by the `skip_if_complete` guard (quick-260909-ubs) — add `--force` to actually re-run it: `uv run python scripts/daily_engine.py --date <date> --force`. A past date is unaffected by the guard, since it only triggers when `<date>` equals today in Asia/Jakarta |
| **`OPS-05: run for <date> finished PARTIAL/FAILED`** | A step broke; the brief may still have been committed with a degraded section | The `errors` array in that row of `ledger/run_log.jsonl` and the `## Errors` block in `reports/status.md` | Address the named step (Postgres down, a stale feed, a render error), then re-run the date |
| **`BRIEF-09: run for <date> hit a BLOCKING data gap`** | A fired trigger's own evidence field was missing, so a rating change was refused | The brief's gap section for the named ticker and field | Backfill the missing data and re-run, or record a deliberate override with `scripts/record_override.py` (category `GAP_REFUSAL`). This is the rarest of the three and is the reason D-08 chose it as an alert condition |

## Phase 7 — what a normal week looks like (OPS-06)

Five `brief(BRIEF-01)` commits and five `ops(OPS-02)` commits per trading week; five green
`daily-watchdog` runs; zero to one alert emails; a notification each trading afternoon, most of
them quiet-day banners requiring no action.

**The tripwire: more than about one alert per week means the alert conditions need retuning, not
more diligence — alert fatigue destroys the read rate this entire system depends on** (ROADMAP
Phase 7 note).

Check the current acknowledgement rate monthly with `uv run python scripts/ack_callback.py --list`.

### Known limits (Phase 7)

| Limit | Cause | Consequence | Closed by |
|---|---|---|---|
| The notification only reaches the operator at that machine | D-04's accepted tradeoff — no push vendor in v1 | A brief nobody is near the Mac for is committed and logged, but nobody is pinged elsewhere | A push-notification vendor, out of Phase 7 scope |
| `launchd` cannot wake a powered-off Mac; `pmset repeat` allows one system-wide pair, already spent on the 19:55 wake for the 20:00 primary fire — so nothing wakes the Mac again for the 22:00 fallback, and each fire's `caffeinate -s` only covers its own run, not the gap between the two | macOS/`pmset` constraints, not a code defect | A missed run is detected by the watchdog, not prevented (07-OPS-RECORD.md: sleep/wake was not exercised on this machine — the watchdog is the verified real safety net). If the Mac idle-sleeps between 20:00 and 22:00, the fallback fire is deferred to the next day's 19:55 wake and silently does not happen for today | Cannot be closed by this system; treat OPS-04 as the guarantee, not the scheduler. Operator mitigation: keep the Mac on mains with automatic sleep disabled from 19:55 through 22:00 |
| GitHub Actions `schedule:` is best-effort and can be minutes-to-an-hour late | Documented GitHub platform behaviour | The 23:20 WIB cutoff absorbs this but a very late run could still produce a false absence alert | Cannot be closed by this system |
| `launchd` refuses to write `StandardOutPath`/`StandardErrorPath` to a file on an external/removable volume — confirmed on this machine (07-OPS-RECORD.md) | macOS `posix_spawn` behaviour for launchd-spawned processes on non-boot volumes | If the repo ever moves back to the boot volume, the `__LOG_DIR__` substitution can safely point at `__REPO_ROOT__/logs` again — but on an external volume it must stay on the boot volume | Fixed for this machine by installing logs to `~/Library/Logs/idxresearch/`; re-evaluate if the hosting setup changes |
| `token_usage` is always 0 in this LLM-free phase | Phase 7 has no LLM/MCP step on the brief path (BRIEF-02) | The field exists so Phase 9 has somewhere honest to write | Phase 9's analysis pipeline |
| `launchd` gives a spawned agent a minimal `PATH` (`/usr/bin:/bin:/usr/sbin:/sbin`) that excludes both common `uv` install directories (`~/.local/bin`, `/opt/homebrew/bin`), and the local pre-commit hooks shell out to a bare `uv` | launchd's default environment for this job, confirmed via `launchctl print gui/501/com.idxresearch.dailyengine` (2026-09-03) | `daily_engine.py` logs `failed to persist/push run-log row: Command '['git', 'commit', ...]' returned non-zero exit status 1` in `daily_engine.err.log`, while `reports/status.md` and `ledger/run_log.jsonl` show uncommitted working-tree changes and OPS-04 reports a missing run; first observed on the 2026-09-02 overnight fire | The `__UV_BIN_DIR__` PATH substitution in the plist (this task) |
| launchd's minimal `PATH` also excluded `/opt/homebrew/bin`, where `alerter` lives, and `scripts/notify_daily.py` invokes it by bare name (`ALERTER = "alerter"`) — the same root cause as the `uv` row above it, second instance | The PATH string added by quick-260903-ejy covered `uv` only; confirmed 2026-09-10 via `which alerter` -> `/opt/homebrew/bin/alerter` | `daily_engine.err.log` logs `notify: \`alerter\` not found -- install it with \`brew install vjeantet/tap/alerter\`; the run itself is unaffected`; the run still records `OK` and commits, but the DELIV-01 banner never displays and `ack_at` stays `null`. First observed on the 2026-09-10 fire — an ACTION REQUIRED day with 4 decisions | Appending `/opt/homebrew/bin` to the plist's `EnvironmentVariables` PATH (quick-260910-tb3) |
| `git push` from an unattended `launchd`-triggered run relies on the same cached HTTPS credential (`osxkeychain`) as an interactive session — this has been unit/integration-tested (a real push against a scratch remote) but **not yet observed from an actual unattended `launchd` firing on this machine**, since the market-data staleness gap (07-OPS-RECORD.md) has so far prevented a real run from reaching the push step | 07-REVIEW.md CR-01's fix is new; the market-data gap and the push-from-launchd path haven't yet overlapped in a single observed run | If the keychain credential is ever inaccessible from the `launchd` GUI session context (untested), the run would commit locally but never push — indistinguishable from OPS-04's "no run" alert until `git log` vs. `git ls-remote origin main` is checked by hand (see the alert-response table above) | The first real trading-day run once the data gap closes; if it fails to push, switch to an SSH deploy key (`IDX_SSH_KEY_PATH` already exists in `engine/config.py` for exactly this) rather than debugging keychain access from a background session |

## MCP Services (idx-data, idx-journal)

> Phase 14: idx-data is ALSO deployed remotely on Cloud Run for Claude mobile/desktop -- see "Phase 14 — idx-data on Cloud Run". The stdio path below is unchanged.

Two FastMCP servers, both stdio subprocesses Claude Code spawns per session from `.mcp.json`
(D-05) — never long-running containers, never a second write path into the journal.

### Starting the servers

They are not started manually. Claude Code spawns them per session from `.mcp.json`. To verify
they work outside a session:

```bash
docker compose up -d postgres            # idx-data needs it; idx-journal does not
uv run --no-sync python -c "import mcp_servers.idx_data.server as s; print(s.mcp.name)"
uv run --no-sync python -c "import mcp_servers.idx_journal.server as s; print(s.mcp.name)"
```

Both must print the server name and nothing else. **Any other output on stdout means the
JSON-RPC stream will be corrupted** — find the stray `print()` before doing anything else
(`engine/tests/test_phase8_coverage.py::test_no_file_under_mcp_servers_contains_print` guards
this in CI, walking the AST of every file under `mcp_servers/` rather than trusting a grep).

### Tool reference

**`idx-data`** — 14 read-only tools over Postgres and thesis frontmatter. Every response carries
`as_of` and `source` (DSVC-02); a gap returns explicit nulls, never an omitted key.

| Tool | Answers |
|---|---|
| `get_quote` | Latest close/volume/value/frequency for one ticker |
| `get_ohlcv` | A bounded OHLCV series, optionally corporate-action-adjusted |
| `get_indicators` | RSI/MACD/ATR/Bollinger/Stoch/OBV/SMA/EMA for one ticker, one date |
| `get_financials` | Filed XBRL line items for one ticker/period/statement, `unmapped_tags` surfaced never dropped (DATA-12) |
| `get_announcements` | Newest-first IDX announcement feed with attachment URLs |
| `get_corporate_actions` | Splits/rights/bonuses as a structured `ratio_old_shares`/`ratio_new_shares` pair (DATA-05) |
| `get_flow` | Foreign buy/sell/net for one ticker |
| `get_ownership` | KSEI local/foreign ownership snapshot |
| `get_flags` | `ticker_flags` (board membership, special notation) for one ticker/date |
| `get_macro` | Macro series (rates, FX) |
| `get_index` | IHSG close series — the benchmark and trading-day oracle (INT-01) |
| `get_peers` | A thin, self-declared peer set from frontmatter `sector` (D-09) |
| `get_triggers` | Fired triggers for one ticker/date, or a whole-run summary |
| `get_risk_report` | Latest-or-dated risk verdicts, PASS rows included (RISK-06) |

**`idx-journal`** — 10 tools: 7 reads and 3 writes, all git-backed, no database.

| Tool | Answers / does |
|---|---|
| `get_position` | A holding's frontmatter + body + CAS tokens (`cas_head`/`cas_blob`) a later write must present |
| `list_positions` | Every `positions/*.md` summary, optionally filtered by status |
| `list_watchlist` | Every `watchlist/*.md` summary, optionally filtered by status |
| `read_policy` | One of 8 named policy documents (IPS, conviction-scale, ...) |
| `get_open_predictions` | Ledger rows with `graded_at is None` |
| `read_analysis_artifacts` | Prior analysis artifacts for a ticker/date (today: always empty — Phase 9 PIPE-18 is the write path) |
| `journal_health` | Whether the journal is currently writable, and why not if not |
| `update_position` | Patches the editable surface of a position, MINUS rating/conviction (JRNL-05) |
| `append_event` | Appends one dated row to a position's `## Event log` |
| `commit_decision` | The ONLY tool that may set rating/conviction — one commit or none (JRNL-04) |

### When a write is refused

| Message contains | Meaning | Do this |
|---|---|---|
| `CASConflict` / `HEAD moved` | Someone else committed since you read the position | Call `get_position` again, re-read the thesis, and decide whether the decision still stands. Do NOT reuse the old tokens. |
| `CASConflict` / `changed` | The position file itself changed since you read it | Same — re-read; the content your decision was based on is stale |
| `another writer holds .git/idx-journal.lock` | `daily_engine.py` or `record_override.py` is mid-commit | Wait a few seconds and retry. If it persists, check for a stuck process; the lock is `fcntl.flock(2)` and releases automatically when the holder dies, so a stale lock means a live process |
| `journal is not writable` | `assert_journal_writable` found a problem | Read the listed reasons — each is actionable (not a git tree, malformed ledger, missing positions/) |
| `push to origin failed; the commit was rolled back and nothing landed -- retry` | `git push` failed (D-10: stdio is push-strict, and the working tree is restored) | Nothing landed, so nothing to clean up. Fix connectivity or auth and retry the same call. The retired "committed locally but NOT pushed" outcome no longer exists |

Stdio reads are at HEAD (D-10), so uncommitted edits to a thesis file are invisible to the journal tools, and a write refuses (`has uncommitted local edits`) rather than overwrite one. For the Cloud Run journal's refusal messages see "Phase 16 — idx-journal on Cloud Run" above.

### Blueprint §6 deviations

| Blueprint §6 | Shipped as | Why |
|---|---|---|
| `mcp/` directory (§4) | `mcp_servers/` | A top-level package named `mcp` shadows the installed MCP SDK and breaks `import fastmcp` with a misleading error. Verified during 08 planning. |
| `get_daily_triggers(date)` | `get_triggers(ticker=None, date=None)` | D-10: optional ticker filter, optional date |
| `get_announcements(..., materiality)` | no materiality parameter | No materiality column exists and nothing computes one — absent rather than present and inert |
| `screen(filters)` | not shipped | M6 screener scope, out of this milestone (PROJECT.md) |
| `record_prediction` | `commit_decision` | PROJECT.md Key Decisions; a rating change and its prediction row must be one transaction |
| `upsert_position` | `update_position` + `commit_decision` | JRNL-05/D-13: the rating-touching half is a separate tool so the type system enforces the rule |
| — | `get_index(index_code, start, end)` added | IHSG is the benchmark every alpha figure is measured against and the trading-day oracle; INT-01 is not groundable without it |
| journal writes via GitHub GraphQL `createCommitOnBranch` | stdio: local `git` CLI + `.git/idx-journal.lock` flock + CAS; Cloud Run: `GraphQLBackend` (Phase 16) | Phase 16 ships GraphQLBackend on Cloud Run, so the Phase 8 D-01 "dropped" wording is superseded. Both writers are CAS-guarded against origin/main (`CASConflict` on a moved head) |

### Known limits (Phase 8)

- `get_flow` returns foreign buy/sell/net only. Blueprint §6.1's "broker summary series" has no
  table and no ETL. Revisit with a paid vendor (CLAUDE.md §3.2 Sectors v2).
- `get_peers` is a thin, self-declared peer set from frontmatter `sector` across the 7 tracked
  tickers (D-09). Not a sector universe. M6 screener scope.
- `write_analysis_artifact`, `write_report` and `get_calibration` were named here as unshipped
  when this line was first written. **Update, Phase 9:** `write_analysis_artifact` shipped in
  Phase 9 (plan 09-08, PIPE-17/18). `write_report` was deliberately NOT built — see
  `### Known limits (Phase 9)` below for why. `get_calibration` remains v2 scope (REFL-03/04),
  unchanged.
- `update_position` cannot clear a field back to null, and cannot change `status`
  HOLDING → SOLD (STATE-11's five exit fields need their own transactional tool). No Phase-8
  requirement asks for either.
- **`commit_decision`'s "one commit or none" has a narrow window the byte-restore does not
  cover — accepted, not fixed.** `write_with_cas` runs, inside the lock:
  `cas_check` → `apply_write()` → `git add` → `git diff --cached --quiet` → `git commit`.
  `commit_decision`'s `apply_write()` closure wraps only its OWN body (the frontmatter write plus
  the ledger append) in the byte-snapshot try/except restore. If `git add` or `git commit` itself
  fails *after* `apply_write()` has already returned — **disk full, a permissions change under
  `.git/`, or `commit.gpgsign=true` with an unavailable or misconfigured key** — both
  `positions/<T>.md` and `ledger/predictions.jsonl` are already modified on disk, the byte
  snapshots are out of scope, and neither `CASConflict` nor `JournalLockUnavailable` describes
  what happened. The result is a dirty working tree with both files changed and no commit, which
  narrowly violates JRNL-04's literal "writes none of them".
  *Why it is accepted rather than fixed:* it is a **loud** failure, never a silent one — the git
  error propagates as a `ToolError` and the tool never reports the write as landed. JRNL-04 holds
  for every failure class this phase actually tests (validation failure, ledger-append failure,
  CAS conflict — see `test_atomic_or_nothing`); the residual class is the git plumbing itself
  failing. Extending the byte-restore to generically wrap `git add`/`git commit` inside
  `write_with_cas` is a larger change than a warning-level, environment-caused risk justifies.
  *Recovery, for the operator:* run `git status`. Both files will show as modified (staged or
  unstaged, depending on where it failed). Then pick one:
  (a) **complete the write** — fix the underlying cause (free disk space, repair `.git/`
  permissions, or `git config commit.gpgsign false`), then
  `git add positions/<T>.md ledger/predictions.jsonl && git commit` reusing the
  `journal(JRNL-04): ...` subject format documented above; or
  (b) **discard it** — `git checkout -- positions/<T>.md ledger/predictions.jsonl`, but ONLY
  after confirming from `git status` that no unrelated uncommitted work is in the tree
  (`daily_engine.py` may legitimately have output in progress) — then re-issue the
  `commit_decision` call after re-reading with `get_position`, since the CAS tokens are stale.
  *Revisit trigger:* if this is ever observed in practice, or if `write_with_cas` gains a third
  caller staging more than two paths.
- **Both of `daily_engine.py`'s git commit paths are now lock-serialised (JRNL-02) — but the
  shared index remains a narrow, accepted sweep surface.** Plan 08-05 wrapped
  `_commit_brief()` in `journal_lock`; 08-VERIFICATION.md found that `_persist_run_log()` —
  the separate `ops(OPS-02)` commit for `ledger/run_log.jsonl` and `reports/status.md`, which
  runs on both the trading-day and the market-holiday path — was still committing with no lock
  at all. Plan 08-10 closed it: the `git add` → `git diff --cached` → `git commit` sequence in
  `_persist_run_log` now runs inside the same `engine/journal/cas.py::journal_lock`, so a
  concurrent `commit_decision()` holding the lock cannot have its staged `positions/<T>.md` +
  `ledger/predictions.jsonl` swept into an `ops(OPS-02)` commit. The run-log and status FILE
  writes stay outside the lock on purpose: a refused commit must still leave the run recorded
  on disk, or the OPS-04 watchdog loses the signal.
  *The residual, accepted:* `git commit` still carries no pathspec, so it commits the whole
  staged index. The lock stops a *concurrent* writer's staging from being swept, but not a
  *leftover* one — if a previous `commit_decision` died in the T-08-34 window above (staged,
  then `git commit` failed on disk-full / `.git` permissions / gpg), those files sit staged in
  the index and the next `daily_engine` run will commit them under a `brief(BRIEF-01)` or
  `ops(OPS-02)` subject.
  *Why it is accepted rather than fixed:* the precondition is the already-documented, already-
  loud T-08-34 failure, whose recovery procedure above tells the operator to resolve the index
  before doing anything else. Making every commit pathspec-scoped
  (`git commit -m ... -- <paths>`) would close it, but that changes Phase 6/7 commit semantics
  (pathspec commits bypass the index and commit working-tree content) and is a larger change
  than a warning-level, precondition-gated risk justifies.
  *Recovery, for the operator:* `git status`. If files you did not expect are staged, resolve
  them per the T-08-34 recovery steps above BEFORE the next `scripts/daily_engine.py` run.
  *Revisit trigger:* if T-08-34 is ever actually observed, or if a fourth writer of this working
  tree appears.
- Phase 8's push-tolerant write behaviour (a local commit standing after a failed push) is retired
  by Phase 16 D-10: stdio writes are push-strict and read at HEAD.
- `get_ohlcv(adjusted=True)` returns raw prices with `adjusted: false` per bar when
  `adj_factor` is NULL. It never substitutes 1.0.
- JRNL-07's caller-side half — an orchestrator that calls `journal_health()` before dispatching
  analysis and aborts on a false — is Phase 9's PIPE-17 contract. Phase 8 ships the server-side
  half: every write tool refuses first, loudly.
- Spike 3 (whether a *scheduled* routine reaches these servers without an approval prompt) is
  untouched by design (D-07). An interactive session has a human present to approve; a routine
  does not. Entirely Phase 9's problem.
- Authentication is the stdio process boundary (D-06). There is no token and no read-only vs
  write token split. Revisit the day transport moves off stdio.

## Analysis pipeline (Phase 9)

1. **What runs, and when.** The LLM analysis step runs inside `scripts/daily_engine.py`'s
   existing `launchd` invocation, synchronously, between risk evaluation and brief assembly
   (D-03, `_llm_analysis_step`). There is no second scheduled job and no separate entry point.
   On a quiet day (no unmuted trigger fired) it costs nothing — the very first gate returns
   before anything else runs.
2. **The four gates, in order.** Each one returns early; a later gate never runs if an earlier
   one aborts.

   | Gate | Checks | Source of truth | On breach |
   |---|---|---|---|
   | PIPE-01 | any unmuted trigger fired | `triggers` table | silent skip, `token_usage: 0` |
   | PIPE-17 | journal writable | `check_journal(repo_root)` (`mcp_servers/idx_journal/health.py`) | error in the run log, brief still written |
   | PIPE-15 | trailing-month tokens | `policy/IPS.md` `## LLM Run Ceilings` + `ledger/run_log.jsonl` | `BudgetExceeded`/`LlmCeilingError` named in the run log |
   | PIPE-16 | 60-day escalation rate vs 30% | `triggers`/`trigger_runs` | `reports/miscalibration/YYYY-MM.md` filed, dispatch skipped |

3. **Resolving a `PENDING_DECISION`.** Step-by-step: read the brief's `## Open pending
   decisions` section; open the cited `analysis/<TICKER>/<date>/r3.md`; if you agree, call
   `commit_decision` from an interactive Claude session with the new rating, conviction and a
   free-text reason; the next brief drops the item automatically because a `DECISION` event now
   follows the `PENDING_DECISION` in the event log (D-07). If you disagree, do nothing — the
   item stands until you decide, by design (see Known limits below: it does not re-alarm).
4. **Changing routing.** Edit `policy/routing.yml`. All nine `TriggerClass` rows must be present;
   removing one fails at load. Valid targets are `A2`, `A4`, `A5` and `no_analyst`.
5. **Changing the token ceilings.** Edit the four `**...:**` lines in `policy/IPS.md`'s
   `## LLM Run Ceilings` section and update its `**As of:**` date. The parser is exact-format
   anchored — run `uv run pytest engine/tests/test_budget_gate.py -x` after editing.
6. **When the escalation gate fires.** Read `reports/miscalibration/YYYY-MM.md`. It is log-only
   (D-12): it mutes nothing. The human actions are a bounded mute in `policy/muted_triggers.yml`
   or a threshold retune through Phase 5's append-only ruleset lock. Dispatch resumes on its own
   once the trailing rate falls back under 30%.
7. **Adding an agent.** Write `.claude/agents/<id>.md` with a `tools:` allowlist, add the id to
   `AnalystId` in `engine/schema/routing.py`, add the routing row, and add it to the
   `AgentId` Literal in `engine/schema/analysis_artifact.py`. `engine/tests/test_agent_definitions.py`
   will fail until all four are consistent — that is deliberate.
8. **Diagnosing a failed run.** `ledger/run_log.jsonl`'s `errors` array carries the `llm-analysis:`
   prefixed message. `AgentPermissionDenied` (`engine/analysis/cli_result.py`) means an agent
   tried a tool outside its allowlist and is a HARD RULE signal, not a transient error.
   `AgentBudgetExhausted` usually means MCP schema-loading overhead consumed the per-agent
   ceiling — raise it or narrow the tier config, do not retry unchanged.

### Known limits (Phase 9)

- **A1 (fundamentals) and A3 (flow) are not built** (D-04, M4 scope). `routing.yml` has no row
  that needs them; Corporate routes wholly to A4.
- **D1–D3 (the decision tier) are not built.** A WEAKENED or BROKEN thesis parks as
  `PENDING_DECISION` and waits for a human `commit_decision` (D-06/D-07). Nothing rates itself.
- **A ticker whose triggers span three analyst classes dispatches nobody.** PIPE-03's escalation
  target (blueprint's P3 Full Coverage) does not exist, so the collision surfaces as a
  deterministic zero-token escalation in the brief rather than a partial dispatch. Planner
  decision, plan 09-02.
- **`write_report` was not built.** RUNBOOK's Phase 8 known-limits list named both it and
  `write_analysis_artifact` as Phase 9 work. Only the latter shipped: the one other report this
  phase produces (`reports/miscalibration/YYYY-MM.md`) is pure Python aggregation with no LLM
  involved and is written through `journal_lock` directly, so an MCP tool no model calls would
  have been stdio surface for no guarantee. Plan 09-08.
- **One warm session was not adopted.** Each agent is a separate `claude -p` process, so the
  MCP schema-loading overhead (measured in `09-SPIKE3.md`) is paid per agent rather than once.
  09-RESEARCH.md Open Question 3: revisit only if that overhead proves unaffordable.
- **A `PreToolUse` hook was not added.** Three layers already enforce the hard rules (schema,
  `tools:` allowlist, the CI artifact check). A hook would be a fourth config surface with no
  coverage the first three lack.
- **An open `PENDING_DECISION` does not re-alarm.** It renders in every brief (D-08) but does not
  flip the quiet-day classification or the notification's decision count, because Phase 7 names
  alert volume as a design constraint. Planner decision, plan 09-10.
- **CI never runs the `claude` CLI.** `engine/tests/test_agent_isolation.py`'s live test needs
  `--run-integration` and `IDX_RUN_LLM_TESTS=1`; the real end-to-end proof is the operator
  sign-off in plan 09-14, recorded in `09-SPIKE3.md` and the phase summary.

### Procedures (Phase 999.1)

**Replay the financials extraction after a mapping or context change.** Phase 999.1 changed
what `financials.payload` means (it now holds the CURRENT reporting period, and carries the
prior period alongside it). Any change to `engine/etl/financial_items.py` or to
`engine/etl/financials.py`'s context selection requires the same replay. It reads only
`var/raw/` and makes ZERO IDX requests, so it is safe to run at any time and does not touch
the Cloudflare rate budget:

    uv run python -m engine.etl.financials --from-cache \
        --tickers BBCA,BBRI,CBDK,PANI,PTRO,AMMN,RAJA

If a filing is missing from `var/raw/`, the run reports `PARTIAL / no_cached_archive` for that
(ticker, year, periode) and continues. Only then fall back to the network path (`--force`
without `--from-cache`), and expect it to be paced.

**Backfill or recompute the fundamental ratios.** Idempotent -- `ON CONFLICT (ticker, period,
ratio_key) DO UPDATE` overwrites every column including `engine_ver`, so rerunning after a
`RATIO_ENGINE_VER` bump updates rows in place rather than duplicating them:

    uv run python -m engine.compute.ratios --tickers BBCA,BBRI,CBDK --dry-run   # inspect first
    uv run python -m engine.compute.ratios --tickers BBCA,BBRI,CBDK

The annualized discrete-quarter rows (`net_interest_margin_q`, `credit_cost_q`, Phase 19 /
IND-08) de-cumulate across adjacent periods, so run `_q` backfills WITHOUT `--periods`. A
`--periods`-filtered run deliberately skips `_q` rows rather than upserting spurious
`missing_period` gaps over good ones.

**Add a ratio.** This is a config change, not a code change:

1. Add the raw components to `engine/etl/financial_items.py` if they are not already mapped,
   verifying each `@name` against a real filing -- never a plausible-looking guess. The
   fixture tests in `engine/tests/test_financials_etl.py` iterate the tuples, so an unverified
   tag fails CI automatically.
2. Add the ratio to `policy/fundamental-ratios.yml`.
3. Bump `RATIO_ENGINE_VER` in `engine/compute/version.py` -- the registry is an INPUT to the
   computation, so editing it is a formula change.
4. `uv run pytest engine/tests/test_ratios.py --snapshot-update`, then rerun without the flag.
5. Replay and backfill with the two procedures above.

### Known limits (Phase 999.1)

| # | Limit | Consequence | Why it stands |
|---|---|---|---|
| 1 | **Every `financials` row written before 999.1 held the PRIOR reporting period.** `engine/etl/financials.py`'s fact loop was last-write-wins across all XBRL contexts, so a row labelled `2025FY` held FY2024's numbers. CBDK's `revenue` held a nil-valued dimensional export-revenue member. | Any analysis produced before the 999.1 replay cited figures one period stale. The Phase 9 sign-off run (2026-06-15) is affected. | Fixed by 999.1-01 and replayed by 999.1-07. Recorded here so a reader of an older artifact knows not to trust its filed figures. |
| 2 | **The engine's NIM is a project convention, not BBCA's regulatory one.** The earning-asset basket is 11 mapped components; BBCA's published NIM follows OJK's earning-asset definition, which no XBRL tag exposes (verified: zero `Margin`-named and zero `EarningAsset`-named tags in BBCA's filing). | Computed 6.051% for BBCA FY2025 against a published ~5.8-6.0%. Expect a residual divergence of tens of basis points. The 5.0% invalidator threshold is meaningful at this basket and would be decorative at a narrower one. | The basket is declared in `policy/fundamental-ratios.yml` and signed off in 999.1-04. Changing it is a one-file edit plus a `RATIO_ENGINE_VER` bump. |
| 3 | **Credit cost is all-in, not ex-restructuring.** `positions/BBCA.md`'s invalidator says "Credit cost above 1.5% ex-restructuring"; no XBRL tag isolates restructuring-related provisioning. | In a restructuring-heavy period the engine reads HIGHER than the figure the 1.5% threshold was written against. It errs toward false alarm, not false silence -- the safer direction, but a real divergence. | No data source exists to fix it. Revisit if IDX's taxonomy ever splits the charge. |
| 4 | **BBRI's credit-cost numerator is a broader concept than BBCA's.** BBRI does not file `idx-cor:ProvisionDuringTheYearofAllowanceforImpairmentLossesonLoans` at all, so its `any_of` group falls back to `AllowancesForImpairmentLossesOnEarningsAssets`, which covers placements and securities impairment too, while the denominator stays gross loans. | BBRI's credit cost reads slightly high relative to a pure loan-only measure, and is not directly comparable to BBCA's. | The alternative -- leaving BBRI without a credit cost at all -- is worse. The divergence is declared in the registry's comments. |
| 5 | **BBRI files none of `idx-cor:NonPerformingFinancingGross` / `...Net`.** Pre-existing since Phase 3, unnoticed because no BBRI fixture existed until 999.1. | `npl_gross_ratio` and `npl_net_ratio` resolve for BBCA only. No ratio 999.1 computes consumes them, so nothing downstream breaks. | Recorded as `KNOWN_GAPS["bbri_npl_ratios"]`. Fixing it needs a BBRI-specific NPL tag nobody has identified. |
| 6 | **`government_bonds` and `other_financial_assets` are filed nil by BBRI.** BBRI carries the same economics inside `marketable_securities_related_parties`. | BBRI's NIM denominator is composed differently from BBCA's even though both use the same registry entry. Cross-bank NIM comparison is approximate. | A nil-filed component contributes zero by design; the alternative (a per-ticker basket) would put ticker-specific logic back into what D-02 made data. |
| 7 | **Quarterly filings are unverified against these mappings.** Every fixture in the repo is an FY (`audit`) filing. The IDX/Fujitsu generator uses the same context vocabulary for quarterlies, but this has not been measured. | A quarterly period could produce unexpected `missing_inputs`. BBCA's invalidator says "for two consecutive quarters", so quarterly correctness matters. | The 999.1-07 backfill runs over every cached period including quarterlies; check its output for unexpected gaps and record what you find here. |
| 8 | **DSVC-01's requirement text does not mention fundamental ratios.** `get_fundamental_ratios` is additive beyond DSVC-01's enumerated 13 domains and is deliberately not claimed under it. | The requirements traceability table has no row for this tool. | Phase 999.1 was logged from a Phase 9 sign-off follow-up, bypassing the requirements pass. Retrofitting a REQ-ID was considered and declined (999.1-RESEARCH.md Open Question 3). |

### Procedures (Phase 19)

**Apply the manual_kpis table.** Use the schema-apply command from the "Applying the schema" step earlier in this runbook; the `manual_kpis` DDL is `CREATE TABLE IF NOT EXISTS`, so it is safe to rerun against local Postgres or Neon.

```bash
psql "$IDX_POSTGRES_DSN" -f infra/schema.sql
```

**Record a disclosed KPI (DATA-19).** Run the entry script. `basis` must be `discrete_quarter` or `point_in_time`. Cumulative year-to-date figures are rejected: convert a YTD figure to the discrete quarter yourself from the cited documents and name both documents in `source_title`. IDR amounts are in full rupiah. Each entry is one git commit. To fix a mistake, use `--correct`, which appends a correction line (the latest `entered_at` wins); never edit existing ledger lines in place.

```bash
uv run python scripts/manual_kpi_entry.py
uv run python scripts/manual_kpi_entry.py --correct
```

**Load the ledger into Postgres.** Dry-run first, then load (add `--dsn` for Neon if `IDX_POSTGRES_DSN` does not already point there). This is not wired into the daily pipeline, so run it after each entry. Git is authoritative; the table is a cache.

```bash
uv run python -m engine.etl.manual_kpis --dry-run
uv run python -m engine.etl.manual_kpis
```

**Cloud Run read access.** No per-table grant is needed. The `idx_data_ro` role holds `GRANT SELECT ON ALL TABLES IN SCHEMA public` plus `ALTER DEFAULT PRIVILEGES ... GRANT SELECT ON TABLES`. If `get_manual_kpis` returns a permission error on Cloud Run, the table was probably created by a different owner than the one that ran the ALTER; re-run the provisioning script (this rotates the role password, so restart idx-data afterwards):

```bash
uv run python scripts/provision_cloud_run_db_role.py --project <gcp-project-id>
uv run python scripts/deploy_cloud_run.py restart idx-data
```

Verify with:

```sql
SELECT has_table_privilege('idx_data_ro', 'manual_kpis', 'SELECT');
```

**Backfill discrete-quarter ratios after the 1.1.0 bump (IND-08).** This produces the `net_interest_margin_q` and `credit_cost_q` rows for each YYYYQ1-Q4 and restamps every row to engine_ver 1.1.0. The write is the existing idempotent upsert.

```bash
uv run python -m engine.compute.ratios --tickers BBCA,BBRI,CBDK --dry-run
uv run python -m engine.compute.ratios --tickers BBCA,BBRI,CBDK
```

**Refresh the de-cumulation fixture.** Only needed if the extraction mapping changes; never hand-edit the fixture.

```bash
uv run python scripts/capture_decumulation_fixture.py
uv run python scripts/capture_decumulation_fixture.py --check
```

### Known limits (Phase 19)

| # | Limit | Consequence | Why it stands |
|---|---|---|---|
| 1 | **Existing ratio keys' `YYYYQ1`-`Q3` rows are cumulative year-to-date, as filed.** Only the `_q` keys are discrete quarters. | A reader comparing a Q3 row of an existing key with a Q2 row is comparing different spans. | The rows are correct for what they are, so they are kept, not deleted. A4's prompt and the tool description say which to cite. |
| 2 | **`_q` annualization is a simple x4.** | Quarters are 90-92 days, so there is a sub-percent distortion. | Acceptable against coarse invalidator thresholds (D-02). |
| 3 | **A quarter whose adjacent stored period is missing is a `missing_period:YYYYQn` gap; Q1 with no prior-year FY stored is a `no_prior_period` gap.** BBCA and BBRI have no 2024 tw1, so their 2024Q1 and 2024Q2 `_q` rows are gaps. | The `_q` row is emitted with a null value and the reason in `missing_inputs`. | De-cumulation needs the adjacent period; nothing is interpolated. |
| 4 | **A nil-filed flow in one period alongside a value in the adjacent one is treated as 0 (absent-vs-nil semantics).** | This can produce a large or negative discrete quarter; negatives are not clamped. | Write-backs are real, and clamping would hide them. |
| 5 | **Manual KPIs carry no YTD basis (D-03), and no trigger evaluates "N consecutive quarters" in code (D-05).** | A4 cites rows side by side and R3 judges. | Judgement stays in the judgment plane. |
| 6 | **Phase 19 resolves limit #7 of Phase 999.1 (quarterly mappings unverified) for BBCA and BBRI 2024-2025.** The golden fixture is real tw1/tw2/tw3/audit data. | Unexpected `missing_inputs` seen on backfill: none observed beyond `missing_period:*` and `no_prior_period` gaps (live backfill 2026-10-05; sparse stored period history produces most gaps). | Fixture-backed for those two names only; CBDK is not covered. |
