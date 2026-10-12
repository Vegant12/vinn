"""Phase 24 / 24-07: Tier 4 assembler (SYN-01, SET-08, SYN-05, ZON-09), synthetic and real."""
from __future__ import annotations

import ast
import datetime as dt
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.evidence import compute_ta_evidence
from engine.ta.setups import activations, risk_factors
from engine.ta.synth_evidence import trigger_ref, zone_ref
from engine.ta.synth_zones import setup_zones
from engine.ta.synthesis import synthesize
from engine.ta.types import (
    COMPONENT_NAMES,
    SETUP_TYPES,
    EvidenceRef,
    SetupType,
    SynthesisSet,
    TAEvidence,
    ZoneRef,
)
from engine.tests.synth_fixtures import mk_alignment, mk_empty, mk_timeframes
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture
from engine.tests.test_ta_setups import SETUP_CASES
from engine.tests.walk_forward import decimate, walk_forward_dates

REPO = Path(__file__).resolve().parents[2]
DEEP_STEP = 50


def test_syn01_empty_daily_and_bar_dates_mismatch_are_unavailable() -> None:
    """SYN-01: no closed daily bar or mismatched bar_dates give an unavailable set, no raise."""
    s = synthesize(mk_timeframes(mk_empty("daily")), mk_alignment(), bar_dates=())
    assert s.status == "unavailable" and s.reason == "no_daily_evidence"
    assert s.setups == ()
    assert len(s.scenarios) == 3 and all(x.status == "unavailable" for x in s.scenarios)
    assert len(s.components) == 8 and all(c.reading == "unavailable" for c in s.components)
    c = SETUP_CASES["bullish_breakout"]()
    for dates in (c.bar_dates[:-1], ()):
        m = synthesize(c.timeframes, c.alignment, bar_dates=dates)
        assert m.status == "unavailable" and m.reason == "bar_dates_mismatch"
        assert m.setups == ()
        assert len(m.scenarios) == 3
        assert all(
            x.status == "unavailable" and x.reason == "bar_dates_mismatch" for x in m.scenarios
        )
        assert len(m.components) == 8 and all(x.reading == "unavailable" for x in m.components)


def bare_asserts(source: str, path: str) -> list[str]:
    return [f"{path}:{n.lineno}" for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assert)]


TIER4_MODULES = (
    "synth_evidence", "synth_zones", "setups", "scenarios", "components", "synthesis",
)


def test_tier4_modules_have_no_bare_assert() -> None:
    """SYN-01: Tier 4 modules guard explicitly, never with assert (python -O strips it)."""
    found: list[str] = []
    for m in TIER4_MODULES:
        p = REPO / "engine" / "ta" / f"{m}.py"
        found += bare_asserts(p.read_text(), str(p.relative_to(REPO)))
    assert found == []


def test_bare_assert_scanner_bites() -> None:
    """SYN-01: the scanner flags a planted assert."""
    assert bare_asserts("assert x", "planted.py") == ["planted.py:1"]


@pytest.mark.parametrize("t", SETUP_TYPES)
def test_set08_primary_flag_and_composition(t: SetupType) -> None:
    """SET-08: first setup is primary; zones and risk factors equal the composed modules."""
    c = SETUP_CASES[t]()
    s = synthesize(c.timeframes, c.alignment, bar_dates=c.bar_dates)
    assert s.status == "available"
    assert t in [x.type for x in s.setups]
    assert [x.primary for x in s.setups] == [i == 0 for i in range(len(s.setups))]
    daily = c.timeframes[0]
    acts = {a.type: a for a in activations(daily, c.bar_dates)}
    for x in s.setups:
        z = setup_zones(acts[x.type], daily)
        assert (x.entry_zone, x.target_zones, x.invalidation_zone) == (
            z.entry, z.targets, z.invalidation,
        )
        assert x.zone_distance_ratio_reason == z.ratio_reason
        assert x.risk_factors == risk_factors(daily, c.alignment, x.side)
    assert len(s.scenarios) == 3 and len(s.components) == len(COMPONENT_NAMES)


def ratio_readers(source: str, path: str) -> list[str]:
    """Attribute reads of zone_distance_ratio; the Setup dataclass's own `self.` invariant check
    in engine/ta/types.py is validation of its own field, not consumption, and is exempt."""
    tree = ast.parse(source)
    own = path == "engine/ta/types.py"
    return [
        f"{path}:{n.lineno}"
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and n.attr == "zone_distance_ratio"
        and not (own and isinstance(n.value, ast.Name) and n.value.id == "self")
    ]


