# Phase 13: Cloud Foundation — Sizing & CAS Spike - Pattern Map

**Mapped:** 2026-09-14
**Files analyzed:** 5 (4 new scripts/artifacts, 1 modified config)
**Analogs found:** 5 / 5

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `scripts/migrate_to_neon.py` | utility (migration/CLI) | batch (pg_dump/pg_restore orchestration + reconciliation) | `scripts/check_ci_phase5.py` (verify/exit-code shape) + `engine/etl/db.py` (DSN/connect pattern) | role-match |
| `scripts/measure_wan_write.py` | utility (CLI, timing harness) | batch / request-response | `scripts/spike_idx_access.py` (paced run, JSONL evidence log, PASS/FAIL verdict) | exact |
| `scripts/spike_graphql_cas.py` | utility (standalone spike, CLI) | event-driven / request-response (GraphQL mutation race) | `scripts/spike_idx_access.py` (spike structure, verdict, resumability) + `engine/journal/cas.py` (CAS semantics to mirror) + `engine/tests/test_idx_journal_cas.py::test_two_writers_one_commit` (two-writer race harness) | exact (structure) / role-match (CAS semantics) |
| `.planning/phases/13-.../13-CAS-SPIKE-RESULT.md` | config (result artifact, not code) | batch (one-time recorded verdict) | No prior `*-RESULT.md` precedent exists in this repo; nearest analog is `scripts/spike_idx_access.py`'s own JSONL `summary_row` + printed `VERDICT:` line — this phase originates the `.md` write-up convention | no analog (novel artifact type) |
| `engine/config.py` (MODIFIED) | config | CRUD (read-only at runtime) | itself — extend the existing `Settings` class in place, following its own established field-addition convention | exact (same file) |

## Pattern Assignments

### `scripts/migrate_to_neon.py` (utility, batch)

**Analogs:** `scripts/check_ci_phase5.py` (CLI shape, exit codes) and `engine/etl/db.py` (DSN resolution, connection pattern)

**Imports pattern** (from `engine/etl/db.py` lines 1-22, adapted):
```python
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import psycopg

from engine.config import Settings, get_settings
```

**DSN resolution pattern to reuse verbatim** (`engine/etl/db.py` lines 37-58):
```python
def resolve_dsn(settings: Settings | None = None) -> str:
    """Fail loudly on an unset DSN -- never fall back to a default database."""
    resolved_settings = settings if settings is not None else get_settings()
    if resolved_settings.postgres_dsn is None:
        raise ValueError(
            "IDX_POSTGRES_DSN is not set. Set it in .env (or the environment) before running "
            "any engine.etl job -- there is deliberately no default database to fall back to."
        )
    return resolved_settings.postgres_dsn.get_secret_value()
```
Apply the same "no default, fail loudly" discipline to a new `resolve_neon_dsn()` (or reuse `resolve_dsn` against a distinct `Settings` field — see `engine/config.py` section below) with an **unpooled** connection string specifically for the `pg_dump`/`pg_restore` step (STACK.md Pattern 1 in RESEARCH.md), never the pooled `-pooler` endpoint.

**Row-count reconciliation query** (RESEARCH.md "Code Examples" section, verbatim SQL to embed as a Python string or run via `psycopg`):
```sql
SELECT
    table_name,
    (xpath('/row/cnt/text()', xml_count))[1]::text::bigint AS exact_row_count
FROM (
    SELECT
        table_name,
        query_to_xml(format('SELECT count(*) AS cnt FROM %I.%I', table_schema, table_name), false, true, '') AS xml_count
    FROM information_schema.tables
    WHERE table_schema = 'public'
) t
ORDER BY table_name;
```
Run this against both the local DSN and the Neon DSN, diff programmatically (dict comparison keyed on `table_name`), never eyeball `\dt+` output (Pitfall 2 in RESEARCH.md).

**CLI verify-only shape pattern** (`scripts/check_ci_phase5.py` lines 18-27, 65-66 — the exit-code/print convention to copy):
```python
def _fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def main() -> int:
    # ... perform check ...
    print("OK: ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```
