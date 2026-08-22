"""engine/tests/test_brief_gaps.py -- BRIEF-08/09 coverage for engine.brief.gaps."""
from __future__ import annotations

import re

from engine.brief.gaps import (
    FEED_TO_NAMESPACES,
    NON_FEED_NAMESPACES,
    STRUCTURAL_FIELD_PREFIXES,
    STRUCTURAL_TRIGGERS,
    TRIGGER_REQUIRED_FIELDS,
    GapItem,
    GapReport,
    GapTier,
    _is_structural,
    classify_gaps,
    merge,
)
from engine.schema.trigger import TRIGGER_IDS
from engine.triggers.context import fired, not_applicable, unevaluable

_FIELD_RE = re.compile(r"^[a-z_]+\.[a-zA-Z_0-9*]+$")


def test_all_trigger_ids_covered_exactly() -> None:
    assert set(TRIGGER_REQUIRED_FIELDS) == set(TRIGGER_IDS)


def test_values_are_tuples_of_matching_fields() -> None:
    for trigger_id, fields in TRIGGER_REQUIRED_FIELDS.items():
        assert isinstance(fields, tuple), trigger_id
        for f in fields:
            assert _FIELD_RE.match(f), f"{trigger_id}: {f!r} does not match field pattern"


def test_t_commodity_is_empty_and_structural() -> None:
    assert TRIGGER_REQUIRED_FIELDS["T_COMMODITY"] == ()
    assert "T_COMMODITY" in STRUCTURAL_TRIGGERS


def test_t_rsi_fields() -> None:
    assert TRIGGER_REQUIRED_FIELDS["T_RSI"] == ("indicators.rsi14",)


def test_t_stop_fields() -> None:
    assert TRIGGER_REQUIRED_FIELDS["T_STOP"] == ("ohlcv.close", "position.stop")


def test_every_namespace_maps_to_a_known_feed_or_non_feed() -> None:
    known_namespaces: set[str] = set()
    for namespaces in FEED_TO_NAMESPACES.values():
        known_namespaces.update(namespaces)
    known_namespaces.update(NON_FEED_NAMESPACES)

    for trigger_id, fields in TRIGGER_REQUIRED_FIELDS.items():
        for f in fields:
            namespace = f.split(".", 1)[0]
            assert namespace in known_namespaces, (
                f"{trigger_id}: namespace {namespace!r} (from field {f!r}) is not in "
                "FEED_TO_NAMESPACES or NON_FEED_NAMESPACES"
            )


def test_gap_tier_literal_values() -> None:
    tiers: tuple[GapTier, ...] = ("STRUCTURAL", "DEGRADED", "BLOCKING")
    assert tiers == ("STRUCTURAL", "DEGRADED", "BLOCKING")


def test_structural_field_prefixes() -> None:
    assert STRUCTURAL_FIELD_PREFIXES == ("ownership.", "vendor.")


# --- Task 2: classify_gaps and the BRIEF-09 refusal trace -----------------------------------


def test_structural_trigger_produces_one_hidden_item() -> None:
    results = [unevaluable("T_COMMODITY", "no commodity series")]
    items = classify_gaps(ticker="BBRI", results=results)
    assert len(items) == 1
    assert items[0].tier == "STRUCTURAL"
    report = merge([items])
    assert report.visible == ()


def test_not_applicable_produces_no_gap_item() -> None:
    results = [not_applicable("T_STOP", "no stop set on this position")]
    items = classify_gaps(ticker="BBRI", results=results)
    assert items == ()


def test_unevaluable_rsi_produces_one_degraded_item() -> None:
    results = [unevaluable("T_RSI", "indicators row or rsi14 missing")]
    items = classify_gaps(ticker="BBRI", results=results)
    assert len(items) == 1
    assert items[0].tier == "DEGRADED"
    assert items[0].field == "indicators.rsi14"
    assert items[0].reason == "indicators row or rsi14 missing"