def test_zon09_ratio_never_read_by_production_code() -> None:
    """ZON-09: no production code reads zone_distance_ratio (D-24-08)."""
    offenders: list[str] = []
    for top in ("engine", "mcp_servers", "scripts"):
        for p in (REPO / top).rglob("*.py"):
            rel = p.relative_to(REPO)
            if ".venv" in rel.parts or rel.parts[:2] == ("engine", "tests"):
                continue
            offenders += ratio_readers(p.read_text("utf-8"), str(rel))
    assert offenders == []


def test_zon09_scanner_bites() -> None:
    """ZON-09: the scanner flags a planted attribute read."""
    assert ratio_readers("x = s.zone_distance_ratio", "planted.py") == ["planted.py:1"]


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


def _real_evidence() -> list[TAEvidence]:
    out: list[TAEvidence] = []
    for path in deep_fixture_paths():
        ticker, bars, days = _deep(path)
        dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
        if bars[-1].ts not in dates:
            dates.append(bars[-1].ts)
        for d in dates:
            out.append(compute_ta_evidence(ticker, [b for b in bars if b.ts <= d], days, d))
    return out


@cache
def _real_cached() -> tuple[TAEvidence, ...]:
    return tuple(_real_evidence())


def _zone_refs(s: SynthesisSet) -> list[ZoneRef]:
    refs: list[ZoneRef] = []
    for x in s.setups:
        for z in (x.entry_zone, *x.target_zones, x.invalidation_zone):
            refs.extend(z.refs)
    for sc in s.scenarios:
        refs.extend(sc.zone_refs)
    return refs


def test_refs_resolve_on_real_fixtures() -> None:
    """SYN-05: every evidence and zone reference resolves to a Tier 1-3 object."""
    from engine.ta.synth_evidence import resolve_evidence

    for ev in _real_cached():
        s = ev.synthesis
        assert s is not None
        daily = ev.timeframes[0]
        evid: list[EvidenceRef] = []
        for x in s.setups:
            evid += [*x.evidence, *x.risk_factors]
        for c in s.components:
            evid += list(c.evidence)
        for ref in evid:
            assert len(resolve_evidence(ref, daily, ev.alignment)) == 1, (ev.ticker, ev.as_of, ref)
        zones = {zone_ref(z) for z in daily.zones}
        trig = {trigger_ref(b.trigger) for b in daily.breakouts}
        if daily.confirmation is not None:
            trig |= {trigger_ref(f.trigger) for f in daily.confirmation.failures}
        for zr in _zone_refs(s):
            if zr.origin == "tier1_zone":
                assert zr in zones, (ev.ticker, ev.as_of, zr)
            else:
                assert zr in trig, (ev.ticker, ev.as_of, zr)


def test_three_scenarios_eight_components_on_real_fixtures() -> None:
    """SCN-01 / CMP-01: every real synthesis has 3 scenarios and 8 components."""
    evs = _real_cached()
    assert evs
    for ev in evs:
        assert ev.synthesis is not None
        assert len(ev.synthesis.scenarios) == 3
        assert len(ev.synthesis.components) == 8


def test_zon07_zon09_hold_on_real_fixtures() -> None:
    """ZON-07: measured_move lies beyond the close and differs from next_level; ZON-09: every
    None ratio has a reason and every range_bound setup reads close_inside_invalidation_zone."""
    n_setups = 0
    for ev in _real_cached():
        if ev.synthesis is None or ev.synthesis.status != "available":
            continue
        close = ev.timeframes[0].close
        assert close is not None
        for x in ev.synthesis.setups:
            n_setups += 1
            assert (x.zone_distance_ratio is None) != (x.zone_distance_ratio_reason is None)
            if x.type == "range_bound":
                assert x.zone_distance_ratio_reason == "close_inside_invalidation_zone"
            if len(x.target_zones) == 2 and x.target_zones[1].status == "available":
                mm = x.target_zones[1]
                assert mm.price_low is not None and mm.price_high is not None
                if x.side == "bullish":
                    assert mm.price_low > close
                else:
                    assert mm.price_high < close
                assert mm.refs != x.target_zones[0].refs
    assert n_setups > 0