`migrate_to_neon.py` should support a `--verify-only` flag (per RESEARCH.md's Test Map: `uv run python scripts/migrate_to_neon.py --verify-only`) that only runs the reconciliation query pair and diff — no `pg_dump`/`pg_restore` invocation — so it is safe to re-run repeatedly during development (RESEARCH.md "Sampling Rate").

**Subprocess invocation pattern** (mirrors `engine/journal/cas.py` lines 40-44's `git()` helper — same "run a subprocess, check=True, capture text" shape, applied to `pg_dump`/`pg_restore`):
```python
def run_pg_tool(*args: str) -> str:
    """Run a pg_dump/pg_restore invocation. check=True -- a failure is loud, never swallowed."""
    return subprocess.run(
        [*args], check=True, capture_output=True, text=True
    ).stdout.strip()
```
Anti-pattern to avoid explicitly (RESEARCH.md Pitfall 2): never trust `pg_restore`'s exit code alone — always follow with `--single-transaction --exit-on-error` flags and the row-count diff as an independent second check.

---

### `scripts/measure_wan_write.py` (utility, batch/request-response)

**Analog:** `scripts/spike_idx_access.py` (paced/timed run with JSONL evidence log and PASS/FAIL verdict — structurally the closest existing script to a timing-harness-with-verdict)

**Imports pattern** (`scripts/spike_idx_access.py` lines 19-47, adapted — drop IDX-fetch-specific imports, keep the shape):
```python
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

from engine.config import Settings, load_settings
from engine.etl.db import connect, resolve_dsn, upsert_many
```

**Timing/evidence-row pattern** (`scripts/spike_idx_access.py` lines 279-297 — the `t0 = time.monotonic()` / elapsed / JSONL-row-per-attempt shape to copy directly, substituting the Neon write batch for the IDX fetch call):
```python
t0 = time.monotonic()
result = do_wan_write_batch(conn, rows)  # e.g. calls upsert_many against Neon
elapsed = time.monotonic() - t0

row: dict[str, object] = {
    "ts": dt.datetime.now(dt.UTC).isoformat(),
    "phase": "cold" if is_cold_start else "warm",
    "elapsed_s": elapsed,
    "row_count": len(rows),
}
log_f.write(json.dumps(row) + "\n")
log_f.flush()
```

**Cold/warm decomposition requirement** (RESEARCH.md Pitfall 4 — not from an existing code analog, but a hard requirement to encode in the CLI flags): support `--cold` and `--warm` as distinct invocation modes (per RESEARCH.md's Test Map: `uv run python scripts/measure_wan_write.py --cold` and `--warm`), where `--cold` instructs the operator/script to wait >5 minutes after the last Neon query before measuring, and the two numbers are reported separately, never blended into one budget figure.

**Representative-batch-shape requirement** (RESEARCH.md Pitfall 3): reuse `engine/etl/db.py::upsert_many`'s existing `executemany`-based batching (already confirmed batched, not row-by-row) against a realistic `ohlcv`/`indicators`/`ticker_flags` volume matching `universe/tracked.yml`'s current 7-ticker scope — do not time a single `SELECT 1`.

**`upsert_many` call shape to reuse verbatim** (`engine/etl/db.py` lines 67-124 signature):
```python
written = upsert_many(
    conn,
    table="ohlcv",
    columns=["ticker", "ts", "close", "source"],
    conflict_key=["ticker", "ts"],
    rows=rows,
)
```

**Local-baseline lookup** (RESEARCH.md Open Question 2 — query `etl_run_log`'s existing timing columns rather than re-instrumenting): use `RUN_LOG_TIMING_FIELDS` from `engine/schema/run_log.py` (`("started_at", "finished_at", "duration_s")`) and `engine/ledger/run_log_store.py::read_run_log` to pull the last several real local `run_date()` durations as the baseline the Neon-measured multiplier is compared against.

---

### `scripts/spike_graphql_cas.py` (utility, standalone spike, event-driven/request-response)

**Analog 1 (script structure/verdict/evidence-log convention):** `scripts/spike_idx_access.py` — copy its overall shape: module docstring naming the roadmap/requirement IDs, a `DEFAULT_LOG` path under `.planning/phases/<this-phase>/`, per-attempt JSONL rows, a `summarise()`/`verdict()` pair, `main()` returning 0/1, `if __name__ == "__main__": raise SystemExit(main(sys.argv))`.

**Verdict/summary pattern to copy** (`scripts/spike_idx_access.py` lines 130-157):
```python
def summarise(rows: list[dict[str, object]]) -> dict[str, object]:
    counts: dict[str, int] = dict.fromkeys(_OUTCOME_KEYS, 0)
    total = 0
    for row in rows:
        total += 1
        outcome = row.get("outcome")
        if outcome in counts:
            counts[outcome] += 1  # type: ignore[index]
    return {"total": total, **counts}


def verdict(summary: dict[str, object]) -> str:
    # explicit, named PASS/FAIL criteria -- never "it ran without error"
    ...
    return "PASS"  # or "FAIL"
```

**CLI arg pattern** (`scripts/spike_idx_access.py` lines 210-237 — the `--scenario` flag maps directly onto RESEARCH.md's `--scenario lost-response` / `--scenario two-writer-race` test map):
```python
parser.add_argument(
    "--scenario",
    choices=["baseline", "lost-response", "two-writer-race"],
    required=True,
    help="which of the 3 bounded spike scenarios to run",
)
```

**Analog 2 (CAS semantics to mirror, not reuse directly — no filesystem in Cloud Run):** `engine/journal/cas.py` — the spike's `expectedHeadOid`-based check is the network analog of `cas_check()`'s "compare current HEAD to the expected token, raise a conflict exception if it moved" pattern (lines 76-91). Model the spike's exception vocabulary the same way (`CASConflict`-equivalent for the GraphQL spike), and follow the two documented pitfalls verbatim:
- **Pitfall 1 (ordering):** capture `expectedHeadOid` at READ time (a fresh `GET` of the branch ref / GraphQL `Query.repository.ref.target.oid`), never derive it from a half-built local commit.
- **Pitfall 2 (retry ordering):** on any ambiguous outcome, re-fetch and check the idempotency token BEFORE deciding whether to retry with a fresh `expectedHeadOid` — this is `cas.py`'s "acquire lock first, check inside it" discipline restated for a network CAS with no lock: check-for-prior-success first, retry-with-fresh-token second, never the reverse.

**Analog 3 (two-writer race test harness — directly portable structure):** `engine/tests/test_idx_journal_cas.py::test_two_writers_one_commit` (lines 268-317) — the `threading.Barrier(2)` release-together pattern is the exact template RESEARCH.md Pitfall 1 explicitly calls out ("reuse that test's threading pattern as a template"):
```python
barrier = threading.Barrier(2)
results: dict[str, str | BaseException | None] = {}

def make_writer(name: str, line: str) -> None:
    def apply_write() -> None:
        ...  # build the mutation payload for this writer

    try:
        barrier.wait()  # release both threads together -- makes the race real
        sha = do_graphql_write(expected_head=shared_head, ...)
        results[name] = sha
    except CASConflictEquivalent as exc:
        results[name] = exc

t1 = threading.Thread(target=make_writer, args=("A", ...))
t2 = threading.Thread(target=make_writer, args=("B", ...))
t1.start(); t2.start(); t1.join(); t2.join()

shas = [v for v in results.values() if isinstance(v, str)]
conflicts = [v for v in results.values() if isinstance(v, CASConflictEquivalent)]
assert len(shas) == 1, f"expected exactly one winner, got {results}"
assert len(conflicts) == 1, f"expected exactly one distinguishable conflict, got {results}"
```
Adapt: use two `httpx.Client()` instances (one per thread) instead of two `write_with_cas` calls, and — per RESEARCH.md Pitfall 5 — assert specifically on the GraphQL error `type`/`message` shape for a stale-`expectedHeadOid` conflict, not merely on "the request failed" (a rate-limit rejection must not be misclassified as a correctly-rejected race).

**GraphQL mutation shape** (RESEARCH.md "Code Examples", confirmed via STACK.md):
```python
import uuid, base64, httpx

idempotency_token = str(uuid.uuid4())
message_headline = f"spike: test write [idem:{idempotency_token}]"

MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url }
  }
}
"""

def attempt_commit(expected_head: str) -> dict:
    resp = httpx.post(
        "https://api.github.com/graphql",
        json={"query": MUTATION, "variables": {"input": {
            "branch": {"repositoryNameWithOwner": SCRATCH_REPO, "branchName": "main"},
            "message": {"headline": message_headline},
            "fileChanges": {"additions": [{"path": "spike.txt",
                             "contents": base64.b64encode(b"payload").decode()}]},
            "expectedHeadOid": expected_head,
        }}},
        headers={"Authorization": f"Bearer {SCOPED_PAT}"},
        timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0),
    )
    return resp.json()
```

**Idempotency-check-before-retry pattern** (RESEARCH.md Pattern 2, mirrors `write_with_cas`'s `on_retry` callback shape at `engine/journal/cas.py` lines 124-180, specifically the "re-read then retry" loop, lines 153-177):
```python
def resolve_ambiguous_outcome() -> bool:
    """Returns True if THIS caller's write already landed (found by idempotency token)."""
    latest = fetch_latest_commit_message(SCRATCH_REPO, "main")
    return idempotency_token in latest
```

**Credential handling** (RESEARCH.md Security Domain — do NOT extend `Settings`/`.env` for the spike's throwaway PAT): keep the fine-grained PAT in a local shell env var or a gitignored scratch file read directly by the script, e.g. `os.environ["SPIKE_GITHUB_PAT"]`, deliberately bypassing `engine/config.py::Settings` (whose `github_token` field is reserved for the eventual Phase 16 production `GraphQLBackend`, per RESEARCH.md's "State of the Art" table).

**Repo lifecycle via `gh` CLI, not `httpx`** (RESEARCH.md architecture diagram):
```python
subprocess.run(["gh", "repo", "create", scratch_name, "--private"], check=True)
...
subprocess.run(["gh", "repo", "delete", f"Vegant12/{scratch_name}", "--yes"], check=True)
```
Follow `engine/journal/cas.py::git()`'s subprocess-wrapper convention (check=True, capture text) for these calls too.

---

### `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` (result artifact, not code)

**No direct analog exists** — this is the first `*-RESULT.md` artifact in this repository. Nearest precedent is `scripts/spike_idx_access.py`'s own printed verdict block (lines 312-328: a `summary_row` dict plus a `VERDICT:`-prefixed print). Structure this new markdown artifact analogously to that JSONL summary row, translated to prose + an embedded evidence table:

**Recommended shape (derived from the spike script's own summary contract, not copied from an existing file):**
```markdown
# Phase 13 CAS Spike Result

**Date:** <run date>
**Scenarios run:** baseline, lost-response, two-writer-race
**Verdict:** PASS | FAIL

## Evidence
| Scenario | Result | Git history excerpt | Notes |
|----------|--------|----------------------|-------|
| baseline | ... | `git log --oneline -3` output | |
| lost-response | ... | commit message showing idem token found on re-read | |
| two-writer-race | ... | exactly one commit landed, one distinguishable conflict logged | |

## Fallback (if FAIL)
Per REQUIREMENTS.md: writes stay local (Mac), only reads move to Cloud Run (Phase 14).
```
Keep this file as a **dated, human-readable verdict + evidence writeup**, distinct from the machine-readable JSONL log the spike script itself writes (mirrors the split `spike_idx_access.py` already has between its JSONL log and its stdout summary — this file is the durable, committed equivalent of that stdout summary).

---

### `engine/config.py` (MODIFIED — add Neon DSN setting)

**Analog:** itself. Follow the exact field-addition convention already established for `postgres_dsn`/`postgres_test_dsn` (lines 51-60):

```python
# No default value on purpose -- an unset DSN must fail at the call site rather than
# silently connecting to some other database.
postgres_dsn: SecretStr | None = None  # IDX_POSTGRES_DSN
postgres_test_dsn: SecretStr | None = None  # IDX_POSTGRES_TEST_DSN, disposable test database
```

**Recommended new field(s), following the same comment/naming/no-default discipline:**
```python
# Phase 13: Neon cutover. Unpooled string is for one-time pg_dump/pg_restore and other
# session-consistency-requiring operations; the pooled (-pooler) string is for everyday
# engine.etl.db.connect() traffic once the cutover is verified (CLOUD-05).
neon_dsn_unpooled: SecretStr | None = None  # IDX_NEON_DSN_UNPOOLED
neon_dsn_pooled: SecretStr | None = None  # IDX_NEON_DSN_POOLED
```
Do **not** add a field for the CAS spike's fine-grained PAT — per Security Domain guidance above, that credential deliberately stays out of `Settings`/`.env` because it is a throwaway, non-production secret and `Settings` uses `extra="forbid"` (any field added here becomes a permanent part of the schema every `.env` must satisfy or omit).

**`.env.example` companion pattern** (`.env.example` lines 26-30, follow the same commented-out-by-default convention):
```
#IDX_NEON_DSN_UNPOOLED=postgresql://<user>:<password>@<project>.<region>.aws.neon.tech/idx?sslmode=require
#IDX_NEON_DSN_POOLED=postgresql://<user>:<password>@<project>-pooler.<region>.aws.neon.tech/idx?sslmode=require
```

## Shared Patterns

### Fail-loud DSN resolution (no default database)
**Source:** `engine/etl/db.py::resolve_dsn` (lines 37-45)
**Apply to:** `migrate_to_neon.py`, `measure_wan_write.py` — any script connecting to Neon must raise `ValueError` on an unset DSN rather than silently falling back to local Postgres or `None`.

### Subprocess wrapper: check=True, capture_output=True, text=True, strip stdout
**Source:** `engine/journal/cas.py::git()` (lines 40-44)
**Apply to:** `migrate_to_neon.py`'s `pg_dump`/`pg_restore` invocations, `spike_graphql_cas.py`'s `gh repo create`/`gh repo delete` invocations.
```python
def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()
```

### Spike script skeleton: module docstring names requirement IDs, JSONL evidence log, verdict function, exit code from verdict
**Source:** `scripts/spike_idx_access.py` (whole-file structure)
**Apply to:** `spike_graphql_cas.py`, `measure_wan_write.py`
```python
if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

### CAS ordering discipline: read token at snapshot time, re-check inside the critical section before commit, re-fetch-and-check-idempotency before any retry
**Source:** `engine/journal/cas.py` module docstring (PITFALL 1, PITFALL 2) and `write_with_cas` (lines 124-180)
**Apply to:** `spike_graphql_cas.py` — this is the single most important correctness pattern to carry over from the proven local design into the unproven network design.

### Tenacity retry shape: jittered pacing + bounded exponential backoff + explicit exhaustion callback (not exception)
**Source:** `engine/ingest/idx_fetch.py::default_retrying` (lines 196-209)
```python
Retrying(
    retry=retry_if_result(_should_retry),
    wait=wait_random(min=PACE_MIN_SECONDS, max=PACE_MAX_SECONDS)
    + wait_exponential(multiplier=1, min=0, max=BACKOFF_MAX_SECONDS),
    stop=stop_after_attempt(MAX_ATTEMPTS) | stop_after_delay(MAX_TOTAL_SECONDS),
    retry_error_callback=_exhausted(feed),
    reraise=False,
)
```
**Apply to:** any retry logic in `measure_wan_write.py` (Neon cold-start/connection retries) and `spike_graphql_cas.py` (only for *transport*-level retries, e.g. a genuine connection drop before send — never for retrying an ambiguous-outcome mutation without first checking the idempotency token per the CAS ordering pattern above).

### `upsert_many`'s executemany batching (already correct, do not re-batch)
**Source:** `engine/etl/db.py::upsert_many` (lines 67-124)
**Apply to:** `measure_wan_write.py` — confirms no new batching logic is needed; point the existing function at the Neon DSN and time it.

### Integration-test gating: `@pytest.mark.integration`, skip without `--run-integration`, `pg_conn`/`scratch_repo` fixtures
**Source:** `engine/tests/conftest.py` (lines 41-59, 62-82) and `engine/tests/test_etl_db.py` (`test_upsert_is_idempotent`, lines 115-159)
**Apply to:** any pytest-style test written for `migrate_to_neon.py`'s reconciliation logic (RESEARCH.md's Test Framework section: "genuinely automatable pytest-style tests for the Neon reconciliation logic"). Do **not** wire `spike_graphql_cas.py`'s scenarios into pytest/CI — RESEARCH.md is explicit this is a manual-only, real-API, one-time-run artifact, not a per-push gate.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` | config/result artifact | batch (one-time recorded verdict) | No prior `*-RESULT.md` deliverable exists anywhere in `.planning/`; this phase originates the convention. Use `scripts/spike_idx_access.py`'s printed verdict/summary block as the nearest structural precedent (see Pattern Assignments above) rather than a literal file analog. |

## Metadata

**Analog search scope:** `engine/journal/`, `engine/etl/`, `engine/config.py`, `engine/schema/run_log.py`, `engine/ledger/`, `scripts/`, `engine/tests/` (conftest.py, test_idx_journal_cas.py, test_etl_db.py), `.env.example`, `.planning/phases/` (searched for prior `*-RESULT.md` precedent — none found)
**Files scanned:** 13 read directly, plus directory listings of `scripts/`, `.planning/phases/`, `engine/tests/`
**Pattern extraction date:** 2026-09-14
```
