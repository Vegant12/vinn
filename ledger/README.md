# `ledger/` — the prediction ledger

This directory holds `predictions.jsonl`, the append-only record of every rated call this system
has made. It is a documented **addition** to blueprint §4, which has no home for the ledger.
`ledger/` did not exist in the original repo layout because the blueprint defines `predictions`
(§5.1) as a Postgres table — but Postgres does not exist until Phase 2/3, and the roadmap requires
the ledger to be started now, because it is unbackfillable if skipped.

## Format

One JSON object per line (JSONL), LF-terminated, UTF-8. Sorted by `made_at`, then `ticker`. Each
line uses the fixed key order matching `PredictionRow`'s declaration order in
`engine/schema/prediction.py`.

## Why JSONL and not CSV

`.csv` is banned by GOV-02 — it is the classic portfolio-data leak vector (a stray column, a
spreadsheet re-save, a diff tool that flattens quoting). JSONL keeps one prediction equal to one
git diff line, has unambiguous numeric and null types (YAML's implicit typing would coerce dates
and read `NO` as a boolean), supports the nested `targets` array natively, and is
Pydantic-validatable one line at a time without loading the whole file into a parser that could
choke on a single bad row.

## Immutability rule

Rows are **appended**, never edited in place, with one narrow exception. Once a row is written,
only the graded fields — `graded_at`, `outcome_px`, `raw_return`, `bench_return`, `alpha`, `hit` —
may ever be mutated, and only when the prediction matures and is graded (Phase 4/6). Nothing else
changes after the row is committed: not `ref_price`, not `thesis_hash`, not `made_at`, not
`targets`. A file that needs a correction gets a new row and a note, not a rewritten one.

## `run_log.jsonl` — the operational run record (OPS-02/OPS-07)

1. One `RunLogRow` per `daily_engine.py` invocation date, JSONL, LF-terminated, UTF-8, fixed key
   order matching `engine/schema/run_log.py`'s declaration order, sorted ascending by `date`.
2. The single designated writer is `scripts/daily_engine.py` via
   `engine/ledger/run_log_store.upsert_run_row`. Nothing else appends.
3. Immutability carve-out: unlike `overrides.jsonl` (no mutation at all), this file follows
   `predictions.jsonl`'s mutate-once precedent — **only `ack_at`** may ever change, once, from
   `null` to a timestamp, and only via `scripts/ack_callback.py` /
   `run_log_store.write_ack`. Every other field is immutable once written.
4. A rerun for an already-logged date REPLACES that date's row rather than appending a second
   one (OPS-03). The row count per date is always exactly one.

## `thesis_hash` — exact computation

`thesis_hash` is the SHA-1 git **blob** object ID of the entire `positions/<TICKER>.md` file —
frontmatter and body, exactly as committed (blueprint §5.1). It is not a hash of a substring, not
a hash of the working-tree copy, and not computed by any hashing library directly.

Compute it with:

```bash
git rev-parse <commit>:positions/<TICKER>.md
```

**Do not** use `git hash-object <file>`. The two commands agree only when the working tree exactly
matches the committed index and no `.gitattributes` filter has been applied differently on the
machine that runs the command — `git hash-object` does not apply `.gitattributes` filters (line
ending normalisation in particular), so it can silently diverge on a machine with different
checkout settings. A CRLF working-tree copy of an identical file produces a completely different
SHA-1 from the LF-committed blob. `git rev-parse <commit>:<path>` reads the object straight out of
the committed tree and is filter-independent and unambiguous — always use it.

`thesis_hash` is SHA-1, not SHA-256, and that is correct: this is a content pointer used to look up
an exact historical document, not a security boundary. **Do not "upgrade" it to SHA-256** — every
value already stored in the ledger would stop resolving to anything. The `^[0-9a-f]{40}$` regex on
both `thesis_hash` and `thesis_hash_commit` in `PredictionRow` pins the format and rejects anything
else, including uppercase hex (git itself only ever emits lowercase).

## Backdating — the honest resolution

