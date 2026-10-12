"""Phase 25 plan 01: TA catalog completeness, grammar, determinism, size bounds."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import json
from decimal import Decimal, InvalidOperation

import pytest

import engine.ta.catalog as cat
from engine.compute.version import TA_ENGINE_VER
from engine.ta import synth_evidence
from engine.ta.catalog import (
    LEVELS_PAYLOAD_MAX_BYTES,
    SETUP_PAYLOAD_MAX_BYTES,
    CatalogRow,
    full_catalog,
    levels_rows,
    ranked_zones,
    render_value,
    setup_rows,
)
from engine.ta.evidence import compute_ta_evidence, evidence_to_jsonable
from engine.ta.finding_grammar import (
    TA_LABEL_MAX_LEN,
    TA_LABEL_RE,
    TA_SCALAR_VALUE_RE,
    ta_source,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.test_ta_evidence import AS_OF


@pytest.fixture(scope="module")
def bbca():  # type: ignore[no-untyped-def]
    return compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)


def _cases():  # type: ignore[no-untyped-def]
    out = []
    for p in deep_fixture_paths():
        t, bars, days = load_deep_fixture(p)
        out.append(pytest.param((t, bars, days, days[-1]), id=p.stem))
    out.append(
        pytest.param(
            ("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF), id="bbca_replay"
        )
    )
    return out


@pytest.fixture(scope="module", params=_cases())
def case_ev(request):  # type: ignore[no-untyped-def]
    t, bars, days, as_of = request.param
    return compute_ta_evidence(t, bars, days, as_of)


def test_render_value() -> None:
    assert render_value(Decimal("6325.0000")) == "6325.0000"
    assert render_value(Decimal("1E+3")) == "1000"
    assert render_value(True) == "true"
    assert render_value(False) == "false"
    assert render_value(dt.date(2026, 7, 31)) == "2026-07-31"
    assert render_value(7) == "7"
    assert render_value("bullish") == "bullish"


def test_grammar() -> None:
    for ok in (
        "TA daily zone R1 price_low",
        "TA all alignment label",
        "TA daily pattern pennant 2026-07-13 breakout up",
    ):
        assert TA_LABEL_RE.match(ok)
    for bad in (
        "TA hourly zone R1 price_low",
        "close",
        "TA daily zone a b c d e f g h",
    ):
        assert not TA_LABEL_RE.match(bad)
    for ok in ("6325.0000", "8,050", "-1.25", "2026-07-31", "confirmed", "HH", "true"):
        assert TA_SCALAR_VALUE_RE.match(ok)
    for bad in ("8,050-8,200", "rsi14=58.8", "6325 IDR", "a b", ""):
        assert not TA_SCALAR_VALUE_RE.match(bad)
    assert ta_source("1.6.0") == "computed:ta_engine@1.6.0"


def test_ranked_zones_match_synth(bbca) -> None:  # type: ignore[no-untyped-def]
    daily = bbca.timeframes[0]
    ranked = ranked_zones(daily)
    r = [z for k, z in ranked if k[0] == "R"]
    s = [z for k, z in ranked if k[0] == "S"]
    c = tuple(z for k, z in ranked if k[0] == "C")
    assert (r[0] if r else None) == synth_evidence.nearest_above(daily)
    assert (s[0] if s else None) == synth_evidence.nearest_below(daily)
    assert c == synth_evidence.contested_zones(daily)


def test_setup_rows_basics(bbca) -> None:  # type: ignore[no-untyped-def]
    d = dict((r.label, r.value) for r in setup_rows(bbca, "daily"))
    assert d["TA daily close"] == "6325.0000"
    assert d["TA daily trend"] == bbca.timeframes[0].trend
    assert d["TA daily pattern pennant 2026-07-13 status"] == "confirmed"
    assert d["TA daily pattern pennant 2026-07-13 breakout up"] == "6218.7500"
    assert d["TA daily pattern pennant 2026-07-13 invalidation up"] == "6140.0000"
    assert d["TA daily synthesis status"] == "available"
    assert "TA daily setup failed_breakout side" in d


@pytest.mark.parametrize("tfn", ["weekly", "monthly"])
def test_no_synthesis_off_daily(bbca, tfn) -> None:  # type: ignore[no-untyped-def]
    for r in setup_rows(bbca, tfn):
        for tok in (" synthesis ", " setup ", " scenario ", " component "):
            assert tok not in r.label


def test_unavailable_synthesis(bbca) -> None:  # type: ignore[no-untyped-def]
    import dataclasses

    reason = "no_daily_evidence"
    old = bbca.synthesis
    syn = dataclasses.replace(
        old,
        status="unavailable",
        reason=reason,
        setups=(),
        scenarios=tuple(
            dataclasses.replace(
                sc,
                status="unavailable",
                reason=reason,
                condition=None,
                implication=None,
                zone_refs=(),
                price_low=None,
                price_high=None,
                vol_ratio_min=None,
                text=None,
            )
            for sc in old.scenarios
        ),
        components=tuple(
            dataclasses.replace(c, reading="unavailable", evidence=()) for c in old.components
        ),
    )
    ev = dataclasses.replace(bbca, synthesis=syn)
    d = {r.label: r.value for r in setup_rows(ev, "daily")}
    assert d["TA daily synthesis reason"] == reason
    assert not any(" setup " in k for k in d)


def test_levels_rows_consistent(bbca) -> None:  # type: ignore[no-untyped-def]
    rows, total, trunc = levels_rows(bbca, "daily")
    assert total == len(ranked_zones(bbca.timeframes[0]))
    assert trunc is False
    _, _, trunc2 = levels_rows(bbca, "daily", per_side=1)
    assert trunc2 is (
        total > 1
        and any(sum(1 for k, _ in ranked_zones(bbca.timeframes[0]) if k[0] == p) > 1 for p in "RSC")
    )
    setup = {r.label: r.value for r in setup_rows(bbca, "daily")}
    for r in rows:
        if r.label in setup:
            assert setup[r.label] == r.value


def test_full_catalog_collision(bbca, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    assert len(full_catalog(bbca).rows) > 0
    monkeypatch.setattr(cat, "_levels_only", lambda ev, tf: (CatalogRow("TA daily close", "1"),))
    monkeypatch.setattr(cat, "full_catalog", cat.full_catalog)
    # builders tuple references _levels_only at call time
    with pytest.raises(ValueError, match="PIPE-20"):
        cat.full_catalog(bbca)


def _numbers(obj: object, out: set[Decimal]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers(v, out)
    elif isinstance(obj, bool):
        return
    elif isinstance(obj, int):
        out.add(Decimal(obj))
    elif isinstance(obj, str):
        with contextlib.suppress(InvalidOperation):
            out.add(Decimal(obj))


def test_catalog_complete_against_evidence(case_ev) -> None:  # type: ignore[no-untyped-def]
    ev = case_ev
    full = full_catalog(ev).rows
    nums: set[Decimal] = set()
    _numbers(evidence_to_jsonable(ev), nums)
    for tf in ev.timeframes:
        n = tf.timeframe
        for rank, z in cat._capped_zones(tf, cat.SETUP_ZONES_PER_SIDE, cat.CONTESTED_ZONES_MAX):
            assert Decimal(full[f"TA {n} zone {rank} price_low"]) == z.price_low
            assert Decimal(full[f"TA {n} zone {rank} price_high"]) == z.price_high
        for s in tf.swings[-cat.SWINGS_REPORTED :]:
            key = f"TA {n} swing {s.kind} {s.formed_on.isoformat()} price"
            assert Decimal(full[key]) == s.price
        if tf.patterns is not None:
            rows = {r.label: r.value for r in setup_rows(ev, n)}
            for e in tf.patterns.events:
                if e.status == "invalidated":
                    continue
                stem = f"TA {n} pattern {e.candidate.family} {e.candidate.created_on.isoformat()}"
                for lv in e.levels:
                    k = f"{stem} {lv.role} {lv.side}"
                    if k in rows:  # beyond PATTERNS_REPORTED cap rows are absent
                        assert Decimal(rows[k]) == lv.price
    syn = ev.synthesis
    if syn is not None and syn.status == "available":
        for s in syn.setups[: cat.SETUPS_REPORTED]:
            stem = f"TA daily setup {s.type}"
            zs = [("entry_zone", s.entry_zone), ("invalidation_zone", s.invalidation_zone)]
            zs += [(f"target_zone{i + 1}", z) for i, z in enumerate(s.target_zones)]
            for role, z in zs:
                if z.status == "available":
                    assert Decimal(full[f"{stem} {role} price_low"]) == z.price_low
                    assert Decimal(full[f"{stem} {role} price_high"]) == z.price_high
        for sc in syn.scenarios:
            if sc.status == "available" and sc.price_low is not None:
                assert Decimal(full[f"TA daily scenario {sc.side} price_low"]) == sc.price_low
    for label, value in full.items():
        try:
            d = Decimal(value.replace(",", ""))
        except InvalidOperation:
            continue
        if TA_SCALAR_VALUE_RE.match(value) and len(value) == 10 and value[4] == "-":
            continue
        assert d in nums, (label, value)


def test_catalog_labels_unique_grammatical_scalar(case_ev) -> None:  # type: ignore[no-untyped-def]
    allrows = []
    for name in ("daily", "weekly", "monthly"):
        allrows += list(setup_rows(case_ev, name)) + list(levels_rows(case_ev, name)[0])
    for r in allrows:
        assert TA_LABEL_RE.match(r.label), r.label
        assert len(r.label) <= TA_LABEL_MAX_LEN
        assert TA_SCALAR_VALUE_RE.match(r.value), (r.label, r.value)
    setup_labels = [r.label for r in setup_rows(case_ev, "daily")]
    assert len(setup_labels) == len(set(setup_labels))
    full_catalog(case_ev)


def test_catalog_deterministic() -> None:
    a = compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)
    b = compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)
    assert dict(full_catalog(a).rows) == dict(full_catalog(b).rows)


def test_projection_size_bounds(case_ev) -> None:  # type: ignore[no-untyped-def]
    s = json.dumps([[r.label, r.value] for r in setup_rows(case_ev, "daily")])
    lv = json.dumps([[r.label, r.value] for r in levels_rows(case_ev, "daily")[0]])
    print("sizes", case_ev.ticker, len(s), len(lv))
    assert len(s) <= SETUP_PAYLOAD_MAX_BYTES
    assert len(lv) <= LEVELS_PAYLOAD_MAX_BYTES


def test_ta_engine_ver_unchanged() -> None:
    assert TA_ENGINE_VER == "1.6.0"


def test_missing_timeframe_raises_value_error(bbca):  # type: ignore[no-untyped-def]
    ev2 = dataclasses.replace(
        bbca, timeframes=tuple(t for t in bbca.timeframes if t.timeframe != "weekly")
    )
    with pytest.raises(ValueError, match="no 'weekly' timeframe"):
        cat.setup_rows(ev2, "weekly")
    with pytest.raises(ValueError, match="no 'weekly' timeframe"):
        cat.levels_rows(ev2, "weekly")
