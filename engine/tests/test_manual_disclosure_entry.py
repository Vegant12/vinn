"""engine/tests/test_manual_disclosure_entry.py -- ACCESS-06.

Task 1: schema tests against ManualDisclosureEntry / ManualDisclosureAdapter.
Task 2: CLI script tests -- prompt, append, dedupe-check, commit.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.schema.disclosure import ManualDisclosureAdapter, ManualDisclosureEntry

# scripts/ is intentionally not a package (no __init__.py) -- load the module by file
# location rather than adding packaging that would change its non-package status.
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "manual_disclosure_entry.py"
_spec = importlib.util.spec_from_file_location("manual_disclosure_entry", SCRIPT)
assert _spec and _spec.loader
mde = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mde)


def _valid() -> dict[str, object]:
    return {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": "2026-08-10",
        "title": "Public Expose",
        "announcement_type": "Pengumuman",
        "url": "https://www.idx.co.id/some/path",
        "source": "MANUAL",
        "entered_at": "2026-08-10T09:00:00+00:00",
        "entered_reason": "automated disclosure feed blocked",
    }


def test_valid_entry_validates() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    assert isinstance(entry, ManualDisclosureEntry)
    assert entry.ticker == "BBCA"


def test_lowercase_ticker_rejected() -> None:
    bad = _valid()
    bad["ticker"] = "bbca"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_five_letter_ticker_rejected() -> None:
    bad = _valid()
    bad["ticker"] = "BBCAX"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_empty_title_rejected() -> None:
    bad = _valid()
    bad["title"] = ""
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_empty_announcement_type_rejected() -> None:
    bad = _valid()
    bad["announcement_type"] = ""
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_unknown_key_rejected() -> None:
    bad = _valid()
    bad["foo"] = 1
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_future_date_rejected() -> None:
    bad = _valid()
    bad["date"] = "2026-08-11"
    bad["entered_at"] = "2026-08-10T09:00:00+00:00"
    with pytest.raises(ValidationError, match="date cannot be in the future"):
        ManualDisclosureAdapter.validate_python(bad)


def test_non_http_url_rejected() -> None:
    bad = _valid()
    bad["url"] = "ftp://example.com"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_null_url_validates() -> None:
    ok = _valid()
    ok["url"] = None
    entry = ManualDisclosureAdapter.validate_python(ok)
    assert entry.url is None


def test_https_url_validates() -> None:
    ok = _valid()
    ok["url"] = "https://www.idx.co.id/some/path"
    entry = ManualDisclosureAdapter.validate_python(ok)
    assert entry.url == "https://www.idx.co.id/some/path"


def test_wrong_schema_version_rejected() -> None:
    bad = _valid()
    bad["schema_version"] = 2
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_frozen_model_rejects_assignment() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    with pytest.raises(ValidationError):
        entry.ticker = "BBRI"


def test_entered_at_is_datetime() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    assert isinstance(entry.entered_at, dt.datetime)


# --- CLI script tests (Task 2) ---


def reader(answers: list[str]) -> Callable[[str], str]:
    it = iter(answers)
    return lambda _prompt: next(it)


FIXED_NOW = dt.datetime(2026, 8, 10, 9, 0, 0, tzinfo=dt.UTC)


def test_prompt_entry_returns_entry_with_no_url() -> None:
    answers = ["BBCA", "2026-08-10", "Public Expose", "Pengumuman", "", ""]
    entry = mde.prompt_entry(reader(answers), now=FIXED_NOW)
    assert entry.url is None
    assert entry.entered_at == FIXED_NOW
    assert entry.entered_reason == mde.DEFAULT_REASON


def test_prompt_entry_uppercases_and_strips_ticker() -> None:
    answers = ["  bbca  ", "2026-08-10", "Public Expose", "Pengumuman", "", ""]
    entry = mde.prompt_entry(reader(answers), now=FIXED_NOW)
    assert entry.ticker == "BBCA"


def test_prompt_entry_invalid_ticker_raises() -> None:
    answers = ["bbcax", "2026-08-10", "Public Expose", "Pengumuman", "", ""]
    with pytest.raises(ValidationError):
        mde.prompt_entry(reader(answers), now=FIXED_NOW)


def test_append_entry_writes_one_line_ending_in_newline(tmp_path: Path) -> None:
    store = tmp_path / "manual_disclosures.jsonl"
    entry = ManualDisclosureAdapter.validate_python(_valid())
    mde.append_entry(entry, store)
    content = store.read_text(encoding="utf-8")
    assert content.endswith("\n")
    assert len(content.splitlines()) == 1

    first_line = content.splitlines()[0]
    other = ManualDisclosureAdapter.validate_python(_valid())
    mde.append_entry(other, store)
    content2 = store.read_text(encoding="utf-8")
    lines = content2.splitlines()
    assert len(lines) == 2
    assert lines[0] == first_line


def test_is_duplicate_true_for_matching_triple(tmp_path: Path) -> None:
    store = tmp_path / "manual_disclosures.jsonl"
    entry = ManualDisclosureAdapter.validate_python(_valid())
    mde.append_entry(entry, store)
    assert mde.is_duplicate(entry, store) is True


def test_is_duplicate_false_for_different_title(tmp_path: Path) -> None:
    store = tmp_path / "manual_disclosures.jsonl"
    entry = ManualDisclosureAdapter.validate_python(_valid())
    mde.append_entry(entry, store)
    other_dict = _valid()
    other_dict["title"] = "A different title"
    other = ManualDisclosureAdapter.validate_python(other_dict)
    assert mde.is_duplicate(other, store) is False


def test_is_duplicate_false_on_empty_store(tmp_path: Path) -> None:
    store = tmp_path / "manual_disclosures.jsonl"
    entry = ManualDisclosureAdapter.validate_python(_valid())
    assert mde.is_duplicate(entry, store) is False


def test_commit_entry_produces_one_commit_touching_only_store(
    scratch_repo: Path,
) -> None:
    (scratch_repo / "ledger").mkdir()
    store = scratch_repo / "ledger" / "manual_disclosures.jsonl"
    store.write_text("", encoding="utf-8", newline="\n")
    entry = ManualDisclosureAdapter.validate_python(_valid())
    mde.append_entry(entry, store)

    from engine.tests.conftest import git as scratch_git

    mde.commit_entry(entry, repo_root=scratch_repo, store=store)

    subject = scratch_git(scratch_repo, "log", "-1", "--format=%s")
    assert subject.strip() == "chore(ACCESS-06): manual disclosure entry BBCA 2026-08-10"

    changed = scratch_git(scratch_repo, "show", "--name-only", "--format=", "HEAD")
    changed_files = [line for line in changed.splitlines() if line.strip()]
    assert changed_files == ["ledger/manual_disclosures.jsonl"]


def test_main_help_returns_0_without_prompting(capsys: pytest.CaptureFixture[str]) -> None:
    result = mde.main(["manual_disclosure_entry.py", "--help"])
    assert result == 0
    captured = capsys.readouterr()
    assert "ACCESS-06" in captured.out
