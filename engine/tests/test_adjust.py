"""Tests for engine/compute/adjust.py -- DATA-06/DATA-07.

Task 1 covers the pure Decimal-only arithmetic (`terp_factor`, `ratio_factor`,
`event_factor`, `cumulative_factor`) with no database. Task 2/3 add
`@pytest.mark.integration` tests for the database pipeline and live-data checks; those use
the shared `pg_conn` fixture (disposable) and a `live_conn`-style fixture (read-mostly)
respectively.
"""
from __future__ import annotations

import datetime as dt
import inspect
import random
from decimal import Decimal

import pytest

from engine.compute import adjust
from engine.schema.corporate_action import CorporateAction

# ---------------------------------------------------------------------------
# Task 1: terp_factor
# ---------------------------------------------------------------------------


def test_terp_factor_bbri_matches_hand_computed() -> None:
    result = adjust.terp_factor(Decimal("3910"), 5523, 1271, Decimal("3400"))
    assert result == Decimal("0.97559867")


def test_terp_matches_hand_computed_bbri() -> None:
    """The intermediate TERP itself, at 4dp, so a failure points at the formula rather
    than at the final rounding."""
    n, m = Decimal(5523), Decimal(1271)
    terp = (Decimal("3910") * n + Decimal("3400") * m) / (n + m)
    assert terp.quantize(Decimal("0.0001")) == Decimal("3814.5908")
    result = adjust.terp_factor(Decimal("3910"), 5523, 1271, Decimal("3400"))
    assert result == Decimal("0.97559867")


def test_terp_factor_pani_matches_hand_computed() -> None:
    result = adjust.terp_factor(Decimal("11900"), 1, 32, Decimal("500"))
    assert result == Decimal("0.07104660")


def test_terp_matches_hand_computed_pani() -> None:
    n, m = Decimal(1), Decimal(32)
    terp = (Decimal("11900") * n + Decimal("500") * m) / (n + m)
    assert terp.quantize(Decimal("0.0001")) == Decimal("845.4545")
    result = adjust.terp_factor(Decimal("11900"), 1, 32, Decimal("500"))
    assert result == Decimal("0.07104660")


def test_terp_factor_subscription_price_equals_p_cum_returns_one() -> None:
    result = adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("1000"))
    assert result == Decimal("1")


def test_terp_factor_nonpositive_p_cum_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("0"), 5, 1, Decimal("100"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("-5"), 5, 1, Decimal("100"))


def test_terp_factor_nonpositive_ratio_side_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 0, 1, Decimal("500"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 0, Decimal("500"))


def test_terp_factor_nonpositive_subscription_price_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("0"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("-10"))


# ---------------------------------------------------------------------------
# Task 1: ratio_factor
# ---------------------------------------------------------------------------


def test_ratio_factor_split() -> None:
    assert adjust.ratio_factor("SPLIT", 1, 5) == Decimal("0.2")


def test_ratio_factor_reverse_split() -> None:
    assert adjust.ratio_factor("REVERSE_SPLIT", 10, 1) == Decimal("10")


def test_ratio_factor_bonus() -> None:
    assert adjust.ratio_factor("BONUS", 4, 1) == Decimal("0.8")


def test_ratio_factor_dividend_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.ratio_factor("DIVIDEND", 1, 1)


def test_ratio_factor_nonpositive_ratio_side_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.ratio_factor("SPLIT", 0, 5)


# ---------------------------------------------------------------------------
# Task 1: event_factor
# ---------------------------------------------------------------------------


def _rights_action(**overrides: object) -> CorporateAction:
    kwargs: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBRI",
        "action_type": "RIGHTS",
        "ex_date": dt.date(2021, 9, 8),
        "ratio_old_shares": 5523,
        "ratio_new_shares": 1271,
        "subscription_price": Decimal("3400"),
        "source": "MANUAL",
        "as_of": dt.date(2026, 8, 17),
    }
    kwargs.update(overrides)
    return CorporateAction.model_validate(kwargs)


