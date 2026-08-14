"""engine/tests/test_tracked_universe.py -- D-01/D-02.

Every negative case writes its own malformed YAML file under `tmp_path` -- the real
`universe/tracked.yml` is only ever read, never mutated, by this suite.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.schema.tracked_universe import load_tracked_universe

VALID_YAML = """\
schema_version: 1
tickers:
  - ticker: BBCA
    added: 2026-08-14
    reason: current holding
  - ticker: BBRI
    added: 2026-08-14
    reason: current holding
"""


def _write(tmp_path: Path, content: str, name: str = "tracked.yml") -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


# --- Positive -----------------------------------------------------------------


def test_loads_real_tracked_yml_with_exactly_seven_tickers_in_order() -> None:
    universe = load_tracked_universe()
    assert universe.codes() == ("BBCA", "BBRI", "CBDK", "PANI", "PTRO", "AMMN", "RAJA")


def test_load_tracked_universe_returns_tickers_in_file_order(tmp_path: Path) -> None:
    path = _write(tmp_path, VALID_YAML)
    universe = load_tracked_universe(path)
    assert universe.codes() == ("BBCA", "BBRI")


# --- Negative -------------------------------------------------------------------


def test_duplicate_ticker_raises_validation_error(tmp_path: Path) -> None:
    content = """\
schema_version: 1
tickers:
  - ticker: BBCA
    added: 2026-08-14
    reason: current holding
  - ticker: BBCA
    added: 2026-08-14
    reason: duplicate
"""
    path = _write(tmp_path, content)
    with pytest.raises(ValidationError, match="duplicate ticker"):
        load_tracked_universe(path)


def test_empty_ticker_list_raises_validation_error(tmp_path: Path) -> None:
    content = """\
schema_version: 1
tickers: []
"""
    path = _write(tmp_path, content)
    with pytest.raises(ValidationError):
        load_tracked_universe(path)


def test_lowercase_ticker_raises_validation_error(tmp_path: Path) -> None:
    content = """\
schema_version: 1
tickers:
  - ticker: bbca
    added: 2026-08-14
    reason: current holding
"""
    path = _write(tmp_path, content)
    with pytest.raises(ValidationError):
        load_tracked_universe(path)


def test_three_letter_ticker_raises_validation_error(tmp_path: Path) -> None:
    content = """\
schema_version: 1
tickers:
  - ticker: BBC
    added: 2026-08-14
    reason: current holding
"""
    path = _write(tmp_path, content)
    with pytest.raises(ValidationError):
        load_tracked_universe(path)


def test_unknown_key_in_ticker_entry_raises_validation_error(tmp_path: Path) -> None:
    content = """\
schema_version: 1
tickers:
  - ticker: BBCA
    added: 2026-08-14
    reason: current holding
    unexpected_key: oops
"""
    path = _write(tmp_path, content)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        load_tracked_universe(path)
