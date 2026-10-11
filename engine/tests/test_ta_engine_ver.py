"""TA-23 -- the TA_ENGINE_VER two-snapshot gate.

Mirrors IND-03 (engine/tests/test_indicators.py::test_engine_ver_snapshot and
test_formula_change_without_version_bump_is_caught). Two independent snapshots exist:

  * test_ta_payload_snapshot: weekly bars, monthly bars and stamped pivot rows for all three
    timeframes, and the Tier 1-4 evidence for BBCA (Phases 21-24),
    built from the committed real BBCA replay data.
  * test_ta_engine_ver_snapshot: {ta_engine_ver, engine_ver}.

A TA calculation change moves the payload, which turns the first snapshot red. Regenerating it
alone would let an unversioned change land; the version snapshot is why that does not work.
The only green state is: TA calculation changed AND TA_ENGINE_VER bumped AND both snapshots
regenerated, in one commit.

ENGINE_VER coupling (Pitfall 4): the TA fixture is committed data, so a change to
engine/compute/adjust.py would not move the payload. Including ENGINE_VER in the version
snapshot makes every ENGINE_VER bump turn this file red until someone decides whether TA moved,
per the rule written in engine/compute/version.py.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

from engine.compute.version import ENGINE_VER, TA_ENGINE_VER
from engine.ta.evidence import compute_ta_evidence
from engine.ta.pivots import detect_pivots, pivot_rows
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES
from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days


def _ta_payload() -> dict[str, Any]:
    bars = load_replay_bars("BBCA")
    trading_days = load_replay_trading_days()
    as_of = bars[-1].ts
    pivots: dict[str, list[dict[str, object]]] = {}
    tf_bars = {
        tf: to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=trading_days)
        for tf in TIMEFRAMES
    }
    for tf in TIMEFRAMES:
        confirmed = [p for p in detect_pivots(tf_bars[tf]) if p.confirmed_date <= as_of]
        pivots[tf] = pivot_rows("BBCA", confirmed, computed_as_of=as_of)
    return {
        "as_of": as_of,
        "ta_engine_ver": TA_ENGINE_VER,
        "weekly_bars": [asdict(b) for b in tf_bars["weekly"]],
        "monthly_bars": [asdict(b) for b in tf_bars["monthly"]],
        "pivots": pivots,
        "tier1": asdict(compute_ta_evidence("BBCA", bars, trading_days, as_of)),
    }


def test_ta_payload_snapshot(snapshot: Any) -> None:
    payload = _ta_payload()
    assert len(payload["pivots"]["daily"]) > 0
    assert len(payload["weekly_bars"]) > 0
    for rows in payload["pivots"].values():
        assert all(row["ta_engine_ver"] == TA_ENGINE_VER for row in rows)
    assert payload["tier1"]["ta_engine_ver"] == TA_ENGINE_VER
    assert len(payload["tier1"]["timeframes"]) == 3
    patterns = payload["tier1"]["timeframes"][0]["patterns"]
    assert isinstance(patterns, dict)
    assert {"events", "conflicts", "settled_reversal_swings", "settled_converging_swings"} <= set(
        patterns
    )
    confirmation = payload["tier1"]["timeframes"][0]["confirmation"]
    assert isinstance(confirmation, dict)
    assert {"momentum", "volume", "divergences", "failures", "conflicts"} <= set(confirmation)
    synthesis = payload["tier1"]["synthesis"]
    assert isinstance(synthesis, dict)
    assert set(synthesis) == {"timeframe", "status", "reason", "setups", "scenarios", "components"}
    assert payload == snapshot


def test_ta_engine_ver_snapshot(snapshot: Any) -> None:
    """Second snapshot: bumping either version turns this red until regenerated."""
    assert {"ta_engine_ver": TA_ENGINE_VER, "engine_ver": ENGINE_VER} == snapshot  # noqa: SIM300


def test_payload_carries_current_ta_engine_ver() -> None:
    payload = _ta_payload()
    stamps = {row["ta_engine_ver"] for rows in payload["pivots"].values() for row in rows}
    assert stamps == {TA_ENGINE_VER}


def test_ta_change_without_version_bump_is_caught(snapshot: Any) -> None:
    """Simulates the TA-23 violation: perturb a computed value and confirm the payload
    snapshot rejects it while TA_ENGINE_VER is unchanged.

    On the installed syrupy 5.x, `SnapshotAssertion.__eq__` returns False on mismatch and, without
    `--snapshot-update`, writes nothing, so `tampered != snapshot` is True and this passes. Under
    `--snapshot-update` a second `.1` entry would be CREATED equal to the tampered value, which
    defeats this test: the .ambr must hold exactly ONE entry for this test name, and any
    `test_ta_change_without_version_bump_is_caught.1` entry must be deleted after a
    --snapshot-update run. syrupy's summary printing "1 snapshot failed" for this comparison
    while the Python test passes is expected, not a regression.
    """
    payload = _ta_payload()
    tampered = deepcopy(payload)
    daily = cast("list[dict[str, Any]]", tampered["pivots"]["daily"])
    daily[0]["price"] = cast("Decimal", daily[0]["price"]) + Decimal("1")
    assert tampered != payload  # the perturbation is real
    assert payload == snapshot  # the committed golden still matches the clean run
    assert tampered != snapshot  # ...and rejects the perturbed one


def test_ta_golden_tests_are_not_integration_marked() -> None:
    """A golden test gaining the integration mark would stop running in CI."""
    source = Path(__file__).read_text(encoding="utf-8")
    for name in (
        "test_ta_payload_snapshot",
        "test_ta_engine_ver_snapshot",
        "test_ta_change_without_version_bump_is_caught",
    ):
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"
