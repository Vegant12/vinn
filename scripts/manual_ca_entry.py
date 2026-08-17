"""scripts/manual_ca_entry.py -- D-08. Record a corporate action by hand when
engine/ingest/ca_ratio.py (D-07) refuses to guess.

D-07's ratio parser is deliberately silent whenever it is not confident: ambiguous,
absent, or implausible ratio text all resolve to `None` rather than a guess, because a
wrong ratio corrupts every adjusted price series downstream while computing without
error. This script is that silence's fallback -- one prompt-validate-commit pass that
writes a `CorporateAction` record the same way `scripts/manual_disclosure_entry.py`
(ACCESS-06) does for disclosures.

When `engine/etl/corporate_actions.py` (plan 03-13) cannot resolve a ratio automatically,
it writes the candidates `ca_ratio.py` saw to a text file and invokes this script with
`--evidence-file PATH` (optionally alongside `--prefill-*` values) so the operator
adjudicates from the same evidence the parser had, not from memory.

Usage:
    uv run python scripts/manual_ca_entry.py
    uv run python scripts/manual_ca_entry.py --evidence-file /tmp/ca_evidence.txt
    uv run python scripts/manual_ca_entry.py --prefill-ticker BBRI --prefill-ex-date 2026-09-01 \\
        --prefill-old 1 --prefill-new 5
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pydantic import ValidationError

from engine.schema.corporate_action import (
    SHARE_RATIO_ACTIONS,
    CorporateAction,
    CorporateActionAdapter,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = REPO_ROOT / "ledger" / "manual_corporate_actions.jsonl"

EVIDENCE_HEADING = "The automated parser saw this and could not decide:"

# CLI flags. Deliberately hand-parsed rather than argparse -- argparse's --help/error
# paths call sys.exit() directly, which would make main() unusable as a plain function
# under test (the test harness calls it and asserts on the returned int).
FLAG_TO_PREFILL_KEY = {
    "--prefill-ticker": "ticker",
    "--prefill-ex-date": "ex_date",
    "--prefill-old": "old",
    "--prefill-new": "new",
}


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def prompt_entry(
    read: Callable[[str], str],
    *,
    now: dt.datetime,
    prefill: dict[str, str] | None = None,
) -> CorporateAction:
    prefill = prefill or {}

    def ask(prompt: str, key: str | None = None) -> str:
        answer = read(prompt).strip()
        if not answer and key is not None:
            return prefill.get(key, "")
        return answer

    ticker = ask("Ticker (4 letters, e.g. BBRI): ", "ticker").upper()
    action_type = ask(
        "Action type [DIVIDEND|SPLIT|REVERSE_SPLIT|RIGHTS|BONUS|WARRANT|MERGER]: "
    ).upper()
    ex_date = ask("Ex-date (YYYY-MM-DD): ", "ex_date")
    cum_date = read("Cum date (YYYY-MM-DD, blank if unknown): ").strip()
    record_date = read("Record date (YYYY-MM-DD, blank if unknown): ").strip()
    payment_date = read("Payment date (YYYY-MM-DD, blank if unknown): ").strip()

    ratio_old_raw = ""
    ratio_new_raw = ""
    cash_raw = ""
    subscription_raw = ""
    if action_type in SHARE_RATIO_ACTIONS:
        ratio_old_raw = ask("Ratio -- OLD shares (integer): ", "old")
        ratio_new_raw = ask("Ratio -- NEW shares (integer): ", "new")
        if action_type == "RIGHTS":
            subscription_raw = read(
                "Subscription price / harga pelaksanaan (IDR per new share): "
            ).strip()
    elif action_type == "DIVIDEND":
        cash_raw = read("Cash amount per share (IDR): ").strip()

    evidence = read("Evidence / where this came from: ").strip()

    return CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": ticker,
            "action_type": action_type,
            "ex_date": ex_date,
            "cum_date": cum_date or None,
            "record_date": record_date or None,
            "payment_date": payment_date or None,
            "ratio_old_shares": int(ratio_old_raw) if ratio_old_raw else None,
            "ratio_new_shares": int(ratio_new_raw) if ratio_new_raw else None,
            "cash_amount": Decimal(cash_raw) if cash_raw else None,
            "subscription_price": Decimal(subscription_raw) if subscription_raw else None,
            "ratio_confidence": "manual",
            "evidence": evidence,
            "source": "MANUAL",
            "as_of": now.date(),
        }
    )


def is_duplicate(entry: CorporateAction, store: Path) -> bool:
    """Operator-typo guard on (ticker, action_type, ex_date) -- NOT content dedup."""
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("ticker") == entry.ticker
            and row.get("action_type") == entry.action_type
            and row.get("ex_date") == entry.ex_date.isoformat()
        ):
            return True
    return False


def append_entry(entry: CorporateAction, store: Path) -> None:
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")


def _commit_subject(entry: CorporateAction) -> str:
    if entry.ratio_old_shares is not None and entry.ratio_new_shares is not None:
        detail = f"ratio {entry.ratio_old_shares}:{entry.ratio_new_shares}"
    elif entry.cash_amount is not None:
        detail = f"cash {entry.cash_amount}"
    else:
        detail = "no ratio/cash"
    return f"data(DATA-05): {entry.ticker} {entry.action_type} ex {entry.ex_date} {detail}"


def commit_entry(entry: CorporateAction, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(
        ["git", "add", str(rel_store)], cwd=repo_root, check=True, capture_output=True, text=True
    )
    subprocess.run(
        ["git", "commit", "-m", _commit_subject(entry)],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return git("rev-parse", "--short", "HEAD", cwd=repo_root)


def _parse_argv(argv: list[str]) -> tuple[str | None, dict[str, str]]:
    evidence_file: str | None = None
    prefill: dict[str, str] = {}
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--evidence-file" and i + 1 < len(args):
            evidence_file = args[i + 1]
            i += 2
        elif arg in FLAG_TO_PREFILL_KEY and i + 1 < len(args):
            prefill[FLAG_TO_PREFILL_KEY[arg]] = args[i + 1]
            i += 2
        else:
            i += 1
    return evidence_file, prefill


def main(argv: list[str], *, read: Callable[[str], str] | None = None) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0

    reader = read or input
    evidence_file, prefill = _parse_argv(argv)

    if evidence_file:
        print(EVIDENCE_HEADING)
        print(Path(evidence_file).read_text(encoding="utf-8"))

    try:
        entry = prompt_entry(reader, now=dt.datetime.now(dt.UTC), prefill=prefill)
    except (ValidationError, ValueError, InvalidOperation) as exc:
        print(exc)
        return 1

    if is_duplicate(entry, STORE_PATH):
        print(f"refused: {entry.ticker} {entry.action_type} {entry.ex_date} already recorded")
        return 1

    append_entry(entry, STORE_PATH)
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
    print(
        f"recorded {entry.ticker} {entry.action_type} {entry.ex_date} -> "
        f"{STORE_PATH.relative_to(REPO_ROOT)} @ {sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