def _split_action(**overrides: object) -> CorporateAction:
    kwargs: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "action_type": "SPLIT",
        "ex_date": dt.date(2021, 10, 13),
        "ratio_old_shares": 1,
        "ratio_new_shares": 5,
        "source": "MANUAL",
        "as_of": dt.date(2026, 8, 17),
    }
    kwargs.update(overrides)
    return CorporateAction.model_validate(kwargs)


def test_event_factor_dispatches_rights_to_terp() -> None:
    action = _rights_action()
    result = adjust.event_factor(action, Decimal("3910"))
    assert result == Decimal("0.97559867")


def test_event_factor_dispatches_split_to_ratio() -> None:
    action = _split_action()
    result = adjust.event_factor(action, None)
    assert result == Decimal("0.2")


def test_event_factor_rights_without_p_cum_raises() -> None:
    action = _rights_action()
    with pytest.raises(adjust.AdjustmentError):
        adjust.event_factor(action, None)


# ---------------------------------------------------------------------------
# Task 1: cumulative_factor
# ---------------------------------------------------------------------------


def test_cumulative_factor_no_events_is_one() -> None:
    assert adjust.cumulative_factor(dt.date(2026, 1, 1), []) == Decimal("1")


def test_cumulative_factor_single_event_before_as_of_is_one() -> None:
    events = [(dt.date(2021, 9, 8), Decimal("0.9755"))]
    assert adjust.cumulative_factor(dt.date(2021, 9, 8), events) == Decimal("1")
    assert adjust.cumulative_factor(dt.date(2021, 9, 30), events) == Decimal("1")


def test_cumulative_factor_compounds_multiple_events() -> None:
    events = [
        (dt.date(2021, 9, 8), Decimal("0.9755")),
        (dt.date(2021, 10, 13), Decimal("0.2")),
    ]
    result_before_both = adjust.cumulative_factor(dt.date(2021, 9, 1), events)
    assert result_before_both == (Decimal("0.9755") * Decimal("0.2")).quantize(
        adjust.ADJ_FACTOR_QUANT
    )

    result_between = adjust.cumulative_factor(dt.date(2021, 9, 30), events)
    assert result_between == Decimal("0.2")

    result_after_both = adjust.cumulative_factor(dt.date(2021, 10, 13), events)
    assert result_after_both == Decimal("1")


def test_compounding_is_order_independent() -> None:
    events = [
        (dt.date(2021, 9, 8), Decimal("0.9755")),
        (dt.date(2021, 10, 13), Decimal("0.2")),
        (dt.date(2025, 1, 3), Decimal("0.1")),
    ]
    as_of = dt.date(2021, 1, 1)
    baseline = adjust.cumulative_factor(as_of, events)

    shuffled = list(events)
    random.Random(42).shuffle(shuffled)
    assert adjust.cumulative_factor(as_of, shuffled) == baseline


# ---------------------------------------------------------------------------
# Task 1: source-inspection guards
# ---------------------------------------------------------------------------


def test_adjust_never_uses_float() -> None:
    source = inspect.getsource(adjust)
    assert "float(" not in source


def test_adjust_never_reads_adj_close() -> None:
    """`Adj Close` / `adj_close` may appear only inside prose explaining why it is excluded
    -- never as a live dict/column key -- mirroring
    test_reconcile.py::test_module_never_uses_adj_close_except_in_explanatory_comments."""
    source = inspect.getsource(adjust)
    assert "Adj Close" in source  # the exclusion is documented, not silently absent
    for line_number, line in enumerate(source.splitlines()):
        if "Adj Close" in line or "adj_close" in line:
            window = "\n".join(
                source.splitlines()[max(0, line_number - 3) : line_number + 1]
            ).lower()
            assert "never" in window, f"undocumented Adj Close mention: {line!r}"
