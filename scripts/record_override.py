"""scripts/record_override.py -- OVR-01/02/03. Record a one-time human override of an engine
output, with a mandatory free-text reason.

This is NOT a mute. A standing policy suppression lives elsewhere (see D-09 in
engine/schema/override.py); this log records that on ONE named date you disagreed with ONE
engine output and what you did instead. Overrides never change the ruleset -- they are the
labelled data a future threshold retune reads (OVR-03). If you want a standing suppression,
edit policy/muted_triggers.yml instead; this script will never write to it.

Categories (OVR-01):
  RISK_BLOCK   -- a risk_verdicts BLOCK you are proceeding past anyway
  MATERIALITY  -- you are reclassifying a fired trigger's escalation call for this one instance
  GAP_REFUSAL  -- you are forcing a rating change through BRIEF-09's blocking-data-gap refusal

Usage:
    uv run python scripts/record_override.py
    uv run python scripts/record_override.py --date 2026-08-21
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from engine.etl.announcements import JAKARTA_TZ
from engine.journal.backend import (
    FileChange,
    JournalBackend,
    JournalDiverged,
    LocalCloneBackend,
    PushRolledBack,
    RollbackRefused,
)
from engine.journal.cas import CASConflict, JournalLockUnavailable, lock_path_for
from engine.schema.override import OverrideEntry, OverrideEntryAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = REPO_ROOT / "ledger" / "overrides.jsonl"

# Deliberately hand-parsed rather than argparse -- argparse's --help/error paths call
# sys.exit() directly, which would make main() unusable as a plain function under test.
FLAG_TO_PREFILL_KEY = {"--date": "ts", "--ticker": "subject"}


def prompt_entry(
    read: Callable[[str], str],
    *,
    now: dt.datetime,
    prefill: dict[str, str] | None = None,
) -> OverrideEntry:
    prefill = prefill or {}

    def ask(prompt: str, key: str | None = None) -> str:
        answer = read(prompt).strip()
        if not answer and key is not None:
            return prefill.get(key, "")
        return answer

    ts = ask("Overridden brief date (YYYY-MM-DD): ", "ts")
    category = ask("Category [RISK_BLOCK|MATERIALITY|GAP_REFUSAL]: ").upper()
    # Case is NOT normalized here: the `sector` check's subject is a free-text sector name read
    # verbatim from positions/*.md (e.g. "Financials"), and uppercasing it would produce an
    # override string that never matches the risk_verdicts row it overrides. Tickers and the BOOK
    # sentinel are still uppercased, below, once check_id is known.
    subject_raw = ask(
        "Subject (4-letter ticker, BOOK for a whole-book check, or the sector name for the "
        "`sector` check): ",
        "subject",
    )

    check_id_raw = ""
    trigger_id_raw = ""
    blocked_field_raw = ""

    if category == "RISK_BLOCK":
        check_id_raw = read(
            "Check id [single_position|sector|top5_concentration|liquidity|ticker_flag|"
            "correlated_cluster]: "
        ).strip().lower()
    elif category == "MATERIALITY":
        trigger_id_raw = read("Trigger id (e.g. T_RSI): ").strip().upper()
    elif category == "GAP_REFUSAL":
        trigger_id_raw = read("Trigger id (e.g. T_STOP): ").strip().upper()
        blocked_field_raw = read(
            "Blocking field the brief refused on (e.g. indicators.rsi14): "
        ).strip()

    engine_verdict = read(
        "What the engine said, verbatim (e.g. BLOCK, always_escalates=False, REFUSED): "
    ).strip()
    operator_decision = read(
        "Your decision [PROCEED|ESCALATE|DOWNGRADE_TO_NO_ACTION|FORCE_RATING_CHANGE]: "
    ).strip().upper()
    reason = read("Reason (FREE TEXT, required -- never a menu selection): ").strip()

    subject = subject_raw if check_id_raw == "sector" else subject_raw.upper()

    return OverrideEntryAdapter.validate_python(
        {
            "schema_version": 1,
            "id": str(uuid.uuid4()),
            "ts": ts,
            "category": category,
            "subject": subject,
            "check_id": check_id_raw or None,
            "trigger_id": trigger_id_raw or None,
            "blocked_field": blocked_field_raw or None,
            "engine_verdict": engine_verdict,
            "operator_decision": operator_decision,
            "reason": reason,
            "recorded_at": now.date().isoformat(),
            "source": "MANUAL",
        }
    )


def is_duplicate(entry: OverrideEntry, store: Path) -> bool:
    """Operator-typo guard on (ts, category, subject, check_id, trigger_id) -- NOT content dedup."""
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("ts") == entry.ts.isoformat()
            and row.get("category") == entry.category
            and row.get("subject") == entry.subject
            and row.get("check_id") == entry.check_id
            and row.get("trigger_id") == entry.trigger_id
        ):
            return True
    return False


def append_entry(entry: OverrideEntry, store: Path) -> None:
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")


def _commit_subject(entry: OverrideEntry) -> str:
    what = entry.check_id or entry.trigger_id or "?"
    return (
        f"ovr(OVR-01): {entry.subject} {entry.category} {what} on {entry.ts.isoformat()} "
        f"-- {entry.operator_decision}"
    )


def _journal_backend(repo_root: Path) -> JournalBackend:
    """Phase 15 / JRNL-09: same seam as scripts/daily_engine.py::_journal_backend."""
    return LocalCloneBackend(repo_root)


def commit_entry(entry: OverrideEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root).as_posix()
    # Shared journal lock + CAS + fetch-and-fast-forward live inside the backend; the commit is
    # path-limited, pushed outside the lock, and rolled back on push failure (D-01).
    backend = _journal_backend(repo_root)
    head, _ = backend.read_head(rel_store)
    sha = backend.commit(
        [FileChange(rel_store, store.read_bytes())],
        expected_head=head,
        message=_commit_subject(entry),
    )
    if sha is None:
        raise RuntimeError(f"{rel_store} unchanged after append -- nothing to commit")
    return sha


def _parse_argv(argv: list[str]) -> dict[str, str]:
    prefill: dict[str, str] = {}
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in FLAG_TO_PREFILL_KEY and i + 1 < len(args):
            prefill[FLAG_TO_PREFILL_KEY[arg]] = args[i + 1]
            i += 2
        else:
            i += 1
    return prefill


def main(argv: list[str], *, read: Callable[[str], str] | None = None) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0

    reader = read or input
    prefill = _parse_argv(argv)

    try:
        entry = prompt_entry(reader, now=dt.datetime.now(JAKARTA_TZ), prefill=prefill)
    except (ValidationError, ValueError) as exc:
        print(exc)
        return 1

    if is_duplicate(entry, STORE_PATH):
        print(f"refused: duplicate override for {entry.subject} {entry.category} on {entry.ts}")
        return 1

    append_entry(entry, STORE_PATH)

    try:
        sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
    except JournalLockUnavailable as exc:
        print(
            f"could not commit: {lock_path_for(REPO_ROOT)} is held by another writer ({exc}); "
            f"the override was recorded in {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed"
            "; rerun after the other writer finishes, or commit it manually",
            file=sys.stderr,
        )
        return 1
    except PushRolledBack as exc:
        # append_entry already wrote the line, so is_duplicate would refuse a rerun; the
        # rolled-back line stays on disk for a manual commit, as the lock-held path documents.
        print(
            "could not commit: push to origin failed and the local commit was rolled back "
            f"({exc}); "
            f"the override was recorded in {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed"
            "; do NOT rerun (the duplicate guard will refuse) -- once origin is reachable, "
            "commit it manually and push",
            file=sys.stderr,
        )
        return 1
    except (CASConflict, JournalDiverged, RollbackRefused) as exc:
        print(
            f"could not commit: the journal clone is not safely aligned with origin/main ({exc}); "
            f"the override was recorded in {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed"
            "; resolve the clone (never force-push), then commit it manually",
            file=sys.stderr,
        )
        return 1
    except subprocess.CalledProcessError as exc:
        # e.g. origin unreachable during fetch, or a git merge/commit/rev-parse failure.
        detail = exc.stderr.strip() if isinstance(exc.stderr, str) and exc.stderr else str(exc)
        print(
            f"could not commit: a git command failed ({detail}); "
            f"the override was recorded in {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed"
            "; do NOT rerun (the duplicate guard will refuse) -- fix the git problem, "
            "then commit it manually and push",
            file=sys.stderr,
        )
        return 1

    print(
        f"recorded override {entry.category} for {entry.subject} -> "
        f"{STORE_PATH.relative_to(REPO_ROOT)} @ {sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
