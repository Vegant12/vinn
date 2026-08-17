"""engine/tests/test_manual_ca_entry.py -- DATA-05/D-08.

CLI script tests for scripts/manual_ca_entry.py: prompt, append, dedupe-check, commit,
and the --evidence-file handoff from engine/ingest/ca_ratio.py's ambiguous outcome.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.tests.conftest import git as scratch_git

# scripts/ is intentionally not a package (no __init__.py) -- load the module by file
# location, matching engine/tests/test_manual_disclosure_entry.py's loader.
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "manual_ca_entry.py"
_spec = importlib.util.spec_from_file_location("manual_ca_entry", SCRIPT)
assert _spec and _spec.loader
mce = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mce)


def reader(answers: list[str]) -> Callable[[str], str]:
    it = iter(answers)
    return lambda _prompt: next(it)


FIXED_NOW = dt.datetime(2026, 9, 1, 9, 0, 0, tzinfo=dt.UTC)


def _prepare_store(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (scratch_repo / "ledger").mkdir()
    store = scratch_repo / "ledger" / "manual_corporate_actions.jsonl"
    monkeypatch.setattr(mce, "REPO_ROOT", scratch_repo)
    monkeypatch.setattr(mce, "STORE_PATH", store)
    return store


# --- 1. RIGHTS entry validates and appends a JSONL line with integer ratios ---


def test_rights_entry_appends_jsonl_with_integer_ratio(tmp_path: Path) -> None:
    store = tmp_path / "manual_corporate_actions.jsonl"
    answers = [
        "bbri",
        "RIGHTS",
        "2026-09-01",
        "",
        "",
        "",
        "1",
        "5",
        "3400",
        "Disclosure PDF page 3",
    ]
    entry = mce.prompt_entry(reader(answers), now=FIXED_NOW)

    assert entry.ticker == "BBRI"
    assert entry.ratio_confidence == "manual"
    assert entry.subscription_price == Decimal("3400")

    mce.append_entry(entry, store)
    line = json.loads(store.read_text(encoding="utf-8").splitlines()[0])
    assert line["ratio_old_shares"] == 1
    assert line["ratio_new_shares"] == 5
    assert isinstance(line["ratio_old_shares"], int)
    assert isinstance(line["ratio_new_shares"], int)
    assert line["ratio_confidence"] == "manual"
    assert line["subscription_price"] == "3400"


# --- 2. DIVIDEND entry with cash amount and no ratio validates ---


def test_dividend_entry_with_cash_and_no_ratio_validates() -> None:
    answers = ["bbca", "DIVIDEND", "2026-09-01", "", "", "", "150", "RUPS decision doc"]
    entry = mce.prompt_entry(reader(answers), now=FIXED_NOW)

    assert entry.cash_amount == Decimal("150")
    assert entry.ratio_old_shares is None
    assert entry.ratio_new_shares is None
    assert entry.ratio_confidence == "manual"


# --- 3. RIGHTS entry with a blank ratio raises ValidationError; main returns 1 ---


def test_prompt_entry_blank_ratio_raises_validation_error() -> None:
    answers = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "", "5", "3400", "incomplete ratio"]
    with pytest.raises(ValidationError):
        mce.prompt_entry(reader(answers), now=FIXED_NOW)


def test_main_blank_ratio_returns_1_without_writing(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)
    answers = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "", "5", "3400", "incomplete ratio"]

    result = mce.main(["manual_ca_entry.py"], read=reader(answers))

    assert result == 1
    assert not store.exists()


# --- 4. A ratio of 0 is rejected ---


def test_prompt_entry_zero_ratio_raises_validation_error() -> None:
    answers = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "0", "5", "3400", "zero ratio typo"]
    with pytest.raises(ValidationError):
        mce.prompt_entry(reader(answers), now=FIXED_NOW)


# --- 5. is_duplicate refuses a second identical (ticker, action_type, ex_date) ---


def test_is_duplicate_true_for_matching_triple(tmp_path: Path) -> None:
    store = tmp_path / "manual_corporate_actions.jsonl"
    answers = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "1", "5", "3400", "first"]
    entry = mce.prompt_entry(reader(answers), now=FIXED_NOW)
    mce.append_entry(entry, store)

    assert mce.is_duplicate(entry, store) is True


def test_main_refuses_duplicate_and_returns_1(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare_store(scratch_repo, monkeypatch)

    answers1 = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "1", "5", "3400", "first entry"]
    first_result = mce.main(["manual_ca_entry.py"], read=reader(answers1))
    assert first_result == 0

    answers2 = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "1", "5", "3400", "duplicate attempt"]
    second_result = mce.main(["manual_ca_entry.py"], read=reader(answers2))
    assert second_result == 1


# --- 6. --evidence-file contents are printed before the first prompt ---


def test_evidence_file_printed_before_result(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_store(scratch_repo, monkeypatch)

    evidence_file = scratch_repo / "evidence.txt"
    evidence_file.write_text(
        "candidate A: 1:5\ncandidate B: 1:10 -- ambiguous, could not choose\n",
        encoding="utf-8",
    )
    answers = [
        "bbri",
        "RIGHTS",
        "2026-09-01",
        "",
        "",
        "",
        "1",
        "5",
        "3400",
        "picked from evidence",
    ]

    result = mce.main(
        ["manual_ca_entry.py", "--evidence-file", str(evidence_file)], read=reader(answers)
    )

    assert result == 0
    out = capsys.readouterr().out
    assert mce.EVIDENCE_HEADING in out
    assert "candidate A: 1:5" in out
    heading_idx = out.index(mce.EVIDENCE_HEADING)
    recorded_idx = out.index("recorded")
    assert heading_idx < recorded_idx


# --- 7. commit_entry produces a commit message prefixed data(DATA-05): ---


def test_commit_entry_message_prefix_and_ticker(scratch_repo: Path) -> None:
    (scratch_repo / "ledger").mkdir()
    store = scratch_repo / "ledger" / "manual_corporate_actions.jsonl"
    store.write_text("", encoding="utf-8", newline="\n")

    answers = ["bbri", "RIGHTS", "2026-09-01", "", "", "", "1", "5", "3400", "PDF page 4"]
    entry = mce.prompt_entry(reader(answers), now=FIXED_NOW)
    mce.append_entry(entry, store)

    mce.commit_entry(entry, repo_root=scratch_repo, store=store)

    subject = scratch_git(scratch_repo, "log", "-1", "--format=%s")
    assert subject.strip().startswith("data(DATA-05):")
    assert "BBRI" in subject
    assert "2026-09-01" in subject
    assert "1:5" in subject

    changed = scratch_git(scratch_repo, "show", "--name-only", "--format=", "HEAD")
    changed_files = [line for line in changed.splitlines() if line.strip()]
    assert changed_files == ["ledger/manual_corporate_actions.jsonl"]


def test_main_help_returns_0_without_prompting(capsys: pytest.CaptureFixture[str]) -> None:
    result = mce.main(["manual_ca_entry.py", "--help"])
    assert result == 0
    captured = capsys.readouterr()
    assert "--evidence-file" in captured.out


# --- 8. subscription_price prompt (Phase 4 / DATA-07) ------------------------------


def test_rights_entry_prompts_for_subscription_price() -> None:
    answers = ["pani", "RIGHTS", "2022-08-09", "", "", "", "1", "32", "500", "PMHMETD I pricing"]
    entry = mce.prompt_entry(reader(answers), now=FIXED_NOW)

    assert entry.subscription_price == Decimal("500")


def test_rights_entry_without_subscription_price_is_rejected(
    scratch_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)
    answers = ["pani", "RIGHTS", "2022-08-09", "", "", "", "1", "32", "", "no price given"]

    result = mce.main(["manual_ca_entry.py"], read=reader(answers))

    assert result == 1
    assert not store.exists()
    out = capsys.readouterr().out
    assert "subscription_price" in out


def test_split_entry_is_not_asked_for_subscription_price() -> None:
    prompts: list[str] = []

    def recording_reader(answers: list[str]) -> Callable[[str], str]:
        it = iter(answers)

        def _read(prompt: str) -> str:
            prompts.append(prompt)
            return next(it)

        return _read

    answers = ["bbca", "SPLIT", "2026-09-01", "", "", "", "1", "5", "1:5 split announced"]
    entry = mce.prompt_entry(recording_reader(answers), now=FIXED_NOW)

    assert entry.subscription_price is None
    assert not any("Subscription price" in p for p in prompts)