The Phase 1 thesis files (`positions/BBCA.md`, `positions/BBRI.md`, `positions/CBDK.md`) were
written in August 2026, well after the actual decision dates they describe. `thesis_hash` therefore
cannot mean "the thesis as it stood at the moment of decision" for these three rows — that document
never existed; the position was decided on, and only written up in git, much later.

The honest resolution, and the reason the row schema carries `recorded_at`, `backdated`, and
`thesis_hash_commit` as first-class fields rather than treating backdating as an implicit property:

- `made_at` — the actual decision date (e.g. 2025-12-19 for BBCA).
- `recorded_at` — the date this ledger row was actually written.
- `backdated: true` whenever `made_at` precedes `recorded_at`.
- `thesis_hash` — the blob SHA of `positions/<TICKER>.md` as committed on `recorded_at`, not as of
  `made_at`.
- `thesis_hash_commit` — the SHA of the commit that blob came from.
- `note` — records plainly that the thesis text is not a contemporaneous record (e.g. "Backdated at
  first ledger construction; thesis text written from the operator's recollection of the original
  rationale, not written at the time of the decision.").

This is what converts LEDGER-01's requirement that backdated rows be "honestly backdated" from an
adverb nobody can check into a machine-checkable property: `PredictionRow._coherent` rejects any row
where `backdated` disagrees with the `made_at`/`recorded_at` comparison, so a row cannot claim to be
contemporaneous when it demonstrably is not.

## When a row is created

Exactly one prediction row is created at the moment a security becomes `status: HOLDING` — either
an initial purchase, or a promotion out of `watchlist/`. **A `watchlist/*.md` entry gets no ledger
row**, even though it may carry a `conviction` field as a pre-trade opinion. Grading an opinion
nobody acted on would dilute the calibration signal the ledger exists to produce — LEDGER-01/02
measure decision quality on capital actually committed, not on research notes.

Because `thesis_hash` is the blob SHA of the *committed* `positions/<TICKER>.md` file, the ordering
is fixed and cannot be collapsed into one commit:

1. The promotion (or initial purchase) commit lands first — `positions/<TICKER>.md` exists in its
   final, HOLDING-state form, committed.
2. Only then can `git rev-parse <commit>:positions/<TICKER>.md` be computed.
3. The ledger row referencing that hash is written as a **second**, separate commit.

## What a promotion does to an existing hash

A `watchlist/ → positions/` promotion (`git mv`, per D-25) changes the file's content — the status
field flips, roughly seven portfolio-only fields (`rating`, `current_weight_pct`, `cost_basis`,
`stop`, `targets`, ...) are added, and two new body sections typically appear. Changed content means
a **new git blob** and therefore a **new `thesis_hash`**.

That is correct and intended, not a defect to guard against: §H.2's rule is that a new decision
produces a new blob. Any prediction rows already in the ledger keep pointing at the blob they were
written against — nothing about them is rewritten when the file is promoted. And because a row
joins on `security_id` (a stable UUID carried unchanged across the promotion, per D-25), not on the
file's path, **no ledger migration is ever required** when a file moves from `watchlist/` to
`positions/`. `security_id` was chosen as the join key specifically so this promotion is free.

## Exits do not clear the judgment fields

When a position is sold, the file stays in `positions/` with `status: SOLD` (per D-29) rather than
moving to a third directory, and it **keeps** its `rating` and `conviction` fields — they are not
blanked or removed on exit. Those two fields are exactly what the ledger graded when the row was
written; clearing them on sale would orphan the Brier-score computation from the rating it scored
against. Phase 6's scorecard join depends on `rating`/`conviction` still being present on a `SOLD`
position's file.

## Phase 3 hand-off — no dual-write

Git is the single authoritative home for `predictions` **until** Phase 3 imports `predictions.jsonl`
into Postgres. At that point Postgres becomes authoritative for `predictions`, and the JSONL file
becomes an immutable historical artifact (or is deleted outright, with the import commit standing
as the record). **Phase 3 must not create a live mirror of this file** — that would violate the
project's no-dual-write rule (every fact has exactly one authoritative home).

The import is one statement, included here for reference:

```sql
CREATE TEMP TABLE _stage (doc jsonb);
\copy _stage FROM 'ledger/predictions.jsonl'
INSERT INTO predictions
SELECT (jsonb_populate_record(NULL::predictions, doc)).*
FROM _stage
ON CONFLICT (id) DO NOTHING;
```

## Future migration (not now)

One file per prediction (`ledger/predictions/<uuid>.json`) would give maximum diff isolation and
zero write contention, and becomes genuinely worthwhile once Phase 8's concurrent journal writers
exist. Migration is roughly a 20-line script. This is a Phase 8 concern — do not do it now.

## manual_disclosures.jsonl (ACCESS-06)

`manual_disclosures.jsonl` is the escape hatch for the automated IDX disclosure feed: when
`GetAnnouncement` is blocked (Cloudflare) or otherwise unavailable, the operator records a
disclosure by hand instead of losing it. It is written only by
`scripts/manual_disclosure_entry.py`, which prompts for five fields, validates them through
`ManualDisclosureEntry` (`engine/schema/disclosure.py`), appends one JSON line, and commits
the result — never hand-edited, never overwritten.

It is append-only, same JSONL discipline as `predictions.jsonl` above, but it is a **separate
file with its own schema**. It lives in `ledger/` rather than a new top-level `disclosures/`
directory for two concrete reasons: (1) `engine/tests/test_repo_layout.py::EXPECTED_DIRECTORIES`
encodes the blueprint §4 directory set, and a new top-level directory would be a layout
divergence this phase has no mandate to make; (2) `ledger/` is already this repo's
append-only-JSONL convention. It is **NOT validated by `validate_ledger`**
(`engine/checks/validate_ledger.py`), which is scoped to `predictions.jsonl` only by exact path,
as is the `validate-ledger` pre-commit hook — the two files do not collide.

Phase 3's DATA-14 announcements ingestion will migrate these rows into whatever `announcements`
storage it designs, and will own content-hash deduplication at that point. This file makes no
attempt at either — `announcement_type` is deliberately free text, not IDX's `JenisPengumuman`
taxonomy, because enumerating that taxonomy is Phase 3's job, not this phase's to guess.

## manual_corporate_actions.jsonl (D-08)

`manual_corporate_actions.jsonl` is the escape hatch for corporate actions no automation in this
project can discover or confidently parse: `engine.etl.corporate_actions` (plan 03-13) ingests
splits and dividends from yfinance and cross-checks the IDX announcement feed for rights issues
yfinance misses, but the announcement feed retains nothing before `RETENTION_FLOOR`
(~2023-07-01) and the ratio parser (`engine/ingest/ca_ratio.py`, D-07) refuses to guess when it
is not confident. Both gaps route here. It is written only by `scripts/manual_ca_entry.py`
(D-08), which prompts for the same fields as `CorporateAction` (`engine/schema/corporate_action.py`),
validates through `CorporateActionAdapter`, appends one JSON line, and commits the result —
never hand-edited, never overwritten. Same JSONL/append-only discipline as `predictions.jsonl`
above; a separate file with its own schema, per the same two reasons `manual_disclosures.jsonl`
lives here rather than in a new top-level directory.

Every row's `ratio_old_shares`/`ratio_new_shares` (when present) is bounded by
`CorporateAction.MAX_RATIO_SIDE` (10,000) — a plausibility gate shared with the automated PDF
parser's `_plausible()` check, so a mis-parsed or mis-typed absurd ratio cannot silently enter
`corporate_actions`. A real corporate ratio that does not reduce to small integers (e.g. a
large-cap rights issue calculated to the exact share, such as BBRI's September 2021 HMETD:
1,000,000,000 old : 230,128,553 new, which are coprime) is stored as the nearest exact rational
reduction within that bound (`Fraction(new, old).limit_denominator(MAX_RATIO_SIDE)` — the same
technique `corporate_actions.py` already applies to yfinance split factors), with the operator's
full original integers preserved verbatim in `evidence` so no precision is lost from the audit
trail even though the structured columns cannot hold a value over 10,000. See
`03-13-SUMMARY.md` for the worked BBRI example.

**Schema backfill carve-out (added 2026-08-17, Phase 4).** The append-only rule governs
*facts*: a corporate action is never restated, superseded, or deleted. It does not govern
*fields* — when a later phase adds a column the schema always needed (Phase 4 added
`subscription_price`, without which TERP is uncomputable), the existing rows are enriched
in place in a single dedicated commit whose message says so, with the new value's
provenance appended to `evidence`. The git diff is the audit trail; a superseding-row
convention would instead require every reader to implement supersession logic to answer
"what is the ratio for this action", which is a worse outcome than a legible one-field diff.

This file is imported into `corporate_actions` by `engine.etl.corporate_actions.import_manual_ledger`
(`uv run python -m engine.etl.corporate_actions --import-manual-ledger`), the same
`db.upsert_many`-only path every other Phase 3 ETL job writes through. At that point Postgres
becomes authoritative and this file becomes an immutable historical artifact, per the project's
no-dual-write rule. The import is idempotent — rows are keyed on `CorporateAction.action_id()`,
so a rerun after a schema-backfill edit like this one updates the existing row in place rather
than duplicating it.

## overrides.jsonl (OVR-01..03)

**Writer.** `overrides.jsonl` is written only by `scripts/record_override.py`. Nothing else in
the codebase appends to it, and no Postgres table mirrors it (D-07: git-only JSONL is
authoritative for v1 — a Postgres mirror would be exactly the dual-write CLAUDE.md forbids).

**Schema.** Rows validate against `engine/schema/override.py::OverrideEntry`. Key order in each
line matches the model's declaration order, same rule as `predictions.jsonl` above.

**Immutability.** Append-only with **no mutation carve-out at all** — unlike `predictions.jsonl`,
which permits the six graded fields (`graded_at`, `outcome_px`, `raw_return`, `bench_return`,
`alpha`, `hit`) to be filled in later, an override row is a one-time dated event and is never
edited after it is written. A mistaken override gets a new row with a correcting `reason`, never
a rewrite.

**Not validated by `validate_ledger.py`.** That module is scoped to `predictions.jsonl` by exact
path (`DEFAULT_LEDGER_PATH`), the same carve-out `manual_disclosures.jsonl` already has.

**Not a mute (D-09).** An override and a mute solve different problems and are never unified:

| | `policy/muted_triggers.yml` | `ledger/overrides.jsonl` |
|---|---|---|
| Nature | standing policy edit | one-time dated event |
| Effect | suppresses a trigger going forward | changes nothing; records disagreement |
| Scope | (ticker, trigger_id) pair, until expiry | one brief date, one engine output |
| Always-escalating rules | forbidden (`Mute._coherent`) | permitted — this is what OVR-01 is for |

**Why the reason is free text (OVR-02).** `reason` has a minimum length and deliberately no
Literal/enum constraint. A dropdown would let the operator answer without thinking, and OVR-03's
whole value is that the reason text is readable evidence when the thresholds are retuned later.

## `manual_kpis.jsonl` -- disclosed KPIs that are not XBRL facts (DATA-19)

1. One `ManualKpiEntry` per line, LF, UTF-8, key order = `engine/schema/manual_kpi.py` declaration order.
2. The single writer is `scripts/manual_kpi_entry.py`.
3. Append-only -- a correction is a NEW line with the same (ticker, kpi_key, period) entered via `--correct`, and the loader keeps the greatest `entered_at`.
4. Only `discrete_quarter` and `point_in_time` bases are accepted; YTD figures must be converted to the discrete quarter by the operator from cited documents before entry.
5. `manual_kpis` in Postgres is a cache loaded from this file by `python -m engine.etl.manual_kpis` -- git is authoritative (no dual-write).
6. Distinct from `manual_disclosures.jsonl` (ACCESS-06 announcements).