def test_stale_feed_produces_degraded_items_for_its_namespaces() -> None:
    items = classify_gaps(ticker="BBRI", results=[], stale_feeds={"ohlcv_flow"})
    fields = {i.field for i in items}
    assert "ohlcv.*" in fields
    assert "flow.*" in fields
    for i in items:
        assert i.tier == "DEGRADED"
        assert "STALE_DATA" in i.reason


def test_fired_stop_with_stale_ohlcv_blocks_on_close() -> None:
    results = [fired("T_STOP", {"close": 100, "stop": 90})]
    items = classify_gaps(ticker="BBRI", results=results, stale_feeds={"ohlcv_flow"})
    blocking = [i for i in items if i.tier == "BLOCKING"]
    assert len(blocking) == 1
    assert blocking[0].field == "ohlcv.close"
    assert blocking[0].trigger_id == "T_STOP"


def test_fired_stop_with_unrelated_rsi_gap_does_not_block() -> None:
    results = [
        fired("T_STOP", {"close": 100, "stop": 90}),
        unevaluable("T_RSI", "indicators row or rsi14 missing"),
    ]
    items = classify_gaps(ticker="BBRI", results=results)
    assert [i for i in items if i.tier == "BLOCKING"] == []


def test_move_and_volume_do_not_cross_block_each_other() -> None:
    results_a = [
        fired("T_MOVE", {"move": 0.05}),
        unevaluable("T_VOLUME", "indicators row or vol_ma20 missing"),
    ]
    items_a = classify_gaps(ticker="BBRI", results=results_a)
    assert [i for i in items_a if i.tier == "BLOCKING"] == []

    results_b = [
        fired("T_VOLUME", {"volume": 1000}),
        unevaluable("T_MOVE", "indicators row or realized_vol60 missing"),
    ]
    items_b = classify_gaps(ticker="BBRI", results=results_b)
    assert [i for i in items_b if i.tier == "BLOCKING"] == []


def test_ma_cross_and_rsi_do_not_cross_block_but_rsi_self_blocks() -> None:
    results_a = [
        fired("T_MA_CROSS", {"sma50": 100, "sma200": 90}),
        unevaluable("T_RSI", "indicators row or rsi14 missing"),
    ]
    items_a = classify_gaps(ticker="BBRI", results=results_a)
    assert [i for i in items_a if i.tier == "BLOCKING"] == []

    results_b = [fired("T_RSI", {"rsi14": 80})]
    items = classify_gaps(ticker="BBRI", results=results_b, stale_feeds={"indicators"})
    blocking = [i for i in items if i.tier == "BLOCKING"]
    assert len(blocking) == 1
    assert blocking[0].field == "indicators.rsi14"


def test_gap_report_blocking_for_and_rating_change_refused() -> None:
    bbri_items = classify_gaps(
        ticker="BBRI", results=[fired("T_STOP", {"close": 100, "stop": 90})],
        stale_feeds={"ohlcv_flow"},
    )
    bbca_items = classify_gaps(
        ticker="BBCA", results=[unevaluable("T_RSI", "indicators row or rsi14 missing")]
    )
    report = merge([bbri_items, bbca_items])
    assert report.blocking_for("BBRI") != ()
    assert report.blocking_for("BBCA") == ()
    assert report.rating_change_refused("BBRI") is True
    assert report.rating_change_refused("BBCA") is False


def test_is_structural_treats_structural_prefix_fields_as_structural_even_when_required() -> None:
    assert _is_structural("T_MACRO", ("ownership.foreign_pct",)) is True


def test_classify_gaps_is_deterministic() -> None:
    results = [
        fired("T_STOP", {"close": 100, "stop": 90}),
        unevaluable("T_RSI", "indicators row or rsi14 missing"),
    ]
    first = classify_gaps(ticker="BBRI", results=results, stale_feeds={"ohlcv_flow"})
    second = classify_gaps(ticker="BBRI", results=results, stale_feeds={"ohlcv_flow"})
    assert first == second


def test_gap_item_and_report_types_exist() -> None:
    assert GapItem is not None
    assert GapReport is not None
