"""engine/tests/test_grandfathered.py -- RISK-04 policy input. No DB."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.risk.grandfather import grandfather_for, load_grandfathered

REPO_ROOT = Path(__file__).resolve().parents[2]
GRANDFATHERED_PATH = REPO_ROOT / "policy" / "grandfathered_breaches.yml"

VALID_YAML = """\
schema_version: 1
dated: 2026-08-06
deepening_tolerance_pp: 5.0
breaches:
  - subject: BBCA
    subject_type: position
    weight_pct: 28.7
    applicable_cap_pct: 15.0
    basis: "conviction 3 -> conviction <= 3 cap"
"""


def test_load_grandfathered_against_real_file() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    assert len(f.breaches) == 3
    assert f.dated == dt.date(2026, 8, 6)
    assert f.deepening_tolerance_pp == 5.0


def test_grandfather_for_bbca_at_grandfathered_weight() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="position", subject="BBCA", observed_pct=28.7)
    assert result is not None
    assert result.subject == "BBCA"


def test_grandfather_for_bbca_within_tolerance() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="position", subject="BBCA", observed_pct=31.0)
    assert result is not None
    assert result.subject == "BBCA"


def test_grandfather_for_bbca_deepened_past_tolerance() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="position", subject="BBCA", observed_pct=34.0)
    assert result is None


def test_grandfather_for_cbdk_is_not_a_named_exception() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="position", subject="CBDK", observed_pct=20.0)
    assert result is None


def test_grandfather_for_sector_case_insensitive() -> None:
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="sector", subject="financials", observed_pct=70.9)
    assert result is not None
    assert result.subject == "Financials"


def test_grandfather_for_subject_type_must_match() -> None:
    """A position exception is not a sector exception."""
    f = load_grandfathered(GRANDFATHERED_PATH)
    result = grandfather_for(f, subject_type="sector", subject="BBCA", observed_pct=28.7)
    assert result is None


def test_grandfathered_file_rejects_non_breach(tmp_path: Path) -> None:
    target = tmp_path / "g.yml"
    target.write_text(
        VALID_YAML.replace("weight_pct: 28.7", "weight_pct: 10.0"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_grandfathered(target)


def test_grandfathered_file_rejects_extra_key(tmp_path: Path) -> None:
    target = tmp_path / "g.yml"
    target.write_text(
        VALID_YAML.replace("weight_pct: 28.7", "weight_pctt: 28.7"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_grandfathered(target)


def test_grandfathered_file_rejects_duplicate_subject(tmp_path: Path) -> None:
    target = tmp_path / "g.yml"
    doubled = VALID_YAML + """\
  - subject: BBCA
    subject_type: position
    weight_pct: 30.0
    applicable_cap_pct: 15.0
    basis: "duplicate"
"""
    target.write_text(doubled, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_grandfathered(target)


def test_grandfathered_file_rejects_sector_subject_as_ticker(tmp_path: Path) -> None:
    target = tmp_path / "g.yml"
    target.write_text(
        VALID_YAML.replace("subject: BBCA", "subject: Financials"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_grandfathered(target)


def test_grandfathered_file_requires_deepening_tolerance_pp(tmp_path: Path) -> None:
    target = tmp_path / "g.yml"
    lines = [
        line for line in VALID_YAML.splitlines(keepends=True)
        if "deepening_tolerance_pp" not in line
    ]
    target.write_text("".join(lines), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_grandfathered(target)
