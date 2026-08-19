"""Tests for engine/triggers/rules.py -- TRIG-02/03/04.

All offline: no network, no database. Builder helpers mirror
test_auto_rejection.py::_symmetric_15pct_regime -- each test names only the fields it cares
about.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest

from engine.compute.adjust import AdjustedBar
from engine.journal.frontmatter_io import read_thesis_file
from engine.risk.portfolio import PortfolioValue
from engine.schema.indicator import ADTV20_SOURCE, IndicatorRow
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.trigger import ALWAYS_ESCALATING, TRIGGER_IDS, TriggerId
from engine.triggers import rules
from engine.triggers.context import (
    AnnouncementRef,
    CorporateActionRef,
    FilingRef,
    FlagsSnapshot,
    MacroSnapshot,
    TickerFacts,
)
from engine.triggers.evidence import EVIDENCE_KEYS
from engine.triggers.floors import Floors
from engine.triggers.thresholds import MOVE_SIGMA_MULTIPLE, STALE_REVIEW_DAYS

TICKER = "TEST"
DAY = dt.date(2026, 8, 17)
PREV_DAY = dt.date(2026, 8, 14)


# ---------------------------------------------------------------------------
# Builder helpers
# ---------------------------------------------------------------------------


def _bar(
    *, ts: dt.date = DAY, close: Decimal = Decimal("1000"), **overrides: object
) -> AdjustedBar:
    defaults: dict[str, object] = {
        "ts": ts,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000_000,
        "value": 1_000_000_000,
        "adj_factor": Decimal("1"),
    }
    defaults.update(overrides)
    return AdjustedBar(**defaults)  # type: ignore[arg-type]


def _indicators(*, ts: dt.date = DAY, **overrides: object) -> IndicatorRow:
    defaults: dict[str, object] = {
        "ticker": TICKER,
        "ts": ts,
        "engine_ver": "1.0.0",
        "as_of": ts,
    }
    defaults.update(overrides)
    return IndicatorRow.model_validate(defaults)


def _position(**overrides: object) -> PositionHolding:
    defaults: dict[str, object] = {
        "ticker": TICKER,
        "security_id": uuid4(),
        "name": "Test Co",
        "sector": "Financials",
        "status": "HOLDING",
        "first_covered": dt.date(2025, 1, 1),
        "last_reviewed": dt.date(2026, 8, 1),
        "model_version": "test",
        "rating": "HOLD",
        "conviction": 3,
        "thesis_status": "INTACT",
        "analyst_coverage": "THIN",
        "horizon_days": 365,
        "buy_zone": None,
        "stop": None,
        "targets": [],
        "position_cap_pct": 15.0,
        "current_weight_pct": 10.0,
        "adtv20_idr": None,
        "invalidators": ["placeholder invalidator"],
    }
    defaults.update(overrides)
    holding = PositionAdapter.validate_python(defaults)
    assert isinstance(holding, PositionHolding)
    return holding


def _floors(**overrides: object) -> Floors:
    defaults: dict[str, object] = {
        "ticker": TICKER,
        "as_of": DAY,
        "move_floor_idr": Decimal("0"),
        "volume_floor_shares": 0,
        "sample_rows": 60,
        "percentile": Decimal("0.75"),
    }
    defaults.update(overrides)
    return Floors(**defaults)  # type: ignore[arg-type]


def _portfolio(**overrides: object) -> PortfolioValue:
    defaults: dict[str, object] = {"total_equity_idr": 100_000_000, "as_of": DAY}
    defaults.update(overrides)
    return PortfolioValue(**defaults)  # type: ignore[arg-type]


def _facts(**overrides: object) -> TickerFacts:
    defaults: dict[str, object] = {
        "ticker": TICKER,
        "day": DAY,
        "position": _position(),
        "portfolio": _portfolio(),
        "bar": _bar(ts=DAY, close=Decimal("1000")),
        "prev_bar": _bar(ts=PREV_DAY, close=Decimal("1000")),
        "indicators": _indicators(),
        "prev_indicators": _indicators(ts=PREV_DAY, as_of=PREV_DAY),
        "flags": None,
        "prev_flags": None,
        "floors": _floors(),
        "new_announcements": (),
        "new_filings": (),
        "corporate_actions": (),
        "macro": None,
        "upcoming_trading_days": (),
    }
    defaults.update(overrides)
    return TickerFacts(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# TRIG-04: the ratio-AND-floor proof
# ---------------------------------------------------------------------------


def test_move_volume_floor() -> None:
    # t_move: ret_1d = 4.5% clears the sigma ratio (realized_vol60=0.3175 -> daily stdev ~2%,
    # MOVE_SIGMA_MULTIPLE 2.0x [plan 05-10's D-04 tuning, was 1.5x] -> ~4% threshold).
    ratio_clearing_bar = _bar(ts=DAY, close=Decimal("1045"))  # move_idr = 45
    indicators = _indicators(realized_vol60=Decimal("0.3175"))

    # Below the floor -> QUIET even though the ratio clears.
    below_floor = _facts(
        bar=ratio_clearing_bar, indicators=indicators, floors=_floors(move_floor_idr=Decimal("60"))
    )
    assert rules.t_move(below_floor).status == "QUIET"

    # At/above the floor -> FIRED.
    at_floor = _facts(
        bar=ratio_clearing_bar, indicators=indicators, floors=_floors(move_floor_idr=Decimal("30"))
    )
    assert rules.t_move(at_floor).status == "FIRED"

    # At/above the floor but the ratio does NOT clear -> QUIET.
    non_clearing_bar = _bar(ts=DAY, close=Decimal("1020"))  # ret_1d = 2%, move_idr = 20
    ratio_not_cleared = _facts(
        bar=non_clearing_bar, indicators=indicators, floors=_floors(move_floor_idr=Decimal("15"))
    )
    assert rules.t_move(ratio_not_cleared).status == "QUIET"

    # t_volume: same three-way proof. vol_ma20 = 1,000,000; ratio multiple 3.0x [plan 05-10's
    # D-04 tuning, was 2.5x].
    indicators_vol = _indicators(vol_ma20=Decimal("1000000"))
    ratio_clearing_volume_bar = _bar(ts=DAY, close=Decimal("1000"), volume=3_600_000)

    below_volume_floor = _facts(
        bar=ratio_clearing_volume_bar,
        indicators=indicators_vol,
        floors=_floors(volume_floor_shares=3_800_000),
    )
    assert rules.t_volume(below_volume_floor).status == "QUIET"

    at_volume_floor = _facts(
        bar=ratio_clearing_volume_bar,
        indicators=indicators_vol,
        floors=_floors(volume_floor_shares=3_000_000),
    )
    assert rules.t_volume(at_volume_floor).status == "FIRED"

    non_clearing_volume_bar = _bar(ts=DAY, close=Decimal("1000"), volume=2_000_000)
    volume_ratio_not_cleared = _facts(
        bar=non_clearing_volume_bar,
        indicators=indicators_vol,
        floors=_floors(volume_floor_shares=1_500_000),
    )
    assert rules.t_volume(volume_ratio_not_cleared).status == "QUIET"


def test_t_move_deannualization_boundary() -> None:
    # realized_vol60 = 0.3175 (ANNUALIZED) implies a daily stdev of ~0.02; at
    # MOVE_SIGMA_MULTIPLE = 2.0 (plan 05-10's D-04 tuning, was 1.5) the ratio threshold is ~0.04
    # (4%). A test that only checks "fires on a big move" would pass with the annualization step
    # silently skipped (a factor-of-sqrt(252) ~= 15.87 bug).
    assert Decimal("2.0") == MOVE_SIGMA_MULTIPLE
    indicators = _indicators(realized_vol60=Decimal("0.3175"))
    floor_never_blocks = _floors(move_floor_idr=Decimal("0"))

    fires = _facts(
        bar=_bar(ts=DAY, close=Decimal("1045")),  # +4.5%
        indicators=indicators,
        floors=floor_never_blocks,
    )
    assert rules.t_move(fires).status == "FIRED"

    quiet = _facts(
        bar=_bar(ts=DAY, close=Decimal("1025")),  # +2.5%
        indicators=indicators,
        floors=floor_never_blocks,
    )
    assert rules.t_move(quiet).status == "QUIET"


# ---------------------------------------------------------------------------
# t_gap
# ---------------------------------------------------------------------------


def test_t_gap_fires_above_threshold_quiet_below() -> None:
    # prev_close 1000, open 1060 -> 6% gap, above GAP_THRESHOLD_PCT = 5% (plan 05-10's D-04
    # tuning, was 3%).
    fires = _facts(
        bar=AdjustedBar(
            ts=DAY, open=Decimal("1060"), high=Decimal("1060"), low=Decimal("1060"),
            close=Decimal("1060"), volume=1_000_000, value=1_000_000_000, adj_factor=Decimal("1"),
        )
    )
    assert rules.t_gap(fires).status == "FIRED"

    quiet = _facts(
        bar=AdjustedBar(
            ts=DAY, open=Decimal("1010"), high=Decimal("1010"), low=Decimal("1010"),
            close=Decimal("1010"), volume=1_000_000, value=1_000_000_000, adj_factor=Decimal("1"),
        )
    )
    assert rules.t_gap(quiet).status == "QUIET"


def test_t_gap_unevaluable_without_prev_bar() -> None:
    facts = _facts(prev_bar=None)
    result = rules.t_gap(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


# ---------------------------------------------------------------------------
# t_value_dry
# ---------------------------------------------------------------------------


def test_t_value_dry_reads_indicators_and_ignores_position_field() -> None:
    portfolio = _portfolio(total_equity_idr=100_000_000)
    position = _position(current_weight_pct=10.0, adtv20_idr=999_999_999)  # would predict FIRED
    # if wrongly read from position (999,999,999 IS > threshold, so the wrong read would say
    # QUIET here -- but indicators says the opposite).
    indicators = _indicators(adtv20_idr=150_000_000, adtv20_source=ADTV20_SOURCE)  # position_value
    # = 10,000,000; threshold = 10,000,000 * 20 = 200,000,000; 150,000,000 < 200,000,000 -> FIRED
    facts = _facts(portfolio=portfolio, position=position, indicators=indicators)
    result = rules.t_value_dry(facts)
    assert result.status == "FIRED"
    assert result.evidence["adtv20_idr"] == 150_000_000

    # Reverse: position field would predict FIRED (tiny), indicators says ample -> QUIET.
    position2 = _position(current_weight_pct=10.0, adtv20_idr=1)
    indicators2 = _indicators(adtv20_idr=500_000_000, adtv20_source=ADTV20_SOURCE)
    facts2 = _facts(portfolio=portfolio, position=position2, indicators=indicators2)
    assert rules.t_value_dry(facts2).status == "QUIET"


def test_t_value_dry_unevaluable_when_indicators_row_missing() -> None:
    facts = _facts(indicators=None)
    result = rules.t_value_dry(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


def test_t_value_dry_unevaluable_when_adtv20_missing() -> None:
    indicators = _indicators(adtv20_idr=None, adtv20_source=None)
    facts = _facts(indicators=indicators)
    result = rules.t_value_dry(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


def test_t_value_dry_always_escalates() -> None:
    assert "T_VALUE_DRY" in ALWAYS_ESCALATING


# ---------------------------------------------------------------------------
# t_zone_in
# ---------------------------------------------------------------------------


def test_t_zone_in_fires_on_entry_quiet_on_second_day_inside() -> None:
    position = _position(buy_zone=[1000.0, 1100.0])

    entry = _facts(
        position=position,
        bar=_bar(ts=DAY, close=Decimal("1050")),
        prev_bar=_bar(ts=PREV_DAY, close=Decimal("900")),
    )
    assert rules.t_zone_in(entry).status == "FIRED"

    still_inside = _facts(
        position=position,
        bar=_bar(ts=DAY, close=Decimal("1060")),
        prev_bar=_bar(ts=PREV_DAY, close=Decimal("1050")),
    )
    assert rules.t_zone_in(still_inside).status == "QUIET"


# ---------------------------------------------------------------------------
# t_zone_in / t_stop / t_target: NOT_APPLICABLE for the real level-less BBCA position
# ---------------------------------------------------------------------------

_BBCA_PATH = Path(__file__).resolve().parents[2] / "positions" / "BBCA.md"


def _load_bbca_holding() -> PositionHolding:
    post = read_thesis_file(_BBCA_PATH)
    position = PositionAdapter.validate_python(dict(post.metadata))
    assert isinstance(position, PositionHolding)
    return position


def test_level_rules_not_applicable_for_real_bbca_position() -> None:
    bbca = _load_bbca_holding()
    assert bbca.buy_zone is None
    assert bbca.stop is None
    assert bbca.targets == []

    facts = _facts(position=bbca)

    zone_result = rules.t_zone_in(facts)
    stop_result = rules.t_stop(facts)
    target_result = rules.t_target(facts)

    for result in (zone_result, stop_result, target_result):
        assert result.status == "NOT_APPLICABLE"
        assert result.reason


# ---------------------------------------------------------------------------
# t_stop / t_target basic behavior
# ---------------------------------------------------------------------------


def test_t_stop_fires_below_stop_quiet_above() -> None:
    position = _position(stop=900.0, buy_zone=None)
    fires = _facts(position=position, bar=_bar(ts=DAY, close=Decimal("850")))
    assert rules.t_stop(fires).status == "FIRED"

    quiet = _facts(position=position, bar=_bar(ts=DAY, close=Decimal("950")))
    assert rules.t_stop(quiet).status == "QUIET"


def test_t_stop_always_escalates() -> None:
    assert "T_STOP" in ALWAYS_ESCALATING


def test_t_target_reports_highest_target_reached() -> None:
    position = _position(targets=[1100.0, 1200.0, 1300.0])
    facts = _facts(position=position, bar=_bar(ts=DAY, close=Decimal("1250")))
    result = rules.t_target(facts)
    assert result.status == "FIRED"
    assert result.evidence["target_index"] == 1
    assert result.evidence["target_hit"] == 1200.0


# ---------------------------------------------------------------------------
# t_ma_cross
# ---------------------------------------------------------------------------


def test_t_ma_cross_golden_death_and_zero() -> None:
    golden = _facts(
        indicators=_indicators(sma50=Decimal("105"), sma200=Decimal("100")),
        prev_indicators=_indicators(
            ts=PREV_DAY, as_of=PREV_DAY, sma50=Decimal("95"), sma200=Decimal("100")
        ),
    )
    golden_result = rules.t_ma_cross(golden)
    assert golden_result.status == "FIRED"
    assert golden_result.evidence["direction"] == "GOLDEN"

    death = _facts(
        indicators=_indicators(sma50=Decimal("95"), sma200=Decimal("100")),
        prev_indicators=_indicators(
            ts=PREV_DAY, as_of=PREV_DAY, sma50=Decimal("105"), sma200=Decimal("100")
        ),
    )
    death_result = rules.t_ma_cross(death)
    assert death_result.status == "FIRED"
    assert death_result.evidence["direction"] == "DEATH"

    at_zero = _facts(
        indicators=_indicators(sma50=Decimal("100"), sma200=Decimal("100")),
        prev_indicators=_indicators(
            ts=PREV_DAY, as_of=PREV_DAY, sma50=Decimal("95"), sma200=Decimal("100")
        ),
    )
    assert rules.t_ma_cross(at_zero).status == "QUIET"


# ---------------------------------------------------------------------------
# t_rsi
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rsi14", "expected_status"),
    [
        # RSI_OVERBOUGHT/RSI_OVERSOLD = 75/25 (plan 05-10's D-04 tuning, was 70/30).
        (Decimal("75"), "QUIET"),
        (Decimal("75.0001"), "FIRED"),
        (Decimal("25"), "QUIET"),
        (Decimal("24.9999"), "FIRED"),
    ],
)
def test_t_rsi_boundary(rsi14: Decimal, expected_status: str) -> None:
    facts = _facts(indicators=_indicators(rsi14=rsi14))
    assert rules.t_rsi(facts).status == expected_status


# ---------------------------------------------------------------------------
# Cross-cutting: trigger_id / evidence keys / always-escalates
# ---------------------------------------------------------------------------


def _fired_facts_for(name: str) -> TickerFacts:
    # t_move/t_gap/t_volume fixtures below clear MOVE_SIGMA_MULTIPLE=2.0 / GAP_THRESHOLD_PCT=5
    # / VOLUME_RATIO_MULTIPLE=3.0 -- plan 05-10's D-04 tuning (was 1.5 / 3 / 2.5).
    if name == "t_move":
        return _facts(
            bar=_bar(ts=DAY, close=Decimal("1045")),
            indicators=_indicators(realized_vol60=Decimal("0.3175")),
            floors=_floors(move_floor_idr=Decimal("0")),
        )
    if name == "t_gap":
        return _facts(
            bar=AdjustedBar(
                ts=DAY, open=Decimal("1060"), high=Decimal("1060"), low=Decimal("1060"),
                close=Decimal("1060"), volume=1_000_000, value=1_000_000_000,
                adj_factor=Decimal("1"),
            )
        )
    if name == "t_volume":
        return _facts(
            bar=_bar(ts=DAY, close=Decimal("1000"), volume=3_600_000),
            indicators=_indicators(vol_ma20=Decimal("1000000")),
            floors=_floors(volume_floor_shares=0),
        )
    if name == "t_value_dry":
        return _facts(
            portfolio=_portfolio(total_equity_idr=100_000_000),
            position=_position(current_weight_pct=10.0),
            indicators=_indicators(adtv20_idr=1, adtv20_source=ADTV20_SOURCE),
        )
    if name == "t_zone_in":
        return _facts(
            position=_position(buy_zone=[1000.0, 1100.0]),
            bar=_bar(ts=DAY, close=Decimal("1050")),
            prev_bar=_bar(ts=PREV_DAY, close=Decimal("900")),
        )
    if name == "t_stop":
        return _facts(
            position=_position(stop=900.0), bar=_bar(ts=DAY, close=Decimal("850"))
        )
    if name == "t_target":
        return _facts(
            position=_position(targets=[1100.0]), bar=_bar(ts=DAY, close=Decimal("1150"))
        )
    if name == "t_ma_cross":
        return _facts(
            indicators=_indicators(sma50=Decimal("105"), sma200=Decimal("100")),
            prev_indicators=_indicators(
                ts=PREV_DAY, as_of=PREV_DAY, sma50=Decimal("95"), sma200=Decimal("100")
            ),
        )
    if name == "t_rsi":
        # RSI_OVERBOUGHT = 75 (plan 05-10's D-04 tuning, was 70) -- 80 clears it.
        return _facts(indicators=_indicators(rsi14=Decimal("80")))
    raise ValueError(name)


_RULE_NAMES = (
    "t_move", "t_gap", "t_volume", "t_value_dry", "t_zone_in", "t_stop", "t_target",
    "t_ma_cross", "t_rsi",
)


@pytest.mark.parametrize("name", _RULE_NAMES)
def test_fired_evidence_keys_match_declared_contract(name: str) -> None:
    rule_fn: Any = getattr(rules, name)
    facts = _fired_facts_for(name)
    result = rule_fn(facts)
    msg = f"{name}: expected FIRED, got {result.status} ({result.reason})"
    assert result.status == "FIRED", msg
    assert set(result.evidence) == set(EVIDENCE_KEYS[result.trigger_id])


@pytest.mark.parametrize("name", _RULE_NAMES)
def test_always_escalates_denormalized(name: str) -> None:
    rule_fn: Any = getattr(rules, name)
    facts = _facts()
    result = rule_fn(facts)
    expected = result.trigger_id in ("T_VALUE_DRY", "T_STOP")
    assert (result.trigger_id in ALWAYS_ESCALATING) == expected


# ---------------------------------------------------------------------------
# t_announce
# ---------------------------------------------------------------------------


def _announcement(**overrides: object) -> AnnouncementRef:
    defaults: dict[str, object] = {
        "id": "ann-1",
        "published_at": dt.datetime(2026, 8, 17, 9, 0, tzinfo=dt.UTC),
        "title": "Material announcement",
        "category": "keterbukaan_informasi",
    }
    defaults.update(overrides)
    return AnnouncementRef(**defaults)  # type: ignore[arg-type]


def test_t_announce_unevaluable_below_retention_floor() -> None:
    facts = _facts(announcements_below_retention=True, new_announcements=(_announcement(),))
    result = rules.t_announce(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


def test_t_announce_fired_with_one_announcement() -> None:
    facts = _facts(new_announcements=(_announcement(),))
    result = rules.t_announce(facts)
    assert result.status == "FIRED"
    assert result.evidence["count"] == 1
    assert result.evidence["titles"] == ["Material announcement"]


def test_t_announce_quiet_with_none_above_floor() -> None:
    facts = _facts(new_announcements=(), announcements_below_retention=False)
    assert rules.t_announce(facts).status == "QUIET"


# ---------------------------------------------------------------------------
# t_filing
# ---------------------------------------------------------------------------


def _filing(**overrides: object) -> FilingRef:
    defaults: dict[str, object] = {
        "period": "2026Q2",
        "statement": "IS",
        "filed_at": dt.datetime(2026, 8, 17, tzinfo=dt.UTC),
    }
    defaults.update(overrides)
    return FilingRef(**defaults)  # type: ignore[arg-type]


def test_t_filing_unevaluable_when_only_undated_filings_exist() -> None:
    facts = _facts(new_filings=(), undated_filings=3)
    result = rules.t_filing(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason and "3" in result.reason


def test_t_filing_quiet_when_both_zero() -> None:
    facts = _facts(new_filings=(), undated_filings=0)
    assert rules.t_filing(facts).status == "QUIET"


def test_t_filing_fired_with_one_new_filing() -> None:
    facts = _facts(new_filings=(_filing(),))
    result = rules.t_filing(facts)
    assert result.status == "FIRED"
    assert result.evidence["count"] == 1
    assert result.evidence["periods"] == ["2026Q2"]


# ---------------------------------------------------------------------------
# t_ca
# ---------------------------------------------------------------------------


def _ca(**overrides: object) -> CorporateActionRef:
    defaults: dict[str, object] = {
        "id": "ca-1",
        "action_type": "DIVIDEND",
        "ex_date": None,
        "cum_date": None,
    }
    defaults.update(overrides)
    return CorporateActionRef(**defaults)  # type: ignore[arg-type]


def _trading_days_from(start: dt.date, n: int) -> tuple[dt.date, ...]:
    # Synthetic weekday-only calendar for test purposes -- t_ca never computes this itself.
    days: list[dt.date] = []
    current = start
    while len(days) < n:
        current += dt.timedelta(days=1)
        if current.weekday() < 5:
            days.append(current)
    return tuple(days)


def test_t_ca_fires_new_action_on_ex_date_match() -> None:
    facts = _facts(
        corporate_actions=(_ca(ex_date=DAY),),
        upcoming_trading_days=_trading_days_from(DAY, 5),
    )
    result = rules.t_ca(facts)
    assert result.status == "FIRED"
    assert result.evidence["reason"] == "new_action"


def test_t_ca_fires_ex_date_upcoming_within_lookahead() -> None:
    upcoming = _trading_days_from(DAY, 5)
    facts = _facts(
        corporate_actions=(_ca(ex_date=upcoming[2]),),  # 3rd trading day out
        upcoming_trading_days=upcoming,
    )
    result = rules.t_ca(facts)
    assert result.status == "FIRED"
    assert result.evidence["reason"] == "ex_date_upcoming"


def test_t_ca_quiet_for_ex_date_beyond_lookahead() -> None:
    upcoming = _trading_days_from(DAY, 5)
    far_ex_date = _trading_days_from(DAY, 9)[-1]
    facts = _facts(
        corporate_actions=(_ca(ex_date=far_ex_date),),
        upcoming_trading_days=upcoming,
    )
    assert rules.t_ca(facts).status == "QUIET"


def test_t_ca_unevaluable_with_empty_upcoming_trading_days() -> None:
    facts = _facts(corporate_actions=(), upcoming_trading_days=())
    result = rules.t_ca(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


# ---------------------------------------------------------------------------
# t_macro
# ---------------------------------------------------------------------------


def test_t_macro_fires_on_bi_rate_change_with_no_fx_data() -> None:
    macro = MacroSnapshot(
        bi_rate=Decimal("6.25"), prev_bi_rate=Decimal("6.00"), usdidr=None, usdidr_5d_ago=None
    )
    facts = _facts(macro=macro)
    result = rules.t_macro(facts)
    assert result.status == "FIRED"
    assert result.evidence["trigger"] == "BI_RATE_CHANGE"


def test_t_macro_fires_on_fx_move_with_no_bi_data() -> None:
    macro = MacroSnapshot(
        bi_rate=None, prev_bi_rate=None, usdidr=Decimal("16400"), usdidr_5d_ago=Decimal("16000")
    )
    facts = _facts(macro=macro)
    result = rules.t_macro(facts)
    assert result.status == "FIRED"
    assert result.evidence["trigger"] == "FX_MOVE"


def test_t_macro_quiet_on_small_fx_move() -> None:
    macro = MacroSnapshot(
        bi_rate=Decimal("6.00"), prev_bi_rate=Decimal("6.00"),
        usdidr=Decimal("16240"), usdidr_5d_ago=Decimal("16000"),  # 1.5%
    )
    facts = _facts(macro=macro)
    assert rules.t_macro(facts).status == "QUIET"


def test_t_macro_trigger_both() -> None:
    macro = MacroSnapshot(
        bi_rate=Decimal("6.25"), prev_bi_rate=Decimal("6.00"),
        usdidr=Decimal("16400"), usdidr_5d_ago=Decimal("16000"),
    )
    facts = _facts(macro=macro)
    result = rules.t_macro(facts)
    assert result.status == "FIRED"
    assert result.evidence["trigger"] == "BOTH"


def test_t_macro_unevaluable_with_no_macro_snapshot() -> None:
    facts = _facts(macro=None)
    result = rules.t_macro(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


# ---------------------------------------------------------------------------
# t_stale
# ---------------------------------------------------------------------------


def test_t_stale_fires_at_91_days() -> None:
    position = _position(last_reviewed=DAY - dt.timedelta(days=STALE_REVIEW_DAYS + 1))
    facts = _facts(position=position)
    result = rules.t_stale(facts)
    assert result.status == "FIRED"
    assert result.evidence["days_since_review"] == STALE_REVIEW_DAYS + 1


def test_t_stale_quiet_at_exactly_90_days() -> None:
    position = _position(last_reviewed=DAY - dt.timedelta(days=STALE_REVIEW_DAYS))
    facts = _facts(position=position)
    assert rules.t_stale(facts).status == "QUIET"


def test_t_stale_quiet_for_negative_days_since_review() -> None:
    # D-03 replay artefact: projecting today's last_reviewed backward as a constant makes
    # days_since_review negative for every historical evaluation date. Must read QUIET, not
    # FIRED and not an error.
    position = _position(last_reviewed=DAY + dt.timedelta(days=200))
    facts = _facts(position=position)
    assert rules.t_stale(facts).status == "QUIET"


# ---------------------------------------------------------------------------
# t_flag
# ---------------------------------------------------------------------------


def _flags(**overrides: object) -> FlagsSnapshot:
    defaults: dict[str, object] = {
        "ts": DAY,
        "uma": False,
        "suspended": False,
        "special_notation": (),
        "full_call_auction": False,
        "listing_board": "Main",
        "limit_hit": "NONE",
        "auto_rejection_regime": "REGIME_2023",
    }
    defaults.update(overrides)
    return FlagsSnapshot(**defaults)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "prev_value", "new_value"),
    [
        ("uma", False, True),
        ("suspended", False, True),
        ("special_notation", ("A", "B"), ("A", "C")),
        ("full_call_auction", False, True),
        ("listing_board", "Main", "Development"),
    ],
)
def test_t_flag_fires_on_field_change(
    field: str, prev_value: object, new_value: object
) -> None:
    prev_flags = _flags(**{field: prev_value})
    flags = _flags(**{field: new_value})
    facts = _facts(flags=flags, prev_flags=prev_flags)
    result = rules.t_flag(facts)
    assert result.status == "FIRED"
    assert field in result.evidence["changed_fields"]  # type: ignore[operator]


def test_t_flag_quiet_when_only_limit_hit_differs() -> None:
    # The explicit proof that T_FLAG and T_AUTO_REJECT do not shadow each other.
    prev_flags = _flags(limit_hit="NONE")
    flags = _flags(limit_hit="ARA")
    facts = _facts(flags=flags, prev_flags=prev_flags)
    assert rules.t_flag(facts).status == "QUIET"


def test_t_flag_quiet_when_special_notation_differs_only_in_order() -> None:
    prev_flags = _flags(special_notation=("B", "A"))
    flags = _flags(special_notation=("A", "B"))
    facts = _facts(flags=flags, prev_flags=prev_flags)
    assert rules.t_flag(facts).status == "QUIET"


def test_t_flag_unevaluable_with_prev_flags_none() -> None:
    facts = _facts(flags=_flags(), prev_flags=None)
    result = rules.t_flag(facts)
    assert result.status == "UNEVALUABLE"
    assert result.reason


# ---------------------------------------------------------------------------
# t_commodity (D-12)
# ---------------------------------------------------------------------------


def test_t_commodity_always_unevaluable_never_quiet_or_fired() -> None:
    shapes = [
        _facts(),
        _facts(
            macro=MacroSnapshot(
                bi_rate=Decimal("6"), prev_bi_rate=Decimal("6"),
                usdidr=Decimal("16000"), usdidr_5d_ago=Decimal("16000"),
            )
        ),
        _facts(flags=_flags(), prev_flags=_flags()),
        _facts(new_announcements=(_announcement(),)),
        _facts(bar=_bar(ts=DAY, close=Decimal("2000"))),
    ]
    for facts in shapes:
        result = rules.t_commodity(facts)
        assert result.status == "UNEVALUABLE"
        assert result.reason


# ---------------------------------------------------------------------------
# t_auto_reject (TRIG-02)
# ---------------------------------------------------------------------------


def test_t_auto_reject() -> None:
    assert rules.t_auto_reject(_facts(flags=_flags(limit_hit="ARA"))).status == "FIRED"
    assert rules.t_auto_reject(_facts(flags=_flags(limit_hit="ARB"))).status == "FIRED"
    assert rules.t_auto_reject(_facts(flags=_flags(limit_hit="NONE"))).status == "QUIET"
    result = rules.t_auto_reject(_facts(flags=_flags(limit_hit=None)))
    assert result.status == "UNEVALUABLE"
    assert result.reason
    no_flags_result = rules.t_auto_reject(_facts(flags=None))
    assert no_flags_result.status == "UNEVALUABLE"


def test_t_auto_reject_and_t_move_both_fire_on_limit_up_bar() -> None:
    # TRIG-02: a limit close typically fires both T_MOVE and T_AUTO_REJECT -- intended, because
    # "closed at the limit" is a categorically different fact from "moved a lot".
    bar = _bar(ts=DAY, close=Decimal("1150"))  # +15% vs prev_bar 1000
    indicators = _indicators(realized_vol60=Decimal("0.3175"))
    floors = _floors(move_floor_idr=Decimal("0"))
    facts = _facts(
        bar=bar, indicators=indicators, floors=floors, flags=_flags(limit_hit="ARA")
    )
    move_result = rules.t_move(facts)
    reject_result = rules.t_auto_reject(facts)
    assert move_result.status == "FIRED"
    assert reject_result.status == "FIRED"
    assert move_result.trigger_id != reject_result.trigger_id


# ---------------------------------------------------------------------------
# ALL_RULES registry (TRIG-01/02/03)
# ---------------------------------------------------------------------------


def test_all_rules_registry_is_complete() -> None:
    assert set(rules.ALL_RULES) == set(TRIGGER_IDS)
    assert len(rules.ALL_RULES) == 17


def test_every_rule_returns_a_ruleresult() -> None:
    facts = _facts()
    for trigger_id, rule_fn in rules.ALL_RULES.items():
        result = rule_fn(facts)
        assert result.trigger_id == trigger_id


def test_always_escalates_denormalized_all_seventeen() -> None:
    assert {tid for tid in rules.ALL_RULES if tid in ALWAYS_ESCALATING} == {
        "T_VALUE_DRY", "T_STOP", "T_FLAG", "T_AUTO_REJECT",
    }


_TRIGGER_NAME_MAP = {
    "T_MOVE": "t_move", "T_GAP": "t_gap", "T_VOLUME": "t_volume",
    "T_VALUE_DRY": "t_value_dry", "T_ZONE_IN": "t_zone_in", "T_STOP": "t_stop",
    "T_TARGET": "t_target", "T_MA_CROSS": "t_ma_cross", "T_RSI": "t_rsi",
}


def _fired_facts_for_trigger(trigger_id: str) -> TickerFacts:
    if trigger_id in _TRIGGER_NAME_MAP:
        return _fired_facts_for(_TRIGGER_NAME_MAP[trigger_id])
    if trigger_id == "T_ANNOUNCE":
        return _facts(new_announcements=(_announcement(),))
    if trigger_id == "T_FILING":
        return _facts(new_filings=(_filing(),))
    if trigger_id == "T_CA":
        return _facts(
            corporate_actions=(_ca(ex_date=DAY),),
            upcoming_trading_days=_trading_days_from(DAY, 5),
        )
    if trigger_id == "T_FLAG":
        return _facts(flags=_flags(uma=True), prev_flags=_flags(uma=False))
    if trigger_id == "T_MACRO":
        return _facts(
            macro=MacroSnapshot(
                bi_rate=Decimal("6.25"), prev_bi_rate=Decimal("6.00"),
                usdidr=None, usdidr_5d_ago=None,
            )
        )
    if trigger_id == "T_STALE":
        return _facts(
            position=_position(last_reviewed=DAY - dt.timedelta(days=STALE_REVIEW_DAYS + 1))
        )
    if trigger_id == "T_AUTO_REJECT":
        return _facts(flags=_flags(limit_hit="ARA"))
    raise ValueError(trigger_id)


@pytest.mark.parametrize("trigger_id", [tid for tid in TRIGGER_IDS if tid != "T_COMMODITY"])
def test_every_fired_result_carries_evidence(trigger_id: str) -> None:
    typed_trigger_id = cast(TriggerId, trigger_id)
    facts = _fired_facts_for_trigger(trigger_id)
    rule_fn: Any = rules.ALL_RULES[typed_trigger_id]
    result = rule_fn(facts)
    msg = f"{trigger_id}: expected FIRED, got {result.status} ({result.reason})"
    assert result.status == "FIRED", msg
    assert result.evidence
    assert set(result.evidence) == set(EVIDENCE_KEYS[typed_trigger_id])
