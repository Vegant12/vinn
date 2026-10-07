"""engine/tests/test_brief_gaps.py -- BRIEF-08/09 coverage for engine.brief.gaps."""
from __future__ import annotations

import datetime as dt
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
from engine.checks.alert_gate import alert_reasons
from engine.etl.announcements import JAKARTA_TZ
from engine.schema.run_log import RunLogRow, run_status
from engine.schema.trigger import TRIGGER_IDS, TriggerId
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


# ---------------------------------------------------------------------------
# Phase 11 / D-05, D-06: where an ETL or compute failure surfaces, and where it does not.
#
# D-05 gives a failure exactly two channels:
#   1. always -> a gap tier in the brief, via etl_run_log -> load_stale_feeds ->
#      FEED_TO_NAMESPACES -> classify_gaps
#   2. conditionally -> Phase 7's existing OPS-05/06 alert gate, but ONLY when it cascades
#      into a BLOCKING gap (a rating change refused) or stops the brief committing at all
# D-06 says the in-between case -- a single-feed or single-ticker hiccup the brief renders
# and commits around -- stays operationally silent. These tests are what make that
# mechanical rather than aspirational.
# ---------------------------------------------------------------------------

# T_STOP's required fields are ("ohlcv.close", "position.stop") -- the first field starts
# with "ohlcv.", making it the trigger this section uses to prove a stale `adjust` source
# escalates to BLOCKING (Test 2).
OHLCV_TRIGGER: TriggerId = "T_STOP"

# T_RSI's sole required field is "indicators.rsi14" -- making it the trigger this section
# uses to prove a stale `indicators` source escalates to BLOCKING (Test 3).
INDICATORS_TRIGGER: TriggerId = "T_RSI"

_DAY = dt.date(2026, 8, 20)


def _run_dt(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 8, 20, hour, minute, tzinfo=JAKARTA_TZ)


def _run_row(**overrides: object) -> RunLogRow:
    payload: dict[str, object] = {
        "schema_version": 1,
        "date": _DAY,
        "started_at": _run_dt(17, 0),
        "finished_at": _run_dt(17, 15),
        "duration_s": 900.0,
        "status": "OK",
        "skip_reason": None,
        "tickers_covered": ("BBRI",),
        "quiet": False,
        "decisions": 0,
        "blocking_gap": False,
        "graded": 0,
        "token_usage": 0,
        "committed": True,
        "commit_sha": "a" * 40,
        "errors": (),
        "ack_at": None,
    }
    payload.update(overrides)
    return RunLogRow.model_validate(payload)


def test_stale_adjust_alone_produces_one_degraded_ohlcv_gap_and_no_blocking() -> None:
    # D-05 channel 1: a stale `adjust` compute step, with no fired trigger, is a DEGRADED
    # note on ohlcv.* -- not a blocking refusal.
    items = classify_gaps(ticker="BBRI", results=[], stale_feeds={"adjust"})
    assert len(items) == 1
    assert items[0].tier == "DEGRADED"
    assert items[0].field == "ohlcv.*"
    assert items[0].reason.startswith("STALE_DATA:")
    report = merge([items])
    assert report.blocking == ()


def test_stale_adjust_with_fired_ohlcv_trigger_blocks_the_rating_change() -> None:
    # D-05 channel 2: the same stale `adjust` source, but a level trigger FIRED on the
    # (possibly unadjusted) price series -- this must escalate to BLOCKING (T-11-08).
    results = [fired(OHLCV_TRIGGER, {"close": 100, "stop": 90})]
    items = classify_gaps(ticker="BBRI", results=results, stale_feeds={"adjust"})
    blocking = [i for i in items if i.tier == "BLOCKING"]
    assert len(blocking) == 1
    assert blocking[0].trigger_id == OHLCV_TRIGGER
    assert blocking[0].field.startswith("ohlcv.")
    report = merge([items])
    assert report.rating_change_refused("BBRI") is True


def test_stale_indicators_with_fired_indicators_trigger_blocks_the_rating_change() -> None:
    # Same D-05 channel 2 escalation, this time through the `indicators` compute source
    # rather than `adjust`.
    results = [fired(INDICATORS_TRIGGER, {"rsi14": 80})]
    items = classify_gaps(ticker="BBRI", results=results, stale_feeds={"indicators"})
    blocking = [i for i in items if i.tier == "BLOCKING"]
    assert len(blocking) == 1
    assert blocking[0].trigger_id == INDICATORS_TRIGGER
    assert blocking[0].field.startswith("indicators.")
    report = merge([items])
    assert report.rating_change_refused("BBRI") is True


def test_stale_reconcile_never_manufactures_a_gap() -> None:
    # D-06: reconcile is a cross-check, never a source of record. Even with a FIRED trigger
    # on the same ticker/date, a stale `reconcile` run produces zero gap items of its own --
    # no `reconcile.*` namespace, no spurious DEGRADED note, no BLOCKING escalation.
    results = [fired(OHLCV_TRIGGER, {"close": 100, "stop": 90})]
    items = classify_gaps(ticker="BBRI", results=results, stale_feeds={"reconcile"})
    assert not any(i.field.startswith("reconcile") for i in items)
    report = merge([items])
    assert report.blocking_for("BBRI") == ()


def test_ok_day_with_only_degraded_gaps_stays_alert_silent() -> None:
    # D-06, alert side: a day whose brief still rendered and committed around a DEGRADED
    # ETL/compute hiccup (status OK, no blocking gap) raises no operational alert.
    row = _run_row(status="OK", blocking_gap=False, errors=())
    assert alert_reasons(row, day=_DAY) == []


def test_blocking_gap_day_alerts_with_brief_09() -> None:
    # D-05 channel 2, alert side: a BLOCKING gap (rating change refused) is loud even when
    # the run otherwise completed OK.
    row = _run_row(status="OK", blocking_gap=True, errors=())
    reasons = alert_reasons(row, day=_DAY)
    assert any("BRIEF-09" in r for r in reasons)


def test_partial_run_day_alerts_with_ops_05() -> None:
    # D-05 channel 2, alert side: a PARTIAL run (e.g. the adjust or indicators step itself
    # raised) is as loud as a FAILED one, independent of the gap tier it produced.
    row = _run_row(status="PARTIAL", errors=("ingest-adjust: recompute failed",))
    reasons = alert_reasons(row, day=_DAY)
    assert any("OPS-05" in r for r in reasons)


def test_run_status_ok_when_committed_with_no_errors() -> None:
    # Regression guard for D-06's mechanical basis: an ETL/compute step that degraded
    # without raising an error leaves the day's run_status OK, not PARTIAL/FAILED.
    assert run_status(skipped=False, committed=True, errors=()) == "OK"


def test_ta_pivots_feed_maps_to_no_namespace() -> None:
    from engine.brief.gaps import FEED_TO_NAMESPACES

    assert FEED_TO_NAMESPACES["ta_pivots"] == ()
