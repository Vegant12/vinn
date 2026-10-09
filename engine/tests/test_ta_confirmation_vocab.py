"""T-23-01: Tier 3 types carry no advice or rating vocabulary and no field that could hold a
resolution. Hermetic.
"""
from __future__ import annotations

import dataclasses
import re
import typing
from collections.abc import Iterable

from engine.ta import types as T
from engine.tests.test_ta_evidence import BANNED

TIER3_LITERALS = (
    T.VolumeQuality, T.TrendVolumeLabel, T.ContractionBasis, T.DivergenceIndicator,
    T.DivergenceKind, T.DivergenceStatus, T.FailedMove, T.FailureKind, T.ConflictName,
)
TIER3_TYPES = (
    T.MomentumState, T.StructureRef, T.BreakoutVolume, T.PatternVolume, T.TrendVolume,
    T.VolumeClimax, T.VolumeContraction, T.VolumeSet, T.DivergenceFact, T.DivergenceEvent,
    T.FailedBreakout, T.Conflict, T.ConfirmationSet,
)
BANNED_TOKENS = frozenset({
    "buy", "sell", "hold", "accumulate", "overweight", "underweight", "target", "recommend",
    "recommendation", "undervalued", "overvalued", "fair", "outperform", "underperform",
    "signal", "trap", "likely", "verdict", "rating", "score", "bias", "winner", "action",
    "entry", "exit",
})
RESOLUTION_TOKENS = frozenset({
    "bias", "verdict", "net", "score", "resolved", "winner", "direction", "rank", "weight",
    "resolution",
})
# `macd_signal` names the MACD signal LINE (an indicator series, MOM-01), not a trading signal.
# The exemption is a single exact field name, so `buy_signal` and friends still fail.
INDICATOR_NAMES = frozenset({"macd_signal"})


def tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[_\W]+", name.lower()) if t}


def vocab_offenders(values: Iterable[str], banned: frozenset[str]) -> list[str]:
    return [v for v in values if v not in INDICATOR_NAMES and tokens(v) & banned]


def _literal_values() -> list[str]:
    return [str(v) for lit in TIER3_LITERALS for v in typing.get_args(lit)]


def _field_names() -> list[str]:
    return [f.name for cls in TIER3_TYPES for f in dataclasses.fields(cls)]


def test_tier3_literal_values_carry_no_banned_tokens() -> None:
    assert len(TIER3_LITERALS) == 9
    assert vocab_offenders(_literal_values(), BANNED_TOKENS) == []


def test_tier3_field_names_carry_no_banned_tokens() -> None:
    assert len(TIER3_TYPES) == 13
    assert vocab_offenders(_field_names(), BANNED_TOKENS) == []


def test_conflict_and_confirmation_set_have_no_resolution_fields() -> None:
    """CFL-01: a conflict or confirmation set has no field that could hold a resolution."""
    for cls in (T.Conflict, T.ConfirmationSet):
        names = [f.name for f in dataclasses.fields(cls)]
        assert vocab_offenders(names, RESOLUTION_TOKENS) == [], cls.__name__


def test_banned_regex_also_clean() -> None:
    text = " ".join(_literal_values() + _field_names())
    assert BANNED.search(text) is None


def test_vocab_scanner_bites() -> None:
    assert vocab_offenders(["buy_signal"], BANNED_TOKENS) == ["buy_signal"]
    assert vocab_offenders(["net_direction"], RESOLUTION_TOKENS) == ["net_direction"]
