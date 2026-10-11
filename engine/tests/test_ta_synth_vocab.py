"""D-24-03 / T-24-01: Tier 4 carries no advice, valuation, rating, sizing, order or composite
vocabulary. Hermetic.
"""
from __future__ import annotations

import dataclasses
import re
import typing
from collections.abc import Iterable
from pathlib import Path

from engine.ta import synth_rules
from engine.ta import types as T
from engine.tests.test_ta_confirmation_vocab import tokens
from engine.tests.test_ta_evidence import BANNED

TIER4_LITERALS = (
    T.SetupType, T.SynthSide, T.Availability, T.ReasonCode, T.EvidenceKind, T.ZoneRole,
    T.ZoneLabel, T.ZoneOrigin, T.ScenarioCondition, T.ScenarioImplication, T.ComponentName,
    T.ComponentReading,
)
TIER4_TYPES = (
    T.EvidenceRef, T.ZoneRef, T.SetupZone, T.Setup, T.Scenario, T.EvidenceComponent,
    T.SynthesisSet,
)
ADVICE_TOKENS = frozenset({
    "buy", "sell", "hold", "accumulate", "overweight", "underweight", "recommend",
    "recommendation", "recommended", "undervalued", "overvalued", "fair", "valuation",
    "outperform", "underperform", "likely", "verdict", "rating", "signal", "trap", "winner",
    "bias", "target", "entry", "exit", "profit", "cheap", "expensive",
})
SIZING_TOKENS = frozenset({
    "size", "sizing", "qty", "quantity", "lot", "lots", "shares", "stop", "limit", "order",
    "orders", "allocation", "allocate", "stake", "leverage", "position", "positions",
    "exposure",
})
COMPOSITE_TOKENS = frozenset({
    "composite", "total", "overall", "aggregate", "rank", "ranking", "score", "scores",
    "weight", "weights", "weighted", "sum", "net",
})
ALLOWED_IDENTIFIERS = frozenset({"entry_zone", "target_zone", "target_zones", "invalidation_zone"})
POLICY = Path(__file__).resolve().parents[2] / "policy" / "ta-setups.md"


def t4_offenders(values: Iterable[str], banned: frozenset[str]) -> list[str]:
    return [v for v in values if v not in ALLOWED_IDENTIFIERS and tokens(v) & banned]


def json_strings(value: object) -> list[str]:
    """Every dict key and every str leaf of a JSON-shaped value (used to scan emitted payloads)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out: list[str] = []
        for k, v in value.items():
            out.append(str(k))
            out += json_strings(v)
        return out
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in json_strings(v)]
    return []


def _literal_values() -> list[str]:
    return [str(v) for lit in TIER4_LITERALS for v in typing.get_args(lit)]


def _field_names() -> list[str]:
    return [f.name for cls in TIER4_TYPES for f in dataclasses.fields(cls)]


def _all_names() -> list[str]:
    return _literal_values() + _field_names()


def test_tier4_literal_values_carry_no_advice_tokens() -> None:
    assert len(TIER4_LITERALS) == 12
    assert t4_offenders(_literal_values(), ADVICE_TOKENS) == []


def test_tier4_field_names_carry_no_advice_tokens() -> None:
    assert len(TIER4_TYPES) == 7
    assert t4_offenders(_field_names(), ADVICE_TOKENS) == []


def test_no_sizing_or_order_fields() -> None:
    """D-24-08: no field or value carries sizing or order semantics."""
    assert t4_offenders(_all_names(), SIZING_TOKENS) == []


def test_composite_not_shipped_no_field_or_token() -> None:
    """TA-22: no composite, total, weight or score exists anywhere in the Tier 4 vocabulary."""
    assert t4_offenders(_all_names(), COMPOSITE_TOKENS) == []
    assert {f.name for f in dataclasses.fields(T.SynthesisSet)} == {
        "timeframe", "status", "reason", "setups", "scenarios", "components",
    }


def test_composite_not_shipped_is_a_recorded_decision() -> None:
    text = POLICY.read_text("utf-8")
    assert "**D-24-15**" in text
    assert "A composite technical evidence score is deliberately not shipped" in text


def test_entry_and_target_only_as_zone_identifiers() -> None:
    offenders = [
        n for n in _all_names()
        if tokens(n) & {"entry", "target"} and n not in ALLOWED_IDENTIFIERS
    ]
    assert offenders == []
    assert set(_all_names()) >= ALLOWED_IDENTIFIERS


def test_scenario_templates_carry_no_banned_words() -> None:
    banned = ADVICE_TOKENS | SIZING_TOKENS | COMPOSITE_TOKENS
    for key, template in synth_rules.SCENARIO_TEMPLATES.items():
        assert not tokens(template) & banned, key
        assert BANNED.search(template) is None, key
        assert re.fullmatch(r"[A-Za-z0-9 .,{}_-]+", template), key
    cond_impl = {(c, i) for c in T.SCENARIO_CONDITIONS for i in T.SCENARIO_IMPLICATIONS}
    assert set(synth_rules.SCENARIO_TEMPLATES) <= cond_impl
    keyed = [i for _, i in synth_rules.SCENARIO_TEMPLATES]
    assert sorted(keyed) == sorted(T.SCENARIO_IMPLICATIONS)


def test_banned_regex_clean_on_tier4_names() -> None:
    assert BANNED.search(" ".join(_all_names())) is None


def test_tier4_vocab_scanner_bites() -> None:
    assert t4_offenders(["position_size"], SIZING_TOKENS) == ["position_size"]
    assert t4_offenders(["target_price"], ADVICE_TOKENS) == ["target_price"]
    assert t4_offenders(["composite_total"], COMPOSITE_TOKENS) == ["composite_total"]
    assert t4_offenders(["target_zones"], ADVICE_TOKENS) == []
    assert json_strings({"a": ["b", {"c": "d"}]}) == ["a", "b", "c", "d"]
