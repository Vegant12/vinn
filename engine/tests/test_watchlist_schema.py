"""engine/tests/test_watchlist_schema.py -- STATE-09.

Every schema case validates through
`WatchlistAdapter.validate_python(dict(read_thesis_file(f).metadata))`. The body-level
event-log case goes through `validate_watchlist.main`, since D-27's "no event log" rule is
enforced by the validator against `post.content`, not by the Pydantic schema.

Every negative test here was observed failing against its bad fixture before being counted
green (RESEARCH L.4's 19-case matrix); the deliberate-regression observations for
`_coherent_rejected` -> `_coherent_base` and for each individual invalid fixture are recorded
in the plan's SUMMARY.
"""
from __future__ import annotations

import copy
import shutil
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.checks.validate_watchlist import main as validate_watchlist_main
from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.watchlist import (
    WatchlistActive,
    WatchlistAdapter,
    WatchlistRejected,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _metadata(name: str) -> dict[str, object]:
    post = read_thesis_file(FIXTURES / name)
    return dict(post.metadata)


# --- Positive ---------------------------------------------------------------


def test_accepts_valid() -> None:
    entry = WatchlistAdapter.validate_python(_metadata("watchlist_valid.md"))
    assert isinstance(entry, WatchlistActive)
    assert entry.fair_value is None
    assert entry.fv_method is None
    assert entry.buy_zone is None


def test_accepts_valid_rejected() -> None:
    entry = WatchlistAdapter.validate_python(_metadata("watchlist_valid_rejected.md"))
    assert isinstance(entry, WatchlistRejected)
    assert entry.rejected_date is not None
    assert entry.rejection_reason


def test_accepts_filled_valuation() -> None:
    meta = _metadata("watchlist_valid.md")
    meta["fair_value"] = 4700.0
    meta["fv_method"] = "DCF"
    meta["fv_updated"] = "2026-08-07"
    meta["buy_zone"] = [4600, 4900]
    entry = WatchlistAdapter.validate_python(meta)
    assert isinstance(entry, WatchlistActive)
    assert entry.fair_value == 4700.0
    assert entry.buy_zone == [4600, 4900]


# --- Negative: schema-level ---------------------------------------------------


def test_rejects_missing_field() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_missing_field.md"))
    assert "sector" in str(exc.value)
    assert "missing" in str(exc.value)


def test_rejects_rejected_without_date() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_rejected_no_date.md"))
    assert "rejected_date" in str(exc.value)
    assert "missing" in str(exc.value)


def test_rejects_rejected_without_reason() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_rejected_no_reason.md"))
    assert "rejection_reason" in str(exc.value)
    assert "missing" in str(exc.value)


def test_rejects_active_with_rejected_date() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(
            _metadata("watchlist_invalid_active_has_rejected_date.md")
        )
    assert "rejected_date" in str(exc.value)
    assert "extra_forbidden" in str(exc.value)


def test_rejects_active_with_null_rejected_date() -> None:
    """The watchlist twin of plan 01-06's decisive `exit_date: null` case (RESEARCH L.4)."""
    meta = copy.deepcopy(_metadata("watchlist_valid.md"))
    meta["rejected_date"] = None
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "extra_forbidden" in str(exc.value)


def test_rejects_bad_priority() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_bad_priority.md"))
    assert "watch_priority" in str(exc.value)
    assert "literal_error" in str(exc.value)


def test_rejects_empty_invalidators() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_empty_invalidators.md"))
    assert "invalidators" in str(exc.value)
    assert "too_short" in str(exc.value)


def test_rejects_position_field() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_position_field.md"))
    assert "current_weight_pct" in str(exc.value)
    assert "extra_forbidden" in str(exc.value)


def test_rejects_sold_status() -> None:
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(_metadata("watchlist_invalid_status_sold.md"))
    err = str(exc.value)
    assert "union_tag_invalid" in err
    assert "WATCHLIST" in err
    assert "REJECTED" in err


def test_rejects_missing_status() -> None:
    meta = copy.deepcopy(_metadata("watchlist_valid.md"))
    del meta["status"]
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "union_tag_not_found" in str(exc.value)


def test_rejects_typo_key() -> None:
    meta = copy.deepcopy(_metadata("watchlist_valid.md"))
    meta["watch_prioroty"] = meta.pop("watch_priority")
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "extra_forbidden" in str(exc.value)


def test_rejects_fv_method_without_fair_value() -> None:
    meta = copy.deepcopy(_metadata("watchlist_valid.md"))
    meta["fv_method"] = "DCF"
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "value_error" in str(exc.value)


def test_rejects_inverted_buy_zone() -> None:
    meta = copy.deepcopy(_metadata("watchlist_valid.md"))
    meta["buy_zone"] = [4900, 4600]
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "value_error" in str(exc.value)


def test_rejects_rejected_date_before_date_added() -> None:
    meta = copy.deepcopy(_metadata("watchlist_valid_rejected.md"))
    meta["rejected_date"] = "2020-01-01"
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "value_error" in str(exc.value)


# --- Negative: body-level (validate_watchlist.main), D-27 --------------------


def test_rejects_event_log_section() -> None:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "watchlist"
        d.mkdir()
        shutil.copy(FIXTURES / "watchlist_invalid_has_event_log.md", d / "ASII.md")
        rc = validate_watchlist_main(["prog", td])
    assert rc == 1


# --- Footgun guard -------------------------------------------------------------


@pytest.mark.parametrize("fixture_name", ["watchlist_valid.md", "watchlist_valid_rejected.md"])
def test_base_validator_runs_on_both_variants(fixture_name: str) -> None:
    """Guards RESEARCH L.1.2: a variant validator that reuses the base method name would
    silently replace it, and this inverted-buy_zone check would then stop firing on
    WatchlistRejected without any warning."""
    meta = copy.deepcopy(_metadata(fixture_name))
    meta["buy_zone"] = [4900, 4600]
    with pytest.raises(ValidationError) as exc:
        WatchlistAdapter.validate_python(meta)
    assert "buy_zone must be [low, high]" in str(exc.value)
