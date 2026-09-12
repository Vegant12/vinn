# Milestones

## v1.0 MVP (Shipped: 2026-09-12)

**Phases completed:** 13 phases (1-12 + backlog Phase 999.1), 113 plans, 227 tasks
**Git range:** `ac12ebf` (2026-08-05) → `HEAD` (2026-09-11), 755 commits, 782 files changed, +272,702/-32 lines

**Key accomplishments:**

- A private, schema-validated repository where every holding carries a falsifiable, versioned thesis and every rated call is logged as a backdated prediction row — CI-enforced privacy, secret scanning, and frontmatter validation from commit one (Phase 1).
- Reachable IDX market data despite Cloudflare bot management (a real 1,250-request paced session completed with zero challenges), feeding five years of IDX-authoritative OHLCV, turnover, foreign flow, ownership, corporate actions, flags, filings, announcements, and macro data, loaded resumably and idempotently (Phases 2-3).
- Every derived number — adjustment factors, technical indicators, the prediction grader — computed by this project itself, golden-tested, and proven correct across real historical rights issues via a CI-enforced replay gate (Phase 4).
- A deterministic trigger and risk engine, calibrated against a year of replayed history, that decides what deserves attention without an LLM in the loop (Phase 5).
- A daily brief and prediction ledger that write and commit themselves — the true zero-token, zero-MCP MVP — scheduled, delivered, and watched by an external dead-man's switch (Phases 6-7).
- Two MCP servers giving the system's state a single, compare-and-swap-guarded write doorway and a fully interrogable read surface, plus an isolated-analyst analysis pipeline with structural (not prompt-level) guarantees against fabricated ratings or invented facts (Phases 8-9).
- Three gap-closure phases (10-12) that resolved every defect found by the 2026-09-02 milestone audit — a bypassed calibration gate, an unattended pipeline that was only half-scheduled, and a ledger write racing outside the journal lock — each independently re-verified live rather than taken on faith.

**Known Gaps** (carried forward as explicitly accepted, not silently dropped — see `.planning/v1.0-MILESTONE-AUDIT.md` for full evidence):

- Phases 4 and 5 never received a formal goal-backward VERIFICATION.md — a process gap, not a functional one. Strong secondary evidence (passing UAT/REVIEW artifacts, live tests, and this milestone's own integration re-check) supports both phases working as built.
- DELIV-02 (the quiet-day push) has never been observed live — no quiet trading day occurred in any observation window during v1.0. Not an engineering gap; needs a real quiet day or a deliberate test fixture.
- DELIV-03 (the action-day deep-link) is exercised at the code-path level but not yet visually confirmed by a human.
- `scripts/build_ledger.py` (a manual, one-shot bootstrap CLI, not in any automated path) writes `ledger/predictions.jsonl` without going through `journal_lock` — low practical risk, found during the 2026-09-12 re-audit.
- REQUIREMENTS.md's checkbox/traceability table carried residual staleness beyond the 2026-09-02 cleanup (~30 IDs shown Pending despite independent evidence of completion) — cosmetic, reconciled in the archived snapshot's notes rather than by rewriting history.

**Deferred items at close:** 9 (see `STATE.md` Deferred Items table for the full itemized list, including two tool false-positives in `gsd-tools audit-open` fixed during this close).

---
