"""engine/tests/test_brief_gaps.py -- BRIEF-08/09 coverage for engine.brief.gaps."""
from __future__ import annotations

import re

from engine.brief.gaps import (
    FEED_TO_NAMESPACES,
    NON_FEED_NAMESPACES,
    STRUCTURAL_FIELD_PREFIXES,
    STRUCTURAL_TRIGGERS,
    TRIGGER_REQUIRED_FIELDS,
    GapTier,
)
from engine.schema.trigger import TRIGGER_IDS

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
