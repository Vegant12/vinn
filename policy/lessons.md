# Lessons

<!-- graded-predictions: 0 -->
**Graded predictions in ledger/predictions.jsonl: 0.** Every entry below is a process-conformance record drawn from thesis diffs, the override log and stored R3 artifacts. No entry is a statement about investment outcomes.

<!-- evidence-through: 2026-09-10 -->
**Evidence through:** 2026-09-10

Written only by `scripts/run_reflection.py` through the idx-journal `write_lessons` tool;
do not hand-edit. `active` entries met the occurrence floor in `policy/IPS.md` and are the
only entries `get_lessons` hands to R3. `unpromoted` entries are observations below the
floor and are never injected. `superseded` entries are retired and kept as history, never
deleted (D-09).

## Entries

```yaml
schema_version: 1
id: L-pending_decision_unresolved-1
kind: pending_decision_unresolved
status: unpromoted
observation: Two position files each gained a PENDING_DECISION row, BBCA on 2026-08-26 and BBRI on 2026-09-10. In both files no later DECISION row follows, so the pending item was still open at the verified head.
hypothesis:
citations:
  - type: thesis_diff
    sha: 7e960fea0d769ebac9402bde1eed9071d28b80c1
    path: positions/BBCA.md
    date: '2026-08-26'
  - type: thesis_diff
    sha: 107c0348215bf5accbfdb303c6868382d391b4b7
    path: positions/BBRI.md
    date: '2026-09-10'
instance_count: 2
first_seen: '2026-08-26'
last_seen: '2026-09-10'
superseded_reason:
```
