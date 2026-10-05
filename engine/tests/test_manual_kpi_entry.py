"""engine/tests/test_manual_kpi_entry.py -- DATA-19. CLI tests for scripts/manual_kpi_entry.py."""
from __future__ import annotations

import datetime as dt
import importlib.util
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.schema.manual_kpi import ManualKpiAdapter

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "manual_kpi_entry.py"
_spec = importlib.util.spec_from_file_location("manual_kpi_entry", SCRIPT)
assert _spec and _spec.loader
mke = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mke)

FIXED_NOW = dt.datetime(2026, 8, 1, 9, 0, 0, tzinfo=dt.UTC)


def reader(answers: list[str]) -> Callable[[str], str]:
    it = iter(answers)
    return lambda _prompt: next(it)


def _answers(**over: str) -> list[str]:
    d = {
        "ticker": "CBDK",
        "key": "marketing_sales",
        "period": "2026Q2",
        "basis": "discrete_quarter",
        "value": "1250000000000",
        "unit": "IDR",
        "date": "2026-07-30",
        "title": "CBDK 2Q26 investor update",
        "url": "https://example.com/x.pdf",
        "reason": "",
    }
    d.update(over)
    return list(d.values())


def _entry(**over: str):  # type: ignore[no-untyped-def]
    return mke.prompt_entry(reader(_answers(**over)), now=FIXED_NOW)


def test_prompt_entry_normalises() -> None:
    e = _entry(
        ticker=" cbdk ",
        key=" Marketing_Sales ",
        period="2026q2",
        basis=" Discrete_Quarter ",
        value="1,250,000,000,000",
    )
    assert (e.ticker, e.kpi_key, e.period, e.basis) == (
        "CBDK", "marketing_sales", "2026Q2", "discrete_quarter",
    )
    assert e.entered_reason == mke.DEFAULT_REASON
    assert str(e.value) == "1250000000000"


def test_prompt_entry_rejects_cumulative() -> None:
    with pytest.raises(ValidationError):
        _entry(basis="cumulative_ytd")


def test_is_duplicate(tmp_path: Path) -> None:
    store = tmp_path / "k.jsonl"
    e = _entry()
    assert mke.is_duplicate(e, store) is False
    mke.append_entry(e, store)
    assert mke.is_duplicate(e, store) is True
    assert mke.is_duplicate(_entry(period="2026Q1"), store) is False


def test_append_entry_one_line_round_trip(tmp_path: Path) -> None:
    store = tmp_path / "k.jsonl"
    e = _entry()
    mke.append_entry(e, store)
    content = store.read_text(encoding="utf-8")
    assert content.endswith("\n")
    assert len(content.splitlines()) == 1
    assert ManualKpiAdapter.validate_json(content.splitlines()[0]) == e


@pytest.mark.parametrize(
    ("correction", "word"), [(False, "entry"), (True, "correction")]
)
def test_commit_entry_subject(scratch_repo: Path, correction: bool, word: str) -> None:
    from engine.tests.conftest import git as scratch_git

    (scratch_repo / "ledger").mkdir()
    store = scratch_repo / "ledger" / "manual_kpis.jsonl"
    store.write_text("", encoding="utf-8", newline="\n")
    e = _entry()
    mke.append_entry(e, store)
    sha = mke.commit_entry(e, repo_root=scratch_repo, store=store, correction=correction)
    assert len(sha) >= 7
    subject = scratch_git(scratch_repo, "log", "-1", "--format=%s").strip()
    assert subject == f"chore(DATA-19): manual KPI {word} CBDK marketing_sales 2026Q2"


def test_main_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert mke.main(["x", "--help"]) == 0
    assert "DATA-19" in capsys.readouterr().out


def _patch_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    store = tmp_path / "ledger" / "manual_kpis.jsonl"
    store.parent.mkdir()
    monkeypatch.setattr(mke, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(mke, "STORE_PATH", store)
    monkeypatch.setattr(mke, "commit_entry", lambda *a, **k: "abc1234")
    return store


def test_main_duplicate_refused_then_corrected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = _patch_main(monkeypatch, tmp_path)
    mke.append_entry(_entry(), store)

    monkeypatch.setattr("builtins.input", reader(_answers()))
    assert mke.main(["x"]) == 1
    assert capsys.readouterr().out.startswith("refused:")
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1

    monkeypatch.setattr("builtins.input", reader(_answers()))
    assert mke.main(["x", "--correct"]) == 0
    assert len(store.read_text(encoding="utf-8").splitlines()) == 2
