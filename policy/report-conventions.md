# Report & Lifecycle Conventions

Conventions that later phases (5, 6, 8, 9) must inherit rather than re-derive. Written now, in
Phase 1, so nothing downstream has to guess.

## Report header convention (GOV-05)

- **`model_version` on position files:** a required frontmatter field (`str`, no enum). Value is
  `human` when the operator authored the content, or the model identifier (e.g. `claude-opus-5`)
  when a model authored or edited it. This is provenance metadata, not a control input -- which is
  why it is not an enum that would need bumping every time a model ships. **`watchlist/*.md`
  carries the same field for the same reason (D-30):** a watchlist file is a model-produced
  research artifact, and GOV-05's noun list ("every report and position file") is read in spirit
  rather than literally -- a watchlist entry is functionally a research artifact just like a
  position file, and denying it provenance tracking would be an arbitrary carve-out.
- **`model_version` on reports (implemented in Phase 6):** every file under `reports/` carries a
  YAML header block containing at minimum `model_version:`, `generated_at:`, and `pipeline:`. A
  quiet-day brief produced with no LLM in the loop carries `model_version: deterministic`.
- **Do not conflate with `engine_ver`.** Blueprint Section 5.1's `indicators.engine_ver` is the
  deterministic-compute version and belongs to Phase 4. Different fields, different lifecycles --
  `model_version` tracks who wrote the prose, `engine_ver` tracks which version of the compute
  plane produced a number.

## Event log conventions

The `## Event log` table uses columns `| Date | Type | Note | Report |` and is ordered
**newest-first**, per blueprint Section 5.2. "Append" therefore means *prepend at the top*.

The permitted `Type` vocabulary is exactly: `COVERAGE`, `DELTA`, `EARNINGS`, `RATING`, `RISK`,
`OVERRIDE`, `NOTE`, `CORRECTION`.

**The event log is a `positions/` concept only (D-27)** -- a `watchlist/*.md` file must not carry
one, and plan 01-07's validator rejects it. Grading and logging events on names that were never
acted on would dilute the record with opinions nobody committed capital behind.

## Frontmatter hygiene

**No YAML comments inside frontmatter.** `python-frontmatter` destroys them on round trip (its
`loads()` ends with `Post(content, handler, **metadata)`, which explodes ruamel's `CommentedMap`
into kwargs and discards every comment). Put explanatory prose in the body's `## Levels logic` or
`## Data gaps` sections instead -- comments written into the frontmatter block will silently vanish
the next time the file is programmatically written.

## Documented deviation from blueprint Section 5.2

`horizon_days` (int) is authoritative over Section 5.2's `horizon: 12-24m` string, resolving a
self-conflict against Section 5.1's `horizon_days INT NOT NULL` column definition. `horizon_label`
is optional and human-facing only, for display purposes -- it carries no computational weight.
Phases 5 and 8 inherit this rather than re-deriving it.

## Ledger hand-off rule (no dual-write)

`ledger/predictions.jsonl` is the single authoritative home for predictions until Phase 3 imports
it into Postgres, at which point Postgres becomes authoritative and the JSONL becomes an immutable
historical artifact. Phase 3 must not create a live mirror -- CLAUDE.md forbids dual-write, and a
JSONL file kept in sync with a Postgres table after the import is exactly that.

## Security lifecycle -- positions/ vs watchlist/

Written down here (D-24...D-31) so Phases 5, 6 and 9 do not each invent their own reading of the
two-directory design.

1. `positions/` is **ever-held**: `status: HOLDING | SOLD`. `watchlist/` is **never-bought**:
   `status: WATCHLIST | REJECTED`. A security exists in exactly one directory at a time -- never
   both, and never neither once it has been added to the repo.

2. **Every portfolio-level read of `positions/` MUST filter to `status == HOLDING`** -- risk checks
   (RISK-02, RISK-03, RISK-05), trigger evaluation (TRIG-05), the daily brief, and every weight-based computation.
   `positions/` is not a list of current holdings; it is a list of every company ever held, current
   or not. Code that iterates `positions/*.md` without this filter will silently count a sold
   position's stale weight in a liquidity or correlation computation.

3. Promotion is `git mv watchlist/<T>.md positions/<T>.md` in **one** commit. `security_id` is
   carried forward unchanged; `date_added` becomes `first_covered`. The full recipe lives in
   `RUNBOOK.md`.

4. **What CI enforces is content, not mechanism.** `git mv` and `cp` + `git rm` produce an
   identical commit -- git stores no rename record. `engine/checks/security_identity.py` enforces
   `security_id` uniqueness across both directories and continuity back to first appearance. Do
   not write a check that claims to detect "was this a `git mv`" -- no such check can exist,
   because the git object model does not distinguish the two.

5. Archive-in-place on sale: `status: SOLD` plus `exit_date`, `exit_reason`, `final_return_pct`,
   `thesis_outcome`, `lessons_learned`. **`rating` and `conviction` are NOT cleared (D-29)** -- the
   prediction ledger grades the call that was made, and blanking them would orphan the Brier
   computation from the rating it scored. `current_weight_pct` becomes `0.0`.

6. Rejection-in-place: `status: REJECTED` plus `rejected_date` and `rejection_reason`. The file is
   never deleted -- the research survives in case the thesis changes and the name is worth
   reconsidering later.

7. **Status-conditional frontmatter fields go LAST in the mapping** (RESEARCH Section L.3 obs. 2),
   after `invalidators`. Blueprint Section 5.2/5.2b show them commented at the bottom for this
   reason. A human editor who inserts them mid-block produces a needlessly large diff, which is
   exactly what STATE-05 exists to prevent -- a one-field change should be a one-line git diff, and
   fields inserted out of position defeat that even under a round-trip-safe YAML writer.
